@echo off
setlocal
cd /d "%~dp0"
if not exist "uninstall.ps1" (
    echo uninstall.ps1 not found next to this batch file.
    pause
    exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "uninstall.ps1" %*
echo.
pause
