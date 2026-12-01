"""Run every (problem, planner, repeat) in a data root, in parallel, resumably.

Design for long unattended runs (laptop overnight, college desktop for days):

- One PyBullet client, robot, floor and RunLog per worker process. Nothing is shared.
- Work is handed out one problem at a time, so a worker builds each scene once and
  runs all of that problem's planner runs back to back.
- Resume = skip. Before starting, every key already in data_root/runs is removed from
  the task list, so the runner can be killed or the machine rebooted at any point and
  simply started again with the same command.
- Retry stage: once a problem's main runs are all in and none solved it, each planner
  gets one run at retry_timeout_s. Derived from the logs, so it also resumes cleanly.
- Workers are replaced every MAX_PROBLEMS_PER_WORKER problems. The ompl wheel reports
  nanobind leaks at exit; recycling caps any slow growth, and each worker reports its
  peak memory so the growth can be measured.
"""

from __future__ import annotations

import multiprocessing as mp
import random
import resource
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

from src.config import GenerationConfig
from src.data.run_log import RunLog, finished_keys, read_runs, run_seed

MAX_PROBLEMS_PER_WORKER = 50


@dataclass(frozen=True)
class Task:
    planner: str
    repeat: int
    stage: str          # "main" or "retry"
    timeout_s: float


def planner_order(problem_id: str, planners: tuple[str, ...]) -> list[str]:
    """Rotate the planner order per problem, so no planner is always run first
    (or always right after a scene rebuild) across the dataset."""
    shift = zlib.crc32(problem_id.encode()) % len(planners)
    return list(planners[shift:] + planners[:shift])


def main_tasks(problem_id: str, config: GenerationConfig, done: set) -> list[Task]:
    """Repeat-major: every planner once, then every planner again. Spreads any drift
    in machine speed evenly over the planners instead of over the repeats."""
    tasks = []
    for repeat in range(config.repeats):
        for planner in planner_order(problem_id, config.planners):
            if (problem_id, planner, repeat, "main") not in done:
                tasks.append(Task(planner, repeat, "main", config.timeout_s))
    return tasks


def problems_needing_retry(rows: list[dict], config: GenerationConfig) -> set[str]:
    """Problems whose main runs are all logged and not one of them solved it."""
    expected = len(config.planners) * config.repeats
    count: dict[str, int] = {}
    solved: set[str] = set()
    for row in rows:
        if row["stage"] != "main":
            continue
        count[row["problem_id"]] = count.get(row["problem_id"], 0) + 1
        if str(row["solved_exact"]) == "1":   # CSV rows hold "1", in-memory rows may hold 1
            solved.add(row["problem_id"])
    return {pid for pid, n in count.items() if n >= expected and pid not in solved}


def retry_tasks(problem_id: str, config: GenerationConfig, done: set) -> list[Task]:
    return [Task(planner, 0, "retry", config.retry_timeout_s)
            for planner in planner_order(problem_id, config.planners)
            if (problem_id, planner, 0, "retry") not in done]


# ---------------------------------------------------------------- worker side
# Module-level state, one copy per worker process (set up by _init_worker).

_worker: dict = {}


def _init_worker(data_root: str, urdf: str, n_workers: int, resolution: float) -> None:
    from src.planning.ompl_runner import quiet_ompl

    quiet_ompl()
    _worker.update(data_root=Path(data_root), urdf=urdf, resolution=resolution,
                   log=RunLog(data_root, n_workers), scenes_built=0)
    _new_world()


def _new_world() -> None:
    """A fresh PyBullet client with the robot and floor; any previous one is dropped."""
    import pybullet as p

    from src.sim.robot import load_robot
    from src.sim.scene import add_floor

    if "client" in _worker:
        p.disconnect(_worker["client"])
    client = p.connect(p.DIRECT)
    robot = load_robot(client, _worker["urdf"])
    add_floor(client, robot)
    _worker.update(client=client, robot=robot, scene=None, bodies=[])


def _use_scene(scene_id: str):
    """Build the problem's scene unless this worker already has it built."""
    from src.sim.scene import Scene, build_scene, clear_scene

    if _worker["scene"] is None or _worker["scene"].scene_id != scene_id:
        clear_scene(_worker["client"], _worker["bodies"])
        scene = Scene.load(_worker["data_root"] / "scenes" / f"{scene_id}.json")
        _worker["bodies"] = build_scene(_worker["client"], scene)
        _worker["scene"] = scene
        _worker["scenes_built"] += 1
    return _worker["scene"]


def _diagnose(problem: dict) -> dict:
    """What the start and goal touch in this worker's world, for the errors log."""
    import pybullet as p

    from src.sim.robot import set_config

    robot, client = _worker["robot"], _worker["client"]
    out = {"n_bodies": p.getNumBodies(physicsClientId=client),
           "scene_bodies": len(_worker["bodies"]), "scenes_built": _worker["scenes_built"]}
    for name in ("start_q", "goal_q"):
        set_config(robot, problem[name])
        p.performCollisionDetection(physicsClientId=client)
        out[name] = [{"body_b": c[2], "link_a": c[3], "link_b": c[4], "distance": c[8]}
                     for c in p.getContactPoints(bodyA=robot.body_id, physicsClientId=client)]
    return out


def _log_error(problem: dict, task: "Task | None", error: Exception, recovered: bool,
               diagnosis: dict | None) -> None:
    """One JSON line per error in <data-root>/errors.jsonl, flushed and fsynced."""
    import json
    import os

    line = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "pid": os.getpid(),
            "problem_id": problem["problem_id"], "task": task and task.__dict__,
            "error": repr(error), "recovered": recovered, "diagnosis": diagnosis}
    with open(_worker["data_root"] / "errors.jsonl", "a") as f:
        f.write(json.dumps(line) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _solve_task(problem: dict, task: Task, seed: int):
    """One planner run. If the endpoint check fails (night 1 of ML-6 crashed on a start
    that was valid in a fresh world), record what it touched, rebuild this worker's
    PyBullet world from scratch and try once more. Returns None if it still fails."""
    from src.planning.ompl_runner import solve

    def attempt():
        _use_scene(problem["scene_id"])
        return solve(_worker["robot"], problem["start_q"], problem["goal_q"], task.planner,
                     task.timeout_s, _worker["resolution"], seed=seed)

    try:
        return attempt()
    except ValueError as error:
        diagnosis = _diagnose(problem)
        _new_world()
        try:
            result = attempt()
        except ValueError as again:
            _log_error(problem, task, again, recovered=False, diagnosis=diagnosis)
            return None
        _log_error(problem, task, error, recovered=True, diagnosis=diagnosis)
        return result


def _run_problem(job: tuple[dict, list[Task]]) -> dict:
    """All of one problem's runs. Never raises: an error is logged and the problem is
    skipped, because one bad problem must not kill the pool and a whole night's run."""
    problem, tasks = job
    started = time.perf_counter()
    n_solved = n_runs = 0
    try:
        scene = _use_scene(problem["scene_id"])
        raw_spec = {**problem, "scene": scene.to_dict()}
        for task in tasks:
            seed = run_seed(problem["problem_id"], task.repeat, task.stage)
            result = _solve_task(problem, task, seed)
            if result is None:
                break                       # endpoint invalid even in a fresh world
            _worker["log"].write(problem_id=problem["problem_id"], scene_id=scene.scene_id,
                                 stage=task.stage, repeat=task.repeat, seed=seed,
                                 result=result, raw_spec=raw_spec)
            n_solved += result.solved_exact
            n_runs += 1
    except Exception as error:              # noqa: BLE001 - logged, never silently dropped
        _log_error(problem, None, error, recovered=False, diagnosis=None)
        _new_world()
    return {"problem_id": problem["problem_id"], "runs": n_runs, "solved": n_solved,
            "error": n_runs < len(tasks), "seconds": time.perf_counter() - started,
            "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024}


# ---------------------------------------------------------------- driver side


def run_stage(jobs: list[tuple[dict, list[Task]]], data_root: Path, urdf: Path,
              n_workers: int, config: GenerationConfig, label: str) -> None:
    if not jobs:
        print(f"[{label}] nothing to do")
        return
    total_runs = sum(len(tasks) for _, tasks in jobs)
    print(f"[{label}] {len(jobs)} problems, {total_runs} runs, {n_workers} workers")

    every = max(1, len(jobs) // 50)
    started = time.perf_counter()
    done_problems = done_runs = solved_runs = errors = 0
    peak_rss = 0.0
    # spawn, not fork: each worker starts a clean interpreter, so no PyBullet or OMPL
    # state from the parent can leak into it.
    ctx = mp.get_context("spawn")
    with ctx.Pool(n_workers, initializer=_init_worker,
                  initargs=(str(data_root), str(urdf), n_workers, config.validity_resolution),
                  maxtasksperchild=MAX_PROBLEMS_PER_WORKER) as pool:
        for out in pool.imap_unordered(_run_problem, jobs):
            done_problems += 1
            done_runs += out["runs"]
            solved_runs += out["solved"]
            peak_rss = max(peak_rss, out["peak_rss_mb"])
            errors += out["error"]
            if done_problems % every == 0 or done_problems == len(jobs):
                elapsed = time.perf_counter() - started
                eta = elapsed / done_runs * (total_runs - done_runs)
                print(f"[{label}] {done_problems}/{len(jobs)} problems  "
                      f"{done_runs}/{total_runs} runs  {solved_runs} solved  "
                      f"elapsed {elapsed / 60:.1f} min  eta {eta / 60:.1f} min  "
                      f"worker peak {peak_rss:.0f} MB"
                      + (f"  {errors} problems with errors, see errors.jsonl" if errors else ""),
                      flush=True)


def run_batch(problems: list[dict], data_root: Path, urdf: Path, n_workers: int,
              config: GenerationConfig, retry: bool = True, shuffle_seed: int = 0) -> None:
    # A fixed shuffle, so problems from one scene or family are not all run in the
    # same stretch of time (thermal throttling, background load).
    problems = list(problems)
    random.Random(shuffle_seed).shuffle(problems)

    done = finished_keys(data_root)
    jobs = [(prob, tasks) for prob in problems
            if (tasks := main_tasks(prob["problem_id"], config, done))]
    run_stage(jobs, data_root, urdf, n_workers, config, "main")

    if retry:
        need = problems_needing_retry(read_runs(data_root), config)
        done = finished_keys(data_root)
        jobs = [(prob, tasks) for prob in problems if prob["problem_id"] in need
                if (tasks := retry_tasks(prob["problem_id"], config, done))]
        run_stage(jobs, data_root, urdf, n_workers, config, "retry")
