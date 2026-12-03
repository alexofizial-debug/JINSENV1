# -*- mode: python ; coding: utf-8 -*-
# Genera dist/JINSEN/JINSEN.exe (carpeta autocontenida: no requiere Python en el equipo del usuario).
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [("assets", "assets")], [], []
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers", "huggingface_hub",
            "edge_tts", "miniaudio", "sounddevice", "_sounddevice_data", "keyring", "pycaw", "comtypes",
            "pypdf", "docx", "send2trash", "livekit", "aiofiles", "uiautomation", "cryptography"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception as e:  # paquete opcional no instalado
        print("aviso: no se pudo recoger", pkg, e)
for pkg in ("piper", "espeakbridge", "piper_phonemize"):      # opcionales: solo si están instalados
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception:
        pass
hiddenimports += collect_submodules("pynput") + collect_submodules("livekit") + ["keyring.backends.Windows", "win32timezone"]

a = Analysis(["main.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=["tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest",
                       "PySide6.QtWebEngineCore", "PySide6.Qt3DCore", "PySide6.QtQuick"],
             noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="JINSEN", console=False,
          icon="assets/jinsen.ico", disable_windowed_traceback=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="JINSEN")
