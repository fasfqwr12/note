@echo off
cd /d "%~dp0"
start "" pythonw "%~dp0file_assistant_desktop.py"
start "" pythonw "%~dp0floating_assistant.py"
exit /b
