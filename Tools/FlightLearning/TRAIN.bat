@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run INSTALL.bat first. & exit /b 1)
if "%~3"=="" (echo Usage: TRAIN.bat SOURCE_HASH POOL_VERSION detect^|pose^|all [--weights PATH] [--resume LAST.PT] & exit /b 2)
".venv\Scripts\python.exe" -m flightlab.windows train %*
exit /b %errorlevel%
