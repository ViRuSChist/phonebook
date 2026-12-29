@echo off
setlocal
cd /d "%~dp0"
if exist ".tools\python\python.exe" (
  ".tools\python\python.exe" run.py
  goto end
)
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo Install Python 3.12 or download Phonebook-Windows-x64.zip from Releases.
    goto end
  )
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto end
".venv\Scripts\python.exe" run.py
:end
pause
