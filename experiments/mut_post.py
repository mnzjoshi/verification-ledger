"""Post-process mutant results. For mutants whose run stopped at a failed stage, re-score the gate as a real
run would see it: only stages before the failure completed, and later stages never ran."""
import json, glob, csv, sys, io, contextlib, tempfile, pathlib, re
from paths import WORK_DIR as D
sys.path.insert(0, str(D / "gate_wt"))
from study_long.src import ledger as L
r0 = json.load(open(D / "results/run_record_merged.json"))
order = [s["id"] for s in r0["stages"]]; so = r0["stage_of"]
rows = [r for r in csv.DictReader(open(D / "results/ledger_reference_run_nov.csv")) if r["step"] != "H.5"]
inv = {(c["step"], c["metric"]): c["stage"] for c in json.load(open(D / "gate_jul/study_long/required_checks.json"))["checks"]}
out = []
for f in sorted(glob.glob(str(D / "results/mutants/M*.json"))):
    m = json.load(open(f))
    m["fail_entries_excl_gate"] = m["fail_rows"] - (1 if "H.5:ledger_coverage" in m["fail_keys"] else 0)
    failed = [s for s, st in m["stage_status"].items() if st == "failed"]
    if failed:
        cut = order.index(failed[0]); before = set(order[:cut])
        keep = [r for r in rows if so[f"{r['step']}|{r['metric']}"][0] in before]
        tmp = pathlib.Path(tempfile.mkdtemp()) / "l.csv"
        with open(tmp, "w", newline="") as fh:
            w = csv.DictWriter(fh, L.COLS); w.writeheader(); w.writerows({k: r[k] for k in L.COLS} for r in keep)
        L.LEDGER = tmp
        try:
            with contextlib.redirect_stdout(io.StringIO()): L.verify_coverage(inv, before - {"climate"})
            m["gate_consistent"] = "accepted"
        except RuntimeError as e:
            m["gate_consistent"] = "rejected: " + str(e)
        m["fail_entries_consistent"] = sum(r["status"] == "FAIL" for r in keep)
    g = m.get("gate_consistent", m["gate"])
    m["gate_counts"] = dict((k, int(v)) for k, v in re.findall(r"(never_ran|unsaved|undeclared|duplicated|not_passed)=(\d+)", g) if int(v))
    m["gate_verdict"] = "accepted" if g.startswith("accepted") else "rejected"
    json.dump(m, open(f, "w"), indent=1); out.append(m)
    print(m["mutant"], "| stop:", m["stage_errors"], "| FAIL entries:", m.get("fail_entries_consistent", m["fail_entries_excl_gate"]),
          "| gate:", m["gate_verdict"], m["gate_counts"], "| NaN notes:", m["nan_notes"])
