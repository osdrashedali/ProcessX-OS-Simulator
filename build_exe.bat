@echo off
REM Builds dist\ProcessX\ProcessX.exe (run from the project folder, inside your virtual environment)
pip install -r requirements.txt || exit /b 1
pyinstaller ProcessX.spec --noconfirm --clean || exit /b 1
echo.
echo Done: dist\ProcessX\ProcessX.exe
