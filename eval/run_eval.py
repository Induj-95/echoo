"""
Echo - evaluation. Run:  python eval/run_eval.py     (needs units.json and your API key set)
Reads eval/qa.json, writes eval/results.md (the table for your results slide).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import common  # noqa: E402
import discovery  # noqa: E402
import llm  # noqa: E402
import search  # noqa: E402


def section(qa, *names):
    if isinstance(qa, dict):
        for n in names:
            if n in qa:
                return qa[n]
    elif isinstance(qa, list):
        return [i for i in qa if str(i.get("category") or i.get("type") or "").lower() in names]
    return []


def prefix(x):
    m = re.match(r"\d+", Path(str(x)).name)
    return m.group(0) if m else str(x)


def docs_hit(expected, doc_ids):
    want = {prefix(e) for e in expected}
    have = {d.split("_")[0] for d in doc_ids}
    return bool(want & have) if want else None


def text_of(item):
    if item.get("current_work_file"):
        return (ROOT / "data" / "novatech" / item["current_work_file"]).read_text(encoding="utf-8")
    return item["current_work_text"]


def main():
    llm.check_key()
    qa = common.load_json(ROOT / "eval" / "qa.json", {})
    rows, notes = [], []

    ans = section(qa, "answerable")
    hits = facts_ok = facts_all = n = 0
    for it in ans:
        if it.get("needs_live_doc"):
            continue
        r = search.ask(it["question"])
        n += 1
        ids = [u["source"]["doc_id"] for u in r["sources"]]
        hits += 1 if docs_hit(it.get("expected_docs", []), ids) else 0
        blob = (r["answer"] + " " + " ".join(u["summary"] for u in r["sources"])).casefold()
        for f in it.get("key_facts", []):
            facts_all += 1
            facts_ok += 1 if str(f).casefold() in blob else 0
        print(f"answerable {n}: {'OK' if docs_hit(it.get('expected_docs', []), ids) else 'MISS'} - {it['question'][:60]}")
    if n:
        rows.append(("Q&A: right source cited", f"{hits}/{n}"))
        if facts_all:
            rows.append(("Q&A: key facts present (text match)", f"{facts_ok}/{facts_all}"))

    un = section(qa, "unanswerable")
    refused = sum(1 for it in un if not search.ask(it["question"])["found"])
    if un:
        rows.append(("Abstention (refused to guess)", f"{refused}/{len(un)}"))

    dis = section(qa, "discovery")
    found = 0
    for it in dis:
        if it.get("needs_live_doc"):
            continue
        res = discovery.discover(text_of(it))
        ids = [c["unit"]["source"]["doc_id"] for c in res["cards"]]
        if it.get("expected_top_doc"):
            ok = bool(ids) and prefix(ids[0]) == it["expected_top_doc"]
        else:
            ok = docs_hit(it.get("expected_docs", []), ids)
        found += 1 if ok else 0
        print(f"discovery: {'FOUND' if ok else 'MISSED'} -> {ids}")
    if dis:
        rows.append(("Forgotten knowledge found", f"{found}/{len(dis)}"))

    cons = section(qa, "conflicts")
    links = common.load_json(common.CONFLICTS, [])
    if cons:
        flagged = len([l for l in links if l["relation"] in ("updates", "contradicts")])
        rows.append(("Conflict/update links detected (see Insights)", str(flagged)))
        notes.append("Conflict scenarios are checked by eye in the Insights tab; the count above is how many links exist.")

    table = "| Test | Result |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)
    if notes:
        table += "\n\n" + "\n".join(notes)
    (ROOT / "eval" / "results.md").write_text(table, encoding="utf-8")
    print("\n" + table)


if __name__ == "__main__":
    main()
