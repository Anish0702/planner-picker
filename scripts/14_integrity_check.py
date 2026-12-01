"""Is a planner run a pure function of (problem, planner, seed)? Check it directly.

Samples runs from a data root's problems and executes each one twice, in two different
random orders across fresh workers, so every run follows a different history of earlier
runs and scenes. With a history-independent collision checker, solved_exact and
n_validity_checks must match exactly (times will differ and are ignored). PRM is listed
separately: OMPL's PRM is known not to be reproducible from the seed.

Writes results/<data-root name>/integrity_check.json. Not a timing run.

    python scripts/14_integrity_check.py --data-root data/ml6b --runs 300 --workers 7
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_config  # noqa: E402
from src.data.problems import load_problems  # noqa: E402
from src.data.run_log import run_seed  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
_w: dict = {}


def _init(data_root: str, resolution: float) -> None:
    import pybullet as p

    from src.planning.ompl_runner import quiet_ompl
    from src.sim.robot import load_robot
    from src.sim.scene import add_floor

    quiet_ompl()
    client = p.connect(p.DIRECT)
    robot = load_robot(client, URDF)
    add_floor(client, robot)
    _w.update(client=client, robot=robot, data_root=Path(data_root), resolution=resolution,
              scene_id=None, bodies=[])


def _run(job: tuple[dict, str, int, float]) -> dict:
    from src.planning.ompl_runner import solve
    from src.sim.scene import Scene, build_scene, clear_scene

    problem, planner, repeat, timeout_s = job
    if _w["scene_id"] != problem["scene_id"]:
        clear_scene(_w["client"], _w["bodies"])
        _w["bodies"] = build_scene(_w["client"], Scene.load(
            _w["data_root"] / "scenes" / f"{problem['scene_id']}.json"))
        _w["scene_id"] = problem["scene_id"]
    seed = run_seed(problem["problem_id"], repeat, "main")
    result = solve(_w["robot"], problem["start_q"], problem["goal_q"], planner, timeout_s,
                   _w["resolution"], seed=seed)
    return {"key": f"{problem['problem_id']}|{planner}|{repeat}",
            "solved": bool(result.solved_exact), "checks": int(result.n_validity_checks)}


def run_pass(jobs: list, order_seed: int, data_root: Path, workers: int,
             resolution: float) -> dict[str, dict]:
    order = list(jobs)
    random.Random(order_seed).shuffle(order)
    with get_context("spawn").Pool(workers, _init, (str(data_root), resolution)) as pool:
        return {r["key"]: r for r in pool.imap_unordered(_run, order)}


def classify(x: dict, y: dict) -> str:
    """How two executions of the same seeded run relate.

    identical:    same outcome and same number of checks
    time_only:    neither solved within 5 s; they just got through a different number
                  of checks before the wall-clock timeout (machine speed, not search)
    budget_flip:  one solved, and the other stopped at FEWER checks than that solve
                  needed, i.e. the same search ran out of time first
    inconsistent: anything else, which means the search itself differed
    """
    if x["solved"] == y["solved"] and x["checks"] == y["checks"]:
        return "identical"
    if not x["solved"] and not y["solved"]:
        return "time_only"
    solved, unsolved = (x, y) if x["solved"] else (y, x)
    if not unsolved["solved"] and unsolved["checks"] < solved["checks"]:
        return "budget_flip"
    return "inconsistent"


def compare(a: dict[str, dict], b: dict[str, dict]) -> dict:
    """Agreement of solved + checks per planner; PRM is known not to be seed-reproducible."""
    by_planner: dict[str, Counter] = {}
    inconsistent = []
    for key in sorted(a):
        planner = key.split("|")[1]
        kind = classify(a[key], b[key])
        by_planner.setdefault(planner, Counter())[kind] += 1
        if kind == "inconsistent" and planner != "PRM":
            inconsistent.append({"key": key, "a": a[key], "b": b[key]})
    return {"by_planner": {k: dict(v) for k, v in by_planner.items()},
            "inconsistent_excluding_PRM": inconsistent,
            "verdict": "deterministic" if not inconsistent else "NOT deterministic"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=300)
    parser.add_argument("--workers", type=int, default=7)
    args = parser.parse_args()
    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    config = load_config()

    rng = random.Random(14)
    problems = load_problems(data_root / "problems" / "problems.parquet")
    jobs = [(pr, rng.choice(config.planners), rng.randrange(config.repeats), config.timeout_s)
            for pr in rng.sample(problems, args.runs)]
    first = run_pass(jobs, 1, data_root, args.workers, config.validity_resolution)
    second = run_pass(jobs, 2, data_root, args.workers, config.validity_resolution)
    result = {"data_root": str(args.data_root), "runs": args.runs, **compare(first, second)}
    out = REPO_ROOT / "results" / data_root.name / "integrity_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1))
    print(json.dumps({k: v for k, v in result.items() if k != "inconsistent_excluding_PRM"},
                     indent=1))
    print(f"inconsistent runs excluding PRM: {len(result['inconsistent_excluding_PRM'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
