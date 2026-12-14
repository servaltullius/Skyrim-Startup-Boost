@echo off
setlocal
if "%~1"=="" (
  py -3 -I -B -X utf8 "%~dp0manage.py" restore
) else (
  py -3 -I -B -X utf8 "%~dp0manage.py" restore --root "%~f1"
)
set "rc=%errorlevel%"
pause
exit /b %rc%
