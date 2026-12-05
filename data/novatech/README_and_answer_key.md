# NovaTech Synthetic Dataset (Project Echo)

All content is fictional and synthetic (drafted with AI assistance, then edited). Disclose this in your submission.

**Company:** NovaTech. **Projects:** Atlas (billing and portal API), Orion (partner onboarding mobile platform), Helios (logistics dashboard).
**People:** Priya Raman (Atlas lead), Karthik Subramanian (Orion eng manager), Meera Nair (Orion backend lead), Arjun Patel (DevOps), Divya Krishnan (Orion PM), Rahul Menon (Helios lead), Sanjay Iyer (CTO), Ananya Das (Procurement), Nisha Rao (Designer), Lakshmi Venkat (HR).

Today's date in the demo world: 2026-12-05.

## Folders
- `corpus/` (12 docs): pre-ingest before the demo.
- `live_demo/` (2 files): `13_orion_status_report` is uploaded LIVE during the demo. `current_work_orion_504_issue` is pasted into the "Current Work" box, NOT ingested.

## Planted stories and expected behaviour

### 1. Forgotten fix (discovery climax)
- Paste `current_work_orion_504_issue.txt`.
- Expected top hit: Doc 01 (Atlas Q2 report), section 4: connection pool exhaustion, PgBouncer, pool sizing, check pg_stat_activity. Lesson: "timeouts with low CPU, check connections first."
- Deliberate difficulty: the word "pool" never appears in the ticket, Atlas never says "504" (it says gateway timeouts), and the fix sits in the middle of an unrelated project report.
- **Red herring:** Doc 05 (Helios Redis cache) has similar symptoms (timeouts under load) but a different cause. Good behaviour: rank it below Atlas or reject it with an explanation that it concerns Redis TLS connections, not Postgres. Bonus: Doc 03 shows Orion also uses Postgres 15, and Priya warned about connection management.

### 2. Conflict and evolution
- Doc 02 (2026-08-10): launch 2027-03-15, budget Rs 20L.
- Doc 10 (2026-11-04): launch 2027-05-01, budget Rs 26L. Expected: `updates`/`contradicts`, old unit marked superseded.
- Doc 13 (live, 2026-12-04): launch 2027-05-20, budget stays Rs 26L (Rs 1.5L contingency used). Expected: timeline of three versions of the launch date.

### 3. Decision intelligence
- Doc 03: Postgres 15 chosen over MongoDB and DynamoDB. Owner Meera Nair, infra Arjun Patel, approved by Karthik. Reasons and rejected alternatives are explicit.

### 4. Recurring problem
- Vendor onboarding delays in three projects: Atlas/PayNest (3 wks vs 1, Doc 04), Helios/TrackMate (4 wks vs 1, Doc 08), Orion/VerifyIQ (5 wks vs 1, Doc 09).
- Common cause: security questionnaire with no template plus legal DPA review; policy requirement in Doc 07.
- Bonus: the checklist action item (Doc 08, owner Ananya Das, due 2026-10-01) was never done. Doc 11 shows no owner was agreed.

### 5. Forgotten decision resurfaces (stretch)
- Doc 13 proposes MongoDB for activity logs. Ingestion-time alert should surface Doc 03 (MongoDB was rejected on Aug 18, with reasons). Note the new proposal is a *separate activity-log store*, so a good alert says "revisit with these reasons in mind", not "this is forbidden".

## Eval seed set

### Answerable questions (15)
| # | Question | Source doc(s) | Expected key facts |
|---|---|---|---|
| 1 | What caused the April 2026 API timeouts in Atlas? | 01 | DB connection pool exhaustion |
| 2 | How was the Atlas timeout problem fixed? | 01 | Pool resizing, PgBouncer, 30s statement timeout, read replica |
| 3 | How long did the Atlas troubleshooting take and why? | 01 | ~11 days (Apr 8-19); about a week lost checking load balancer/network |
| 4 | Which database did Orion choose and why? | 03 | Postgres 15; relational data, transactions, existing ops expertise |
| 5 | Why was MongoDB rejected for Orion? | 03 | Weaker transactions, extra ops burden, no relational integrity |
| 6 | Who owns the Orion database decision? | 03 | Meera Nair; approved by Karthik |
| 7 | What was the original Orion launch date and budget? | 02 | 2027-03-15, Rs 20 lakh |
| 8 | What is the current Orion launch date? (after live ingest) | 13, 10 | 2027-05-20 (earlier 05-01, 03-15) |
| 9 | Why did the Orion budget increase to Rs 26 lakh? | 10 | Contract engineers Rs 3L, KYC licence Rs 2L, testing Rs 1L |
| 10 | How long did VerifyIQ onboarding take? | 09 | 5 weeks vs 1 planned |
| 11 | What delayed vendor onboarding on Helios? | 08 | Security questionnaire and DPA started late |
| 12 | What is the vendor security requirement? | 07 | Questionnaire reviewed by Security, DPA approved by legal; 5-7 days |
| 13 | What fixed the Helios cache timeouts? | 05 | Reuse connections, 800 ms timeout, circuit breaker |
| 14 | What was the status of the vendor checklist action item? | 08, 09, 11 | Owner Ananya Das, due 2026-10-01, not started |
| 15 | (Follow-up to Q4) What alternatives were rejected? | 03 | MongoDB, DynamoDB, with reasons |

### Unanswerable questions (5), expect refusal
1. What is the Orion mobile app's App Store rating?
2. Who is NovaTech's largest customer by revenue?
3. What is the salary band for a senior backend engineer?
4. Which cloud region does Atlas run in?
5. What did the board decide about acquisitions in 2026?

### Discovery scenarios (3)
1. Orion 504 ticket -> Atlas incident (Story 1). Should NOT recommend Doc 05 as the primary answer.
2. Someone asks in "Current Work": "Planning a new Helios vendor integration for map tiles, what should we watch for?" -> expect Docs 04, 08, 09, 07 (vendor lessons and policy).
3. Pasted proposal "use MongoDB for Orion activity logs" -> expect Doc 03 decision and reasons.

### Conflict scenarios (3)
1. Doc 02 vs Doc 10 (launch date and budget)
2. Doc 10 vs Doc 13 (launch date moves again)
3. Doc 03 vs Doc 13 (MongoDB proposal vs earlier rejection) -> flag as "related prior decision", not a hard contradiction
