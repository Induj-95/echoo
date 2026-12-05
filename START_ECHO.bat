@echo off
cd /d "%~dp0"
set /p GEMINI_API_KEY=Paste your Gemini key and press Enter: 
set ECHO_PROVIDER=gemini
set ECHO_MODEL=gemini-flash-lite-latest
set ECHO_FAST_MODEL=gemini-flash-lite-latest
set ECHO_REASONING_EFFORT=low
set ECHO_DELAY=10
echo.
echo 1 = Build memory (conflicts and insights)
echo 2 = Open the app
echo 3 = Run evaluation
set /p C=Choose 1, 2 or 3: 
if "%C%"=="1" python app/ingest.py --build
if "%C%"=="2" python -m streamlit run app/app.py
if "%C%"=="3" python eval/run_eval.py
pause
