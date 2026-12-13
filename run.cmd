@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Missing .venv - follow the installation steps in README.md.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m bioimage
if errorlevel 1 (
    echo.
    echo BioImage Explorer stopped with an error. Details: bioimage-error.log
    pause
)
