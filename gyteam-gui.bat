@echo off
rem Run from source on Windows. Most people should use NodeWarTeamBuilder.exe from Releases instead.
rem Needs Python 3.10+ and: pip install -r requirements.txt
cd /d "%~dp0"
start "" pythonw -m gyteam %*
