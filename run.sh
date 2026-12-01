#!/usr/bin/env bash
# Lancement local (Linux/macOS). Prérequis : Python 3.10+ ; Tesseract recommandé pour l'OCR.
set -e
cd "$(dirname "$0")/backend"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
echo ">> DocGuard : http://localhost:8000"
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
