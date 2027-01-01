@echo off
setlocal
cd /d "%~dp0"
if /i not "%~1"=="--check" nvidia-smi || goto fail

set "P=env\Scripts\python.exe"
if exist "%P%" goto ready
for %%V in (3.11 3.12 3.10) do (
  py -%%V -c "import sys; assert sys.maxsize > 2**32" >nul 2>&1 && (
    py -%%V -m venv env || goto fail
    goto ready
  )
)
python -c "import sys; assert sys.maxsize > 2**32 and (3,10) <= sys.version_info[:2] <= (3,12)" >nul 2>&1 || goto missing
python -m venv env || goto fail
:ready
"%P%" --version || goto fail
if /i "%~1"=="--check" exit /b 0
"%P%" -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cu118 || goto fail
"%P%" -m pip install transformers==4.55.4 peft==0.17.1 accelerate==1.10.1 bitsandbytes==0.47.0 || goto fail
"%P%" -u train.py %1 || goto fail
pause
exit /b 0
:missing
echo Install 64-bit Python with winget install -e --id Python.Python.3.11
echo Then reopen the launcher.
pause
exit /b 1
:fail
echo Check Python 3.11, NVIDIA driver, free GPU memory and internet.
pause
exit /b 1
