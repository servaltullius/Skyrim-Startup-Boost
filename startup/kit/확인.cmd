@echo off
setlocal
if "%~1"=="" (
  py -3 -I -B -X utf8 "%~dp0manage.py" verify
) else (
  py -3 -I -B -X utf8 "%~dp0manage.py" verify --root "%~f1"
)
set "rc=%errorlevel%"
pause
exit /b %rc%
