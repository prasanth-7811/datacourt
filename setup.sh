#!/usr/bin/env sh
# One-command setup: installs into .venv, runs the tests, opens the dashboard.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/streamlit run app.py
