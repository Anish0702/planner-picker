# Developer notes

Things that are not obvious from the code: the frozen data schema, the pipeline, OMPL wheel
quirks, robot mesh fixes, the gripper model, replay, and collision/timing gotchas.

## Data schema — v1 FROZEN 2026-10-13

Frozen settings live in `configs/generation_v1.json` (JSON, not yaml: no extra dependency):
5 planners, 2 repeats, 5 s timeout, 20 s retry, **validity resolution 0.002** (~0.027 rad,
~8 mm at full reach; 0.005 was ~19 mm and can jump through a 2 cm shelf).

- **scenes/{scene_id}.json** (`src/sim/scene.py`): `scene_id`, `family` (shelf | table | bin | fixture; `dev` only under data/dev), `seed`, `objects` (`type`=box, `position`, `size` = full edge lengths in m, `orientation` = quat xyzw), `schema_version`.
- **problems/problems.parquet** (`src/data/problems.py`): `problem_id` (`<scene_id>-p000`), `scene_id`, `start_q`, `goal_q` (6 floats each), `generation_mode` (random_joint | ik_pose), `ik_residual_m` (null for random_joint), `seed` (per problem). Written once, before any runs.
- **runs/runs-{host}-{pid}-{utc}.csv** (`src/data/run_log.py`, append-only, one file per worker process, one row per planner run, column order = `RUN_COLUMNS`):
  `schema_version, run_id, problem_id, scene_id, planner, stage (main|retry), repeat, timeout_s, seed, solved_exact, approximate, time_s, path_length, n_waypoints, n_validity_checks, validity_resolution, path_file, n_workers, machine, cpu_model, n_physical_cores, ompl_version, pybullet_version, git_commit, timestamp, raw_spec_json`
  - `seed` = `run_seed(problem_id, repeat, stage)`: crc32-based, **identical for all planners** on a (problem, repeat) → common random numbers.
  - `path_file` = `paths/paths-{same tag}.jsonl#{run_id}`; empty if unsolved. Load with `load_path()`.
  - `git_commit` gets `-dirty` if src/scripts/configs had uncommitted changes. Commit before a real run.
- **Crash safety / resume:** each row is fsynced; the path line is written before the row (row = commit marker). `read_runs()` drops a row cut off by a crash; `finished_keys()` gives the `(problem_id, planner, repeat, stage)` set a restarted runner skips.
- **processed/per_planner.parquet:** one row per (problem, planner) with features, `success_rate`, `median_time`, `median_path_length`.
- **processed/per_problem.parquet:** one row per problem with features, `unsolved_within_budget`, `best_planner`.

Never overwrite raw runs. If the schema changes, bump `schema_version` and add a new config file.

**Every run row carries `raw_spec_json`** — the full problem spec (start/goal joint vectors,
obstacle poses, RNG seed). This is insurance: a feature you forgot to log can then be recomputed
offline in minutes instead of by re-running hours of compute.

## Pipeline

1. **Setup:** load the URDF in PyBullet (`p.DIRECT`), place a box, check the collision of one configuration, then do one OMPL RRTConnect solve.
2. **Scenes:** 4 families with randomized parameters, all sized to the myCobot's short reach. Start with 2.
3. **Problems:** pilot uses random collision-free joint configs. Main run uses IK goals near objects (PyBullet `calculateInverseKinematics`, then **FK residual check**, then validity check).
4. **Runs:** 5 planners (RRTConnect, RRTstar, BITstar, PRM, KPIECE1) × 2 repeats, 5 s timeout. If nothing solves a problem, run each planner once for 20 s. Still unsolved → `unsolved_within_budget = 1` (a proxy label, not a proof).
5. **Features** (must be cheap, milliseconds): `n_obstacles`, `obstacle_volume`, `joint_distance`, `line_collision_fraction` (N=20 interpolated points), `start_free`, `goal_free` (fraction of valid random offsets), `goal_limit_margin`, `goal_manipulability` (sqrt(det(J Jᵀ))), `scene_family` (one-hot). Also log how long feature extraction takes — **this cost is charged against every reported gain.**
6. **Pilot (~300 problems):** the two kill tests. Compute the SBS vs oracle gap and the solve-time distribution. If the gap is small, shift the focus to time and give-up prediction.
7. **Scale up** to ~10k problems using multiprocessing.
8. **Models:**
   - success classifier (success_rate ≥ 1/2 with 2 repeats)
   - log10(time) regressor
   - give-up classifier (`unsolved_within_budget`)
   - Unit 3 analysis
   - multi-task MLP
9. **Decision rule:** for each planner, E_p = P_p·t_p + (1 − P_p)·T_p, with T_p = min(3·t_p, 5 s). Pick the lowest E_p and fall back to the next best on failure. Skip planning if P(unsolved) is above a threshold tuned on validation data. This is a **myopic one-step approximation** — it ignores the cost of the fallback. Say so in the report.
10. **Evaluation:** total time per 100 problems on held-out scenes, compared against:
    - always RRTConnect
    - SBS
    - parallel-all-5 (report both wall time and compute)
    - **fixed-cutoff-with-restarts (Luby)** — the strongest non-learned rival
    - oracle
    All learned numbers reported **net of feature extraction + inference time.**
11. **Bonus:** run the trained picker on the myCobot's Raspberry Pi. Check whether it still beats SBS, and how feature time compares with planning time.

## OMPL Python API — verified 2026-09-16

The `ompl` **2.0.1** pip wheel uses newer nanobind-style bindings, **not** the Boost.Python
bindings that every OMPL tutorial and Stack Overflow answer is written against. Three differences
matter, and all three will look like "OMPL is broken" if you hit them cold:

| Tutorials say | This wheel wants |
|---|---|
| `ss.setStateValidityChecker(ob.StateValidityCheckerFn(fn))` | `ss.setStateValidityChecker(fn)` — a plain callable |
| `s = ob.State(space)` | `s = space.allocState()` (returns `RealVectorStateType`, indexes fine) |
| `ob.ScopedState` | does not exist |
| `ompl.util.OMPL_VERSION` | does not exist — use `importlib.metadata.version("ompl")` |

Verified working on WSL2 Ubuntu-22.04 / Python 3.10.12: all five planners solve a toy problem
with exact solutions, and the infinite cost threshold does make RRT\* and BIT\* stop early
(~1.3 ms) instead of burning the full timeout.

OMPL also logs at Info/Debug by default and will flood a batch run. Quiet it before generating
data (`quiet_ompl()`).

**Reseeding per run works (tested 2026-10-13), despite OMPL's own warning.** Calling
`ou.RNG.setSeed(s)` after planners exist prints "Changing seed now will not lead to
deterministic sampling", but because every solve builds a fresh planner, the same seed gives
the identical run (same checks, same path) for RRTConnect, RRT\*, BIT\* and KPIECE1, in any
order and across processes. **PRM is not reproducible from the seed.** `solve(..., seed=)`
reseeds with the log muted for just that call.

On interpreter exit the wheel prints `nanobind: leaked N instances` lines. Harmless for short
scripts; the batch runner must check that worker memory stays flat over thousands of solves.

## Robot meshes — the upstream set is partly broken (found 2026-09-16)

Checked against a depth-1 clone of `elephantrobotics/mycobot_ros2`:

| Mesh | Problem |
|---|---|
| `mycobot_280_pi/G_base.dae` | coordinates in millimetres, URDF assumes metres → 150 m base plate |
| `mycobot_280_pi/joint1_pi.dae` | same unit problem |
| `mycobot_280_pi/joint6,7.dae` | same unit problem |
| `mycobot_280_pi/joint5.dae` | corrupt — broken material reference, no loader can read it |
| `mycobot_280_jn/joint5.dae` | empty |

**PyBullet silently skips meshes it cannot parse.** The robot still loads, the links just have
no collision geometry, and the checker returns confidently wrong answers. This cost a wrong
benchmark number before it was caught — treat any "it loaded fine" as unverified until every
link is accounted for.

**What we do instead:** kinematics (joint origins, axes, limits) come from the 280 Pi URDF
unchanged. Link *geometry* comes from `mycobot_280_m5`, whose mesh set is complete and correctly
scaled — the 280 M5 is the same mechanical arm with a different controller. Each mesh is reduced
to its **convex hull**, which is standard practice for collision geometry and conservative: a
hull is never smaller than the true link, so it cannot miss a real collision.
`scripts/01_prepare_urdf.py` does all of this and refuses to write the URDF if any link fails its
plausibility check (5 mm–400 mm extent).

**Do not decimate the hulls.** Tested at 128 faces: `joint2` lost 32% of its volume, which
shrinks the collision shape and would silently mark colliding configurations as valid. Wrong
labels are far more expensive than slow checks.

**Mesh origins come from the URDF the meshes come from (fixed 2026-10-20).** The M5 URDF
places joint1 and joint5 differently from the Pi URDF; using Pi origins on M5 meshes put the
joint5 hull ~39 mm beside the real wrist (and turned joint1's by 90°). `01_prepare_urdf.py`
now copies each link's mesh origin from the M5 URDF; `test_collision_hulls_sit_where_the_real_links_are`
guards it. Datasets before this (pilots, `data/ml6`) used the wrong wrist: comparison only.

**Own visual model (2026-10-20).** Replays render real meshes + the adaptive
gripper from `robot/visual/`, built by `scripts/15_build_visual_model.py` from a clone of the
public `elephantrobotics/mycobot_ros2`. Nothing is shared with the separate SmolVLA project
that uses the same arm.

## Gripper planning model and held object (added 2026-10-20, for v2 pick-and-place)

`scripts/01_prepare_urdf.py --gripper` (or `--gripper-only`) writes
`robot/mycobot_280_pi_gripper.urdf` = the arm URDF unchanged + the official adaptive gripper
as **fixed** links, so the arm stays 6-DOF with the same joint order. All numbers are measured
from the public upstream (`mycobot_280_pi_adaptive_gripper.urdf` + `adaptive_gripper/*.dae`,
which are in mm) and saved in `robot/meshes_gripper/gripper.json`:
- mount: `joint6_flange` → `gripper_base` xyz (0, 0, 0.034), rpy (1.579, 0, 0) (upstream value;
  1.579 is probably a typo for 1.5708, a 0.5° tilt, kept as published).
- fingers are a parallel linkage driven by `gripper_controller` (−0.74…0.15). **Negative closes**
  (per the URDF; not checked on the real gripper): pad gap 43.4 mm at 0.15, 39.3 at 0, 3.6 at −0.74.
  Fixed at **−0.3505 rad = 25.0 mm between the pads** (every v2 object is 25 mm across).
- collision: 3 convex hulls in `robot/meshes_gripper/` (palm, left = left1+2+3, right), no
  decimation. Being convex, the finger hulls also fill the space between their links.
- `tcp` link (massless, no geometry): between the pads, 10 mm back from the tips; at the
  holding opening (−0.6, 7.6, 106.6) mm in the flange frame. tcp z = approach (out of the
  fingers), tcp x = closing axis. IK targets `tcp`, never the flange.
- self-collision filter: only `gripper_left`–`gripper_right` (their gear links meet in the palm;
  the hulls overlap ~1.5 mm at every config). `GRIPPER_SELF_COLLISION_FILTERS` in `src/sim/robot.py`.

**Held object** (`attach_held(robot, size, *centred_grasp(size))`): a box body moved with the
tcp on every `set_config`; `in_collision` also checks its contacts with the same distance < 0
rule. Filtered against the gripper links, `tcp` and `joint6_flange`; active against the arm, the
base, scene boxes and the floor. Without a held object and with the arm URDF, behaviour is
exactly as before. Cost: `scripts/16_bench_gripper.py`.

## Replay and recording — MuJoCo (added 2026-10-14)

**PyBullet generates all data. MuJoCo only replays logged runs** (scene JSON + saved path) for
watching and for paper/slide media. Never use MuJoCo results as labels.
`scripts/08_replay.py --data-root <root> --problem-id <id>` plus one of:
`--view` (interactive window, loops), `--record` (1280×720 MP4), `--compare` (all 5 planners
tiled 3×2 with an info card, 1920×960 MP4), `--still` (1920×1080 PNG for the paper).
Output: `results/videos/` (MP4s gitignored, regenerable). Code: `src/viz/`.

- **Cross-engine check (paper-worthy):** FK identical to PyBullet (0.0000 mm, 2000 configs);
  collision verdicts agree on 97.2%, and **MuJoCo never flags a collision PyBullet allowed** —
  all disagreements are PyBullet-only, within ±2 mm of contact. So the data checker is
  slightly conservative, never permissive. Every replay re-checks its path in MuJoCo and
  prints the closest contact; `tests/test_viz.py` guards the agreement.
- Videos play every path at the same joint speed (1 rad/s); the caption carries planning time.
  The planned path is a translucent tube from frame 1; the arm then follows it.
- **URDF in MuJoCo:** `discardvisual` defaults to on for URDF and silently deletes all
  materials/textures; `build_world` turns it off. Joint order = PyBullet's; scene quats are
  xyzw, MuJoCo wants wxyz.
- **Rendering under WSL** goes through Mesa's D3D12 layer on the AMD 780M (the RTX 4060 is no
  faster here). A bare 1280×720 frame is ~27 ms, but **every extra scene object costs ~2.8 ms
  per frame** — a 400-sphere trail made frames take 1.1 s. Draw paths as one mesh
  (`tube_mesh`), keep decorations to a handful. Current cost: ~17 s per single-run video,
  ~2 min per 5-planner comparison.
- **Calling WSL from Git Bash:** `wsl.exe` expands `$VARS` itself and Git Bash rewrites
  `/home/...` paths to `C:/Program Files/Git/...`. Use `MSYS_NO_PATHCONV=1` and avoid `$` in
  commands passed to `wsl.exe` (put logic in a script file instead).

## Critical gotchas

- **Never put an obstacle where the robot is mounted.** Any contact means invalid, and the base
  link rests on its mounting surface permanently — so adding a ground plane under the arm makes
  every configuration invalid. Verified: a floor slab at z≈0 gave 0/3000 valid configs. Scene
  generators keep obstacles ≥ 0.11 m from the base axis (base plate is ±0.059 × ±0.079 m).
- **But there must be a floor (fixed 2026-10-13).** Without one, planners route links below the
  table — impossible paths counted as successes (3.8% of random configs in an empty scene were
  "valid" only because nothing was under the arm). `add_floor()` puts the floor top at the
  base's lowest point (**z = −0.034 m, not 0**) and disables collision between the floor and the
  fixed base links (-1, 0) only. Every world that produces data must call it.
- **PyBullet reports no contacts between the fixed base and static bodies.** A box through the
  base plate is invisible to `getContactPoints`; `check_scene` uses `getClosestPoints` instead.
- **Same root cause: PyBullet never reports contacts between two static (mass 0) bodies.** A
  held object must have mass > 0 (`HELD_MASS_KG`), or it passes silently through every scene
  box and the floor. Nothing is simulated, so the mass value is irrelevant otherwise.
  `tests/test_gripper.py` drives a held box into a box and into the floor to guard it.

- **Optimizing planners (RRT\*, BIT\*):** set the objective cost threshold to infinity so they stop at the first solution. Otherwise they always use the full timeout. **Verified working.**
  ```python
  obj = ob.PathLengthOptimizationObjective(si)
  obj.setCostThreshold(ob.Cost(float("inf")))
  ss.setOptimizationObjective(obj)
  ```
- **Count only exact solutions** (`ss.haveExactSolutionPath()`). OMPL can return approximate solutions, and those are failures here.
- **Time** = `ss.getLastPlanComputationTime()`. Call `ss.clear()` between runs so nothing carries over.
- **Fix the state validity checking resolution** (`si.setStateValidityCheckingResolution(...)`) and keep it the same for all runs, or timings aren't comparable.
- **Joint limits** come from the URDF. Use them as the bounds of the OMPL real vector state space.
- **PyBullet doesn't resolve `package://` mesh paths.** Rewrite them in a local copy of the URDF.
- **Self-collision:** load with `p.URDF_USE_SELF_COLLISION | p.URDF_USE_SELF_COLLISION_EXCLUDE_PARENT`, or every configuration looks invalid. Use `setCollisionFilterPair` for link pairs whose meshes overlap by design. Visually inspect the collision shapes once.
- **Collision check:** reset joint states, call `p.performCollisionDetection()`, then check `p.getContactPoints` robot-vs-obstacles and robot-vs-self.
- **Count only penetration (contact distance < 0) — fixed 2026-10-20.** PyBullet also
  reports non-penetrating contacts (a few mm) for pairs it touched recently, so "any
  contact = collision" made validity depend on earlier checks: it crashed ML-6 night 1 and
  made seeded runs non-reproducible. `tests/test_robot.py` replays the real case.
- **Path simplification:** do **not** simplify during the timed run. Optionally simplify afterwards and log `simplified_length` / `simplify_time_s` separately. Raw RRTConnect paths are far longer than BIT\* paths, so `path_length` is not comparable across planners otherwise.
- **Multiprocessing:** each worker creates its own PyBullet client. Never share one.
- **Timing comparability:** `getLastPlanComputationTime()` is wall-clock, so worker contention inflates it. Log `n_workers` and hold it fixed across any set of timings you compare. **Designate one laptop as the timing machine**; use the other only for model training.
- **Common random numbers:** use the same seed sequence across planners on the same problem. Without this, the oracle (min over repeats) is inflated by noise and you measure headroom that does not exist.
- **Seeds:** reseed OMPL right before every solve with `run_seed(problem_id, repeat, stage)`, the same for every planner. That gives common random numbers and makes each run reproducible on its own (see the OMPL API notes; PRM excepted).
- **Free-space connectivity:** a scene can split the free space into regions with no path between them. Problems spanning two regions burn the full budget on every planner (~150 s of compute each). The empty scene (with floor) is connected: 20/20 random problems solve. The main mechanism seen so far: **joint1 cannot wrap around (±2.93 rad), so any obstacle the upright arm cannot sweep past cuts joint1's range in two** — e.g. a 17 cm box 0.13 m from the base axis (table-00000, dev), or the dev benchmark shelf at z≈0.22. How many tall boxes sit near the base therefore largely sets the `unsolved_within_budget` rate. Measure it in the pilot before tuning generators.
- **Git:** commit from Windows Git Bash or WSL, both work (`.gitattributes` forces LF). Real data runs must be on a clean commit.
- **CV must be `GroupKFold` with `groups=scene_id`.** Never split by problem. Also report a leave-one-family-out result as a generalization check.
- **Fit scalers, SMOTE and feature selection inside the CV folds only** (use sklearn/imblearn Pipelines).
- **Accuracy is misleading** because unsolved problems are rare. Report precision, recall and F1, plus MAE on log time.
- **Planner defaults:** OMPL defaults are not tuned. A reviewer will say the comparison handicapped the competition. At minimum, record which parameters were left at default.

