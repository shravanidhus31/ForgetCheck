@echo off
rem Starts the ForgetCheck demo at http://localhost:8600 . Keep this window open while presenting.
cd /d "%~dp0"
set FC_DB=%~dp0data\forgetcheck.db
set FC_ARTIFACTS=C:\Users\shravani\dev\forgetcheck\artifacts
start "" http://localhost:8600
"C:\Users\shravani\dev\forgetcheck\.venv\Scripts\python.exe" -m streamlit run app\Home.py --server.port 8600 --server.headless true --browser.gatherUsageStats false
pause
