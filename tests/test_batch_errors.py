"""One bad problem must never kill the batch pool (ML-6 night 1 crashed on one).

Runs the worker functions in this process: _init_worker, then _run_problem on a problem
whose start is inside a box. It must return with error=True, write errors.jsonl and no
run rows, and the worker must still solve a good problem afterwards.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.run_log import read_runs  # noqa: E402
from src.planning import batch  # noqa: E402
from src.sim.scene import Box, Scene  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
HOME = [0.0] * 6
SIDE = [1.2, 1.2, 0.0, 0.0, 0.0, 0.0]          # leaning well away from the pillar


@pytest.fixture
def worker(tmp_path):
    if not URDF.is_file():
        pytest.skip("run scripts/01_prepare_urdf.py first")
    (tmp_path / "scenes").mkdir()
    # A pillar through the upright arm's home pose (clear of the base plate itself).
    Scene("dev-00000", "dev", 0, [Box(position=[0.0, 0.0, 0.25], size=[0.04, 0.04, 0.05])]
          ).save(tmp_path / "scenes")
    batch._worker.clear()
    batch._init_worker(str(tmp_path), str(URDF), 1, 0.002)
    yield tmp_path
    import pybullet as p
    p.disconnect(batch._worker["client"])
    batch._worker.clear()


def problem(pid, start, goal):
    return {"problem_id": pid, "scene_id": "dev-00000", "start_q": start, "goal_q": goal,
            "generation_mode": "dev", "ik_residual_m": None, "seed": 0}


def test_invalid_start_is_logged_and_skipped_without_raising(worker):
    tasks = [batch.Task("RRTConnect", 0, "main", 0.5)]
    out = batch._run_problem((problem("dev-00000-p000", HOME, SIDE), tasks))
    assert out["error"] and out["runs"] == 0
    lines = [json.loads(x) for x in (worker / "errors.jsonl").read_text().splitlines()]
    assert len(lines) == 1 and lines[0]["recovered"] is False
    assert lines[0]["diagnosis"]["start_q"]          # it recorded what the start touches
    assert read_runs(worker) == []

    # The same worker carries on with a good problem.
    good = batch._run_problem((problem("dev-00000-p001", SIDE, [-1.2, 1.2, 0, 0, 0, 0]),
                               tasks))
    assert not good["error"] and good["runs"] == 1
