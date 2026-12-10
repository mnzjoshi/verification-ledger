# Verification Ledgers for Auditable Machine Learning Pipelines

Evidence package for the paper *Verification Ledgers for Auditable Machine Learning Pipelines: A Technical Case Study from Nepal* (Manish Joshi, Sushil Shrestha, Manish Pokharel; Kathmandu University), submitted to the Deerwalk Journal of Computer Science and Information Technology (DJCSIT) for IT4D 2026.

The paper studies a run-time verification ledger in a multi-source machine learning pipeline for index-based crop insurance in Nepal, and evaluates a coverage gate that reconciles a predeclared inventory of required checks with saved ledger entries and execution records.

This repository holds the ledgers, the gate, the reviewed inventory, the experiment scripts and their outputs. The full research pipeline is held in a separate private repository. Every git revision and branch named in this README and in the paper (5831cfc, d1b79ec, f6ce58f on branch `coverage-gate`, cb17788 and 24c3728 on branch `gate-run-jul`, 937c5f1) refers to that private repository, not to this one, which holds a single snapshot commit.

## Contents

| Folder | What it holds | Paper section |
| --- | --- | --- |
| `ledgers/` | The three verification ledgers analysed (CSV: timestamp, step, metric, value, expected, status, note) | 3.3, 4.1, 4.5, 4.6 |
| `gate/` | `ledger.py` with `verify_coverage` (the coverage gate), the orchestrator `main.py` that calls it, the six scenario tests, and `gate-run-jul.patch`, the full diff of the gate wiring against revision 5831cfc | 3.4 |
| `inventory/` | `required_checks_reviewed.json`: the 53 checks of the July 2026 ledger, each with its writing stage and the authors' decision (41 Required, 9 Optional, 3 Drop), reviewed 10 December 2026 | 3.4, 4.7 |
| `experiments/` | Scripts for the ledger audit, fault injection, pipeline mutation, end-to-end summary and Fig. 2 | 3.5 |
| `results/` | Outputs of every experiment, run records of the end-to-end run, and JUnit reports of the unit tests | 4 |
| `figures/` | Fig. 1 and Fig. 2 at 300 dpi | 3.4, 4.3 |

### Ledgers

| File | Run | Pipeline revision | Entries (PASS / NOTE / FAIL) |
| --- | --- | --- | --- |
| `ledger_2026-07_5831cfc.csv` | 7 July 2026, main run of the case study | 5831cfc | 137 (53 / 84 / 0) |
| `ledger_2026-10_d1b79ec.csv` | 14 to 15 October 2026, reported only as a replication | d1b79ec | 173 (68 / 105 / 0) |
| `ledger_2026-11_end_to_end_gate-run-jul.csv` | 27 to 28 November 2026, July code with the gate wired in (branch `gate-run-jul`) | cb17788 | 138, including the gate's own entry H.5 |

The October figures are never combined with the July figures.

### Results

| File | Content |
| --- | --- |
| `audit.json`, `pass_coded_*.csv`, `note_coded_*.csv` | Ledger content audit: check types, shared step identifiers, NOTE entries that state a criterion, plain assertions, cross-run drift |
| `injection_July.csv`, `injection_October.csv`, `injection_summary.csv` | Fault injection: 2,824 faulty ledgers judged by the failure-count rule, the step-level rule and the coverage gate |
| `mutants/M*.json`, `M9_parser_regression.txt` | Nine pipeline mutants and the parser regression mutant; `M1b_after_review.json` and `R_after_review.json` are the reruns after the inventory review |
| `e2e.json`, `run_record_seg2.json`, `run_record_merged.json` | End-to-end run with the gate, and its execution records |
| `reviewed_inventory_gate.json` | Gate results with the reviewed inventory |
| `pytest_d1b79ec.xml`, `pytest_f6ce58f.xml` | Unit tests rerun for the study (30 of 30 and 31 of 31 passed) |

## Reproducing

The scripts are kept as they were executed, except that their working locations are now set by two environment variables (see `experiments/paths.py`): `PIPELINE_REPO`, a clone of the private pipeline repository, and `WORK_DIR`, a working folder holding the ledgers and a `results/` folder. Because they read the private pipeline repository, they do not run from this repository alone; they document what was done. All of their outputs are in `results/`.

- `audit.py` and `inject.py` need only the ledgers and, for the stage of each check, the pipeline source at the named revision (`stagemap.py`). The derived stage of each required check is recorded in `inventory/required_checks_reviewed.json`.
- `inject.py` runs the actual `verify_coverage` from `gate/ledger.py`. Single-target fault classes are enumerated exhaustively; the class that deletes one to three checks is sampled 1,000 times per ledger with fixed seeds (20260707 and 20261014).
- `mutate.py` applies each defect to a copy of the pipeline and re-executes the affected stages. `mut_post.py` rescores runs that stopped at a failed stage.
- The end-to-end run was executed in two segments because of a two-hour limit on background jobs in the computing environment; `resume_prep.py` prepared the second segment. The climate-extraction stage was not executed because the raw reanalysis file is not stored in the pipeline repository; its committed output was reused and recorded as reused.

The end-to-end run used two CPU cores. Library versions were not recorded with the run, which is one of the gaps the paper discusses: the ledger schema stores no software environment.

## Data

No raw source data are redistributed here. The pipeline uses:

| Data | Source | Access |
| --- | --- | --- |
| District cereal statistics | Ministry of Agriculture and Livestock Development (MoALD), *Statistical Information on Nepalese Agriculture* | Published annual reports |
| National cereal yields (2014 cross-check) | FAOSTAT, Food and Agriculture Organization of the United Nations | CC BY 4.0 |
| Daily climate, 2002 to 2024 | ERA5 daily statistics on single levels, Copernicus Climate Data Store (`derived-era5-single-levels-daily-statistics`, 0.25°) | Licence to use Copernicus Products |
| District vegetation index (NDVI) | *Nepal: NDVI at Subnational Level*, NASA and WFP, via the Humanitarian Data Exchange | Creative Commons Attribution International |
| District boundaries | Administrative boundaries of Nepal's 75 districts | See the source's terms |
| Disaster incident records | National Emergency Operation Centre (NEOC), Ministry of Home Affairs | Export from the source |

Copies of every input except ERA5 are held in the private pipeline repository and are available from the corresponding author on request, subject to each source's terms.

## Licence

Code (`gate/`, `experiments/`) is released under the MIT License (`LICENSE`). Ledgers, the inventory, results and figures (`ledgers/`, `inventory/`, `results/`, `figures/`) are released under the Creative Commons Attribution 4.0 International licence (`LICENSE-DATA`).

## Citation

M. Joshi, S. Shrestha, and M. Pokharel. "Verification ledgers for auditable machine learning pipelines: A technical case study from Nepal." *Deerwalk Journal of Computer Science and Information Technology*, forthcoming.
