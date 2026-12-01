@echo off
REM Подготовка Koda на новом компьютере: своё окружение + зависимости.
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m venv .venv
) else (
    where python >nul 2>nul
    if not %errorlevel%==0 (
        echo Python не найден. Установите Python 3.10+ с python.org
        echo и отметьте галочку "Add python.exe to PATH".
        pause
        exit /b 1
    )
    python -m venv .venv
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
) else (
    echo Не удалось создать окружение .venv
    pause
    exit /b 1
)

echo.
echo Готово. Запускайте run.bat
pause
