@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PY="

rem Prefer an interpreter that already has the dependencies installed
call :probe python
if not defined PY call :probe "py -3"
if not defined PY call :probe "C:\Program Files\Python310\python.exe"
if not defined PY call :probe python3

if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  if exist "C:\Program Files\Python310\python.exe" set "PY=C:\Program Files\Python310\python.exe"
)
if not defined PY (
  echo [x] Python not found. Install Python 3.9+ and tick "Add to PATH".
  pause
  exit /b 1
)

%PY% -c "import fastapi, uvicorn, fitz, bs4, multipart" >nul 2>nul
if errorlevel 1 (
  echo [*] First run: installing dependencies for %PY% ^(1-3 min^)...
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [x] pip install failed. Check your network and try again.
    pause
    exit /b 1
  )
)

echo.
echo   Starting... browser will open http://127.0.0.1:8766
echo   Close this window to stop the server.
echo.
start "" /b cmd /c "timeout /t 3 >nul & start "" http://127.0.0.1:8766"
%PY% -m app.main

pause
exit /b 0

:probe
"%~1" -c "import fastapi, uvicorn, fitz, bs4, multipart" >nul 2>nul
if errorlevel 1 goto :eof
set "PY=%~1"
goto :eof
