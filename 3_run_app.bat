@echo off
cd /d "%~dp0"
set ECHO_PROVIDER=gemini
set ECHO_REASONING_EFFORT=low
set /p GEMINI_API_KEY=Paste your Gemini key and press Enter: 
python -m streamlit run app\app.py
pause
