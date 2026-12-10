"""Locations used by the experiment scripts. Set them with environment variables.

PIPELINE_REPO: a clone of the (private) research pipeline repository.
WORK_DIR:      working folder that holds the ledgers, worktrees and a results/ folder.
"""
import os, pathlib
PIPELINE_REPO = os.environ.get("PIPELINE_REPO", str(pathlib.Path("../index-based-insurance").resolve()))
WORK_DIR = pathlib.Path(os.environ.get("WORK_DIR", "work")).resolve()
