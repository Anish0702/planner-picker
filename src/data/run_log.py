"""Schema v1 for raw planner runs, and the append-only log that writes them.

One CSV row per planner run. Each worker process writes its own CSV file plus a JSONL
file of solution paths, so workers never share a file handle. Rows are flushed and
fsynced one at a time: if the machine reboots mid-run, at most the row being written
is lost, and `finished_keys` tells a restarted runner what to skip.

The path line is written *before* the CSV row. The row is the commit marker: a run
counts as done only once its row exists, and an orphan path line from a crash between
the two writes is harmless (its run_id is never referenced).
"""

from __future__ import annotations

import csv
import json
import os
import platform
import subprocess
import uuid
import zlib
from datetime import datetime, timezone
from functools import lru_cache
from importlib import metadata
from pathlib import Path

SCHEMA_VERSION = 1

# Order is part of the schema. Never reorder or rename; add columns only with a version bump.
RUN_COLUMNS = [
    "schema_version",
    "run_id",
    "problem_id",
    "scene_id",
    "planner",
    "stage",               # "main" (repeats at timeout_s) or "retry" (one run at retry_timeout_s)
    "repeat",
    "timeout_s",
    "seed",                # OMPL seed for this run; identical across planners (common random numbers)
    "solved_exact",
    "approximate",         # approximate-only solution; still a failure
    "time_s",              # getLastPlanComputationTime(); ~timeout_s when unsolved
    "path_length",         # joint-space length of the raw path; empty when unsolved
    "n_waypoints",
    "n_validity_checks",
    "validity_resolution",
    "path_file",           # "<paths jsonl relative to data root>#<run_id>"; empty when unsolved
    "n_workers",
    "machine",
    "cpu_model",
    "n_physical_cores",
    "ompl_version",
    "pybullet_version",
    "git_commit",
    "timestamp",           # UTC ISO 8601, when the row was written
    "raw_spec_json",       # full problem spec: start/goal, obstacles, seeds
]

# What makes a run unique. A restarted runner skips any key already in the log.
RunKey = tuple[str, str, int, str]   # (problem_id, planner, repeat, stage)


def run_seed(problem_id: str, repeat: int, stage: str) -> int:
    """Deterministic OMPL seed for one (problem, repeat, stage).

    Deliberately does not depend on the planner, so all five planners see the same
    seed on the same repeat. crc32 rather than Python's hash(), which changes
    between processes.
    """
    return zlib.crc32(f"{problem_id}/{stage}/{repeat}".encode()) or 1


@lru_cache(maxsize=1)
def machine_info() -> dict:
    """Hardware and software identity, logged on every row.

    Timings from different machines are not comparable, so every row has to say
    where it came from, not just which hostname.
    """
    cpu_model = platform.processor() or "unknown"
    physical = set()
    try:
        current = {}
        for line in Path("/proc/cpuinfo").read_text().splitlines() + [""]:
            if not line.strip():
                if "core id" in current:
                    physical.add((current.get("physical id"), current["core id"]))
                current = {}
                continue
            key, _, value = line.partition(":")
            current[key.strip()] = value.strip()
            if key.strip() == "model name":
                cpu_model = value.strip()
    except OSError:
        pass
    return {
        "machine": platform.node(),
        "cpu_model": cpu_model,
        "n_physical_cores": len(physical) or os.cpu_count(),
        "ompl_version": metadata.version("ompl"),
        "pybullet_version": metadata.version("pybullet"),
        "git_commit": git_commit(),
    }


def git_commit() -> str:
    """Commit hash of the code that produced the run, with -dirty if there were
    uncommitted changes. 'unknown' outside a git checkout."""
    repo = Path(__file__).resolve().parent.parent.parent
    try:
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=10, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", "src", "scripts", "configs", "robot"],
                               capture_output=True, text=True, timeout=30).stdout.strip()
        return head + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class RunLog:
    """Append-only writer for one worker process."""

    def __init__(self, data_root: str | Path, n_workers: int):
        self.data_root = Path(data_root)
        self.n_workers = n_workers
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        tag = f"{platform.node()}-{os.getpid()}-{stamp}"

        runs_dir = self.data_root / "runs"
        paths_dir = self.data_root / "paths"
        runs_dir.mkdir(parents=True, exist_ok=True)
        paths_dir.mkdir(parents=True, exist_ok=True)

        self.runs_path = runs_dir / f"runs-{tag}.csv"
        self.paths_path = paths_dir / f"paths-{tag}.jsonl"
        self._runs = open(self.runs_path, "a", newline="")
        self._paths = open(self.paths_path, "a")
        self._writer = csv.DictWriter(self._runs, fieldnames=RUN_COLUMNS)
        if self._runs.tell() == 0:
            self._writer.writeheader()
            self._sync(self._runs)

    @staticmethod
    def _sync(handle) -> None:
        handle.flush()
        os.fsync(handle.fileno())

    def write(self, *, problem_id: str, scene_id: str, stage: str, repeat: int, seed: int,
              result, raw_spec: dict) -> dict:
        """Log one SolveResult. Returns the row as written."""
        run_id = uuid.uuid4().hex
        path_file = ""
        if result.solved_exact:
            self._paths.write(json.dumps({"run_id": run_id, "path": result.path}) + "\n")
            self._sync(self._paths)
            path_file = f"{self.paths_path.relative_to(self.data_root).as_posix()}#{run_id}"

        row = {
            "schema_version": SCHEMA_VERSION,
            "run_id": run_id,
            "problem_id": problem_id,
            "scene_id": scene_id,
            "planner": result.planner,
            "stage": stage,
            "repeat": repeat,
            "timeout_s": result.timeout_s,
            "seed": seed,
            "solved_exact": int(result.solved_exact),
            "approximate": int(result.approximate),
            "time_s": f"{result.time_s:.6f}",
            "path_length": "" if result.path_length is None else f"{result.path_length:.6f}",
            "n_waypoints": len(result.path),
            "n_validity_checks": result.n_validity_checks,
            "validity_resolution": result.validity_resolution,
            "path_file": path_file,
            "n_workers": self.n_workers,
            **machine_info(),
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "raw_spec_json": json.dumps(raw_spec, separators=(",", ":")),
        }
        self._writer.writerow(row)
        self._sync(self._runs)
        return row

    def close(self) -> None:
        self._runs.close()
        self._paths.close()


def read_runs(data_root: str | Path) -> list[dict]:
    """Every complete row from every runs-*.csv under data_root/runs.

    A row cut off by a crash is dropped, so it gets re-run rather than counted. It shows
    up either as missing fields (DictReader fills them with None) or, if the cut landed
    inside the last column, as raw_spec_json that no longer parses.
    """
    rows = []
    for path in sorted((Path(data_root) / "runs").glob("runs-*.csv")):
        with open(path, newline="") as handle:
            for row in csv.DictReader(handle):
                if None in row.values() or None in row:
                    continue
                if row["schema_version"] != str(SCHEMA_VERSION):
                    continue
                try:
                    json.loads(row["raw_spec_json"])
                except json.JSONDecodeError:
                    continue
                rows.append(row)
    return rows


def finished_keys(data_root: str | Path) -> set[RunKey]:
    """Runs already in the log, for a restarted runner to skip."""
    return {(r["problem_id"], r["planner"], int(r["repeat"]), r["stage"])
            for r in read_runs(data_root)}


def load_path(data_root: str | Path, path_file: str) -> list[list[float]]:
    """Fetch one saved solution path from its path_file reference."""
    file_part, _, run_id = path_file.partition("#")
    with open(Path(data_root) / file_part) as handle:
        for line in handle:
            record = json.loads(line)
            if record["run_id"] == run_id:
                return record["path"]
    raise KeyError(path_file)
