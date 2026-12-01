"""Copy a stratified subset of an existing data root's problems into a new data root.

Used to re-time the same problems under different conditions (e.g. a quiet machine),
so the comparison is like for like. Takes the first `--scenes-per-level` scenes of each
(family, difficulty level) and the first `--problems-per-scene` problems in each.
Scene JSONs are copied, never moved; the source data root is only read.

    python scripts/09_subset_problems.py --source data/pilot_v2 --dest data/pilot_v2_quiet \
        --scenes-per-level 2 --problems-per-scene 4
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.problems import load_problems, save_problems  # noqa: E402


def pick_scenes(scene_levels: dict, per_level: int) -> list[str]:
    """First `per_level` scene ids (sorted) for each (family, level) pair."""
    groups: dict[tuple[str, str], list[str]] = {}
    for scene_id in sorted(scene_levels):
        key = (scene_id.split("-")[0], scene_levels[scene_id]["level"])
        groups.setdefault(key, []).append(scene_id)
    return [sid for ids in groups.values() for sid in ids[:per_level]]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--scenes-per-level", type=int, default=2)
    parser.add_argument("--problems-per-scene", type=int, default=4)
    args = parser.parse_args()
    source, dest = (REPO_ROOT / d if not d.is_absolute() else d for d in (args.source, args.dest))

    if (dest / "problems" / "problems.parquet").exists():
        print(f"ERROR: {dest} already has problems; pick a new --dest.")
        return 1
    meta = json.loads((source / "scene_levels.json").read_text())
    scenes = pick_scenes(meta["scenes"], args.scenes_per_level)

    (dest / "scenes").mkdir(parents=True, exist_ok=True)
    for sid in scenes:
        shutil.copy2(source / "scenes" / f"{sid}.json", dest / "scenes" / f"{sid}.json")
    problems = [pr for pr in load_problems(source / "problems" / "problems.parquet")
                if pr["scene_id"] in scenes
                and int(pr["problem_id"].rsplit("-p", 1)[1]) < args.problems_per_scene]
    save_problems(problems, dest / "problems" / "problems.parquet")
    meta["scenes"] = {sid: meta["scenes"][sid] for sid in scenes}
    meta["subset_of"] = str(source.relative_to(REPO_ROOT))
    (dest / "scene_levels.json").write_text(json.dumps(meta, indent=1))
    print(f"copied {len(scenes)} scenes, {len(problems)} problems to {dest.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
