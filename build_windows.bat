@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
title Compilando JINSEN
cd /d "%~dp0"
echo ============================================
echo   JINSEN - Compilacion (ejecutable + instalador)
echo ============================================

py -3.12 --version >nul 2>nul || (
  echo [ERROR] No se encontro Python 3.12. Abra el menu Inicio, escriba cmd, y ejecute: py install 3.12
  pause
  exit /b 1
)
set PY=py -3.12

rem Si el entorno virtual se creo con otra version de Python, se recrea con la 3.12
if exist .venv (
  findstr /c:"version = 3.12" .venv\pyvenv.cfg >nul || (
    echo Entorno anterior con otra version de Python: se recrea con 3.12...
    rmdir /s /q .venv
  )
)
rem Si el entorno existe pero su pip esta danado (por ejemplo una compilacion anterior interrumpida), se recrea
if exist .venv (
  .venv\Scripts\python.exe -m pip --version >nul 2>nul || (
    echo El entorno anterior esta danado: se recrea desde cero...
    rmdir /s /q .venv
    if exist .venv (
      echo [ERROR] No pude borrar la carpeta .venv. Cierre otras ventanas, borrela a mano y vuelva a ejecutar.
      pause
      exit /b 1
    )
  )
)
if not exist .venv (
  echo [1/6] Creando entorno virtual con Python 3.12...
  %PY% -m venv .venv || (echo [ERROR] No se pudo crear el entorno virtual & pause & exit /b 1)
)
call .venv\Scripts\activate.bat

echo [2/6] Instalando dependencias (puede tardar varios minutos)...
python -m pip --version >nul 2>nul || (echo [ERROR] pip no funciona en el entorno nuevo. Borre la carpeta .venv y vuelva a ejecutar & pause & exit /b 1)
python -m pip install --upgrade pip >nul 2>nul
python -m pip install -r requirements-dev.txt || (echo [ERROR] Fallo la instalacion de dependencias & pause & exit /b 1)

echo [3/6] Ejecutando pruebas...
python -m pytest tests -q
if errorlevel 1 echo [AVISO] Alguna prueba fallo; se continua con la compilacion de todas formas.

echo [4/6] Generando iconos y manual...
python tools\make_icon.py && python tools\make_manual.py || (echo [ERROR] No se pudieron generar recursos & pause & exit /b 1)

echo [5/6] Creando JINSEN.exe con PyInstaller...
python -m PyInstaller --noconfirm --clean jinsen.spec || (echo [ERROR] PyInstaller fallo & pause & exit /b 1)

if defined SIGN_PFX call :sign "dist\JINSEN\JINSEN.exe"
echo [6/6] Creando instalador con Inno Setup...
set ISCC=
for /d %%D in ("%ProgramFiles(x86)%\Inno Setup*" "%ProgramFiles%\Inno Setup*" "%LOCALAPPDATA%\Programs\Inno Setup*") do if exist "%%~D\ISCC.exe" set "ISCC=%%~D\ISCC.exe"
if "%ISCC%"=="" (
  echo [AVISO] Inno Setup no esta instalado: descarguelo de https://jrsoftware.org/isdl.php y vuelva a ejecutar este archivo.
  echo         Mientras tanto puede usar dist\JINSEN\JINSEN.exe directamente.
  pause & exit /b 0
)
"%ISCC%" installer\jinsen.iss || (echo [ERROR] Inno Setup fallo & pause & exit /b 1)

if defined SIGN_PFX for %%F in (dist\installer\*.exe) do call :sign "%%F"
echo.
echo LISTO:
echo   Ejecutable:  dist\JINSEN\JINSEN.exe
echo   Instalador:  dist\installer\JINSEN_Setup_1.4.1.exe
pause
exit /b 0

:sign
rem Firma digital OPCIONAL: defina SIGN_PFX (ruta al .pfx) y SIGN_PASSWORD antes de ejecutar este archivo.
set SIGNTOOL=
for /r "%ProgramFiles(x86)%\Windows Kits\10\bin" %%S in (signtool.exe) do if /i "%%~dpS" neq "" set "SIGNTOOL=%%S"
if "%SIGNTOOL%"=="" (echo [AVISO] No encontre signtool.exe: instale el Windows SDK para firmar. & goto :eof)
"%SIGNTOOL%" sign /f "%SIGN_PFX%" /p "%SIGN_PASSWORD%" /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 %1 || echo [AVISO] Fallo la firma de %1
goto :eof
