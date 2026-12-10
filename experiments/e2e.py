"""Summarize the end-to-end reference run (R0) on branch gate-run and run a negative check."""
import json, csv, sys, shutil, tempfile, pathlib, io, contextlib
import pandas as pd
from paths import WORK_DIR as D
W = D / "gate_jul"
sys.path.insert(0, str(W))
from study_long.src import ledger as L
rec = json.load(open(W / "study_long/outputs/paper/run_record.json"))
seg1 = json.load(open(W / "prior_seg1.json"))["stages"]
rec["stages"] = seg1 + rec["stages"]; rec["segments"] = 2
led = pd.read_csv(W / "study_long/outputs/paper/verification_ledger.csv", dtype=str, keep_default_na=False)
octl = pd.read_csv(D / "ledger_jul.csv", dtype=str, keep_default_na=False)
K = lambda d: set(zip(d.step, d.metric))
body = led[led.step != "H.5"]
same = body.merge(octl, on=["step", "metric"], suffixes=("_r", "_o"))
inv = json.load(open(W / "study_long/required_checks.json"))
out = dict(git_revision=rec["git_revision"], started=rec["started"], finished=rec["finished"], gate=rec.get("gate"),
           stages={s: sum(1 for x in rec["stages"] if x["status"] == s) for s in ("completed", "reused", "failed")},
           reused=[x["id"] for x in rec["stages"] if x["status"] == "reused"],
           seconds=round(sum(x["seconds"] for x in rec["stages"]), 1),
           rows=len(led), steps=led.step.nunique(), status=led.status.value_counts().to_dict(),
           h5=led[led.step == "H.5"].to_dict("records"),
           keys_equal_ref=K(body) == K(octl), n_shared=len(same),
           status_equal_ref=bool((same.status_r == same.status_o).all()),
           value_diff=int((same.value_r != same.value_o).sum()),
           value_diff_keys=[f"{a}:{b}" for a, b, x, y in zip(same.step, same.metric, same.value_r, same.value_o) if x != y][:20],
           inventory_n=inv["n"])
# stage tagging check: every entry attributed to exactly one stage, and agreeing with the inventory map
so = rec["stage_of"]; invmap = {f"{c['step']}|{c['metric']}": c["stage"] for c in inv["checks"]}
out["tag_multi_stage"] = [k for k, v in so.items() if len(v) != 1]
out["tag_mismatch_inventory"] = [k for k, st in invmap.items() if k in so and so[k] != [st]]
out["tagged_entries_segment2"] = len(so)
# negative check: delete one required entry from a copy of the saved ledger and rerun the gate
rows = list(csv.DictReader(open(W / "study_long/outputs/paper/verification_ledger.csv")))
rows = [r for r in rows if r["step"] != "H.5"]
victim = next(i for i, r in enumerate(rows) if (r["step"], r["metric"]) == ("B.2", "dd_rows"))
neg = []
for name, keep, completed in (("delete B.2 dd_rows (stage completed)", [r for i, r in enumerate(rows) if i != victim],
                               {x["id"] for x in rec["stages"] if x["status"] == "completed"}),
                              ("delete B.2 dd_rows and mark degdays not completed", [r for i, r in enumerate(rows) if i != victim],
                               {x["id"] for x in rec["stages"] if x["status"] == "completed"} - {"degdays"}),
                              ("unchanged copy", rows, {x["id"] for x in rec["stages"] if x["status"] == "completed"})):
    tmp = pathlib.Path(tempfile.mkdtemp()) / "l.csv"
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, L.COLS); w.writeheader(); w.writerows({k: r[k] for k in L.COLS} for r in keep)
    L.LEDGER = tmp
    invd = {(c["step"], c["metric"]): c["stage"] for c in inv["checks"]}
    try:
        with contextlib.redirect_stdout(io.StringIO()): L.verify_coverage(invd, completed)
        neg.append([name, "accepted"])
    except RuntimeError as e:
        neg.append([name, str(e)])
out["negative_checks"] = neg
json.dump(out, open(D / "results/e2e.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
