"""
Echo - cited answers.  ask(question, history) -> {answer, sources, found, standalone_question}
CLI test:  python app/search.py "Why did Orion choose Postgres?"
"""
import re
import sys
from datetime import datetime

from common import QLOG, append_jsonl, call, load_units, unit_full, unit_line

REWRITE_TOOL = {"name": "rewrite", "description": "Standalone version of a follow-up question.",
                "input_schema": {"type": "object", "properties": {"question": {"type": "string"}},
                                 "required": ["question"]}}
SELECT_TOOL = {"name": "select_units", "description": "Pick the units that help answer the question.",
               "input_schema": {"type": "object", "properties": {
                   "ids": {"type": "array", "items": {"type": "string"}}}, "required": ["ids"]}}
ANSWER_TOOL = {"name": "answer", "description": "Grounded answer with citations.",
               "input_schema": {"type": "object", "properties": {
                   "found": {"type": "boolean"}, "answer": {"type": "string"},
                   "used_ids": {"type": "array", "items": {"type": "string"}}},
                   "required": ["found", "answer", "used_ids"]}}

REWRITE_SYS = ("Rewrite the follow-up question as a complete standalone question, using the conversation "
               "for context (project names, topics). Change nothing else. If it is already standalone, return it as is.")
SELECT_SYS = ("You help search a company knowledge base. Given a question and a list of knowledge units "
              "(id | type | project | date | title - summary), return the ids of up to 8 units that are "
              "relevant to answering it, most relevant first. Include units for the same fact from different "
              "dates (old and new). Return an empty list if nothing is relevant.")
ANSWER_SYS = ("Answer ONLY from the provided knowledge units. Cite each claim with the unit id in square "
              "brackets, e.g. [ku_03_01]. If the units do not contain the answer, set found=false and say "
              "'I couldn't find this in the knowledge base.' Never use outside knowledge. Set found=false only when no unit "
              "contains anything that answers the question. If a unit is marked "
              "SUPERSEDED, treat it as the older value and state the newer one as current. For decisions, "
              "include the reasons, the rejected alternatives and who decided, when stated. Be concise. "
              "used_ids lists the unit ids you cited.")

NOT_FOUND = "I couldn't find this in the knowledge base."


def _log(q, sources, found):
    append_jsonl(QLOG, {"time": datetime.now().isoformat(timespec="seconds"), "question": q,
                        "found": found, "doc_ids": sorted({u["source"]["doc_id"] for u in sources})})


STOP = set("the a an and or of to in on for is are was were did do does why what who how when which "
           "with it that this be by from has have any".split())


def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1 and w not in STOP}


def keyword_hits(q, units, k=6):
    """Plain word overlap, so a weak model cannot make the search come back empty."""
    qw = _words(q)
    scored = []
    for u in units:
        text = " ".join([u["title"], u["summary"], u.get("project", ""), u.get("rationale") or "",
                         " ".join(u.get("alternatives_rejected") or []),
                         "alternatives rejected" if u.get("alternatives_rejected") else ""])
        n = len(qw & _words(text))
        if n >= 2:
            scored.append((n, u["id"]))
    scored.sort(key=lambda x: -x[0])
    return [i for _, i in scored[:k]]


def ask(question, history=None, top=8):
    units = load_units()
    by_id = {u["id"]: u for u in units}
    miss = {"answer": NOT_FOUND, "sources": [], "found": False, "standalone_question": question}
    if not units:
        return miss
    q = question
    history = [h for h in (history or []) if h.get("answer") and h["answer"] != NOT_FOUND]
    if history:
        convo = "\n".join(f"Q: {h['question']}\nA: {h['answer'][:300]}" for h in history[-3:])
        q = call("fast", REWRITE_SYS, REWRITE_TOOL,
                 f"Conversation:\n{convo}\n\nFollow-up: {question}").get("question") or question
    miss["standalone_question"] = q
    catalog = "\n".join(unit_line(u) for u in units)
    sel = call("fast", SELECT_SYS, SELECT_TOOL, f"Question: {q}\n\nUNITS:\n{catalog}")
    picked = [i for i in sel.get("ids", []) if i in by_id][:top]
    added = [i for i in keyword_hits(q, units) if i not in picked]
    ids = picked + added
    debug = {"question_used": q, "ai_picked": picked, "keyword_added": added}
    miss["debug"] = debug
    if not ids:
        _log(q, [], False)
        return miss
    evidence = "\n\n".join(unit_full(by_id[i]) for i in ids)
    out = call("smart", ANSWER_SYS, ANSWER_TOOL, f"Question: {q}\n\nKNOWLEDGE UNITS:\n{evidence}")
    if not out.get("found") or not out.get("answer"):
        _log(q, [], False)
        return miss
    order = []

    def number(m):
        nums = []
        for tok in re.split(r"[,\s]+", m.group(1)):
            if tok in by_id:
                if tok not in order:
                    order.append(tok)
                nums.append(f"[{order.index(tok) + 1}]")
        return "".join(nums) if nums else m.group(0)

    answer = re.sub(r"\[([^\]]+)\]", number, out["answer"])
    for i in out.get("used_ids", []):
        if i in by_id and i not in order:
            order.append(i)
    sources = [by_id[i] for i in order]
    _log(q, sources, True)
    return {"answer": answer, "sources": sources, "found": True, "standalone_question": q, "debug": debug}


if __name__ == "__main__":
    import llm
    llm.check_key()
    r = ask(" ".join(sys.argv[1:]) or "Why did Orion choose Postgres?")
    print(r["answer"], "\nFOUND:", r["found"])
    for n, u in enumerate(r["sources"], 1):
        print(f"[{n}] {u['id']} {u['source']['filename']}: {u['title']}")
