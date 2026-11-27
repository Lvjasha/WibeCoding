@echo off
rem Запуск TimeTracker без консоли. Если зависимостей нет — создаёт .venv и ставит их.
setlocal
cd /d "%~dp0"

python -c "import PySide6, win32gui" >nul 2>&1
if not errorlevel 1 (
    start "" pythonw "src\main.py"
    exit /b 0
)

if not exist ".venv\Scripts\pythonw.exe" (
    echo [TimeTracker] Готовлю окружение, это займёт минуту...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)

start "" ".venv\Scripts\pythonw.exe" "src\main.py"
exit /b 0

:error
echo [TimeTracker] Не удалось подготовить окружение. Нужен Python 3.10+ в PATH.
pause
exit /b 1
