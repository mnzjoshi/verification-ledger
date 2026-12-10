"""Mutation experiments on the real pipeline (branch gate-run).

Each mutant copies the reference worktree (after the reference run R0), applies one realistic
defect to real code or input data, re-executes the pipeline from the first affected stage
(upstream ledger rows and outputs come from R0), and records what each safeguard reports:
  - stage exception / plain assert (pipeline stops)
  - failure-count view: number of FAIL rows in the saved ledger
  - coverage gate verdict and counts (H.5)
"""
import json, re, shutil, subprocess, sys, csv, pathlib, time
from paths import WORK_DIR as D
BASE = D / "gate_jul"
OUT = D / "results" / "mutants"; OUT.mkdir(parents=True, exist_ok=True)

def sub(path, old, new, count=1):
    s = path.read_text(); assert old in s, (path, old); path.write_text(s.replace(old, new, count))

SHIM = '''
class _PrintOnlyLedger:  # injected compatibility shim: echoes to console, persists nothing
    def record(self, step, metric, value, expected, status, note=""):
        print(f"  [ledger] {step} | {metric} = {value} (exp {expected}) -> {status}")
    def check(self, step, metric, value, ok, expected, note=""):
        self.record(step, metric, value, expected, "PASS" if ok else "FAIL", note)
    def note(self, step, metric, value, expected="(informational)", note_=""):
        self.record(step, metric, value, expected, "NOTE", note_)
ledger = _PrintOnlyLedger()
'''

MUTANTS = {
 "M1a_drop_district_early": dict(stage="master", end="master", desc="One district (Bhaktapur) filtered out while assembling the master panel, before its built-in checks",
     patch=lambda w: sub(w/"study_long/scripts/07_build_master_long.py", '    master = master.sort_values(["District", "Fiscal_Year"]).reset_index(drop=True)\n',
         '    master = master[master["District"].astype(str).str.upper() != "BHAKTAPUR"]\n    master = master.sort_values(["District", "Fiscal_Year"]).reset_index(drop=True)\n')),
 "M1b_drop_district_late": dict(stage="master", end="D_ceiling", desc="One district (Bhaktapur) filtered out after the master panel's checks, just before it is saved",
     patch=lambda w: sub(w/"study_long/scripts/07_build_master_long.py", '    master.to_csv(OUT, index=False)',
         '    master = master[master["District"].astype(str).str.upper() != "BHAKTAPUR"]\n    master.to_csv(OUT, index=False)')),
 "M2_variant_spelling": dict(stage="ndvi", end="D_ceiling", desc="Boundary source spells a district 'Kabhrepalanchok', a variant absent from the NDVI name map",
     patch=lambda w: _variant(w)),
 "M3_print_only_stage": dict(stage="T4_volatility", end="T4_volatility", desc="Compatibility shim in one stage echoes ledger rows to the console but persists nothing",
     patch=lambda w: sub(w/"study_long/scripts/32_monsoon_volatility.py", "from study_long.src.seasons import crop_season_fy\n", "from study_long.src.seasons import crop_season_fy\n" + SHIM)),
 "M4_stage_skipped": dict(stage="T4_volatility", end="T4_volatility", desc="A stage is dropped from the orchestrator's stage list (as if commented out)",
     patch=lambda w: sub(w/"study_long/main.py", '    ("T2_areayield",', '    # ("T2_areayield",')),
 "M5_assert_as_note": dict(stage="E_index", end="E_index", desc="A pipeline-level assertion is rewritten as an informational note",
     patch=lambda w: sub(w/"study_long/scripts/24_index_economics.py", 'ledger.check("E.3", "at_least_one_index_hedges", any_beats, any_beats,', 'ledger.note("E.3", "at_least_one_index_hedges", any_beats,')),
 "M6_stage_crash": dict(stage="F_robust", end="F_robust", desc="A mid-pipeline stage raises an exception before writing any row",
     patch=lambda w: sub(w/"study_long/scripts/25_robustness.py", "\nimport ", "\nraise RuntimeError('injected crash')\nimport ", 1)),
 "M7_rerun_without_reset": dict(stage="E_index", end="E_index", desc="A partial re-run appends to the canonical ledger without a reset", patch=None),
 "M8_degenerate_threshold": dict(stage="features", end="degdays", desc="Wheat heat-stress threshold set to 60 C, so heat days are zero in every row",
     patch=lambda w: sub(w/"study_long/config.py", '"Wheat": 30.0, "Maize": 35.0}', '"Wheat": 60.0, "Maize": 35.0}')),
}

def _variant(w):
    import openpyxl
    p = w/"raw_data/npl_admin_boundaries.xlsx"
    wb = openpyxl.load_workbook(p); n = 0
    for ws in wb:
        for row in ws.iter_rows():
            for c in row:
                if c.value == "Kavrepalanchok": c.value = "Kabhrepalanchok"; n += 1
    assert n > 0; wb.save(p)

def run(mid, spec, r0):
    w = D / f"mut_{mid}"
    if w.exists(): shutil.rmtree(w)
    shutil.copytree(BASE, w, symlinks=True)
    if spec["patch"]: spec["patch"](w)
    order = [s["id"] for s in r0["stages"]]
    a, b = order.index(spec["stage"]), order.index(spec["end"])
    rerun = set(order[a:b + 1])
    removed = set(rerun) | ({"T2_areayield"} if mid == "M4_stage_skipped" else set())
    if mid == "M7_rerun_without_reset": removed = set()
    led = w/"study_long/outputs/paper/verification_ledger.csv"
    rows = [r for r in csv.DictReader(open(led)) if r["step"] != "H.5"]
    so = r0["stage_of"]
    keep = [r for r in rows if not (set(so.get(f"{r['step']}|{r['metric']}", ["?"])) & removed)]
    with open(led, "w", newline="") as f:
        wr = csv.DictWriter(f, list(rows[0].keys())); wr.writeheader(); wr.writerows(keep)
    prior = [s for s in r0["stages"] if s["status"] == "completed" and s["id"] not in removed and s["id"] not in rerun]
    if mid == "M7_rerun_without_reset": prior = [s for s in r0["stages"] if s["status"] == "completed"]
    json.dump({"stages": prior}, open(w/"prior.json", "w"))
    cmd = [sys.executable, "study_long/main.py", "--from", spec["stage"], "--to", spec["end"], "--gate", "--prior-record", "prior.json"]
    if "climate" in rerun: cmd += ["--reuse", "climate"]
    t = time.time()
    p = subprocess.run(cmd, cwd=w, env={"PYTHONPATH": ".", "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/root", "MPLBACKEND": "Agg"},
                       capture_output=True, text=True)
    (OUT/f"{mid}.log").write_text(p.stdout[-30000:] + "\n--- STDERR ---\n" + p.stderr[-8000:])
    rec = json.load(open(w/"study_long/outputs/paper/run_record.json"))
    saved = list(csv.DictReader(open(led)))
    new_rows = saved[len(keep):]
    res = dict(mutant=mid, description=spec["desc"], stages_rerun=order[a:b + 1], exit_code=p.returncode, seconds=round(time.time()-t,1),
               stage_status={s["id"]: s["status"] for s in rec["stages"]},
               stage_errors=[s.get("error") for s in rec["stages"] if s["status"] == "failed"],
               rows_written=len(new_rows), fail_rows=sum(r["status"] == "FAIL" for r in saved),
               fail_keys=[f"{r['step']}:{r['metric']}" for r in saved if r["status"] == "FAIL"][:10],
               nan_notes=[f"{r['step']}:{r['metric']}" for r in new_rows if r["status"] == "NOTE" and r["value"].lower() in ("nan", "")],
               gate=rec.get("gate"))
    json.dump(res, open(OUT/f"{mid}.json", "w"), indent=1)
    shutil.rmtree(w)
    return res

if __name__ == "__main__":
    r0 = json.load(open(D/"results/run_record_merged.json"))
    ids = sys.argv[1:] or list(MUTANTS)
    for mid in ids:
        r = run(mid, MUTANTS[mid], r0); print(json.dumps(r)[:600], flush=True)
