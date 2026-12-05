"""
Echo - memory evolution and conflict detection.
Compares each new unit with similar OLDER units: same | updates | contradicts | extends | unrelated.
Old units are never deleted; they get superseded_by so history is preserved.
CLI: python app/conflicts.py --scan   (compare all units in date order; run once after extraction)
"""
import re
from datetime import datetime

from common import CONFLICTS, call, load_json, load_units, save_json, save_units

PAIR_TOOL = {"name": "classify_pairs", "description": "Relation of each new unit to old units.",
             "input_schema": {"type": "object", "properties": {"results": {"type": "array", "items": {
                 "type": "object", "properties": {
                     "new_id": {"type": "string"}, "old_id": {"type": "string"},
                     "relation": {"type": "string", "enum": ["same", "updates", "contradicts", "extends", "unrelated"]},
                     "reason": {"type": "string"}}, "required": ["new_id", "old_id", "relation", "reason"]}}},
                 "required": ["results"]}}
PAIR_SYS = ("For each NEW unit and each OLD unit listed under it, decide: same (duplicate fact), updates (new "
            "replaces old value such as a changed date, budget or status), contradicts (they cannot both be "
            "true and it is not a simple update), extends (adds detail, old stays valid) or unrelated. Judge "
            "only from the text. Give a one-sentence reason naming the old and new values.")


def _tok(u):
    text = f"{u['title']} {u['summary']} {' '.join(u.get('tech', []))}"
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def similar(new, units, k=3, min_sim=0.12):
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
    out = call("fast", PAIR_SYS, PAIR_TOOL, "\n\n".join(groups), max_tokens=4000).get("results", [])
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


def scan_all(batch=8):
    units = load_units(False)
    ordered = sorted([u for u in units if u.get("quote_verified")], key=lambda u: (u.get("date") or "", u["id"]))
    links = []
    for i in range(0, len(ordered), batch):
        try:
            links += detect(ordered[i:i + batch], units)
            print(f"   compared {min(i + batch, len(ordered))}/{len(ordered)} units")
        except Exception as e:  # keep going; report the batch that failed
            print(f"   BATCH {i // batch + 1} FAILED (rerun later): {str(e)[:120]}")
    save_units(units)
    store_links(links)
    return links


if __name__ == "__main__":
    import sys
    import llm
    if "--scan" in sys.argv:
        llm.check_key()
        found = scan_all()
        print(f"Found {len(found)} links. Saved to {CONFLICTS}")
    else:
        print("Use: python app/conflicts.py --scan")
