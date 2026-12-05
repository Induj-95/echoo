"""
Echo - Step 1: read each document and turn it into "Knowledge Units" using Claude.

Run all documents:      python app/extract.py
Run one (for testing):  python app/extract.py --only 01

Needs ECHO_PROVIDER and the matching API key (see setup steps). Default provider: anthropic.
Output: data/processed/units.json
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

import llm

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data" / "novatech" / "corpus"
OUT = ROOT / "data" / "processed" / "units.json"

SYSTEM_PROMPT = """You extract organizational knowledge from company documents.

Break the document into Knowledge Units: small, self-contained facts worth remembering later
(decisions, problems, solutions, lessons, events, updates, action items).

STRICT RULES
1. Extract ONLY what the text explicitly states. Do not infer, guess, or add outside knowledge.
2. Every unit needs a "quote": an EXACT, word-for-word copy of one contiguous passage from the
   document (max 300 characters) that supports the unit. Never paraphrase inside the quote.
3. Write each summary so it makes sense ON ITS OWN: name the project, people, and numbers.
   Someone reading only this unit, without the document, must understand it.
4. Make separate units for separate facts. An incident review should give a problem unit,
   a solution unit, and a lesson unit, not one blob.
5. For decisions, fill "rationale" (why) and "alternatives_rejected" (what was rejected and why).
6. For plans, dates, budgets or schedule changes, keep the exact values (e.g. "2027-03-15", "Rs 20 lakh").
7. "date" is the date the fact happened or was recorded, in YYYY-MM-DD. If unclear use the document date.
8. "project" is the project name (Atlas, Orion, Helios) or "company" for company-wide items.
9. Skip trivia. Typically 4 to 12 units per document.
"""

TOOL = {
    "name": "record_units",
    "description": "Record the knowledge units extracted from the document.",
    "input_schema": {
        "type": "object",
        "properties": {
            "units": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": [
                            "decision", "problem", "solution", "lesson",
                            "event", "update", "action_item"]},
                        "title": {"type": "string", "description": "Short headline, max 12 words"},
                        "summary": {"type": "string", "description": "1-3 self-contained sentences"},
                        "project": {"type": "string"},
                        "people": {"type": "array", "items": {"type": "string"}},
                        "tech": {"type": "array", "items": {"type": "string"},
                                 "description": "Technologies, vendors, systems mentioned"},
                        "date": {"type": "string", "description": "YYYY-MM-DD"},
                        "rationale": {"type": "string", "description": "Decisions only: why"},
                        "alternatives_rejected": {"type": "array", "items": {"type": "string"},
                                                  "description": "Decisions only"},
                        "quote": {"type": "string", "description": "Exact copy from the document"},
                        "confidence": {"type": "number", "description": "0 to 1"},
                    },
                    "required": ["type", "title", "summary", "project", "date", "quote", "confidence"],
                },
            }
        },
        "required": ["units"],
    },
}


def read_doc(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    date = re.search(r"^Date:\s*(\d{4}-\d{2}-\d{2})", text, re.MULTILINE)
    src = re.search(r"^Source type:\s*(.+)$", text, re.MULTILINE)
    return {
        "doc_id": path.stem,
        "filename": path.name,
        "text": text,
        "doc_date": date.group(1) if date else None,
        "source_type": src.group(1).strip() if src else "unknown",
    }


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().casefold()


def quote_is_in_text(quote: str, text: str) -> bool:
    """Anti-fabrication check: is the quoted passage really in the document?"""
    q = _norm(quote)
    return len(q) > 0 and q in _norm(text)


def extract_units(doc: dict) -> list:
    user_msg = (f"Document filename: {doc['filename']}\nDocument date: {doc['doc_date']}\n"
                f"Source type: {doc['source_type']}\n\n--- DOCUMENT START ---\n{doc['text']}\n--- DOCUMENT END ---")
    out = llm.call_tool("smart", SYSTEM_PROMPT, TOOL, user_msg, max_tokens=8000)
    return (out or {}).get("units", [])


def build_records(doc: dict, raw_units: list) -> list:
    records = []
    prefix = doc["doc_id"].split("_")[0]
    for i, u in enumerate(raw_units, start=1):
        u = dict(u)
        u["id"] = f"ku_{prefix}_{i:02d}"
        u["quote_verified"] = quote_is_in_text(u.get("quote", ""), doc["text"])
        u["source"] = {"doc_id": doc["doc_id"], "filename": doc["filename"],
                       "doc_date": doc["doc_date"], "source_type": doc["source_type"]}
        records.append(u)
    return records


def main():
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="only process files starting with this prefix, e.g. 01")
    args = parser.parse_args()

    llm.check_key()
    delay = float(os.getenv("ECHO_DELAY", "0" if llm.PROVIDER == "anthropic" else "6"))
    print(f"Using provider: {llm.PROVIDER} | model: {llm.model_for('smart')}")

    files = sorted(CORPUS.glob("*.txt"))
    if args.only:
        files = [f for f in files if f.name.startswith(args.only)]
    if not files:
        raise SystemExit(f"No documents found in {CORPUS}")

    all_units = []
    for path in files:
        doc = read_doc(path)
        print(f"Reading {doc['filename']} ...")
        recs = build_records(doc, extract_units(doc))
        time.sleep(delay)  # be gentle with free-tier rate limits
        bad = sum(1 for r in recs if not r["quote_verified"])
        kinds = {}
        for r in recs:
            kinds[r["type"]] = kinds.get(r["type"], 0) + 1
        print(f"   {len(recs)} units {kinds} | quotes not found in text: {bad}")
        all_units.extend(recs)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # When testing one doc, keep units from other docs already saved.
    if args.only and OUT.exists():
        keep_ids = {f.stem for f in files}
        old = [u for u in json.loads(OUT.read_text(encoding="utf-8"))
               if u["source"]["doc_id"] not in keep_ids]
        all_units = old + all_units
    OUT.write_text(json.dumps(all_units, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved {len(all_units)} units to {OUT}")


if __name__ == "__main__":
    main()
