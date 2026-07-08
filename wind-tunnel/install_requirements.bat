@echo off
setlocal

echo ================================================
echo Thesis camera and image-processing environment
echo ================================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python was not found. Install Python 3.10 or newer first.
    pause
    exit /b 1
)

python -m pip --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pip was not found.
    pause
    exit /b 1
)

echo Installing Python packages...
python -m pip install -r requirements.txt

echo.
echo Done. Edit the paths in the scripts or set the environment variables described in README.md.
pause
