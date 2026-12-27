@echo off
setlocal
cd /d "%~dp0"
env\Scripts\python.exe -X utf8 -u launch.py %*
if errorlevel 1 (
 echo ChawDive stopped. Check local setup.
 if "%~1"=="" pause
 exit /b 1
)
