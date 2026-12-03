"""Detección de la palabra de activación sobre la transcripción local (tolerante a errores de Whisper)."""
from __future__ import annotations

import difflib
import re
import unicodedata

# Variantes fonéticas frecuentes con las que se transcribe «Jinsen» en español.
DEFAULT_VARIANTS = {
    "jinsen": ["yinsen", "jensen", "ginsen", "hinsen", "jinzen", "jinson", "yinson", "jinsin", "dinsen",
               "yinsin", "chinsen", "inzen", "jincen", "jinsem", "gincen", "yincen"],
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def find_wake(text: str, wake: str, extra_variants: list[str] | None = None) -> tuple[bool, str]:
    """Devuelve (encontrada, instrucción). La instrucción es el texto tras la palabra
    (o el anterior si la palabra va al final: «abre Chrome, Jinsen»)."""
    words = [(m.group(), m.start(), m.end()) for m in re.finditer(r"[\wÀ-ÿ']+", text)]
    nw = [norm(w[0]) for w in words]
    wk = norm(wake).split()
    if not wk or not nw:
        return False, text
    wphrase = " ".join(wk)
    variants = {wphrase, *DEFAULT_VARIANTS.get(wphrase, []), *[norm(v) for v in (extra_variants or [])]}
    k = len(wk)
    for i in range(len(nw) - k + 1):
        cand = " ".join(nw[i:i + k])
        ok = cand in variants
        if not ok and len(wphrase) >= 5:
            ok = difflib.SequenceMatcher(None, cand, wphrase).ratio() >= 0.8
        if ok:
            after = text[words[i + k - 1][2]:].lstrip(" ,.:;!¡¿?-—")
            before = text[:words[i][1]].strip(" ,.:;!¡¿?-—")
            return True, (after or before).strip()
    return False, text
