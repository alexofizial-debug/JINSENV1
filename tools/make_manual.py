"""Convierte MANUAL_DE_USUARIO.md en dist/MANUAL_DE_USUARIO.html (con estilo oscuro)."""
from pathlib import Path
import markdown

root = Path(__file__).resolve().parent.parent
html = markdown.markdown((root / "MANUAL_DE_USUARIO.md").read_text(encoding="utf-8"), extensions=["tables", "toc"])
page = f"""<!doctype html><html lang="es"><meta charset="utf-8"><title>JINSEN — Manual de usuario</title>
<style>body{{background:#0a0b0e;color:#e9ebef;font:16px/1.6 'Segoe UI',sans-serif;max-width:820px;margin:40px auto;padding:0 20px}}
h1,h2,h3{{font-weight:300;letter-spacing:.04em}}h1{{color:#ff3040}}a{{color:#ff6070}}code{{background:#14161b;padding:2px 6px;border-radius:5px}}
table{{border-collapse:collapse}}td,th{{border:1px solid #252830;padding:6px 12px}}blockquote{{border-left:3px solid #ff3040;margin:0;padding-left:14px;color:#8b919d}}</style>
<body>{html}</body></html>"""
out = root / "dist"
out.mkdir(exist_ok=True)
(out / "MANUAL_DE_USUARIO.html").write_text(page, encoding="utf-8")
print("manual generado")
