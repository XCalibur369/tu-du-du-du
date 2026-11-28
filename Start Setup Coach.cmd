@echo off
setlocal
cd /d "%~dp0"
python -c "import tkinter, numpy, torch, safetensors" >nul 2>nul
if errorlevel 1 goto dependencies
where pythonw.exe >nul 2>nul
if errorlevel 1 goto console
start "" pythonw.exe "%~dp0coach.py"
exit /b
:console
python "%~dp0coach.py"
if errorlevel 1 pause
exit /b
:dependencies
echo Setup Coach needs Python with Tk, NumPy, PyTorch and safetensors.
echo Install the dependencies with:
echo python -m pip install -r requirements.txt
pause
