"""One run, end to end, through every file the real pipeline uses.

scene JSON -> problems.parquet -> OMPL solve -> runs CSV row + paths JSONL -> read back.

Writes under data/dev/ (gitignored, never mixed with real data). If any link in the
chain is broken, this is where it shows up, before 10k problems depend on it.

Run:  python scripts/04_one_row.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pybullet as p

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402
from src.data.problems import load_problems, random_joint_problems, save_problems  # noqa: E402
from src.data.run_log import RUN_COLUMNS, RunLog, load_path, read_runs, run_seed  # noqa: E402
from src.planning.ompl_runner import quiet_ompl, solve  # noqa: E402
from src.sim.robot import load_robot  # noqa: E402
from src.sim.scene import Scene, add_floor, benchmark_scene, build_scene  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
DATA_ROOT = REPO_ROOT / "data" / "dev"


def main() -> int:
    config = load_config()
    quiet_ompl()
    client = p.connect(p.DIRECT)
    try:
        robot = load_robot(client, URDF)
        add_floor(client, robot)   # same world as the batch runner

        # 1. scene -> JSON, then reload it, so the run uses what is on disk
        scene_path = benchmark_scene().save(_mkdir(DATA_ROOT / "scenes"))
        scene = Scene.load(scene_path)
        build_scene(client, scene)

        # 2. one problem -> parquet, then reload it
        problems_path = DATA_ROOT / "problems" / "problems.parquet"
        save_problems(random_joint_problems(robot, scene.scene_id, n=1, seed=scene.seed),
                      problems_path)
        problem = load_problems(problems_path)[0]

        # 3. solve with the frozen settings
        stage, repeat = "main", 0
        seed = run_seed(problem["problem_id"], repeat, stage)
        result = solve(robot, problem["start_q"], problem["goal_q"], "RRTConnect",
                       config.timeout_s, config.validity_resolution, seed=seed)

        # 4. log it
        raw_spec = {**problem, "scene": scene.to_dict()}
        log = RunLog(DATA_ROOT, n_workers=1)
        written = log.write(problem_id=problem["problem_id"], scene_id=scene.scene_id,
                            stage=stage, repeat=repeat, seed=seed, result=result,
                            raw_spec=raw_spec)
        log.close()

        # 5. read back from disk and check
        row = next(r for r in read_runs(DATA_ROOT) if r["run_id"] == written["run_id"])
        assert list(row) == RUN_COLUMNS, "column order drifted from schema v1"
        if row["path_file"]:
            path = load_path(DATA_ROOT, row["path_file"])
            assert path[0] == problem["start_q"] and path[-1] == problem["goal_q"]

        print(f"wrote {log.runs_path.relative_to(REPO_ROOT)}")
        for key in RUN_COLUMNS:
            value = row[key]
            if key == "raw_spec_json":
                value = f"{len(value)} chars, keys {list(json.loads(value))}"
            print(f"  {key:<20} {value}")
        return 0
    finally:
        p.disconnect(client)


def _mkdir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


if __name__ == "__main__":
    raise SystemExit(main())
