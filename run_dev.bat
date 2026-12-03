@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=py -3.12
if exist .venv ( findstr /c:"version = 3.12" .venv\pyvenv.cfg >nul || rmdir /s /q .venv )
if not exist .venv ( %PY% -m venv .venv )
call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt
python main.py --debug
pause
