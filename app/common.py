"""Echo - shared helpers: file paths, loading/saving units, and one paced way to call the AI."""
import json
import os
import time
from datetime import date, datetime
from pathlib import Path

import llm

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CORPUS = DATA / "novatech" / "corpus"
LIVE = DATA / "novatech" / "live_demo"
UPLOADS = DATA / "uploads"
PROC = DATA / "processed"
UNITS = PROC / "units.json"
CONFLICTS = PROC / "conflicts.json"
ALERTS = PROC / "alerts.json"
INSIGHTS = PROC / "insights.json"
FEEDBACK = PROC / "feedback.jsonl"
QLOG = PROC / "query_log.jsonl"


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def append_jsonl(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(path):
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
    except Exception:
        pass
    return out


def load_units(verified_only=True):
    units = load_json(UNITS, [])
    if verified_only:  # units whose quote was not found in the source are hidden (anti-fabrication)
        units = [u for u in units if u.get("quote_verified")]
    return units


def save_units(units):
    save_json(UNITS, units)


def days_since(d):
    try:
        return (date.today() - datetime.strptime(d, "%Y-%m-%d").date()).days
    except Exception:
        return 0


def unit_line(u, n=170):
    flag = f" [SUPERSEDED by {u['superseded_by']}]" if u.get("superseded_by") else ""
    return (f"{u['id']} | {u['type']} | {u.get('project', '?')} | {u.get('date', '?')} | "
            f"{u['title']} - {u['summary'][:n]}{flag}")


def unit_full(u):
    parts = [f"ID: {u['id']}", f"Type: {u['type']}", f"Project: {u.get('project', '?')}",
             f"Date: {u.get('date', '?')}", f"Source: {u['source']['filename']}",
             f"Title: {u['title']}", f"Summary: {u['summary']}"]
    if u.get("rationale"):
        parts.append(f"Rationale: {u['rationale']}")
    if u.get("alternatives_rejected"):
        parts.append("Alternatives rejected: " + "; ".join(u["alternatives_rejected"]))
    if u.get("people"):
        parts.append("People: " + ", ".join(u["people"]))
    if u.get("superseded_by"):
        parts.append(f"STATUS: SUPERSEDED by {u['superseded_by']} (an older value; a newer unit replaced it)")
    parts.append(f"Quote: {u.get('quote', '')}")
    return "\n".join(parts)


class AIError(RuntimeError):
    """The AI could not be reached or returned nothing usable (quota, rate limit, model error)."""


def call(role, system, tool, user_text, max_tokens=4000):
    """Ask the AI (via llm.py). Raises AIError on failure instead of pretending nothing was found."""
    out = llm.call_tool(role, system, tool, user_text, max_tokens=max_tokens)
    if out is None:
        raise AIError("The AI did not return a usable reply (rate limit, quota or model error). "
                      "Details are printed in the black window. Wait a few minutes or use a fresh key, then try again.")
    time.sleep(float(os.getenv("ECHO_DELAY", "0" if llm.PROVIDER == "anthropic" else "3")))
    return out
