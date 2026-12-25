@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.13 -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
echo Environment ready.
pause
exit /b 0
:fail
echo Install Python 3.13 with the Python launcher and check your Internet connection.
pause
exit /b 1
