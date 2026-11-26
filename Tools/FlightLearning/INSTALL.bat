@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher missing. Install Python 3.11 or newer. & exit /b 1)
where ffmpeg >nul 2>nul || (echo FFmpeg is required on PATH. & exit /b 1)
where ffprobe >nul 2>nul || (echo FFprobe is required on PATH. & exit /b 1)
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv || exit /b 1
".venv\Scripts\python.exe" -m pip install --upgrade pip || exit /b 1
".venv\Scripts\python.exe" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128 || exit /b 1
".venv\Scripts\python.exe" -m pip install -e ".[ml]" || exit /b 1
".venv\Scripts\python.exe" -c "import torch; print('CUDA available:',torch.cuda.is_available()); print('GPU:',torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only')" || exit /b 1
echo Installed. Keep videos and models outside the Git folder.
