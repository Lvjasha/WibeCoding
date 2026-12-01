@echo off
REM Запуск Koda без окна консоли.
REM Ищет Python в порядке: .venv рядом с проектом -> pythonw в PATH -> python.
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
    goto :eof
)
if exist ".venv\Scripts\python.exe" (
    start "" /min ".venv\Scripts\python.exe" main.py
    goto :eof
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw main.py
    goto :eof
)

where python >nul 2>nul
if %errorlevel%==0 (
    python main.py
    goto :eof
)

echo Python не найден. Запустите setup.bat или установите Python 3.10+
pause
