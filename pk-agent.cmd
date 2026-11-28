@echo off
rem pk-agent launcher - by Pranav Kulkarni
rem Lets you type "pk-agent" from any folder instead of "python agent.py".
rem %~dp0 is this file's own folder, so agent.py is found no matter where you are.
rem %* passes any arguments through, e.g.  pk-agent "add a test for fib.py"
python "%~dp0agent.py" %*
