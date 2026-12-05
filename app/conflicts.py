"""
Echo - memory evolution and conflict detection.
Compares each new unit with similar OLDER units: same | updates | contradicts | extends | unrelated.
Old units are never deleted; they get superseded_by so history is preserved.
CLI: python app/conflicts.py --scan   (compare all units in date order; run once after extraction)
"""
import hashlib
import re
from datetime import datetime

from common import CONFLICTS, PROC, call, load_json, load_units, save_json, save_units

PROGRESS = PROC / "scan_progress.json"

PAIR_TOOL = {"name": "classify_pairs", "description": "Relation of each new unit to old units.",
             "input_schema": {"type": "object", "properties": {"results": {"type": "array", "items": {
                 "type": "object", "properties": {
                     "new_id": {"type": "string"}, "old_id": {"type": "string"},
                     "relation": {"type": "string", "enum": ["same", "updates", "contradicts", "extends", "unrelated"]},
                     "reason": {"type": "string"}}, "required": ["new_id", "old_id", "relation", "reason"]}}},
                 "required": ["results"]}}
PAIR_SYS = ("For each NEW unit and each OLD unit listed under it, decide: same (duplicate fact), updates (new "
            "replaces old value such as a changed date, budget or status), contradicts (they cannot both be "
            "true and it is not a simple update), extends (adds detail, old stays valid) or unrelated. Leave out unrelated pairs. Judge "
            "only from the text. Give a one-sentence reason naming the old and new values.")


def _tok(u):
    text = f"{u['title']} {u['summary']} {' '.join(u.get('tech', []))}"
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def similar(new, units, k=5, min_sim=0.12):
    nt, scored = _tok(new), []
    for o in units:
        if o["id"] == new["id"] or o["source"]["doc_id"] == new["source"]["doc_id"]:
            continue
        if (o.get("date") or "") > (new.get("date") or ""):
            continue  # only compare with older information
        ot = _tok(o)
        sim = len(nt & ot) / max(1, len(nt | ot))
        sim += 0.15 if o.get("project") == new.get("project") else 0
        sim += 0.05 if o["type"] == new["type"] else 0
        if sim >= min_sim:
            scored.append((sim, o))
    scored.sort(key=lambda x: -x[0])
    return [o for _, o in scored[:k]]


def detect(new_units, all_units):
    """Classify new units against older ones. Mutates all_units (superseded_by). Returns new links."""
    by_id = {u["id"]: u for u in all_units}
    groups, valid = [], set()
    for n in new_units:
        olds = similar(n, all_units)
        if olds:
            groups.append(f"NEW {n['id']} ({n.get('date')}): {n['title']} - {n['summary']}\n" +
                          "\n".join(f"  OLD {o['id']} ({o.get('date')}): {o['title']} - {o['summary']}" for o in olds))
            valid |= {(n["id"], o["id"]) for o in olds}
    if not groups:
        return []
    out = call("fast", PAIR_SYS, PAIR_TOOL, "\n\n".join(groups), max_tokens=8000).get("results", [])
    links = []
    for r in out:
        key = (r.get("new_id"), r.get("old_id"))
        if key not in valid or r.get("relation") not in ("updates", "contradicts", "same", "extends"):
            continue
        new, old = by_id[key[0]], by_id[key[1]]
        if r["relation"] in ("updates", "contradicts") and not old.get("superseded_by"):
            old["superseded_by"] = new["id"]
        if r["relation"] == "same":
            new["duplicate_of"] = old["id"]
        links.append({"old_id": old["id"], "new_id": new["id"], "relation": r["relation"],
                      "reason": r.get("reason", ""), "detected_at": datetime.now().isoformat(timespec="seconds")})
    return links


def store_links(links):
    existing = load_json(CONFLICTS, [])
    seen = {(l["old_id"], l["new_id"]) for l in existing}
    existing += [l for l in links if (l["old_id"], l["new_id"]) not in seen]
    save_json(CONFLICTS, existing)


def _sig(u):
    return hashlib.sha256(f"{u['id']}|{u['title']}|{u['summary']}".encode("utf-8")).hexdigest()[:16]


def scan_all(batch=6, restart=False):
    """Compare all units in date order. Progress is saved after every batch, so a rerun only does what is left."""
    units = load_units(False)
    ordered = sorted([u for u in units if u.get("quote_verified")], key=lambda u: (u.get("date") or "", u["id"]))
    done = set() if restart else set(load_json(PROGRESS, []))
    todo = [u for u in ordered if _sig(u) not in done]
    print(f"   {len(ordered) - len(todo)} units already compared, {len(todo)} to go")
    links, failed = [], 0
    for i in range(0, len(todo), batch):
        part = todo[i:i + batch]
        try:
            found = detect(part, units)
        except Exception as e:  # stop on repeated failure instead of burning quota
            failed += 1
            print(f"   BATCH FAILED: {str(e)[:120]}")
            if failed >= 2:
                print("   Two batches failed in a row. Stopping; run the same command later to continue.")
                break
            continue
        failed = 0
        links += found
        save_units(units)
        store_links(found)
        done |= {_sig(u) for u in part}
        save_json(PROGRESS, sorted(done))
        print(f"   saved batch: {min(i + batch, len(todo))}/{len(todo)}, {len(found)} links")
    left = sum(1 for u in ordered if _sig(u) not in done)
    print("   COMPLETE: every unit was compared." if not left else f"   INCOMPLETE: {left} units still to compare.")
    return links


if __name__ == "__main__":
    import sys
    import llm
    if "--scan" in sys.argv:
        llm.check_key()
        found = scan_all(restart="--restart" in sys.argv)
        total = len(load_json(CONFLICTS, []))
        print(f"Found {len(found)} new links, {total} in total. Saved to {CONFLICTS}")
    else:
        print("Use: python app/conflicts.py --scan")
