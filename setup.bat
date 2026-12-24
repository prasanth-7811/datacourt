@echo off
cd /d "%~dp0"
python -m venv .venv || exit /b 1
.venv\Scripts\python -m pip install -q -r requirements.txt || exit /b 1
.venv\Scripts\python -m pytest -q || exit /b 1
.venv\Scripts\streamlit run app.py
