"""Watch or record logged planner runs in MuJoCo. Reads the logs only, never writes data.

Pick a run by problem (+ planner, repeat, stage) or by run_id, then one mode:

  # interactive window (rotate with mouse); loops the path
  python scripts/08_replay.py --data-root data/pilot --problem-id shelf-00002-p003 --view

  # MP4 of one planner's run (default: results/videos/<problem>_<planner>.mp4)
  python scripts/08_replay.py --data-root data/pilot --problem-id shelf-00002-p003 --planner BITstar --record

  # all five planners on one problem, tiled, for slides
  python scripts/08_replay.py --data-root data/pilot --problem-id shelf-00002-p003 --compare

  # one high-resolution PNG with the full gripper trail, for the paper
  python scripts/08_replay.py --data-root data/pilot --problem-id shelf-00002-p003 --still

Every replay also re-checks the path in MuJoCo and prints the closest contact.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.run_log import load_path, read_runs  # noqa: E402
from src.sim.scene import Scene  # noqa: E402
from src.viz.mujoco_world import build_world, recheck_path, set_config  # noqa: E402
from src.viz.render import (  # noqa: E402
    Caption, info_card, render_path, render_still, scene_camera, tile, write_video,
)

PLANNERS = ["RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"]
VIDEO_DIR = REPO_ROOT / "results" / "videos"


def find_run(rows, args, planner):
    if args.run_id:
        return next(r for r in rows if r["run_id"] == args.run_id)
    matches = [r for r in rows if r["problem_id"] == args.problem_id and r["planner"] == planner
               and r["stage"] == args.stage and int(r["repeat"]) == args.repeat]
    if not matches:
        raise SystemExit(f"no {args.stage} run r{args.repeat} of {planner} on {args.problem_id}")
    return matches[0]


def run_path_and_caption(data_root: Path, row: dict) -> tuple[list[list[float]], Caption]:
    """The path to show, and the text that goes with it. Unsolved runs show the start
    configuration and say so."""
    spec = __import__("json").loads(row["raw_spec_json"])
    caption_lines = [f"{row['problem_id']}  ·  {row['stage']} r{row['repeat']}"]
    if row["solved_exact"] == "1":
        path = load_path(data_root, row["path_file"])
        caption_lines.insert(0, f"solved in {float(row['time_s']) * 1000:.1f} ms  ·  "
                                f"path {float(row['path_length']):.2f} rad")
    else:
        path = [spec["start_q"], spec["start_q"]]
        caption_lines.insert(0, f"not solved in {float(row['timeout_s']):g} s")
    return path, Caption(row["planner"], caption_lines)


def report_recheck(model, path, label: str) -> float:
    """Print and return the closest contact along the path in MuJoCo (inf = none)."""
    worst = recheck_path(model, path)
    verdict = "no contact" if worst == float("inf") else f"closest contact {worst * 1000:+.2f} mm"
    print(f"\n  MuJoCo re-check [{label}]: {verdict}", flush=True)
    return worst


def view(model, path) -> None:
    """Interactive window. Loops the path until the window is closed."""
    import mujoco
    import mujoco.viewer

    from src.viz.mujoco_world import densify
    from src.viz.render import FPS, JOINT_SPEED

    data = mujoco.MjData(model)
    dense = densify(path, JOINT_SPEED / FPS)
    with mujoco.viewer.launch_passive(model, data) as viewer:
        while viewer.is_running():
            for q in list(dense) + [dense[-1]] * FPS:
                if not viewer.is_running():
                    break
                set_config(model, data, q)
                viewer.sync()
                time.sleep(1 / FPS)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--problem-id")
    parser.add_argument("--run-id")
    parser.add_argument("--planner", default="RRTConnect", choices=PLANNERS)
    parser.add_argument("--repeat", type=int, default=0)
    parser.add_argument("--stage", default="main", choices=["main", "retry"])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--view", action="store_true")
    mode.add_argument("--record", action="store_true")
    mode.add_argument("--compare", action="store_true")
    mode.add_argument("--still", action="store_true")
    parser.add_argument("--azimuth", type=float, help="camera angle override (degrees)")
    parser.add_argument("--out", type=Path, help="output file (default under results/videos)")
    args = parser.parse_args()
    if not (args.problem_id or args.run_id):
        parser.error("give --problem-id or --run-id")

    data_root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    rows = read_runs(data_root)
    first = find_run(rows, args, args.planner)
    scene = Scene.load(data_root / "scenes" / f"{first['scene_id']}.json")
    model = build_world(scene)
    camera = scene_camera(scene, args.azimuth)
    stem = first["problem_id"]

    if args.compare:
        clips, times, contacts = [], {}, []
        for planner in PLANNERS:
            row = find_run(rows, args, planner)
            path, caption = run_path_and_caption(data_root, row)
            contacts.append(report_recheck(model, path, planner))
            clips.append(render_path(scene, path, caption, camera, 640, 480))
            if row["solved_exact"] == "1":
                times[planner] = float(row["time_s"]) * 1000
        fastest, slowest = min(times, key=times.get), max(times, key=times.get)
        clean = all(c == float("inf") for c in contacts)
        card = info_card(640, 480, stem, [
            f"{scene.family} scene  ·  {args.stage} r{args.repeat}",
            f"fastest: {fastest}  {times[fastest]:.1f} ms",
            f"slowest: {slowest}  {times[slowest]:.1f} ms",
            "playback at equal joint speed (1 rad/s);",
            "captions give planning time",
            "MuJoCo re-check: " + ("no contact on any path" if clean else "see console"),
        ])
        clips.append([card])
        out = args.out or VIDEO_DIR / f"{stem}_compare.mp4"
        write_video(tile(clips, columns=3), out)
        print(f"wrote {out}")
        return 0

    path, caption = run_path_and_caption(data_root, first)
    report_recheck(model, path, first["planner"])
    if args.view:
        view(model, path)
    elif args.record:
        out = args.out or VIDEO_DIR / f"{stem}_{first['planner']}.mp4"
        write_video(render_path(scene, path, caption, camera, 1280, 720), out)
        print(f"wrote {out}")
    elif args.still:
        import imageio

        out = args.out or VIDEO_DIR / f"{stem}_{first['planner']}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        imageio.imwrite(out, render_still(scene, path, caption, camera, 1920, 1080))
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
