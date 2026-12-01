"""Re-check every problem's start and goal with the exact run-time collision checker.

Night 1 of ML-6 crashed on a start that was valid at generation but in collision when
the runner checked it. So before (re)running, every endpoint is checked in a fresh
worker-style world (robot + floor + scene from its JSON, as in batch._init_worker),
each one three times from a different previous joint state: the home pose, the other
endpoint, and a random config. A configuration right at contact distance can give a
different verdict depending on the state before it, so an endpoint only counts as valid
if all three checks agree that it is free.

Problems that fail go to <data-root>/invalid_problems.json with the reason; 06 skips them.

    python scripts/13_check_endpoints.py --data-root data/ml6 --workers 7
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.problems import load_problems  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"
_world: dict = {}


def _init(data_root: str) -> None:
    import pybullet as p

    from src.sim.robot import load_robot
    from src.sim.scene import add_floor

    client = p.connect(p.DIRECT)
    robot = load_robot(client, URDF)
    add_floor(client, robot)
    _world.update(client=client, robot=robot, data_root=Path(data_root))


def endpoint_verdicts(robot, q, other_q, rng) -> list[bool]:
    """Validity of q checked after three different previous states."""
    from src.sim.robot import is_valid, set_config

    verdicts = []
    for before in ([0.0] * robot.dof, other_q, rng.uniform(robot.lower, robot.upper)):
        set_config(robot, before)
        verdicts.append(is_valid(robot, q))
    return verdicts


def classify(verdicts: list[bool]) -> str | None:
    """None if always free; 'collision' if never free; 'flicker' if it depends."""
    if all(verdicts):
        return None
    return "collision" if not any(verdicts) else "flicker"


def check_scene_problems(job: tuple[str, list[dict]]) -> list[dict]:
    from src.sim.scene import Scene, build_scene, clear_scene

    scene_id, problems = job
    robot = _world["robot"]
    bodies = build_scene(_world["client"],
                         Scene.load(_world["data_root"] / "scenes" / f"{scene_id}.json"))
    bad = []
    for pr in problems:
        rng = np.random.default_rng(pr["seed"])
        for name, q, other in (("start", pr["start_q"], pr["goal_q"]),
                               ("goal", pr["goal_q"], pr["start_q"])):
            verdicts = endpoint_verdicts(robot, q, other, rng)
            reason = classify(verdicts)
            if reason:
                bad.append({"problem_id": pr["problem_id"], "endpoint": name, "reason": reason,
                            "verdicts": verdicts, "generation_mode": pr["generation_mode"]})
    clear_scene(_world["client"], bodies)
    return bad


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=7)
    args = parser.parse_args()
    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    out = data_root / "invalid_problems.json"
    if out.exists():
        print(f"ERROR: {out} exists; it is written once.")
        return 1

    by_scene: dict[str, list[dict]] = {}
    for pr in load_problems(data_root / "problems" / "problems.parquet"):
        by_scene.setdefault(pr["scene_id"], []).append(pr)
    with get_context("spawn").Pool(args.workers, _init, (str(data_root),)) as pool:
        bad = [b for chunk in pool.imap_unordered(check_scene_problems, sorted(by_scene.items()))
               for b in chunk]

    invalid: dict[str, list[dict]] = {}
    for b in bad:
        invalid.setdefault(b.pop("problem_id"), []).append(b)
    n = sum(len(v) for v in by_scene.values())
    summary = {
        "checked_problems": n,
        "invalid_problems": len(invalid),
        "by_reason": dict(Counter(e["reason"] for v in invalid.values() for e in v)),
        "by_endpoint": dict(Counter(e["endpoint"] for v in invalid.values() for e in v)),
        "by_generation_mode": dict(Counter(v[0]["generation_mode"] for v in invalid.values())),
    }
    out.write_text(json.dumps({"summary": summary, "problems": invalid}, indent=1))
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
