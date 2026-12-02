@echo off
REM Double-click to start BountyGuideAI. First run creates the virtualenv.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Setting up for first run...
  python -m venv .venv
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
.venv\Scripts\python run.py %*
