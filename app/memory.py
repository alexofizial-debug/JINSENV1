"""Memoria persistente en SQLite: recuerdos, historial, registro de acciones y recordatorios."""
from __future__ import annotations

import csv
import json
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import vault

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories(
    id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL DEFAULT 'general',
    content TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL, role TEXT NOT NULL,
    text TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS action_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, tool TEXT NOT NULL,
    args TEXT, outcome TEXT NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS reminders(
    id INTEGER PRIMARY KEY AUTOINCREMENT, due REAL NOT NULL, text TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS contacts(
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', aliases TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS routines(
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    triggers TEXT NOT NULL DEFAULT '[]', steps TEXT NOT NULL DEFAULT '',
    schedule TEXT NOT NULL DEFAULT '', days TEXT NOT NULL DEFAULT '', last_run TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS usage(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, model TEXT NOT NULL, input INTEGER NOT NULL DEFAULT 0,
    output INTEGER NOT NULL DEFAULT 0, cache_read INTEGER NOT NULL DEFAULT 0, cache_write INTEGER NOT NULL DEFAULT 0,
    searches INTEGER NOT NULL DEFAULT 0, cost REAL NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_msg_ts ON messages(ts);
"""


class Memory:
    def __init__(self, path: Path | str, key: bytes | None = None):
        """key: si se entrega, la base vive en memoria y se guarda CIFRADA en `path` (migra una base antigua sin cifrar)."""
        self._lock = threading.RLock()
        self._path = None if str(path) == ":memory:" else Path(path)
        self._key = key if (key and self._path) else None
        self.recovered = False                       # True si no se pudo descifrar y se partió de cero
        self._closed = False
        self._db_closed = False
        self._needs_save = False                     # ¿hay algo que escribir al abrir? (archivo nuevo, migración o recuperación)
        if self._key:
            self._db = self._open_encrypted()
            self._evt = threading.Event()
            threading.Thread(target=self._saver, name="memoria-cifrada", daemon=True).start()
        else:
            self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.executescript(SCHEMA)
            for ddl in ("ALTER TABLE contacts ADD COLUMN telegram TEXT NOT NULL DEFAULT ''",
                        "ALTER TABLE routines ADD COLUMN event TEXT NOT NULL DEFAULT ''"):     # migraciones suaves
                try:
                    self._db.execute(ddl)
                except sqlite3.OperationalError:
                    pass
            self._db.commit()
        if self._needs_save:
            self._touch()
        self.session = time.strftime("%Y%m%d-%H%M%S")

    # ---------------- cifrado en reposo ----------------
    def _open_encrypted(self) -> sqlite3.Connection:
        db = sqlite3.connect(":memory:", check_same_thread=False)
        data = self._path.read_bytes() if self._path.exists() else b""
        plain = b""
        self._needs_save = not data
        if data:
            try:
                if vault.is_encrypted(data):
                    plain = vault.decrypt(data, self._key)
                elif data.startswith(b"SQLite format 3"):          # base antigua sin cifrar: se migra
                    plain = data
                    self._needs_save = True
                else:
                    raise ValueError("formato desconocido")
            except Exception as e:  # noqa: BLE001 - clave incorrecta o archivo dañado
                bad = self._path.with_suffix(".corrupt")
                log.error("No se pudo abrir la memoria cifrada (%s); se conserva como %s y se parte de cero", e, bad.name)
                os.replace(self._path, bad)
                self.recovered = True
                self._needs_save = True
        if plain:
            db.deserialize(plain)
        return db

    def _touch(self) -> None:
        if self._key:
            self._evt.set()

    def _saver(self) -> None:
        while not self._closed:
            self._evt.wait()
            if self._closed:
                break
            time.sleep(1.5)                                       # agrupa varias escrituras seguidas
            if self._closed:
                break
            self._evt.clear()
            try:
                self.flush()
            except Exception:  # noqa: BLE001
                log.exception("No se pudo guardar la memoria cifrada")

    def flush(self) -> None:
        """Escribe ahora el archivo cifrado (de forma atómica)."""
        if not self._key:
            return
        with self._lock:
            if self._db_closed:                                   # el guardado diferido llegó tras cerrar la base
                return
            blob = vault.encrypt(self._db.serialize(), self._key)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        os.replace(tmp, self._path)

    def export_actions_csv(self, path: str | Path) -> int:
        """Exporta el registro de acciones (herramienta, resultado y detalle; sin los argumentos). Devuelve las filas."""
        rows = self._rows(self._q("SELECT * FROM action_log ORDER BY id"))
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["fecha", "herramienta", "resultado", "detalle"])
            for r in rows:
                w.writerow([datetime.fromtimestamp(r["ts"]).strftime("%Y-%m-%d %H:%M:%S"), r["tool"], r["outcome"], r["detail"] or ""])
        return len(rows)

    # ---------------- utilidades ----------------
    def _q(self, sql: str, params=(), commit=False):
        with self._lock:
            cur = self._db.execute(sql, params)
            if commit:
                self._db.commit()
                self._touch()
            return cur

    @staticmethod
    def _rows(cur) -> list[dict]:
        return [dict(r) for r in cur.fetchall()]

    # ---------------- recuerdos ----------------
    def add_memory(self, content: str, category: str = "general") -> int:
        content = content.strip()
        if not content:
            raise ValueError("Recuerdo vacío")
        now = time.time()
        dup = self._q("SELECT id FROM memories WHERE lower(content)=lower(?)", (content,)).fetchone()
        if dup:                                   # evita duplicados exactos
            self._q("UPDATE memories SET updated=? WHERE id=?", (now, dup["id"]), True)
            return dup["id"]
        cur = self._q("INSERT INTO memories(category,content,created,updated) VALUES(?,?,?,?)",
                      (category.strip() or "general", content, now, now), True)
        return cur.lastrowid

    def list_memories(self, query: str = "", limit: int = 200) -> list[dict]:
        if query:
            like = f"%{query}%"
            cur = self._q("SELECT * FROM memories WHERE content LIKE ? OR category LIKE ? "
                          "ORDER BY updated DESC LIMIT ?", (like, like, limit))
        else:
            cur = self._q("SELECT * FROM memories ORDER BY updated DESC LIMIT ?", (limit,))
        return self._rows(cur)

    def update_memory(self, mem_id: int, content: str, category: Optional[str] = None) -> bool:
        if category is None:
            cur = self._q("UPDATE memories SET content=?, updated=? WHERE id=?", (content.strip(), time.time(), mem_id), True)
        else:
            cur = self._q("UPDATE memories SET content=?, category=?, updated=? WHERE id=?",
                          (content.strip(), category, time.time(), mem_id), True)
        return cur.rowcount > 0

    def delete_memory(self, mem_id: int) -> bool:
        return self._q("DELETE FROM memories WHERE id=?", (mem_id,), True).rowcount > 0

    def clear_memories(self) -> None:
        self._q("DELETE FROM memories", (), True)

    # ---------------- historial ----------------
    def add_message(self, role: str, text: str) -> None:
        if text.strip():
            self._q("INSERT INTO messages(session,role,text,ts) VALUES(?,?,?,?)",
                    (self.session, role, text.strip(), time.time()), True)

    def recent_messages(self, limit: int = 60, other_sessions_only: bool = False) -> list[dict]:
        if other_sessions_only:
            cur = self._q("SELECT * FROM messages WHERE session<>? ORDER BY id DESC LIMIT ?", (self.session, limit))
        else:
            cur = self._q("SELECT * FROM messages ORDER BY id DESC LIMIT ?", (limit,))
        return list(reversed(self._rows(cur)))

    def search_messages(self, query: str, limit: int = 12) -> list[dict]:
        cur = self._q("SELECT * FROM messages WHERE text LIKE ? ORDER BY id DESC LIMIT ?", (f"%{query}%", limit))
        return list(reversed(self._rows(cur)))

    def clear_messages(self) -> None:
        self._q("DELETE FROM messages", (), True)

    # ---------------- registro de acciones ----------------
    def log_action(self, tool: str, args: dict, outcome: str, detail: str = "") -> None:
        try:
            a = json.dumps(args, ensure_ascii=False, default=str)[:600]
        except Exception:
            a = str(args)[:600]
        self._q("INSERT INTO action_log(ts,tool,args,outcome,detail) VALUES(?,?,?,?,?)",
                (time.time(), tool, a, outcome, detail[:300]), True)

    def recent_actions(self, limit: int = 100) -> list[dict]:
        return self._rows(self._q("SELECT * FROM action_log ORDER BY id DESC LIMIT ?", (limit,)))

    # ---------------- recordatorios ----------------
    def add_reminder(self, due_ts: float, text: str) -> int:
        return self._q("INSERT INTO reminders(due,text) VALUES(?,?)", (due_ts, text.strip()), True).lastrowid

    def due_reminders(self, now: Optional[float] = None) -> list[dict]:
        return self._rows(self._q("SELECT * FROM reminders WHERE done=0 AND due<=? ORDER BY due", (now or time.time(),)))

    def pending_reminders(self) -> list[dict]:
        return self._rows(self._q("SELECT * FROM reminders WHERE done=0 ORDER BY due"))

    def finish_reminder(self, rid: int) -> None:
        self._q("UPDATE reminders SET done=1 WHERE id=?", (rid,), True)

    # ---------------- gasto de la API ----------------
    def add_usage(self, model: str, u: dict, cost: float) -> None:
        self._q("INSERT INTO usage(ts,model,input,output,cache_read,cache_write,searches,cost) VALUES(?,?,?,?,?,?,?,?)",
                (time.time(), model, u.get("input", 0), u.get("output", 0), u.get("cache_read", 0),
                 u.get("cache_write", 0), u.get("searches", 0), cost), True)

    def usage_since(self, since_ts: float) -> dict:
        r = self._q("SELECT COUNT(*) n, COALESCE(SUM(cost),0) c, COALESCE(SUM(input),0) i, COALESCE(SUM(output),0) o "
                    "FROM usage WHERE ts>=?", (since_ts,)).fetchone()
        return {"calls": r["n"], "cost": r["c"], "input": r["i"], "output": r["o"]}

    def usage_by_model(self, since_ts: float) -> list[dict]:
        return self._rows(self._q("SELECT model, COUNT(*) calls, SUM(cost) cost FROM usage WHERE ts>=? GROUP BY model "
                                  "ORDER BY cost DESC", (since_ts,)))

    def clear_usage(self) -> None:
        self._q("DELETE FROM usage", (), True)

    # ---------------- contactos ----------------
    def save_contact(self, name: str, phone: str = "", email: str = "", aliases: str = "", telegram: str = "") -> int:
        name = name.strip()
        if not name:
            raise ValueError("Falta el nombre")
        row = self._q("SELECT * FROM contacts WHERE name=?", (name,)).fetchone()
        if row:                                          # actualiza solo lo que llega informado
            phone, email, aliases = phone or row["phone"], email or row["email"], aliases or row["aliases"]
            telegram = telegram or row["telegram"]
            self._q("UPDATE contacts SET phone=?, email=?, aliases=?, telegram=? WHERE id=?",
                    (phone, email, aliases, telegram, row["id"]), True)
            return row["id"]
        return self._q("INSERT INTO contacts(name,phone,email,aliases,telegram) VALUES(?,?,?,?,?)",
                       (name, phone, email, aliases, telegram), True).lastrowid

    def list_contacts(self) -> list[dict]:
        return self._rows(self._q("SELECT * FROM contacts ORDER BY name"))

    def delete_contact(self, contact_id: int) -> bool:
        return self._q("DELETE FROM contacts WHERE id=?", (contact_id,), True).rowcount > 0

    # ---------------- rutinas ----------------
    def save_routine(self, name: str, triggers: list, steps: str, schedule: str = "", days: str = "", event: str = "") -> int:
        name = name.strip()
        if not name:
            raise ValueError("Falta el nombre")
        trig = json.dumps([t.strip() for t in triggers if t.strip()], ensure_ascii=False)
        row = self._q("SELECT id FROM routines WHERE name=?", (name,)).fetchone()
        if row:
            self._q("UPDATE routines SET triggers=?, steps=?, schedule=?, days=?, event=? WHERE id=?",
                    (trig, steps, schedule.strip(), days.strip(), event.strip(), row["id"]), True)
            return row["id"]
        return self._q("INSERT INTO routines(name,triggers,steps,schedule,days,event) VALUES(?,?,?,?,?,?)",
                       (name, trig, steps, schedule.strip(), days.strip(), event.strip()), True).lastrowid

    def list_routines(self) -> list[dict]:
        rows = self._rows(self._q("SELECT * FROM routines ORDER BY name"))
        for r in rows:
            r["triggers"] = json.loads(r["triggers"] or "[]")
        return rows

    def delete_routine(self, name: str) -> bool:
        return self._q("DELETE FROM routines WHERE name=?", (name.strip(),), True).rowcount > 0

    def mark_routine_run(self, name: str, stamp: str) -> None:
        self._q("UPDATE routines SET last_run=? WHERE name=?", (stamp, name), True)

    def close(self) -> None:
        self._closed = True
        if self._key:
            self._evt.set()
            try:
                self.flush()
            except Exception:  # noqa: BLE001
                log.exception("Guardado final de la memoria")
        with self._lock:
            self._db_closed = True
            self._db.close()
