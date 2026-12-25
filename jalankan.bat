@echo off
cd /d "%~dp0"
set "PY=py"
where py >nul 2>nul || set "PY=python"
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python belum terpasang. Unduh dari https://www.python.org/downloads/ dan centang "Add Python to PATH".
  pause
  exit /b 1
)
%PY% -c "import cv2, PIL" >nul 2>nul || %PY% -m pip install opencv-python pillow
%PY% webcam_drive.py
if errorlevel 1 pause
 