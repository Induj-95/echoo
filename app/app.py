"""
Echo - web app (Streamlit). Version 2: the Ask tab gives real answers with sources.
Run:  python -m streamlit run app/app.py
"""
import json
import os
import re
from pathlib import Path

import streamlit as st

# On Streamlit Cloud, keys are stored in Settings > Secrets. Copy them into the environment
# BEFORE importing search/llm (they read the environment when imported).
try:
    for _k in ("ECHO_PROVIDER", "GEMINI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY",
               "ECHO_MODEL", "ECHO_FAST_MODEL", "ECHO_REASONING_EFFORT"):
        if _k in st.secrets and not os.getenv(_k):
            os.environ[_k] = str(st.secrets[_k])
except Exception:
    pass  # no secrets file when running locally: that is fine

import search  # noqa: E402  (must come after the secrets are loaded)

ROOT = Path(__file__).resolve().parent.parent
UNITS_FILE = ROOT / "data" / "processed" / "units.json"
CORPUS = ROOT / "data" / "novatech" / "corpus"
UPLOADS = ROOT / "data" / "uploads"

SAMPLE_UNITS = [{
    "id": "sample_01", "type": "decision", "title": "Orion uses Postgres (sample)",
    "summary": "Sample unit shown until you run extract.py. Orion chose Postgres 15 over MongoDB.",
    "project": "Orion", "date": "2026-08-18", "quote": "Orion will use managed Postgres 15",
    "quote_verified": True,
    "source": {"filename": "03_orion_architecture_meeting_2026-08-18.txt"},
}]


def load_units():
    if UNITS_FILE.exists():
        return json.loads(UNITS_FILE.read_text(encoding="utf-8")), True
    return SAMPLE_UNITS, False


def show_unit(u, number=None):
    badge = "verified quote" if u.get("quote_verified") else "quote NOT verified"
    prefix = f"[{number}] " if number else ""
    with st.expander(f"{prefix}[{u['type']}] {u['title']}  ({u.get('date', '?')})"):
        st.write(u["summary"])
        st.caption(f"Project: {u.get('project', '?')}  |  Source: {u['source']['filename']}  |  {badge}")
        st.markdown(f"> {u.get('quote', '')}")


def number_citations(answer: str, sources: list) -> str:
    """Turn citations like [ku_03_01] into friendly numbers like [1]."""
    index = {s["id"]: i for i, s in enumerate(sources, start=1)}
    return re.sub(r"ku_\d+_\d+", lambda m: str(index.get(m.group(0), m.group(0))), answer)


def show_answer(entry):
    r = entry["result"]
    st.markdown(number_citations(r["answer"], r["sources"]))
    if r["found"]:
        st.caption(f"Confidence: {r['confidence']}  |  Searched as: \"{r['standalone_question']}\"")
        st.markdown("**Sources**")
        for i, s in enumerate(r["sources"], start=1):
            show_unit(s, number=i)
    st.caption("AI-generated. Verify with the sources.")


st.set_page_config(page_title="Echo", page_icon="🧠", layout="wide")
st.title("🧠 Echo")
st.caption("Your organization's memory, that speaks up when it matters.")

units, loaded = load_units()
if not loaded:
    st.warning("No extracted data yet. Showing a sample. Run `python app/extract.py` first.")

if "history" not in st.session_state:
    st.session_state.history = []  # list of {"question": ..., "answer": ..., "result": ...}

tab_ask, tab_lib, tab_ins = st.tabs(["Ask", "Library", "Insights"])

with tab_ask:
    st.caption("Try: \"Why did Orion choose Postgres?\"  then follow up with  \"What alternatives were rejected?\"")
    for entry in st.session_state.history:
        with st.chat_message("user"):
            st.write(entry["question"])
        with st.chat_message("assistant"):
            show_answer(entry)

    question = st.chat_input("Ask anything about your organization")
    if question:
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            with st.spinner("Searching the organization's memory..."):
                try:
                    result = search.ask(question, history=st.session_state.history)
                except SystemExit as e:  # e.g. API key missing
                    result = {"question": question, "standalone_question": question,
                              "answer": f"Setup problem: {e}", "found": False,
                              "confidence": "low", "sources": []}
                except Exception as e:
                    result = {"question": question, "standalone_question": question,
                              "answer": f"Something went wrong: {e}", "found": False,
                              "confidence": "low", "sources": []}
            entry = {"question": question, "answer": result["answer"], "result": result}
            show_answer(entry)
        st.session_state.history.append(entry)
    if st.session_state.history and st.button("Clear conversation"):
        st.session_state.history = []
        st.rerun()

with tab_lib:
    st.subheader("Documents")
    counts = {}
    for u in units:
        counts[u["source"]["filename"]] = counts.get(u["source"]["filename"], 0) + 1
    if CORPUS.exists():
        for f in sorted(CORPUS.glob("*.txt")):
            st.write(f"{f.name}  -  {counts.get(f.name, 0)} units")
    st.subheader("Upload a new document")
    up = st.file_uploader("TXT file", type=["txt"])
    if up is not None:
        UPLOADS.mkdir(parents=True, exist_ok=True)
        (UPLOADS / up.name).write_bytes(up.getvalue())
        st.success(f"Saved {up.name}. (Extraction of uploads is a later step.)")

with tab_ins:
    st.subheader("Current Work")
    st.caption("Paste an issue or plan. Echo will look for forgotten knowledge. (To be built)")
    work = st.text_area("What are you working on?", height=150)
    if st.button("Find forgotten knowledge") and work:
        st.info("Discovery engine not connected yet.")
    st.subheader("Conflicts and changes")
    st.caption("Alerts about contradicting or updated information will appear here. (To be built)")
    st.subheader("All knowledge units")
    for u in units:
        show_unit(u)
