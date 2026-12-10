"""Fault-injection campaign on real verification ledgers.

Uses the actual ledger.verify_coverage implementation (branch coverage-gate, commit f6ce58f)
against a temporary copy of each real ledger. Compares three acceptance rules:
  G0  failure-count gate  : accept iff no FAIL row (the pipeline's H.4 rule)
  GS  step-level coverage : accept iff every required step id has >=1 PASS row and no FAIL
  GC  coverage gate       : ledger.verify_coverage (check-level inventory, status validation,
                            execution records, reread of saved file)
Ground truth is known for every injected fault, so detection and diagnosis can be scored.
"""
import sys, csv, json, random, re, copy, tempfile, pathlib, collections
import pandas as pd
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from paths import WORK_DIR
GATE_WT = str(WORK_DIR / "gate_wt")
sys.path.insert(0, GATE_WT)
from study_long.src import ledger as L
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from stagemap import stage_map

PREFIX = {'B':'degdays','SCOPE':'scope','A':'A_break','C':'C_infer','D':'D_ceiling','E':'E_index',
          'F':'F_robust','T1':'T1_voi','T2':'T2_areayield','T4':'T4_volatility','DM':'DM_map',
          'GAP':'GAP_corpus','U':'U_uncertainty','G':'G_figures','H':'H_audit'}

def load(path):
    with open(path, newline="") as f: return list(csv.DictReader(f))

def assign_stages(rows, rev, ledger_csv):
    order, m = stage_map(rev, ledger_csv)
    order = [s for s, _ in order]
    from stagemap import git
    srcs = {n: git("show", f"{rev}:study_long/scripts/{f}") for n, f in stage_map(rev, ledger_csv)[0]}
    out = []
    for r in rows:
        c = m[r["step"]]
        if len(c) > 1:  # disambiguate by metric literal
            c2 = [s for s in c if r["metric"] in srcs[s]] or c
            c = c2
        out.append(c[0] if c else None)
    return order, out

def prefix_stage(step):
    return PREFIX.get(step.split(".")[0])

class Run:
    def __init__(self, ledger_csv, rev):
        self.rows = load(ledger_csv)
        self.order, self.stage = assign_stages(self.rows, rev, ledger_csv)
        for r, s in zip(self.rows, self.stage): r["_stage"] = s
        req = [r for r in self.rows if r["status"] == "PASS"]
        self.inv_true = {(r["step"], r["metric"]): r["_stage"] for r in req}
        self.inv_prefix = {(r["step"], r["metric"]): prefix_stage(r["step"]) for r in req}
        self.stages_run = [s for s in self.order if s in set(self.stage)]

def gate_G0(rows): return not any(r["status"] == "FAIL" for r in rows)
def gate_GS(rows, inv):
    if any(r["status"] == "FAIL" for r in rows): return False
    have = {r["step"] for r in rows if r["status"] == "PASS"}
    return all(k[0] in have for k in inv)

def gate_GC(rows, inv, completed, print_only=False):
    """Run real verify_coverage on a temp copy. Returns (accepted, counts dict or reason)."""
    tmp = pathlib.Path(tempfile.mkdtemp()) / "ledger.csv"
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, L.COLS); w.writeheader()
        for r in rows: w.writerow({k: r[k] for k in L.COLS})
    L.LEDGER = tmp
    orig = L.record
    if print_only:  # compatibility shim: echo to console, persist nothing (the GS.0-GS.3 failure)
        def shim(step, metric, value, expected, status, note=""):
            return {"step": step, "metric": metric, "status": status, "note": note}
        L.record = shim
    import io, contextlib
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            L.verify_coverage(inv, completed)
        return True, {}
    except RuntimeError as e:
        msg = str(e)
        cnt = dict((k, int(v)) for k, v in re.findall(r"(never_ran|unsaved|undeclared|duplicated|not_passed|FAIL)=(\d+)", msg))
        if "does not match" in msg: cnt["persist_mismatch"] = 1
        return False, cnt
    finally:
        L.record = orig

def strip(rows): return [dict(r) for r in rows]

def faults(run, rng):
    """Yield (fault_id, rows, inventory_true, inventory_prefix, completed_true, truth dict, print_only)."""
    req_idx = [i for i, r in enumerate(run.rows) if r["status"] == "PASS"]
    stages_req = sorted({run.rows[i]["_stage"] for i in req_idx}, key=run.order.index)
    allst = run.stages_run
    while True:
        yield None  # placeholder for generator protocol (not used)

def make(run, fid, rng, target=None):
    rows = strip(run.rows); inv_t = dict(run.inv_true); inv_p = dict(run.inv_prefix)
    comp = set(run.stages_run); truth = {}; po = False
    req_idx = [i for i, r in enumerate(rows) if r["status"] == "PASS"]
    stages_req = sorted({rows[i]["_stage"] for i in req_idx}, key=run.order.index)
    if fid == "C0_clean":
        pass
    elif fid in ("F1_delete_one", "F2_delete_1to3"):
        k = 1 if fid == "F1_delete_one" else rng.randint(1, 3)
        drop = {target} if target is not None else set(rng.sample(req_idx, k)); rows = [r for i, r in enumerate(rows) if i not in drop]
        truth = {"unsaved": k}
    elif fid == "F3_stage_abort":
        s = target if target is not None else rng.choice(stages_req); cut = run.stages_run.index(s)
        dead = set(run.stages_run[cut:])
        rows = [r for r in rows if r["_stage"] not in dead]
        comp = set(run.stages_run[:cut])
        truth = {"never_ran": sum(1 for v in inv_t.values() if v in dead)}
    elif fid == "F4_printonly_stage":
        s = target if target is not None else rng.choice(stages_req)
        rows = [r for r in rows if r["_stage"] != s]
        truth = {"unsaved": sum(1 for v in inv_t.values() if v == s)}
    elif fid == "F5_pass_to_note":
        i = target if target is not None else rng.choice(req_idx); rows[i]["status"] = "NOTE"; truth = {"downgraded": 1}
    elif fid == "F6_pass_to_fail":
        i = target if target is not None else rng.choice(req_idx); rows[i]["status"] = "FAIL"; truth = {"FAIL": 1}
    elif fid == "F7_duplicate_stage":
        s = target if target is not None else rng.choice(stages_req); rows = rows + [dict(r) for r in rows if r["_stage"] == s]
        truth = {"duplicated": sum(1 for v in inv_t.values() if v == s)}
    elif fid == "F8_gate_write_lost":
        po = True; truth = {"persist_mismatch": 1}
    elif fid == "F9_unspecified_omission":
        i = target if target is not None else rng.choice(req_idx); key = (rows[i]["step"], rows[i]["metric"])
        rows = [r for j, r in enumerate(rows) if j != i]; inv_t.pop(key); inv_p.pop(key)
        truth = {"out_of_scope": 1}
    elif fid == "F10_stale_evidence":
        i = target if target is not None else rng.choice(req_idx); rows[i]["timestamp"] = "2026-01-01T00:00:00+00:00"; truth = {"out_of_scope": 1}
    elif fid == "F11_wrong_value_kept_pass":
        i = target if target is not None else rng.choice(req_idx); rows[i]["value"] = "-999"; truth = {"out_of_scope": 1}
    return rows, inv_t, inv_p, comp, truth, po

FAULTS = ["C0_clean","F1_delete_one","F2_delete_1to3","F3_stage_abort","F4_printonly_stage","F5_pass_to_note",
          "F6_pass_to_fail","F7_duplicate_stage","F8_gate_write_lost","F9_unspecified_omission",
          "F10_stale_evidence","F11_wrong_value_kept_pass"]

def prefix_completed(comp_true, inv_p, run):
    # orchestrator reports real stage names; prefix gate looks up its prefix-derived stage in that set
    return comp_true

def campaign(name, ledger_csv, rev, n, seed):
    run = Run(ledger_csv, rev); rng = random.Random(seed); recs = []
    for fid in FAULTS:
        req_idx = [i for i, r in enumerate(run.rows) if r["status"] == "PASS"]
        stages_req = sorted({run.rows[i]["_stage"] for i in req_idx}, key=run.order.index)
        if fid in ("C0_clean", "F8_gate_write_lost"): targets = [None]
        elif fid == "F2_delete_1to3": targets = [None] * n          # random multi-fault sample
        elif fid in ("F3_stage_abort", "F4_printonly_stage", "F7_duplicate_stage"): targets = stages_req  # exhaustive
        else: targets = req_idx                                      # exhaustive over required checks
        for rep, t in enumerate(targets):
            rows, inv_t, inv_p, comp, truth, po = make(run, fid, rng, t)
            a0 = gate_G0(rows); aS = gate_GS(rows, inv_t)
            aC, cnt = gate_GC(rows, inv_t, comp, po)
            aP, cntP = gate_GC(rows, inv_p, comp, po)
            def diag(c):
                if "never_ran" in truth or "unsaved" in truth:
                    return int(c.get("never_ran", 0) == truth.get("never_ran", 0) and c.get("unsaved", 0) == truth.get("unsaved", 0))
                return None
            recs.append(dict(run=name, fault=fid, rep=rep, target=str(t), G0_accept=a0, GS_accept=aS, GC_accept=aC,
                             GCprefix_accept=aP, GC_diag_ok=diag(cnt) if not aC else None,
                             GCprefix_diag_ok=diag(cntP) if not aP else None,
                             truth=json.dumps(truth), GC_counts=json.dumps(cnt), GCprefix_counts=json.dumps(cntP)))
    return run, pd.DataFrame(recs)

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); out.mkdir(exist_ok=True, parents=True)
    D = str(WORK_DIR) + "/"
    allr = []
    for name, f, rev, seed in (("July", D+"ledger_jul.csv", "5831cfc", 20260707), ("October", D+"ledger_oct.csv", "d1b79ec", 20261014)):
        run, df = campaign(name, f, rev, int(sys.argv[2]), seed)
        df.to_csv(out / f"injection_{name}.csv", index=False); allr.append(df)
        print(name, "required checks:", len(run.inv_true), "stages with rows:", len(run.stages_run),
              "prefix-unmapped required:", sum(v is None for v in run.inv_prefix.values()),
              "prefix-mismatched required:", sum(run.inv_prefix[k] != run.inv_true[k] for k in run.inv_true))
    df = pd.concat(allr)
    g = df.groupby(["run", "fault"]).agg(n=("rep", "size"),
        G0_detect=("G0_accept", lambda s: 1 - s.mean()), GS_detect=("GS_accept", lambda s: 1 - s.mean()),
        GC_detect=("GC_accept", lambda s: 1 - s.mean()), GC_diag=("GC_diag_ok", "mean"),
        GCprefix_diag=("GCprefix_diag_ok", "mean")).reset_index()
    g.to_csv(out / "injection_summary.csv", index=False)
    pd.set_option("display.width", 200); print(g.to_string())
