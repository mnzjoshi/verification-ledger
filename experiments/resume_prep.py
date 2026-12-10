"""Prepare segment 2 of the reference run after segment 1 was stopped by the 2-hour job limit."""
import re, json, csv, sys, pathlib
from paths import WORK_DIR as D
W = D / "gate_jul"; sys.path.insert(0, str(D / "exp"))
from inject import assign_stages
log = (D / "run_R0jul.log").read_text()
done = re.findall(r"^-- stage (\S+) OK \(([\d.]+)s\)", log, re.M)
reused = re.findall(r"^-- stage (\S+) REUSED", log, re.M)
started = re.findall(r"^STAGE (\S+) ", log, re.M)
interrupted = started[-1] if started[-1] not in [d[0] for d in done] else None
led = W / "study_long/outputs/paper/verification_ledger.csv"
rows = list(csv.DictReader(open(led)))
order, st = assign_stages(rows, "5831cfc", str(led))
keep = [r for r, s in zip(rows, st) if s != interrupted]
with open(led, "w", newline="") as f:
    w = csv.DictWriter(f, list(rows[0].keys())); w.writeheader(); w.writerows(keep)
seg1 = [{"id": s, "status": "completed", "seconds": float(t)} for s, t in done] + [{"id": s, "status": "reused", "seconds": 0.0} for s in reused]
json.dump({"stages": seg1}, open(W / "prior_seg1.json", "w"), indent=1)
print("completed:", [d[0] for d in done], "reused:", reused, "interrupted:", interrupted,
      "rows kept:", len(keep), "of", len(rows))
