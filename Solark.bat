@echo off
title Solark
cd /d "%~dp0"
python -c "import PyQt6" 2>nul
if errorlevel 1 (
  echo Solark needs Python with PyQt6. To add it, run:  python -m pip install PyQt6
  pause
  exit /b
)
start "" pythonw solark.py
