@echo off
chcp 65001 >nul 2>&1

title CrossOS Copy - Build Tool
cls

echo.
echo ========================================
echo.
echo       CrossOS Copy - Windows Build Tool
echo.
echo ========================================
echo.

timeout /t 1 /nobreak >nul

echo [CHECK] Checking Python environment...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Python not found!
    echo.
    echo Please install Python:
    echo https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

python --version
echo.

echo [1/3] Installing dependencies...
pip uninstall pathlib -y -q 2>nul
pip install pyperclip -q
pip install pyautogui -q
pip install pywin32 -q
pip install pyinstaller -q
echo [OK] Dependencies installed
echo.

if not exist "dist" mkdir dist
if not exist "build" mkdir build

echo [2/3] Building executable...
echo [INFO] This may take a few minutes...
echo.

pyinstaller --onefile --noconsole ^
    --name CrossOS ^
    --distpath dist ^
    --workpath build ^
    --specpath . ^
    --hidden-import=tkinter ^
    --hidden-import=tkinter.scrolledtext ^
    --hidden-import=tkinter.font ^
    --hidden-import=pyperclip ^
    --hidden-import=pyautogui ^
    --hidden-import=win32clipboard ^
    --hidden-import=win32con ^
    --collect-all=tkinter ^
    --collect-all=pyperclip ^
    client.py

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Build failed!
    echo.
    pause
    exit /b 1
)
echo [OK] Build completed
echo.

echo [3/3] Cleaning up...
if exist "build" rmdir /s /q build 2>nul
echo [OK] Cleanup completed
echo.

echo ========================================
echo.
echo          Build Successful!
echo.
echo ========================================
echo.
echo File location:
echo %CD%\dist\CrossOS.exe
echo.
if exist "dist\CrossOS.exe" (
    for %%A in (dist\CrossOS.exe) do echo Size: %%~zA bytes
)
echo.
echo.
echo [USAGE]
echo 1. Run dist\CrossOS.exe
echo 2. Another device also runs CrossOS
echo 3. Use /connect IP to connect
echo.
echo.
echo [Press any key to exit...]
pause >nul
