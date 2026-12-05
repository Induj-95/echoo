"""
Echo - web app (Streamlit).  Run:  python -m streamlit run app/app.py
Tabs: Ask (cited chat) | Library (documents + live upload) | Insights (forgotten knowledge, conflicts, timeline, analytics)
"""
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

try:  # on Streamlit Cloud, copy Secrets into environment variables BEFORE llm.py is imported
    for k in ("ECHO_PROVIDER", "GEMINI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY",
              "ECHO_REASONING_EFFORT", "ECHO_MODEL", "ECHO_FAST_MODEL", "ECHO_DELAY"):
        if k in st.secrets and not os.getenv(k):
            os.environ[k] = str(st.secrets[k])
except Exception:
    pass
sys.path.insert(0, str(Path(__file__).resolve().parent))

import alerts  # noqa: E402
import common  # noqa: E402
import discovery  # noqa: E402
import ingest  # noqa: E402
import search  # noqa: E402

st.set_page_config(page_title="Echo", page_icon="🧠", layout="wide")
st.title("🧠 Echo")
st.caption("Your organization's memory, that speaks up when it matters.  "
           "AI-generated answers: verify with the cited sources. All sample data is synthetic.")


def safe(fn, *a, **kw):
    """Run an AI call; show a friendly error instead of crashing the page."""
    try:
        return fn(*a, **kw)
    except SystemExit as e:
        st.error(f"Setup problem: {e}")
    except Exception as e:
        st.error(f"Something went wrong: {type(e).__name__}: {str(e)[:300]}")
    return None


def show_unit(u, label=None):
    badge = "verified quote" if u.get("quote_verified") else "quote NOT verified"
    with st.expander(label or f"[{u['type']}] {u['title']}  ({u.get('date', '?')})"):
        st.write(u["summary"])
        if u.get("rationale"):
            st.write(f"**Why:** {u['rationale']}")
        if u.get("alternatives_rejected"):
            st.write("**Rejected:** " + "; ".join(u["alternatives_rejected"]))
        if u.get("superseded_by"):
            st.warning(f"Superseded by {u['superseded_by']} (newer information exists)")
        st.caption(f"Project: {u.get('project', '?')} | Source: {u['source']['filename']} | {badge}")
        st.markdown(f"> {u.get('quote', '')}")


units_all = common.load_units(False)
units = [u for u in units_all if u.get("quote_verified")]
by_id = {u["id"]: u for u in units_all}
if not units:
    st.warning("No extracted data yet. Run extract.py first (see README), then upload data/processed/units.json.")

tab_ask, tab_lib, tab_ins = st.tabs(["Ask", "Library", "Insights"])

# ---------------------------------------------------------------- ASK
with tab_ask:
    if "chat" not in st.session_state:
        st.session_state.chat = []
    for turn in st.session_state.chat:
        with st.chat_message("user"):
            st.write(turn["question"])
        with st.chat_message("assistant"):
            st.write(turn["answer"])
            if turn["sources"]:
                st.caption(f"Confidence: {len(turn['sources'])} supporting source(s), all quotes verified")
            for n, u in enumerate(turn["sources"], 1):
                show_unit(u, f"[{n}] {u['title']} - {u['source']['filename']}")
            if turn.get("debug"):
                with st.expander("How Echo searched (debug)"):
                    st.json(turn["debug"])
    q = st.chat_input("Ask anything about your organization")
    if q:
        hist = [{"question": t["question"], "answer": t["answer"]} for t in st.session_state.chat]
        with st.spinner("Searching memory..."):
            r = safe(search.ask, q, hist)
        if r:
            st.session_state.chat.append({"question": q, "answer": r["answer"], "sources": r["sources"],
                                          "debug": r.get("debug")})
            st.rerun()
    if st.session_state.chat and st.button("Clear chat"):
        st.session_state.chat = []
        st.rerun()

# ---------------------------------------------------------------- LIBRARY
with tab_lib:
    st.subheader("Documents")
    counts = {}
    for u in units_all:
        counts[u["source"]["filename"]] = counts.get(u["source"]["filename"], 0) + 1
    names = sorted({p.name for p in common.CORPUS.glob("*.txt")} | set(counts))
    for n in names:
        st.write(f"{n}  -  {counts.get(n, 0)} units")
    st.subheader("Add a new document (live)")
    up = st.file_uploader("TXT file", type=["txt"])
    if up is not None and st.button("Add to memory"):
        common.UPLOADS.mkdir(parents=True, exist_ok=True)
        path = common.UPLOADS / up.name
        path.write_bytes(up.getvalue())
        with st.spinner("Reading the document, then checking it against old knowledge..."):
            res = safe(ingest.ingest_file, path)
        if res:
            if res["status"] == "duplicate":
                st.info("This document is already in memory (same content). Nothing changed.")
            else:
                st.success(f"Added {len(res['new_units'])} units.")
                for l in res["links"]:
                    if l["relation"] in ("updates", "contradicts"):
                        o, n = by_id.get(l["old_id"]), next((x for x in res["new_units"] if x["id"] == l["new_id"]), None)
                        st.warning(f"**{l['relation'].upper()}**: {l['reason']}")
                        if o and n:
                            c1, c2 = st.columns(2)
                            c1.markdown(f"**Before** ({o.get('date')})\n\n{o['summary']}")
                            c2.markdown(f"**Now** ({n.get('date')})\n\n{n['summary']}")
                for a in res["alerts"]:
                    st.error(f"Prior decision: {a['message']}")
    with st.expander("Demo helper"):
        if st.button("Remove uploaded documents (reset demo)"):
            st.success(f"Removed {ingest.reset_live()} units. Reload the page.")

# ---------------------------------------------------------------- INSIGHTS
with tab_ins:
    st.subheader("Current Work: forgotten knowledge")
    st.caption("Paste an issue, ticket or plan. Echo looks for relevant knowledge from OTHER projects.")
    demo = sorted(common.LIVE.glob("current_work*.txt"))
    if demo and st.button("Load demo ticket"):
        st.session_state["work"] = demo[0].read_text(encoding="utf-8")
    work = st.text_area("What are you working on?", height=160, key="work")
    if st.button("Find forgotten knowledge") and work.strip():
        with st.spinner("Abstracting the problem, searching, verifying..."):
            st.session_state["disc"] = safe(discovery.discover, work)
    disc = st.session_state.get("disc")
    if disc:
        if not disc["cards"]:
            st.info("No verified forgotten knowledge found for this.")
        for i, c in enumerate(disc["cards"]):
            u = c["unit"]
            st.success(f"**Possibly relevant forgotten knowledge** (match {c['score']:.2f})\n\n"
                       f"**{u['title']}**: {u['summary']}\n\n**Why relevant:** {c['why']}\n\n"
                       f"Source: {u['source']['filename']} | {u.get('project')} | {u.get('date')}")
            b1, b2, _ = st.columns([1, 1, 6])
            for col, label in ((b1, "Useful"), (b2, "Not useful")):
                if col.button(label, key=f"fb_{label}_{i}_{u['id']}"):
                    common.append_jsonl(common.FEEDBACK, {"unit_id": u["id"], "verdict": label.lower()})
                    st.toast("Thanks, feedback saved")
        if disc.get("more"):
            with st.expander("Also relevant"):
                for c in disc["more"]:
                    st.write(f"**{c['unit']['title']}** ({c['unit']['source']['filename']}): {c['why']}")
        if disc["ruled_out"]:
            with st.expander("Looked at, but ruled out by verification"):
                for c in disc["ruled_out"]:
                    st.write(f"**{c['unit']['title']}** ({c['unit']['source']['filename']}): {c['why']}")

    st.divider()
    st.subheader("Conflicts and changes")
    links = [l for l in common.load_json(common.CONFLICTS, []) if l["relation"] in ("updates", "contradicts")]
    if not links:
        st.caption("None yet. Run: python app/ingest.py --build")
    for l in links:
        o, n = by_id.get(l["old_id"]), by_id.get(l["new_id"])
        if not (o and n):
            continue
        st.warning(f"**{l['relation'].upper()}** - {l['reason']}")
        c1, c2 = st.columns(2)
        c1.markdown(f"**Before** ({o.get('date')}, {o['source']['filename']})\n\n{o['summary']}")
        c2.markdown(f"**Now** ({n.get('date')}, {n['source']['filename']})\n\n{n['summary']}")
    for a in common.load_json(common.ALERTS, []):
        d = by_id.get(a["decision_id"])
        st.error(f"**Prior decision alert:** {a['message']}" + (f"\n\nOriginal reasoning: {d.get('rationale', '')}" if d else ""))

    st.divider()
    st.subheader("Timeline")
    projects = ["All"] + sorted({u.get("project", "?") for u in units})
    t1, t2 = st.columns(2)
    proj = t1.selectbox("Project", projects)
    kw = t2.text_input("Topic keyword (e.g. launch, budget)")
    for u in alerts.timeline(units, proj, kw):
        mark = "  (superseded)" if u.get("superseded_by") else ""
        st.write(f"**{u.get('date')}**  [{u['type']}] {u['title']}{mark}  - _{u['source']['filename']}_")

    st.divider()
    st.subheader("Recurring problems and overdue actions")
    ins = alerts.load_insights()
    if st.button("Refresh these (uses the AI)"):
        with st.spinner("Analysing..."):
            safe(alerts.refresh_insights)
        st.rerun()
    for g in ins["recurring"]:
        st.warning(f"**Recurring organizational issue:** {g['label']} - seen in {', '.join(g['projects'])}. {g['why']}")
    for o in ins["overdue"]:
        u = by_id.get(o["id"])
        if u:
            st.error(f"**Overdue action item:** {u['title']} ({u.get('project')}, {u.get('date')}). {o['why']}")
    if not ins["recurring"] and not ins["overdue"]:
        st.caption("Nothing computed yet. Run: python app/ingest.py --build, or press Refresh.")

    st.divider()
    st.subheader("Analytics")
    a1, a2 = st.columns(2)
    if units:
        a1.caption("Knowledge units by type")
        a1.bar_chart(pd.Series(pd.Series([u["type"] for u in units]).value_counts()))
        a2.caption("Knowledge units by project")
        a2.bar_chart(pd.Series(pd.Series([u.get("project", "?") for u in units]).value_counts()))
    qlog = common.read_jsonl(common.QLOG)
    used = {d for r in qlog for d in r.get("doc_ids", [])}
    never = [p.stem for p in sorted(common.CORPUS.glob("*.txt")) if p.stem not in used]
    st.write(f"Questions asked: {len(qlog)}  |  unanswered: {sum(1 for r in qlog if not r['found'])}")
    if qlog:
        st.write("Documents never used in an answer: " + (", ".join(never) if never else "none"))
        st.caption("Knowledge gaps (questions with no answer): " +
                   (" | ".join(r["question"] for r in qlog if not r["found"]) or "none"))
    fb = common.read_jsonl(common.FEEDBACK)
    if fb:
        st.write(f"Discovery 'useful' rate: {sum(1 for f in fb if f['verdict'] == 'useful')}/{len(fb)}")
    st.caption("All knowledge units")
    for u in units:
        show_unit(u)
