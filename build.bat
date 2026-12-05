@echo off
setlocal
cd /d "%~dp0"

echo Installing dependencies...
py -m pip install --upgrade pip
py -m pip install customtkinter pynput pyinstaller pillow
if errorlevel 1 goto :pipfail

if not exist "autotyper.py" goto :nosource

if exist "dist\AutoTyper.exe" del /q "dist\AutoTyper.exe"

if exist "icon.ico" goto :withicon

echo.
echo [WARNING] icon.ico was not found next to build.bat. Building without a custom icon...
echo.
py -m PyInstaller --onefile --noconsole --clean ^
  --collect-all customtkinter ^
  --hidden-import pynput.keyboard._win32 ^
  --hidden-import pynput.mouse._win32 ^
  --name AutoTyper autotyper.py
goto :built

:withicon
echo Building AutoTyper.exe with icon.ico...
py -m PyInstaller --onefile --noconsole --clean ^
  --icon icon.ico ^
  --add-data "icon.ico;." ^
  --collect-all customtkinter ^
  --hidden-import pynput.keyboard._win32 ^
  --hidden-import pynput.mouse._win32 ^
  --name AutoTyper autotyper.py

:built
if not exist "dist\AutoTyper.exe" goto :buildfail

echo Refreshing Windows icon cache...
ie4uinit.exe -show >nul 2>&1

echo.
echo ============================================================
echo  Done! Your single file is here:  dist\AutoTyper.exe
echo  (You can ignore the build folder and the .spec file.)
echo ============================================================
pause
exit /b 0

:pipfail
echo.
echo [ERROR] Could not install the required packages. Check your internet connection and that Python is installed.
pause
exit /b 1

:nosource
echo.
echo [ERROR] autotyper.py was not found next to build.bat.
pause
exit /b 1

:buildfail
echo.
echo [ERROR] The build failed and dist\AutoTyper.exe was not created. Close AutoTyper if it is running, then scroll up to see the error lines.
pause
exit /b 1
