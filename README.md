# Echo: an organizational memory that speaks up

Hackathon project (TRIVORA 2026, Project Echo). Echo reads company documents, stores the key facts
as "Knowledge Units" (with a verified quote from the source), answers questions with sources, and
(next step) proactively surfaces forgotten knowledge relevant to current work.

All sample data is **synthetic** (a fictional company, NovaTech).

## Folders
| Folder | What is inside |
|---|---|
| `app/` | The code: `extract.py` (documents to facts), `search.py` (cited answers), `llm.py` (talks to the AI), `app.py` (web page) |
| `data/novatech/corpus/` | 12 sample documents to load before the demo |
| `data/novatech/live_demo/` | 2 files used live during the demo (do not load them before) |
| `data/novatech/README_and_answer_key.md` | The hidden stories and the correct answers |
| `eval/qa.json` | Test questions for measuring accuracy |

## Run it on Windows (no typing needed)
1. Install Python from python.org (tick "Add Python to PATH").
2. Open a terminal in this folder and run: `python -m pip install -r requirements.txt`
3. Get a free key at https://aistudio.google.com/apikey
4. Double-click `1_test_one_document.bat`, paste your key when asked.
5. If it worked, double-click `2_extract_all.bat`.
6. Double-click `3_run_app.bat` to open the web page.

## Run it by typing commands
```
set ECHO_PROVIDER=gemini
set GEMINI_API_KEY=your-key
set ECHO_REASONING_EFFORT=low
python app/extract.py --only 01
python app/extract.py
python app/search.py "Why did Orion choose Postgres?"
python -m streamlit run app/app.py
```
Mac/Linux: use `export NAME=value` instead of `set NAME=value`, and `python3`.

## Settings (environment variables)
| Name | Meaning |
|---|---|
| `ECHO_PROVIDER` | `gemini` (free), `groq` (free) or `anthropic` (paid). Default: `anthropic` |
| `GEMINI_API_KEY` / `GROQ_API_KEY` / `ANTHROPIC_API_KEY` | The key for the provider you chose |
| `ECHO_MODEL`, `ECHO_FAST_MODEL` | Optional: override the model names |
| `ECHO_REASONING_EFFORT` | Optional: `low` keeps free-tier calls fast |

Not sure which models your key can use? Run `python app/check_models.py`.

## Cloud deployment (Streamlit Community Cloud)
Repository: this repo, branch `main`, main file `app/app.py`.
In the app's Settings > Secrets add:
```
ECHO_PROVIDER = "gemini"
GEMINI_API_KEY = "your-key"
ECHO_REASONING_EFFORT = "low"
```

## Safety
Never commit API keys to GitHub. Keys go in the terminal or in Streamlit Secrets only.

## Third-party tools (disclosure)
Python, Streamlit, Google Gemini API (or Groq / Anthropic Claude API), openai and anthropic Python SDKs,
GitHub, Streamlit Community Cloud. Sample documents were drafted with AI assistance.
