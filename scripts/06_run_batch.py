"""Run all planners on all problems in a data root. Safe to stop and restart.

    python scripts/06_run_batch.py --data-root data/pilot
    python scripts/06_run_batch.py --data-root data/pilot          # again: resumes

Commit before a real run: every row records the git commit, with -dirty if src/,
scripts/ or configs/ had uncommitted changes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import DEFAULT_CONFIG, load_config  # noqa: E402
from src.data.problems import load_problems  # noqa: E402
from src.data.run_log import machine_info  # noqa: E402
from src.planning.batch import run_batch  # noqa: E402

URDF = REPO_ROOT / "robot" / "mycobot_280_pi.urdf"


def pin_config(data_root: Path, config_path: Path) -> bool:
    """Remember which config a data root was started with; refuse to resume with another.

    Repeats, timeouts and the "all main runs failed -> retry" rule all come from the
    config, so mixing two configs in one root would silently corrupt the labels.
    """
    pin = data_root / "run_config.json"
    name = config_path.name
    if pin.exists():
        pinned = json.loads(pin.read_text())["config"]
        if pinned != name:
            print(f"ERROR: {data_root.name} was started with {pinned}, not {name}")
            return False
        return True
    pin.parent.mkdir(parents=True, exist_ok=True)
    pin.write_text(json.dumps({"config": name, "content": json.loads(config_path.read_text())},
                              indent=1))
    return True


def drop_invalid(problems: list[dict], data_root: Path) -> tuple[list[dict], int]:
    """Leave out problems that scripts/13_check_endpoints.py found invalid."""
    path = data_root / "invalid_problems.json"
    if not path.exists():
        return problems, 0
    bad = set(json.loads(path.read_text())["problems"])
    kept = [pr for pr in problems if pr["problem_id"] not in bad]
    return kept, len(problems) - len(kept)


def stamp_provenance(data_root: Path, config_path: Path, info: dict, workers: int,
                     args: argparse.Namespace, event: str, excluded: int = 0) -> None:
    """Append one line per runner start/end to <data-root>/PROVENANCE.jsonl.

    With the config's sha256 and the git commit on every session, anyone can check
    that a frozen dataset was produced by one config and one version of the code,
    even when it was run over several nights.
    """
    line = {"event": event, "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "config": config_path.name,
            "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
            "git_commit": info["git_commit"], "machine": info["machine"],
            "n_workers": workers, "limit": args.limit, "retry": not args.no_retry,
            "excluded_invalid": excluded}
    with open(data_root / "PROVENANCE.jsonl", "a") as f:
        f.write(json.dumps(line) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=None,
                        help="default and maximum: physical cores - 1")
    parser.add_argument("--limit", type=int, default=None, help="only the first N problems")
    parser.add_argument("--no-retry", action="store_true")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                        help="generation config (default configs/generation_v1.json)")
    args = parser.parse_args()

    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    if not pin_config(data_root, config_path):
        return 1
    config = load_config(config_path)
    info = machine_info()

    # Physical cores - 1: one core stays free for the OS, so it does not steal time
    # from planner runs and inflate their timings.
    max_workers = max(1, info["n_physical_cores"] - 1)
    workers = args.workers or max_workers
    if workers > max_workers:
        print(f"ERROR: {workers} workers > physical cores - 1 = {max_workers}")
        return 1

    print(f"{info['machine']} | {info['cpu_model']} | {info['n_physical_cores']} physical "
          f"cores | ompl {info['ompl_version']} | commit {info['git_commit']}")
    if info["git_commit"].endswith("-dirty"):
        print("WARNING: uncommitted changes in src/, scripts/ or configs/")

    problems = load_problems(data_root / "problems" / "problems.parquet")
    problems, excluded = drop_invalid(problems, data_root)
    if excluded:
        print(f"skipping {excluded} problems listed in invalid_problems.json")
    if args.limit:
        problems = problems[: args.limit]
    stamp_provenance(data_root, config_path, info, workers, args, "start", excluded)
    run_batch(problems, data_root, URDF, workers, config, retry=not args.no_retry)
    stamp_provenance(data_root, config_path, info, workers, args, "end", excluded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
