@echo off
setlocal
cd /d "%~dp0"
python serve.py --open %*
if errorlevel 1 (
  echo FixTrail could not start. If port 8742 is already in use, open http://127.0.0.1:8742/.
  pause
)
