@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" server\main.py
if errorlevel 1 pause
