@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run INSTALL.bat first. & exit /b 1)
if "%~1"=="" (echo Usage: ANALYZE_VIDEO.bat "VIDEO.MP4" [--detector "SUIT.PT"] [--pose "POSE.PT"] & exit /b 2)
".venv\Scripts\python.exe" -m flightlab.windows analyze %*
exit /b %errorlevel%
