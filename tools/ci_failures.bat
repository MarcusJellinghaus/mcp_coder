@echo off
REM Analyse red GitHub Actions CI runs. Usage: tools\ci_failures.bat [--repo NAME ...] [--days 10] [--workflow ci.yml] [--outdir DIR]
set "PYTHON=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PYTHON%" goto novenv
"%PYTHON%" "%~dp0ci_failures.py" %*
exit /b %ERRORLEVEL%
:novenv
echo ERROR: project venv Python not found: %PYTHON% 1>&2
exit /b 1
