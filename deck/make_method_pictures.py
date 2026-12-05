"""Pictures for the submission deck's method slides, written to deck/assets/.

Run from the repo root:  python deck/make_method_pictures.py
Inputs: replay stills in results/videos and docs/report/figures, a poster frame of the
5-planner comparison video (deck/assets/compare_poster.png, grabbed with ffmpeg at 3 s),
and the counts in docs/report/numbers.tex.
"""
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Wedge, Circle, FancyArrowPatch, FancyBboxPatch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deck" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
NUM = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}",
                      (ROOT / "docs/report/numbers.tex").read_text(encoding="utf8")))

NAVY, BLUE, LIGHT, GREY, INK = "#C55A11", "#ED7D31", "#FBE5D6", "#A6A6A6", "#262626"   # orange theme
plt.rcParams.update({"font.family": "Calibri", "font.size": 14})


def crop(path, box):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    return im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))


# 1. Workcells: shelf, bin, fixture stills side by side.
stills = [ROOT / "docs/report/figures/shelf-00005-p007_BITstar.png",
          ROOT / "results/videos/bin-00002-p002_RRTConnect.png",
          ROOT / "results/videos/fixture-00001-p002_RRTConnect.png"]
tiles = [crop(p, (0.25, 0.2, 0.8, 0.95)).resize((660, 600)) for p in stills]
row = Image.new("RGB", (660 * 3 + 20, 600), "white")
for i, t in enumerate(tiles):
    row.paste(t, (i * 670, 0))
row.save(OUT / "step1_workcells.png")

# 2. Five planners on one problem: top row of the comparison video frame.
crop(OUT / "compare_poster.png", (0, 0, 1, 0.5)).save(OUT / "step2_planners.png")

# 3. Label: 17 of every 100 moves were never solved.
share = round(float(NUM["UnsolvedPct"]))
fig, ax = plt.subplots(figsize=(6, 3))
for k in range(100):
    r, c = divmod(k, 20)
    ax.add_patch(Circle((c, -r), 0.36, color=NAVY if k < share else LIGHT))
ax.set_xlim(-0.6, 19.6); ax.set_ylim(-4.6, 0.6); ax.set_aspect("equal"); ax.axis("off")
fig.savefig(OUT / "step3_label.png", dpi=150, bbox_inches="tight", facecolor="white")
plt.close(fig)


# 4. Base-sweep test, seen from above.
def sweep_picture(path, size, card=False):
    fig, ax = plt.subplots(figsize=size)
    ax.add_patch(Circle((0, 0), 1.0, fill=False, ls="--", color=GREY, lw=1.5))
    ax.add_patch(Wedge((0, 0), 1.0, 20, 160, width=0.32, color=LIGHT))   # swept arc
    ax.add_patch(Rectangle((-0.22, -0.16), 0.44, 0.32, color=GREY))        # base plate
    ax.add_patch(Rectangle((-0.18, 0.95), 0.36, 0.3, color=NAVY))         # box in the way
    for ang, lab in [(20, "start"), (160, "goal")]:
        import math
        x, y = 0.84 * math.cos(math.radians(ang)), 0.84 * math.sin(math.radians(ang))
        ax.add_patch(Circle((x, y), 0.07, color=BLUE))
        ax.text(x + (0.16 if ang < 90 else -0.16), y - 0.2, lab, ha="left" if ang < 90 else "right",
                color=INK, fontsize=13)
    ax.add_patch(FancyArrowPatch((0.75, 0.38), (-0.75, 0.38), connectionstyle="arc3,rad=0.45",
                                 arrowstyle="-|>", mutation_scale=16, color=BLUE, lw=2))
    ax.text(0, 1.33, "box blocks the turn", ha="center", color=NAVY, fontsize=13, weight="bold")
    if not card:
        ax.text(0, -0.42, "arm base (top view)", ha="center", color=INK, fontsize=12)
    ax.set_xlim(-1.5, 1.5); ax.set_ylim(-0.3 if card else -1.1, 1.5); ax.set_aspect("equal"); ax.axis("off")
    if card:
        for tx in ax.texts:
            tx.set_fontsize(17)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


sweep_picture(OUT / "sweep_large.png", (4.2, 3.2))
sweep_picture(OUT / "step4_sweep.png", (4.2, 3.2), card=True)

# 5. Models: a small decision tree (an illustration, not the trained model).
# Axes are in inches (1 unit = 1 in), so box sizes and font sizes agree.
fig, ax = plt.subplots(figsize=(7, 2.6))
nodes = [((3.5, 2.2), "turn blocked?", False), ((1.9, 1.25), "line hits obstacles?", False),
         ((5.3, 1.25), "likely solvable", True), ((0.95, 0.3), "likely impossible", True),
         ((2.95, 0.3), "likely solvable", True)]
for (x, y), label, leaf in nodes:
    ax.add_patch(FancyBboxPatch((x - 0.92, y - 0.27), 1.84, 0.54, boxstyle="round,pad=0.03",
                                color=LIGHT if leaf else NAVY))
    ax.text(x, y, label, ha="center", va="center", fontsize=14, color=INK if leaf else "white")
for a, b, lab in [((3.5, 2.2), (1.9, 1.25), "yes"), ((3.5, 2.2), (5.3, 1.25), "no"),
                  ((1.9, 1.25), (0.95, 0.3), "yes"), ((1.9, 1.25), (2.95, 0.3), "no")]:
    ax.plot([a[0], b[0]], [a[1] - 0.3, b[1] + 0.3], color=GREY, lw=1.5)
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    ax.text(mx, my, lab, ha="center", va="center", fontsize=13, color=GREY,
            bbox=dict(facecolor="white", edgecolor="none", pad=1))
ax.set_xlim(0, 7); ax.set_ylim(0, 2.6); ax.axis("off")
fig.subplots_adjust(0, 0, 1, 1)
fig.savefig(OUT / "step5_models.png", dpi=150, facecolor="white")
plt.close(fig)

# 6. Decide: a 0.5 s probe, then continue or give up (axes in inches).
probe = float(NUM["ProbeS"])
fig, ax = plt.subplots(figsize=(6.5, 2.4))
ax.add_patch(Rectangle((0.1, 0.75), 2.0, 0.9, color=BLUE))
ax.text(1.1, 1.2, f"try RRTConnect\nfor {probe:g} s", ha="center", va="center", color="white", fontsize=15)
ax.add_patch(FancyArrowPatch((2.2, 1.4), (3.2, 1.9), arrowstyle="-|>", mutation_scale=16, color=GREY, lw=1.5))
ax.add_patch(FancyArrowPatch((2.2, 1.0), (3.2, 0.5), arrowstyle="-|>", mutation_scale=16, color=GREY, lw=1.5))
ax.add_patch(FancyBboxPatch((3.3, 1.62), 3.0, 0.58, boxstyle="round,pad=0.03", color=LIGHT))
ax.text(4.8, 1.91, "solved: done", ha="center", va="center", fontsize=15, color=INK)
ax.add_patch(FancyBboxPatch((3.3, 0.2), 3.0, 0.58, boxstyle="round,pad=0.03", color=NAVY))
ax.text(4.8, 0.49, "not yet: model decides", ha="center", va="center", fontsize=15, color="white")
ax.set_xlim(0, 6.5); ax.set_ylim(0, 2.4); ax.axis("off")
fig.subplots_adjust(0, 0, 1, 1)
fig.savefig(OUT / "step6_decide.png", dpi=150, facecolor="white")
plt.close(fig)

print("wrote", sorted(p.name for p in OUT.glob("*.png")))

# 7. Real arm: a cropped lab photo (4 Dec 2026, side camera; people cropped out) and the base
# angles the logged poses covered, against the joint limit the base-turn test relies on.
lab = Path("D:/projects/ros/report/figs/20261204_071213_side_after_lift.png")
if lab.exists():
    crop(lab, (0.0, 0.2, 0.58, 0.74)).save(OUT / "real_arm_lift.png")
import json
pc = json.loads((ROOT / "results/real_arm/pose_check.json").read_text())
fig, ax = plt.subplots(figsize=(6.4, 2.3))
ax.barh(2, 336, left=-168, height=0.5, color=LIGHT)
ax.text(0, 2, "range the robot model allows: −168° to 168°", ha="center", va="center", fontsize=13, color=INK)
for row, (day, label) in enumerate([("2026-11-21", "21 Nov teaching"), ("2026-12-04", "4 Dec pick-and-place")]):
    lo, hi = pc["per_day"][day]["joint1_range_deg"]
    ax.barh(1 - row, hi - lo, left=lo, height=0.5, color=NAVY if row else BLUE)
    ax.text(hi + 4, 1 - row, label + ": " + f"{lo:.1f}° to {hi:.1f}°".replace("-", "−"), va="center", fontsize=13, color=INK)
ax.set_xlim(-180, 260); ax.set_ylim(-0.5, 2.5); ax.set_yticks([])
ax.set_xticks([-168, -90, 0, 90, 168]); ax.tick_params(labelsize=12, colors=INK)
for sp in ["top", "right", "left"]:
    ax.spines[sp].set_visible(False)
ax.set_xlabel("base joint angle (degrees)", fontsize=13, color=INK)
fig.savefig(OUT / "real_arm_base_range.png", dpi=150, bbox_inches="tight", facecolor="white")
plt.close(fig)
print("wrote real-arm pictures")
