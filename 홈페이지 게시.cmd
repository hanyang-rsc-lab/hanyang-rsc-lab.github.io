@echo off
setlocal
python -B "%~dp0publish_papers.py"
set "publishResult=%errorlevel%"
pause
exit /b %publishResult%
