"""
Echo - Step 2: search the knowledge units and write answers WITH sources.

Test from the terminal:
    python app/search.py "Why did Orion choose Postgres?"

Used by the web app like this:
    from search import ask
    result = ask("Why did Orion choose Postgres?", history=[])
    result["answer"], result["found"], result["sources"]

How it works (2 AI calls per question):
  1. SELECT : a fast model reads a compact index of all units, rewrites follow-up questions into
              standalone ones, and picks the units that could answer the question (by meaning).
  2. ANSWER : a stronger model answers ONLY from those units, citing them like [ku_03_01].
              If the units don't contain the answer, it must say so (abstain).
Scaling note: with thousands of units, step 1 would be replaced by embeddings + a vector index.
"""
import json
import os
import sys
from pathlib import Path

import llm

ROOT = Path(__file__).resolve().parent.parent
UNITS_FILE = ROOT / "data" / "processed" / "units.json"
NOT_FOUND = "I couldn't find this in the knowledge base."

SELECT_SYSTEM = """You are the search engine of a company memory system.
You receive an INDEX of knowledge units (id | type | project | date | title - summary),
the recent chat history, and the user's new question.

Do two things:
1. Rewrite the new question as a complete standalone question, using the history to resolve words
   like "it", "that", "its cost", "what about Orion". If it is already standalone, copy it.
2. Choose the unit ids that could help answer it. Judge by MEANING, not exact words.
   Include units that give reasons, decisions, dates and numbers. Most relevant first, at most 6.
   If nothing in the index is relevant, return an empty list. Do not force a match."""

SELECT_TOOL = {
    "name": "select_units",
    "description": "Return the standalone question and the relevant unit ids.",
    "input_schema": {
        "type": "object",
        "properties": {
            "standalone_question": {"type": "string"},
            "unit_ids": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["standalone_question", "unit_ids"],
    },
}

ANSWER_SYSTEM = f"""You answer questions for a company using ONLY the SOURCES provided.

RULES
1. Use only facts in the sources. Never add outside knowledge or guess.
2. After every claim, cite the source id in square brackets, like [ku_03_01].
3. If the sources do not contain the answer, set found=false and answer exactly: "{NOT_FOUND}"
4. If sources show something that changed over time or disagree, say so and give the dates.
5. Be concise: at most about 120 words. Plain language."""

ANSWER_TOOL = {
    "name": "write_answer",
    "description": "Write the final answer with citations.",
    "input_schema": {
        "type": "object",
        "properties": {
            "found": {"type": "boolean", "description": "true only if the sources answer the question"},
            "answer": {"type": "string"},
            "cited_ids": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        },
        "required": ["found", "answer", "cited_ids", "confidence"],
    },
}


def load_units(only_verified: bool = True) -> list:
    if not UNITS_FILE.exists():
        return []
    units = json.loads(UNITS_FILE.read_text(encoding="utf-8"))
    if only_verified:  # drop units whose quote was not found in the source text
        units = [u for u in units if u.get("quote_verified", True)]
    return units


def build_index(units: list) -> str:
    lines = []
    for u in units:
        summary = u["summary"][:220]
        lines.append(f"{u['id']} | {u['type']} | {u.get('project', '?')} | {u.get('date', '?')} | "
                     f"{u['title']} - {summary}")
    return "\n".join(lines)


def format_history(history) -> str:
    if not history:
        return "(none)"
    return "\n".join(f"Q: {h['question']}\nA: {h['answer']}" for h in history[-3:])


def format_sources(units: list) -> str:
    blocks = []
    for u in units:
        b = [f"[{u['id']}] type={u['type']} project={u.get('project', '?')} date={u.get('date', '?')} "
             f"file={u['source']['filename']}", f"Summary: {u['summary']}"]
        if u.get("rationale"):
            b.append(f"Rationale: {u['rationale']}")
        if u.get("alternatives_rejected"):
            b.append("Alternatives rejected: " + "; ".join(u["alternatives_rejected"]))
        b.append(f"Quote: {u.get('quote', '')}")
        blocks.append("\n".join(b))
    return "\n\n".join(blocks)


def ask(question: str, history=None, units=None) -> dict:
    """Main function. Returns a dict with: answer, found, confidence, sources, standalone_question."""
    units = units if units is not None else load_units()
    result = {"question": question, "standalone_question": question, "answer": NOT_FOUND,
              "found": False, "confidence": "low", "sources": []}
    if not units:
        result["answer"] = "No knowledge loaded yet. Run extract.py first."
        return result
    by_id = {u["id"]: u for u in units}

    # Step 1: select
    sel = llm.call_tool("fast", SELECT_SYSTEM, SELECT_TOOL,
                     f"INDEX:\n{build_index(units)}\n\nHISTORY:\n{format_history(history)}\n\n"
                     f"NEW QUESTION: {question}")
    if not sel:
        result["answer"] = "Sorry, the AI service did not respond. Please try again."
        return result
    result["standalone_question"] = sel.get("standalone_question") or question
    chosen = [by_id[i] for i in sel.get("unit_ids", []) if i in by_id][:6]  # ignore invented ids
    if not chosen:
        return result  # abstain: nothing relevant

    # Step 2: answer from the chosen units only
    ans = llm.call_tool("smart", ANSWER_SYSTEM, ANSWER_TOOL,
                     f"SOURCES:\n{format_sources(chosen)}\n\nQUESTION: {result['standalone_question']}")
    if not ans:
        result["answer"] = "Sorry, the AI service did not respond. Please try again."
        return result
    result["found"] = bool(ans.get("found"))
    result["answer"] = ans.get("answer") or NOT_FOUND
    result["confidence"] = ans.get("confidence", "low")
    chosen_ids = {u["id"] for u in chosen}
    cited = [i for i in ans.get("cited_ids", []) if i in chosen_ids]  # only real sources
    result["sources"] = [by_id[i] for i in cited] if result["found"] else []
    if not result["found"]:
        result["answer"] = NOT_FOUND
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python app/search.py "your question"')
    r = ask(" ".join(sys.argv[1:]))
    print("\nANSWER:", r["answer"])
    print("FOUND:", r["found"], "| CONFIDENCE:", r["confidence"])
    for s in r["sources"]:
        print(f"  - [{s['id']}] {s['source']['filename']} ({s.get('date')}): {s['title']}")
