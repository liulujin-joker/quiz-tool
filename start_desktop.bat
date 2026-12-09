@echo off
chcp 65001 >nul
title 题库刷题（排查模式）
cd /d "%~dp0"

rem 这是「带黑窗」的启动方式，只在打不开、要看到报错时用。
rem 日常请双击桌面上的「题库刷题」图标（pythonw 启动，没有黑窗）。

set PY=
if exist "C:\Program Files\Python310\python.exe" set PY=C:\Program Files\Python310\python.exe
if not defined PY (
  for /f "delims=" %%i in ('where python 2^>nul') do if not defined PY set PY=%%i
)
if not defined PY (
  echo 没找到 Python，请先装 Python 3.10+ 并勾选 Add to PATH
  pause
  exit /b 1
)

"%PY%" -c "import fastapi, uvicorn" 2>nul
if errorlevel 1 (
  echo 首次运行，安装依赖...
  "%PY%" -m pip install -r requirements.txt
)

"%PY%" -m app.desktop
if errorlevel 1 pause
