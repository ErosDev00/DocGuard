@echo off
cd /d "%~dp0backend"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
echo ^>^> DocGuard : http://localhost:8000
uvicorn app.main:app --host 127.0.0.1 --port 8000
