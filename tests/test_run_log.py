"""Tests for the schema v1 run log: column order, crash safety, resume, path lookup."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.run_log import (  # noqa: E402
    RUN_COLUMNS, RunLog, finished_keys, load_path, read_runs, run_seed,
)


def fake_result(solved=True):
    """Stands in for a SolveResult so these tests need neither OMPL nor PyBullet."""
    path = [[0.0] * 6, [0.5] * 6, [1.0] * 6] if solved else []
    return SimpleNamespace(planner="RRTConnect", solved_exact=solved, approximate=False,
                           time_s=0.0123 if solved else 5.0,
                           path_length=2.449 if solved else None, path=path,
                           n_validity_checks=42, timeout_s=5.0, validity_resolution=0.002)


def write_one(log, problem_id="s-p000", repeat=0, solved=True):
    return log.write(problem_id=problem_id, scene_id="s", stage="main", repeat=repeat,
                     seed=run_seed(problem_id, repeat, "main"), result=fake_result(solved),
                     raw_spec={"problem_id": problem_id})


def test_row_round_trips_in_schema_order(tmp_path):
    log = RunLog(tmp_path, n_workers=1)
    written = write_one(log)
    log.close()

    rows = read_runs(tmp_path)
    assert len(rows) == 1
    assert list(rows[0]) == RUN_COLUMNS
    assert rows[0]["run_id"] == written["run_id"]
    assert rows[0]["solved_exact"] == "1"


def test_solved_path_can_be_loaded_back(tmp_path):
    log = RunLog(tmp_path, n_workers=1)
    row = write_one(log)
    log.close()
    assert load_path(tmp_path, row["path_file"]) == fake_result().path


def test_unsolved_run_has_no_path(tmp_path):
    log = RunLog(tmp_path, n_workers=1)
    row = write_one(log, solved=False)
    log.close()
    assert row["path_file"] == "" and row["path_length"] == ""


def test_finished_keys_drive_resume(tmp_path):
    log = RunLog(tmp_path, n_workers=1)
    write_one(log, "s-p000", repeat=0)
    write_one(log, "s-p000", repeat=1)
    log.close()
    assert finished_keys(tmp_path) == {("s-p000", "RRTConnect", 0, "main"),
                                       ("s-p000", "RRTConnect", 1, "main")}


def test_row_cut_off_by_a_crash_is_ignored(tmp_path):
    log = RunLog(tmp_path, n_workers=1)
    write_one(log, "s-p000")
    write_one(log, "s-p001")
    log.close()

    # Simulate power loss partway through the last row's final (JSON) column.
    text = log.runs_path.read_text()
    log.runs_path.write_text(text[:-12])

    assert {r["problem_id"] for r in read_runs(tmp_path)} == {"s-p000"}


def test_row_cut_off_early_is_ignored(tmp_path):
    log = RunLog(tmp_path, n_workers=1)
    write_one(log, "s-p000")
    log.close()
    with open(log.runs_path, "a") as handle:
        handle.write("1,abc,s-p001,s,RRTConnect,main")   # crash after 6 fields
    assert {r["problem_id"] for r in read_runs(tmp_path)} == {"s-p000"}


def test_run_seed_is_stable_and_shared_across_planners():
    # Same (problem, repeat, stage) -> same seed, every process, every planner.
    assert run_seed("s-p000", 0, "main") == run_seed("s-p000", 0, "main")
    assert run_seed("s-p000", 0, "main") != run_seed("s-p000", 1, "main")
    assert run_seed("s-p000", 0, "main") != run_seed("s-p000", 0, "retry")
    assert run_seed("s-p000", 0, "main") > 0   # OMPL rejects seed 0
