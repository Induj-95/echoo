@echo off
set ECHO_PROVIDER=gemini
set /p GEMINI_API_KEY=Paste your Gemini key and press Enter: 
set ECHO_REASONING_EFFORT=low
python app\ingest.py --build
pause
