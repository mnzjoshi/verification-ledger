#!/usr/bin/env python
"""study_long/main.py — single entry point that recreates ALL paper results.

Runs the canonical pipeline stages in dependency order so no one needs to know which
script to call or in what order. Each stage is executed in-process via runpy (so SEED,
the verification ledger, and module state are shared exactly as in a manual run).

Usage (from repo root, with the geospatial env on PATH):
    python study_long/main.py            # full end-to-end reproduction (resets the ledger)
    python study_long/main.py --list     # print the ordered stages and exit
    python study_long/main.py --only D   # run a single stage by id
    python study_long/main.py --from C   # run from a stage to the end (no ledger reset)
    python study_long/main.py --experiments  # run the opt-in methods studies (e.g. algo_cmp)

Opt-in EXPERIMENTS (methods studies that are expensive and not part of the headline
findings, e.g. the algorithm-selection horse-race) are kept OUT of the default full run.
They append to the ledger; the default run and its 0-FAIL audit do not depend on them.

Run with the project env, e.g.:
    PYTHONPATH=. <myenv-python> study_long/main.py

Stages are grouped: DATA (build the panel from raw inputs) -> ANALYSIS (the paper's
findings) -> FIGURES + AUDIT. A full run resets the ledger first; partial runs (--only,
--from) append, so you keep the rest of the ledger intact.
"""

import argparse
import runpy
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "study_long" / "scripts"

# (id, label, script-filename). id is the stable handle for --only/--from.
STAGES = [
    # ---- DATA: build the 2002-2024 panel from raw inputs ----
    ("ndvi",       "NDVI features (2002-2024)",            "01_extend_ndvi.py"),
    ("crop_verify","Verify crop slice vs reference",       "03_verify_crop_slice.py"),
    ("climate",    "Daily district climate (parquet)",     "05_emit_daily_climate_long.py"),
    ("climate_verify","Verify climate CSVs reproduce",     "05_verify_climate_csvs.py"),
    ("features",   "Engineered climate features",          "06_build_climate_features_long.py"),
    ("master",     "Assemble master panel",                "07_build_master_long.py"),
    ("baseline",   "Rolling baseline + detrended deviation","08_baseline_detrend_long.py"),
    ("degdays",    "Degree-days -> master_long_plus_dd",   "21_build_degree_days.py"),
    # ---- ANALYSIS: the paper's findings ----
    ("scope",      "SCOPE long-panel crop-scoping table",  "28_crop_scoping.py"),
    ("A_break",    "A  2014 structural break",             "20_break_2014.py"),
    ("C_infer",    "C  inference panel (climate->yield)",  "22_inference_panel.py"),
    ("C_wheat",    "C  wheat grain-fill heat threshold",   "22b_wheat_heat_threshold.py"),
    ("D_ceiling",  "D  predictability ceiling (skill)",    "23_predictability_ceiling.py"),
    ("E_index",    "E  index economics (hedging/basis)",   "24_index_economics.py"),
    ("F_robust",   "F  robustness battery",                "25_robustness.py"),
    ("T1_voi",     "T1 value-of-information ladder",       "30_voi_ladder.py"),
    ("T2_areayield","T2 area-yield incumbent benchmark",   "31_areayield_benchmark.py"),
    ("T4_volatility","T4 monsoon volatility statistic",    "32_monsoon_volatility.py"),
    ("DM_map",     "DM stakeholder decision map",          "33_decision_map.py"),
    ("GAP_corpus", "Gap-claim corpus coding + sweep",      "40_gap_corpus.py"),
    ("U_uncertainty","Track B uncertainty / CIs",          "41_uncertainty.py"),
    # ---- FIGURES + AUDIT (must be last: audits all artifacts above) ----
    ("G_figures",  "G  paper figures",                     "26_paper_figures.py"),
    ("H_audit",    "H  manifest + determinism + ledger",   "27_cleanup_audit.py"),
]

# Opt-in methods studies — NOT in the default full run (expensive; supporting, not headline).
# Run with `--experiments`, or individually via `--only <id>` / `--from <id>`.
EXPERIMENTS = [
    ("algo_cmp",   "Algorithm-selection study (opt-in)",   "34_algorithm_comparison.py"),
    ("voi_algo",   "Value-of-information across roster (opt-in)", "35_voi_by_algorithm.py"),
]

IDS = [s[0] for s in STAGES]
EXP_IDS = [s[0] for s in EXPERIMENTS]
ALL_STAGES = STAGES + EXPERIMENTS
ALL_IDS = IDS + EXP_IDS


def _script_path(fname):
    p = SCRIPTS / fname
    if not p.exists():
        raise FileNotFoundError(f"canonical script missing: {p}")
    return str(p)


def list_stages():
    print("Canonical pipeline stages (study_long/main.py):\n")
    for i, (sid, label, fname) in enumerate(STAGES, 1):
        print(f"  {i:>2}. {sid:<14} {label:<42} scripts/{fname}")
    print(f"\n{len(STAGES)} canonical stages. Run all: `python study_long/main.py`  | "
          "one: `--only <id>` | from: `--from <id>`")
    print("\nOpt-in experiments (NOT in the default run; `--experiments` or `--only <id>`):\n")
    for i, (sid, label, fname) in enumerate(EXPERIMENTS, 1):
        print(f"  E{i}. {sid:<14} {label:<42} scripts/{fname}")


def run_stage(sid, label, fname):
    print("\n" + "=" * 78)
    print(f"STAGE {sid} — {label}   (scripts/{fname})")
    print("=" * 78)
    t0 = time.time()
    # Some scripts end with sys.exit(0)/SystemExit; under runpy that would otherwise
    # terminate this orchestrator. Treat exit code 0/None as success, nonzero as failure.
    try:
        runpy.run_path(_script_path(fname), run_name="__main__")
    except SystemExit as e:
        code = e.code
        if code not in (0, None):
            raise RuntimeError(f"stage {sid} ({fname}) exited with code {code}") from None
    print(f"-- stage {sid} OK ({time.time() - t0:.1f}s)")


def write_run_order():
    """RUN_ORDER.md is reduced to a pointer at this entry point (single source of truth)."""
    lines = ["# Canonical run order",
             "",
             "The run order is owned by **`study_long/main.py`** — there is no separate ordered",
             "script list to keep in sync. Reproduce all paper results with:",
             "",
             "```bash",
             "PYTHONPATH=. <env-python> study_long/main.py        # full end-to-end",
             "PYTHONPATH=. <env-python> study_long/main.py --list # show ordered stages",
             "```",
             "",
             "Legacy / superseded scripts live in `study_long/scripts/legacy/` (not run by main.py);",
             "see `study_long/scripts/legacy/README.md`.",
             ""]
    (REPO / "study_long" / "RUN_ORDER.md").write_text("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Recreate all paper results (canonical pipeline).")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--list", action="store_true", help="print ordered stages and exit")
    g.add_argument("--only", metavar="ID", help="run a single stage by id (canonical or experiment)")
    g.add_argument("--from", dest="from_", metavar="ID", help="run from this stage to the end")
    g.add_argument("--experiments", action="store_true",
                   help="run the opt-in methods studies (not in the default run)")
    ap.add_argument("--reuse", action="append", default=[], metavar="ID",
                    help="do not execute this stage; reuse its committed outputs (recorded as 'reused')")
    ap.add_argument("--to", dest="to_", metavar="ID",
                    help="with --from: stop after this stage (used by the mutation experiments)")
    ap.add_argument("--gate", action="store_true",
                    help="run the coverage gate after a partial run (full runs always run it)")
    ap.add_argument("--prior-record", metavar="JSON",
                    help="run_record.json of an earlier run whose completed stages count as completed")
    args = ap.parse_args(argv)

    if args.list:
        list_stages()
        return 0

    # select stages (--only resolves against canonical + experiment ids)
    if args.only:
        if args.only not in ALL_IDS:
            ap.error(f"unknown stage id {args.only!r}; valid: {', '.join(ALL_IDS)}")
        selected = [s for s in ALL_STAGES if s[0] == args.only]
        full = False
    elif args.from_:
        if args.from_ not in IDS:
            ap.error(f"unknown stage id {args.from_!r}; valid: {', '.join(IDS)}")
        start = IDS.index(args.from_)
        selected = STAGES[start:]
        if args.to_:
            selected = selected[:[x[0] for x in selected].index(args.to_) + 1]
        full = False
    elif args.experiments:
        selected = EXPERIMENTS
        full = False
    else:
        selected = STAGES
        full = True

    # a FULL run resets the ledger so the canonical run has no stale/duplicate rows
    if full:
        from study_long.src import ledger
        ledger.reset()
        write_run_order()
        print(f"[main] full run: ledger reset; {len(selected)} stages")
    else:
        print(f"[main] partial run: {len(selected)} stage(s), ledger appended (not reset)")

    import json, subprocess
    from datetime import datetime, timezone
    from study_long.src import ledger
    record = {"git_revision": subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                                             capture_output=True, text=True).stdout.strip(),
              "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "full_run": full, "stages": []}
    prior = []
    if args.prior_record:
        prior = [st for st in json.load(open(args.prior_record))["stages"] if st["status"] == "completed"]
        record["prior_completed"] = [st["id"] for st in prior]
    t0 = time.time()
    for sid, label, fname in selected:
        if sid in args.reuse:
            record["stages"].append({"id": sid, "status": "reused", "seconds": 0.0})
            print(f"-- stage {sid} REUSED (committed outputs; not executed)")
            continue
        ledger.set_stage(sid)
        ts = time.time()
        try:
            run_stage(sid, label, fname)
        except Exception as e:  # record the failure, stop (later stages depend on it), then audit
            record["stages"].append({"id": sid, "status": "failed", "seconds": round(time.time() - ts, 1),
                                     "error": f"{type(e).__name__}: {e}"[:300]})
            print(f"!! stage {sid} FAILED: {type(e).__name__}: {e}")
            break
        record["stages"].append({"id": sid, "status": "completed", "seconds": round(time.time() - ts, 1)})
    ledger.set_stage(None)

    print("\n" + "=" * 78)
    print(f"PIPELINE FINISHED — {len(record['stages'])} stage(s) in {time.time() - t0:.1f}s")
    rc = 0
    if any(st["status"] == "failed" for st in record["stages"]):
        rc = 1
    if full or args.gate:
        import pandas as pd
        led = pd.read_csv(ledger.LEDGER)
        fails = int((led["status"] == "FAIL").sum())
        print(f"Ledger: {len(led)} rows | FAIL = {fails}   (failure-count view)")
        inv_path = REPO / "study_long" / "required_checks.json"
        checks = json.load(open(inv_path))["checks"]
        inv = {(c["step"], c["metric"]): c["stage"] for c in checks if c.get("decision", "Required") == "Required"}
        opt = {(c["step"], c["metric"]) for c in checks if c.get("decision") in ("Optional", "Drop")}
        completed = {st["id"] for st in record["stages"] + prior if st["status"] == "completed"}
        try:
            ledger.verify_coverage(inv, completed, opt)
            record["gate"] = "accepted"
            print("COVERAGE GATE: accepted")
        except RuntimeError as e:
            record["gate"] = f"rejected: {e}"
            print(f"COVERAGE GATE: rejected -- {e}")
            rc = 2
    record["finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record["stage_of"] = {f"{k[0]}|{k[1]}": sorted(map(str, v)) for k, v in ledger.STAGE_OF.items()}
    out = REPO / "study_long" / "outputs" / "paper" / "run_record.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(record, open(out, "w"), indent=1)
    return rc

if __name__ == "__main__":
    sys.exit(main())
