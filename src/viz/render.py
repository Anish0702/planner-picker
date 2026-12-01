"""Turn a logged run into frames: camera, gripper trail, start/goal markers, caption.

Motion in the videos is NOT planning time. Every path is played at the same joint
speed so planners can be compared by eye; the caption carries the planning time.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import mujoco
import numpy as np

from src.viz.mujoco_world import build_world, densify, flange_trace, set_config

FPS = 30
JOINT_SPEED = 1.0          # rad/s for the fastest-moving joint during playback
HOLD_START_S = 0.6
HOLD_END_S = 1.2
TRAIL_RGBA = [0.165, 0.471, 0.839, 1.0]      # #2a78d6
START_RGBA = [0.45, 0.45, 0.45, 0.55]
GOAL_RGBA = [0.106, 0.686, 0.478, 0.65]      # #1baf7a


@dataclass
class Caption:
    title: str          # e.g. "RRTConnect"
    lines: list[str]    # e.g. ["solved in 18.2 ms", "path 7.23 rad"]


def scene_camera(scene, azimuth: float | None = None) -> mujoco.MjvCamera:
    """Look at the arm from 60 degrees round from where the obstacles are, so the arm
    does not hide the clutter and the clutter does not hide the arm."""
    cam = mujoco.MjvCamera()
    cam.lookat[:] = [0.0, 0.0, 0.13]
    cam.distance = 0.82
    cam.elevation = -24
    if azimuth is None:
        azimuth = 135.0
        if scene is not None and scene.objects:
            xy = np.mean([b.position[:2] for b in scene.objects], axis=0)
            azimuth = math.degrees(math.atan2(xy[1], xy[0])) + 60
    cam.azimuth = azimuth
    return cam


def _add_sphere(scn: mujoco.MjvScene, pos, radius: float, rgba) -> None:
    if scn.ngeom >= scn.maxgeom:
        return
    mujoco.mjv_initGeom(scn.geoms[scn.ngeom], mujoco.mjtGeom.mjGEOM_SPHERE,
                        [radius, 0, 0], np.asarray(pos, dtype=float),
                        np.eye(3).flatten(), np.asarray(rgba, dtype=np.float32))
    scn.ngeom += 1


def decorate(scn: mujoco.MjvScene, start, goal, current=None) -> None:
    """Start and goal markers, plus a bead on the gripper. Only three extra objects:
    under WSL each one costs ~2.8 ms per frame. The path itself is a tube mesh
    built into the model (see mujoco_world.tube_mesh)."""
    _add_sphere(scn, start, 0.012, START_RGBA)
    _add_sphere(scn, goal, 0.012, GOAL_RGBA)
    if current is not None:
        _add_sphere(scn, current, 0.006, TRAIL_RGBA)


def world_with_trail(scene, path: list[list[float]], alpha: float):
    """The scene plus this path's flange trace as a tube. Returns (model, trace)."""
    trace = flange_trace(build_world(scene), densify(path, 0.01))
    rgba = (*TRAIL_RGBA[:3], alpha)
    return build_world(scene, trail=trace[:: max(1, len(trace) // 300)], trail_rgba=rgba), trace


def overlay(frame: np.ndarray, caption: Caption) -> np.ndarray:
    """Draw the caption in the top-left corner with Pillow (MuJoCo's own text overlay
    is not available in offscreen rendering)."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont

    img = Image.fromarray(frame)
    draw = ImageDraw.Draw(img, "RGBA")
    height = img.height
    big = ImageFont.truetype(font_manager.findfont("DejaVu Sans"), max(14, height // 22))
    small = ImageFont.truetype(font_manager.findfont("DejaVu Sans"), max(11, height // 34))
    pad = height // 40
    lines = [(caption.title, big)] + [(text, small) for text in caption.lines]
    widths = [draw.textbbox((0, 0), text, font=font)[2] for text, font in lines]
    heights = [draw.textbbox((0, 0), text, font=font)[3] + pad // 2 for text, font in lines]
    draw.rounded_rectangle([pad, pad, pad * 3 + max(widths), pad * 2 + sum(heights)],
                           radius=pad // 2, fill=(255, 255, 255, 210))
    y = pad * 1.5
    for (text, font), h in zip(lines, heights):
        draw.text((pad * 2, y), text, font=font, fill=(11, 11, 11, 255))
        y += h
    return np.asarray(img)


def render_path(scene, path: list[list[float]], caption: Caption,
                camera: mujoco.MjvCamera, width: int, height: int) -> list[np.ndarray]:
    """All frames of one run, at constant joint speed, with holds at both ends.
    The whole planned path is visible from the first frame; the arm then follows it."""
    model, trace = world_with_trail(scene, path, alpha=0.45)
    dense = densify(path, JOINT_SPEED / FPS)
    data = mujoco.MjData(model)
    flange = model.body("joint6_flange").id
    renderer = mujoco.Renderer(model, height, width)
    frames = []
    schedule = ([0] * int(HOLD_START_S * FPS) + list(range(len(dense)))
                + [len(dense) - 1] * int(HOLD_END_S * FPS))
    try:
        for k in schedule:
            set_config(model, data, dense[k])
            renderer.update_scene(data, camera)
            decorate(renderer.scene, trace[0], trace[-1], data.xpos[flange])
            frames.append(overlay(renderer.render(), caption))
    finally:
        renderer.close()
    return frames


def render_still(scene, path, caption, camera, width, height) -> np.ndarray:
    """One frame at the goal with the whole path as a solid tube: the paper figure."""
    model, trace = world_with_trail(scene, path, alpha=1.0)
    data = mujoco.MjData(model)
    set_config(model, data, path[-1])
    renderer = mujoco.Renderer(model, height, width)
    try:
        renderer.update_scene(data, camera)
        decorate(renderer.scene, trace[0], trace[-1])
        return overlay(renderer.render(), caption)
    finally:
        renderer.close()


def info_card(width: int, height: int, title: str, lines: list[str]) -> np.ndarray:
    """A plain text tile for the spare cell of a comparison grid."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (width, height), (252, 252, 251))
    draw = ImageDraw.Draw(img)
    font_path = font_manager.findfont("DejaVu Sans")
    big = ImageFont.truetype(font_path, height // 18)
    small = ImageFont.truetype(font_path, height // 28)
    y = height // 10
    draw.text((width // 12, y), title, font=big, fill=(11, 11, 11))
    y += height // 7
    for line in lines:
        draw.text((width // 12, y), line, font=small, fill=(82, 81, 78))
        y += height // 14
    return np.asarray(img)


def tile(clips: list[list[np.ndarray]], columns: int) -> list[np.ndarray]:
    """Play several clips side by side; shorter clips hold their last frame."""
    length = max(len(c) for c in clips)
    h, w, _ = clips[0][0].shape
    rows = math.ceil(len(clips) / columns)
    out = []
    for i in range(length):
        canvas = np.full((rows * h, columns * w, 3), 252, dtype=np.uint8)
        for j, clip in enumerate(clips):
            r, c = divmod(j, columns)
            canvas[r * h:(r + 1) * h, c * w:(c + 1) * w] = clip[min(i, len(clip) - 1)]
        out.append(canvas)
    return out


def write_video(frames: list[np.ndarray], path: Path) -> None:
    import imageio

    path.parent.mkdir(parents=True, exist_ok=True)
    # yuv420p + even dimensions: plays in PowerPoint, Google Slides and browsers.
    with imageio.get_writer(path, fps=FPS, codec="libx264", quality=8,
                            macro_block_size=2, ffmpeg_params=["-pix_fmt", "yuv420p"]) as writer:
        for frame in frames:
            writer.append_data(frame)
