@echo off
setlocal
set "PROJECT_ROOT=%~dp0"
set "SETUP_EXIT=1"

if exist "%PROJECT_ROOT%.venv\Scripts\python.exe" (
    goto use_venv
)

where py >nul 2>nul
if not errorlevel 1 (
    goto use_py
)

where python >nul 2>nul
if not errorlevel 1 (
    goto use_python
)

echo Python 3.10 or newer was not found. Install Python, then rerun setup.bat.
exit /b 1

:use_venv
"%PROJECT_ROOT%.venv\Scripts\python.exe" "%PROJECT_ROOT%setup.py" %*
set "SETUP_EXIT=%ERRORLEVEL%"
goto finish

:use_py
py -3 "%PROJECT_ROOT%setup.py" %*
set "SETUP_EXIT=%ERRORLEVEL%"
goto finish

:use_python
python "%PROJECT_ROOT%setup.py" %*
set "SETUP_EXIT=%ERRORLEVEL%"

:finish
exit /b %SETUP_EXIT%
