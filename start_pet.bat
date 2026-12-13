@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PET_PYTHON="
set "PET_READY="
if exist ".venv\Scripts\python.exe" call :check "%~dp0.venv\Scripts\python.exe"
if defined PET_READY goto launch
for /f "delims=" %%I in ('where python.exe 2^>nul ^| findstr /i /v "\\WindowsApps\\"') do if not defined PET_READY call :check "%%I"
if defined PET_READY goto launch
for /f "delims=" %%I in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do call :check "%%I"
if defined PET_READY goto launch
for /d %%I in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if not defined PET_READY if exist "%%I\python.exe" call :check "%%I\python.exe"
if defined PET_READY goto launch
rem The Chinese help file includes the manual command: pip install -r requirements.txt
echo.
type "config\start_help.txt"
echo.
if not defined PET_PYTHON goto help
echo "%PET_PYTHON%" -m pip install -r requirements.txt
type "config\install_prompt.txt"
choice /c YN /n
if errorlevel 2 exit /b 1
if errorlevel 1 goto install
:help
pause
exit /b 1

:install
"%PET_PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto help
call :check "%PET_PYTHON%"
if defined PET_READY goto launch
goto help

:check
"%~1" -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 exit /b
if not defined PET_PYTHON set "PET_PYTHON=%~1"
"%~1" -c "from PySide6.QtWidgets import QApplication; from PIL import Image; import httpx" >nul 2>&1
if errorlevel 1 exit /b
set "PET_READY=%~1"
exit /b 0

:launch
for %%I in ("%PET_READY%") do set "PYW=%%~dpIpythonw.exe"
if exist "%PYW%" (
    start "" "%PYW%" "%~dp0run.py"
) else (
    "%PET_READY%" "%~dp0run.py"
)
