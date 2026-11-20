@echo off
setlocal
cd /d "%~dp0"
py -3.12 -m venv .venv || goto failed
.venv\Scripts\python -m pip install -r requirements-ai.txt || goto failed
.venv\Scripts\python setup_ai.py || goto failed
echo AI siap. Jalankan Start-Local.bat.
pause
exit /b 0
:failed
echo Setup gagal. Semak Python 3.12 x64 dan sambungan internet.
pause
exit /b 1
