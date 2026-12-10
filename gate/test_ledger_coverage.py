"""Scenario tests for ledger.verify_coverage (the H.5 coverage gate).

Each scenario starts from a copy of the canonical ledger
(study_long/outputs/paper/verification_ledger.csv). The inventory of required checks
is taken from that ledger's PASS rows, and each check's stage is approximated by its
step prefix (e.g. "B.2" -> "B"). In real use the inventory comes from the manifest.

These tests confirm the gate's logic only; the gate is not yet called by main.py.
"""

import csv
import shutil

import pytest

from study_long.src import ledger as L
from study_long.src import paths

CANONICAL = paths.OUT / "paper" / "verification_ledger.csv"


def _rows():
    with open(CANONICAL, newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def setup(tmp_path, monkeypatch):
    if not CANONICAL.exists():
        pytest.skip("canonical ledger not present")
    copy = tmp_path / "ledger.csv"
    shutil.copy(CANONICAL, copy)
    monkeypatch.setattr(L, "LEDGER", copy)
    rows = _rows()
    inventory = {(r["step"], r["metric"]): r["step"].split(".")[0]
                 for r in rows if r["status"] == "PASS"}
    stages = set(inventory.values())
    return copy, rows, inventory, stages


def _write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, L.COLS)
        w.writeheader()
        w.writerows(rows)


def _last_row(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))[-1]


def test_complete_record_accepted(setup):
    copy, rows, inventory, stages = setup
    L.verify_coverage(inventory, stages)
    last = _last_row(copy)
    assert last["step"] == "H.5" and last["status"] == "PASS"
    assert last["note"].startswith(f"{len(rows) + 1} rows incl. this one")


def test_check_ran_but_not_saved(setup):
    copy, rows, inventory, stages = setup
    _write(copy, [r for r in rows if (r["step"], r["metric"]) != ("B.2", "dd_finite")])
    with pytest.raises(RuntimeError, match="never_ran=0; unsaved=1"):
        L.verify_coverage(inventory, stages)


def test_check_never_ran(setup):
    copy, rows, inventory, stages = setup
    _write(copy, [r for r in rows if (r["step"], r["metric"]) != ("B.2", "dd_finite")])
    with pytest.raises(RuntimeError, match="never_ran=1; unsaved=0"):
        L.verify_coverage(inventory, stages - {"B"})


def test_undeclared_check(setup):
    copy, rows, inventory, stages = setup
    inv = {k: v for k, v in inventory.items() if k != ("D.1", "vardecomp_sums1_Wheat")}
    with pytest.raises(RuntimeError, match="undeclared=1"):
        L.verify_coverage(inv, stages)


def test_fail_row_rejected(setup):
    copy, rows, inventory, stages = setup
    L.record("X.1", "extra_fail", 1, "0", "FAIL")
    with pytest.raises(RuntimeError, match="FAIL=1"):
        L.verify_coverage(inventory, stages)


def test_print_only_gate_write_rejected(setup, monkeypatch):
    copy, rows, inventory, stages = setup
    # Reproduce the logging failure: the gate's own write reaches only the console.
    monkeypatch.setattr(L, "record", lambda *a, **k: print("  [print-only stub]", a[:2]))
    with pytest.raises(RuntimeError, match="does not match the gate's summary"):
        L.verify_coverage(inventory, stages)


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
