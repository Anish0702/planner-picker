"""Freeze the held-out test scenes and the distribution subset BEFORE any planner runs.

Both are chosen from scene ids and difficulty levels only (scene_levels.json), never from
run outcomes, so no evaluation choice can be tuned after seeing results:

- test split: in every (family, level) stratum, the 20% of scenes that come first when
  ordered by crc32("split_v1/<scene_id>"). Leave-one-family-out folds are just the four
  families and need no file.
- distribution subset: about `--dist-scenes` whole test scenes, allocated to strata in
  proportion to their size and picked by crc32("dist_v1/<scene_id>"). These get 12
  repeats per (problem, planner) on night 2, to check predicted time distributions. The
  inclusion probability of each stratum is recorded so results can be re-weighted.

    python scripts/12_freeze_split.py --data-root data/ml6 --out configs/split_v1.json
"""

from __future__ import annotations

import argparse
import json
import sys
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def hash_order(scene_ids: list[str], salt: str) -> list[str]:
    """A fixed pseudo-random order that anyone can recompute from the ids."""
    return sorted(scene_ids, key=lambda sid: zlib.crc32(f"{salt}/{sid}".encode()))


def strata(scene_levels: dict[str, dict]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for sid, meta in sorted(scene_levels.items()):
        groups.setdefault(f"{sid.split('-')[0]}/{meta['level']}", []).append(sid)
    return groups


def freeze(scene_levels: dict[str, dict], test_fraction: float, dist_scenes: int) -> dict:
    groups = strata(scene_levels)
    test = {key: hash_order(ids, "split_v1")[:round(test_fraction * len(ids))]
            for key, ids in groups.items()}
    n_test = sum(len(ids) for ids in test.values())
    dist, inclusion = {}, {}
    for key, ids in test.items():
        k = min(len(ids), round(dist_scenes * len(ids) / max(n_test, 1)))
        dist[key] = hash_order(ids, "dist_v1")[:k]
        inclusion[key] = round(k / len(ids), 4) if ids else 0.0
    return {
        "test_fraction": test_fraction,
        "test_scenes": sorted(sid for ids in test.values() for sid in ids),
        "test_scenes_by_stratum": {k: len(v) for k, v in test.items()},
        "dist_subset_scenes": sorted(sid for ids in dist.values() for sid in ids),
        "dist_inclusion_prob_by_stratum": inclusion,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("configs/split_v1.json"))
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--dist-scenes", type=int, default=100)
    args = parser.parse_args()
    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    out = args.out if args.out.is_absolute() else REPO_ROOT / args.out
    if out.exists():
        print(f"ERROR: {out.relative_to(REPO_ROOT)} exists; a frozen split is never rewritten.")
        return 1

    scene_levels = json.loads((data_root / "scene_levels.json").read_text())["scenes"]
    result = {
        "description": "Frozen before any planner run (see scripts/12_freeze_split.py). Test "
                       "scenes are held out from all model selection; leave-one-family-out "
                       "folds = the four families. dist_subset_scenes get 12 repeats.",
        "source": str(args.data_root),
        **freeze(scene_levels, args.test_fraction, args.dist_scenes),
    }
    out.write_text(json.dumps(result, indent=1))
    print(f"{len(result['test_scenes'])} test scenes, "
          f"{len(result['dist_subset_scenes'])} distribution-subset scenes "
          f"-> {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
