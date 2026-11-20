@echo off
setlocal
where py >nul 2>&1
if not errorlevel 1 (
    py -3 --version >nul 2>&1
    if not errorlevel 1 (
        py -3 "%~dp0start_local.py" %*
        goto finish
    )
)
where python >nul 2>&1
if not errorlevel 1 (
    python "%~dp0start_local.py" %*
    goto finish
)
echo Python 3 diperlukan untuk jalankan galeri LAN.
:finish
pause
