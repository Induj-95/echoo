"""Echo - decision alerts, timeline, recurring problems, overdue action items (Insights tab)."""
import os
import re
from datetime import datetime

from common import INSIGHTS, call, load_json, load_units, save_json, unit_line

GROUP_TOOL = {"name": "groups", "description": "Groups of units about the same recurring issue.",
              "input_schema": {"type": "object", "properties": {"groups": {"type": "array", "items": {
                  "type": "object", "properties": {"label": {"type": "string"},
                                                   "unit_ids": {"type": "array", "items": {"type": "string"}},
                                                   "why": {"type": "string"}},
                  "required": ["label", "unit_ids", "why"]}}}, "required": ["groups"]}}
GROUP_SYS = ("Group these units when they describe the SAME recurring organizational issue (same root cause "
             "or process failure) appearing in different projects. Do not group units that merely share a "
             "keyword. Only return groups of 2 or more units. 'why' is one sentence naming the common cause.")
OVER_TOOL = {"name": "overdue", "description": "Which action items look unfinished.",
             "input_schema": {"type": "object", "properties": {"results": {"type": "array", "items": {
                 "type": "object", "properties": {"id": {"type": "string"}, "overdue": {"type": "boolean"},
                                                  "why": {"type": "string"}},
                 "required": ["id", "overdue", "why"]}}}, "required": ["results"]}}
OVER_SYS = ("Each ACTION ITEM was assigned on a date. Using the later units listed, decide whether there is "
            "evidence it was completed. overdue=true only if nothing later shows it was done (or later "
            "units show the same problem recurring). 'why' is one sentence.")


def _alt_name(alt):
    return re.split(r"\s*[\(:\-–—]\s*", alt.strip(), maxsplit=1)[0].strip()


def prior_decision_alerts(new_units, all_units):
    """New unit mentions something a past decision REJECTED -> warn, with the old reasoning."""
    alerts = []
    decisions = [u for u in all_units if u["type"] == "decision" and u.get("alternatives_rejected")]
    for n in new_units:
        text = f"{n['title']} {n['summary']} {' '.join(n.get('tech', []))}".lower()
        for d in decisions:
            if d["id"] == n["id"] or (d.get("date") or "") > (n.get("date") or ""):
                continue
            for alt in d["alternatives_rejected"]:
                name = _alt_name(alt)
                if len(name) > 2 and name.lower() in text and n.get("project") == d.get("project"):
                    alerts.append({"kind": "prior_decision", "new_id": n["id"], "decision_id": d["id"],
                                   "rejected": alt, "time": datetime.now().isoformat(timespec="seconds"),
                                   "message": f"'{n['title']}' mentions {name}, which was rejected earlier "
                                              f"in '{d['title']}' ({d.get('date')})."})
                    break
    return alerts


def timeline(units, project=None, keyword=None):
    sel = [u for u in units if u["type"] in ("event", "update", "decision", "problem", "solution")]
    if project and project != "All":
        sel = [u for u in sel if u.get("project") == project]
    if keyword:
        k = keyword.lower()
        sel = [u for u in sel if k in f"{u['title']} {u['summary']}".lower()]
    return sorted(sel, key=lambda u: (u.get("date") or "", u["id"]))


def recurring(units):
    pool = [u for u in units if u["type"] in ("problem", "event", "lesson", "action_item")]
    if not pool:
        return []
    out = call("smart", GROUP_SYS, GROUP_TOOL, "\n".join(unit_line(u) for u in pool)).get("groups", [])
    by_id = {u["id"]: u for u in pool}
    need = int(os.getenv("ECHO_RECURRING_MIN", "3"))
    res = []
    for g in out:
        us = [by_id[i] for i in g.get("unit_ids", []) if i in by_id]
        projects = sorted({u.get("project") for u in us if u.get("project") not in (None, "", "company")})
        if len(projects) >= need:
            res.append({"label": g["label"], "why": g["why"], "projects": projects, "unit_ids": [u["id"] for u in us]})
    return res


def overdue(units):
    items = [u for u in units if u["type"] == "action_item"]
    if not items:
        return []
    blocks = []
    for a in items:
        later = [u for u in units if (u.get("date") or "") > (a.get("date") or "") and u["id"] != a["id"]]
        blocks.append(f"ACTION ITEM {unit_line(a, 300)}\nLATER UNITS:\n" + "\n".join(unit_line(u, 100) for u in later))
    out = call("smart", OVER_SYS, OVER_TOOL, "\n\n".join(blocks)).get("results", [])
    by_id = {u["id"]: u for u in items}
    return [{"id": r["id"], "why": r["why"]} for r in out if r.get("overdue") and r.get("id") in by_id]


def refresh_insights():
    units = load_units()
    data = load_insights()
    for key, fn in (("recurring", recurring), ("overdue", overdue)):
        data[key] = fn(units)  # an AI failure raises here; earlier results stay saved
        data["built"] = datetime.now().isoformat(timespec="seconds")
        save_json(INSIGHTS, data)
    return data


def load_insights():
    return load_json(INSIGHTS, {"recurring": [], "overdue": [], "built": None})
