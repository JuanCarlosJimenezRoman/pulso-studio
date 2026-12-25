@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo Instala FFmpeg primero: winget install Gyan.FFmpeg
  pause
  exit /b 1
)
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  pause
  exit /b 1
)
echo Abre http://127.0.0.1:8765 en tu navegador.
.venv\Scripts\python.exe run.py
pause
