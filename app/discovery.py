"""
Echo - Forgotten Knowledge Engine.
discover(current_text) -> {"cards": [...], "ruled_out": [...], "signature": {...}}
Pipeline: problem signature -> cross-project candidates -> scoring -> AI verification (noise filter).
"""
from common import call, days_since, load_units, unit_full, unit_line

SIG_TOOL = {"name": "signature", "description": "Abstract problem signature.", "input_schema": {
    "type": "object", "properties": {
        "current_project": {"type": "string", "description": "Project the text is about, or empty"},
        "symptoms": {"type": "string"},
        "technology": {"type": "array", "items": {"type": "string"}},
        "root_cause_hypotheses": {"type": "array", "items": {"type": "string"}},
        "search_text": {"type": "string", "description": "Problem described without project-specific names"}},
    "required": ["current_project", "symptoms", "technology", "root_cause_hypotheses", "search_text"]}}
CAND_TOOL = {"name": "candidates", "description": "Candidate knowledge units.", "input_schema": {
    "type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "relevance": {"type": "number", "description": "0 to 1"}},
        "required": ["id", "relevance"]}}}, "required": ["items"]}}
JUDGE_TOOL = {"name": "verdicts", "description": "Relevance verdicts.", "input_schema": {
    "type": "object", "properties": {"verdicts": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "relevant": {"type": "boolean"}, "score": {"type": "number"},
        "why": {"type": "string"}}, "required": ["id", "relevant", "score", "why"]}}},
    "required": ["verdicts"]}}

SIG_SYS = ("Turn the user's current work item (a ticket, bug or plan) into a problem signature. Describe "
           "symptoms, technologies and 2-3 plausible root causes. search_text must strip project-specific "
           "names so it can match similar problems in OTHER projects. current_project is the project the "
           "text is about (e.g. Orion), or an empty string if unclear.")
CAND_SYS = ("You search a company's past knowledge for things that could help with a current problem. "
            "Units are listed as id | type | project | date | title - summary. Return up to 8 units that might "
            "help, even if they come from an unrelated project and use different words (e.g. 'gateway "
            "timeouts' vs '504 errors'). Prefer solutions, lessons and decisions. relevance is 0 to 1.")
JUDGE_SYS = ("You verify whether past knowledge truly helps with a current problem. A unit is relevant ONLY if "
             "it addresses the same underlying cause or mechanism, or gives a fix that would plausibly apply. "
             "A similar symptom with a DIFFERENT cause is NOT relevant. For each unit give relevant, score 0-1 "
             "and 'why' in at most 2 sentences. If not relevant, say what differs. Use only the text provided.")
TYPE_BONUS = {"solution": 0.15, "lesson": 0.15, "decision": 0.10, "problem": 0.05}


def discover(current_text, current_project=None, threshold=0.6, top=5):
    units = load_units()
    sig = call("fast", SIG_SYS, SIG_TOOL, current_text)
    proj = (current_project or sig.get("current_project") or "").strip().lower()
    pool = [u for u in units if not (proj and u.get("project", "").lower() == proj)]
    by_id = {u["id"]: u for u in pool}
    result = {"cards": [], "more": [], "ruled_out": [], "signature": sig, "excluded_project": proj}
    if not by_id:
        return result
    sig_text = (f"Symptoms: {sig.get('symptoms', '')}\nTechnology: {', '.join(sig.get('technology', []))}\n"
                f"Possible causes: {'; '.join(sig.get('root_cause_hypotheses', []))}\n"
                f"Description: {sig.get('search_text', current_text)}")
    catalog = "\n".join(unit_line(u) for u in pool)
    cands = call("fast", CAND_SYS, CAND_TOOL, f"CURRENT PROBLEM\n{sig_text}\n\nUNITS:\n{catalog}").get("items", [])
    pre = {}
    for c in cands:
        u = by_id.get(c.get("id"))
        if u:
            dormancy = min(1.0, days_since(u.get("date", "")) / 365)
            pre[u["id"]] = (0.6 * float(c.get("relevance", 0)) + TYPE_BONUS.get(u["type"], 0)
                            + (0.10 if proj else 0) + 0.15 * dormancy)
    ranked = sorted(pre, key=pre.get, reverse=True)[:6]
    if not ranked:
        return result
    # a matched problem often has its fix and lesson in the same document: always verify those too
    docs = {by_id[i]["source"]["doc_id"] for i in ranked[:3]}
    for u in pool:
        if u["id"] not in ranked and u["type"] in ("solution", "lesson") and u["source"]["doc_id"] in docs:
            ranked.append(u["id"])
            pre.setdefault(u["id"], 0.5)
    ranked = ranked[:10]
    evidence = "\n\n".join(unit_full(by_id[i]) for i in ranked)
    verdicts = call("smart", JUDGE_SYS, JUDGE_TOOL,
                    f"CURRENT WORK:\n{current_text}\n\nSIGNATURE:\n{sig_text}\n\nCANDIDATE UNITS:\n{evidence}"
                    ).get("verdicts", [])
    scored = []
    for v in verdicts:
        u = by_id.get(v.get("id"))
        if not u:
            continue
        judge = float(v.get("score", 0))
        final = 0.8 * judge + 0.2 * min(1.0, pre.get(u["id"], 0))
        scored.append({"unit": u, "score": round(final, 2), "judge_score": judge,
                       "why": v.get("why", ""), "relevant": bool(v.get("relevant")) and judge >= threshold})
    scored.sort(key=lambda x: -x["score"])
    for s in scored:
        if not s["relevant"]:
            result["ruled_out"].append(s)
        elif len(result["cards"]) < top:
            result["cards"].append(s)
        else:
            result["more"].append(s)
    return result
