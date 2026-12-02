# Daily Completed Tasks Journal (`TASKS_DONE.md`)

Living log for the **current day** (`2026-11-30`). At the end of each day (or start of the next day), rotate entries into `docs/archive/YYYY-MM-DD_TASKS_DONE.md`.

**Archive Index**:
- [`2026-11-29_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/2026-11-29_TASKS_DONE.md) — Historical log covering `2026-11-25` through `2026-11-29` (System Audit 2.0 remediation, Live/Sim parity, E10_W3_CAP3 promotion, Batch Analytics, Fixed-Slot Disk Cache, FeedHandler resilience, Statutory Charges, Uncapped `*_runner` suite, Unseeded `SystemRandom` delayed latency, and Upstox Option Greeks recording).

---

## 2026-11-30 — Audit Triage (`IMPROVEMENTS.md`) & Daily `TASKS_DONE.md` Rotation Setup

- **Claude Audit & Suggestions Verification ([`IMPROVEMENTS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPROVEMENTS.md), [`2026-11-28_CLAUDE_AUDIT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/2026-11-28_CLAUDE_AUDIT.md), [`2026-11-28_CLAUDE_SUGGESTIONS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/2026-11-28_CLAUDE_SUGGESTIONS.md))**:
  - Cross-checked all findings/suggestions (`F1..F8`, `S1..S6`) against the live codebase.
  - Filtered out misunderstandings / already-resolved items (`S4-03`, `F4-04`/`S2-04`, `F8-04`, `F5-03`, `F5-04`, `S1-07`, `S2-05`, `F3-02`, `F4-03`) and rejected `F5-01`/`S2-01` (per unseeded `SystemRandom` delayed latency requirement).
  - Promoted all genuine remaining safety, resilience, testing, core-feed, and UI observability items into [`IMPROVEMENTS.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/IMPROVEMENTS.md) (Part 6 + integrated Parts 1–4 roadmap).
- **Daily Journal Archival Workflow**:
  - Archived `2026-11-25`–`2026-11-29` entries to [`docs/archive/2026-11-29_TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/2026-11-29_TASKS_DONE.md) and initialized the daily [`docs/live/TASKS_DONE.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/TASKS_DONE.md) log.

---

## 2026-12-02 — 51-Experiment Re-Run Under Statutory Charges & Uncapped Runners (`Nov 16 – Dec 01`)

- **Post-Expiry (`Nov 25 – Dec 01`, 5d) vs Pre-Expiry (`Nov 16 – 23`, 6d) Split Study ([`scripts/run_45_experiments.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/run_45_experiments.py), [`scripts/analyze_45_results.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/analyze_45_results.py), [`scripts/generate_full_report_45.py`](file:///Users/yorha/Documents/Trading%20Stuff/scripts/generate_full_report_45.py))**:
  - Built Phase 1 bundles for `2026-11-30` (`614` H0 opps) and `2026-12-01` (`604` H0 opps) and re-ran all `51` variants × `11` sessions across the active `23`-track ensemble (`9 v1` + `14 v2`, including `7 *_runner` tracks + `600s` stale-ratchet timer) using canonical `((₹20 + ₹20) + 0.23% sell) × 118% GST` charges and unseeded `SystemRandom` delayed fills ([`data/experiments/nov16_dec01_51exp_charges_runners/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments/nov16_dec01_51exp_charges_runners)).
  - Moved all experiment JSON snapshots from `docs/live/experiments/` to [`data/experiments/`](file:///Users/yorha/Documents/Trading%20Stuff/data/experiments), archived the prior pre-charge 9-day report to [`2026-11-28_SIMULATION_HYPOTHESIS_REPORT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/archive/2026-11-28_SIMULATION_HYPOTHESIS_REPORT.md), and generated the updated Post-Expiry ranked report in [`SIMULATION_HYPOTHESIS_REPORT.md`](file:///Users/yorha/Documents/Trading%20Stuff/docs/live/SIMULATION_HYPOTHESIS_REPORT.md).
