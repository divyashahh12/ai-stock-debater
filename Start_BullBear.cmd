@echo off
setlocal
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\BullBear\python-env"
set "PY=%VENV%\Scripts\python.exe"
if exist "%PY%" goto check
py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 goto usepython
py -3 -m venv "%VENV%"
if errorlevel 1 goto fail
goto check
:usepython
python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 goto needpython
python -m venv "%VENV%"
if errorlevel 1 goto fail
:check
"%PY%" -c "import streamlit, yfinance, lxml.etree" >nul 2>&1
if not errorlevel 1 goto run
echo Installing project dependencies in a private environment...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
:run
echo Launching Bull vs Bear on this computer. Press Ctrl+C to stop.
"%PY%" -m streamlit run app.py --server.address 127.0.0.1 --server.headless false
if errorlevel 1 goto fail
exit /b 0
:needpython
echo Install Python 3.11 or 3.12 from https://www.python.org/downloads/ and add it to PATH.
echo Meanwhile you can open Apple_Debate.html directly.
pause
exit /b 1
:fail
echo Could not start the project. Check the error above and your connection.
echo Apple_Debate.html works offline without setup.
pause
exit /b 1
