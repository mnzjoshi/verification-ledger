"""ledger.py — verification ledger for the paper pipeline.

Every pipeline step records >=1 row here so progress is auditable later. A step is
"done" only when its row(s) exist and none are FAIL.

  record(step, metric, value, expected, status, note="")
    status in {"PASS","FAIL","NOTE"}  (NOTE = informational result, not pass/fail)

Rows append to study_long/outputs/paper/verification_ledger.csv. Helpers `check`
(bool->PASS/FAIL) and `note` (informational) wrap the common cases.
"""

import collections
import csv
from datetime import datetime, timezone

from study_long.src import paths

LEDGER = paths.OUT / "paper" / "verification_ledger.csv"
COLS = ["timestamp", "step", "metric", "value", "expected", "status", "note"]
VALID = {"PASS", "FAIL", "NOTE"}

# Run-time stage tagging: main.py calls set_stage() before each stage, so every persisted
# row can be attributed to the stage that wrote it (step prefixes are not reliable).
CURRENT_STAGE = None
STAGE_OF = collections.defaultdict(set)


def set_stage(sid):
    global CURRENT_STAGE
    CURRENT_STAGE = sid


def _ensure():
    (paths.OUT / "paper").mkdir(parents=True, exist_ok=True)
    if not LEDGER.exists():
        with open(LEDGER, "w", newline="") as f:
            csv.writer(f).writerow(COLS)


def reset():
    """Truncate the ledger to a fresh header row. Called by main.py at the start of a
    FULL end-to-end run so the canonical ledger has no stale/duplicate rows from prior
    partial re-runs. Partial runs (--only/--from) must NOT reset."""
    (paths.OUT / "paper").mkdir(parents=True, exist_ok=True)
    with open(LEDGER, "w", newline="") as f:
        csv.writer(f).writerow(COLS)


def record(step, metric, value, expected, status, note=""):
    """Append one ledger row. Returns the row dict. Raises on bad status."""
    status = str(status).upper()
    if status not in VALID:
        raise ValueError(f"status must be one of {VALID}, got {status!r}")
    _ensure()
    row = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "step": step, "metric": metric, "value": value, "expected": expected,
        "status": status, "note": note,
    }
    with open(LEDGER, "a", newline="") as f:
        csv.DictWriter(f, COLS).writerow(row)
    STAGE_OF[(step, metric)].add(CURRENT_STAGE)
    print(f"  [ledger] {step} | {metric} = {value} (exp {expected}) -> {status}"
          + (f"  // {note}" if note else ""))
    return row


def check(step, metric, value, ok, expected, note=""):
    """Record PASS if ok else FAIL."""
    return record(step, metric, value, expected, "PASS" if ok else "FAIL", note)


def note(step, metric, value, expected="(informational)", note_=""):
    """Record an informational NOTE row."""
    return record(step, metric, value, expected, "NOTE", note_)


def verify_coverage(inventory, completed_stages, optional=()):
    """Fail closed unless the saved ledger fully evidences a complete run.

    inventory: {(step, metric): stage_id} for every required check.
    completed_stages: stage ids the orchestrator saw finish with exit
        code 0, recorded independently of the ledger.
    optional: (step, metric) keys that may be recorded but are not required
        (reviewed as optional, or retired); they are not flagged as undeclared.

    Called by main.py at the end of a full run (branch gate-run-jul).
    """
    _ensure()
    with open(LEDGER, newline="") as f:
        rows = list(csv.DictReader(f))
    asserted = [(r["step"], r["metric"]) for r in rows
                if r["status"] in ("PASS", "FAIL")]
    counts = collections.Counter(asserted)
    passed = {(r["step"], r["metric"]) for r in rows if r["status"] == "PASS"}
    fails = sum(r["status"] == "FAIL" for r in rows)

    # 1. Reconcile the inventory with the recorded assertions.
    missing = [k for k in inventory if k not in counts]
    optional = set(optional)
    undeclared = [k for k in counts if k not in inventory and k not in optional]
    duplicated = [k for k, n in counts.items() if n > 1]
    # 2. Validate status: one PASS row per required check, no FAIL anywhere.
    not_passed = [k for k in inventory if k in counts and k not in passed]
    # 3. Use execution records to separate "never ran" from "ran, not saved".
    never_ran = [k for k in missing if inventory[k] not in completed_stages]
    unsaved = [k for k in missing if inventory[k] in completed_stages]

    problems = {"never_ran": never_ran, "unsaved": unsaved,
                "undeclared": undeclared, "duplicated": duplicated,
                "not_passed": not_passed}
    n_bad = sum(len(v) for v in problems.values()) + fails
    summary = (f"{len(rows) + 1} rows incl. this one; "
               + "; ".join(f"{k}={len(v)}" for k, v in problems.items())
               + f"; FAIL={fails}")
    check("H.5", "ledger_coverage", n_bad, n_bad == 0,
          f"all {len(inventory)} required checks passed once", summary)

    # 4. Confirm the saved ledger agrees with the summary just reported.
    with open(LEDGER, newline="") as f:
        saved = list(csv.DictReader(f))
    if len(saved) != len(rows) + 1 or saved[-1]["note"] != summary:
        raise RuntimeError("H.5: saved ledger does not match the gate's summary")
    if n_bad:
        raise RuntimeError(f"H.5: coverage gate failed: {summary}")
