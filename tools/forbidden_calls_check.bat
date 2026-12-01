@echo off
REM Run tools\check_forbidden_calls.py; the rules are in its RULES
REM
REM Usage from cmd.exe: tools\forbidden_calls_check.bat

python tools\check_forbidden_calls.py %*
exit /b %ERRORLEVEL%
