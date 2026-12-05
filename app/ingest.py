"""
Echo - add a document to memory (used by the web app and the command line).
  python app/ingest.py --build                       compare everything + build insights (run after extract.py)
  python app/ingest.py --file path/to/doc.txt        add one document (e.g. the live demo status report)
  python app/ingest.py --reset-live                  remove everything that is not one of the 12 corpus documents
"""
import hashlib
import sys

import alerts as alerts_mod
import conflicts
import extract
from common import AIError, ALERTS, CONFLICTS, CORPUS, INSIGHTS, load_json, load_units, save_json, save_units


def ingest_file(path):
    doc = extract.read_doc(path)
    sha = hashlib.sha256(doc["text"].encode("utf-8")).hexdigest()[:16]
    units = load_units(False)
    if any(u["source"].get("sha") == sha for u in units):
        return {"status": "duplicate", "new_units": [], "links": [], "alerts": []}
    recs = extract.build_records(doc, extract.extract_units(doc))
    if not recs:
        raise AIError("No facts were extracted, so nothing was saved. Check the black window, wait, and try again.")
    taken = {u["id"] for u in units}
    for r in recs:  # keep ids unique even if two files share a number prefix
        while r["id"] in taken:
            r["id"] += "x"
        taken.add(r["id"])
        r["source"]["sha"] = sha
    verified = [r for r in recs if r["quote_verified"]]
    everything = units + recs
    links = conflicts.detect(verified, everything)
    new_alerts = alerts_mod.prior_decision_alerts(verified, [u for u in units if u.get("quote_verified")])
    save_units(everything)
    conflicts.store_links(links)
    save_json(ALERTS, load_json(ALERTS, []) + new_alerts)
    return {"status": "ok", "new_units": recs, "links": links, "alerts": new_alerts}


def reset_live():
    keep_files = {p.name for p in CORPUS.glob("*.txt")}
    units = load_units(False)
    kept = [u for u in units if u["source"]["filename"] in keep_files]
    gone = {u["id"] for u in units} - {u["id"] for u in kept}
    for u in kept:
        if u.get("superseded_by") in gone:
            del u["superseded_by"]
        if u.get("duplicate_of") in gone:
            del u["duplicate_of"]
    save_units(kept)
    save_json(CONFLICTS, [l for l in load_json(CONFLICTS, []) if l["new_id"] not in gone and l["old_id"] not in gone])
    save_json(ALERTS, [a for a in load_json(ALERTS, []) if a.get("new_id") not in gone])
    return len(gone)


if __name__ == "__main__":
    import llm
    from pathlib import Path
    llm.check_key()
    if "--build" in sys.argv:
        links = conflicts.scan_all()
        print(f"Conflict scan: {len(links)} new links")
        data = alerts_mod.refresh_insights()
        print(f"Insights: {len(data['recurring'])} recurring problems, {len(data['overdue'])} overdue actions")
    elif "--file" in sys.argv:
        r = ingest_file(Path(sys.argv[sys.argv.index("--file") + 1]))
        print(r["status"], f"| {len(r['new_units'])} units | {len(r['links'])} links | {len(r['alerts'])} alerts")
    elif "--reset-live" in sys.argv:
        print("Removed", reset_live(), "units")
    else:
        print(__doc__)
