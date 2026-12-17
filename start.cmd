@echo off
cd /d "%~dp0"
if exist ".tools\python\python.exe" (
  ".tools\python\python.exe" run.py
) else (
  if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt && ".venv\Scripts\python.exe" run.py
)
pause
