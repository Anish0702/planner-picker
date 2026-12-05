# Which Planner, and When to Give Up?

Learning to predict motion planner success, planning time and infeasibility in cobot workcells.

Course project for 23RAI303 Machine Learning, B.Tech Robotics and AI, Amrita School of Engineering, Bengaluru.
Team 3: Anish Koduganti and Manan Tulsian. Faculty guide: Prakash Marimuthu.

- Report: [`docs/report/main.pdf`](docs/report/main.pdf) (LaTeX source in `docs/report/`)
- Slides: [`results/ml6b_prelim/planner_picker_final.pptx`](results/ml6b_prelim/planner_picker_final.pptx)

## The problem

A sampling-based planner like RRTConnect cannot tell an impossible move from a slow one. If you
ask for an impossible move, it waits out the whole timeout, and the robot usually retries. On the
myCobot 280 Pi, which plans on one Raspberry Pi core with no GPU, that wasted time adds up.

## What we did

1. Generated 10,000 planning problems for the myCobot 280 Pi in simulation (PyBullet for
   collision checking), across four workcell types: shelf, table, bin and fixture.
2. Solved every problem with five OMPL planners (RRTConnect, RRT\*, BIT\*, PRM, KPIECE1), twice
   each, with a 5 s timeout and a 20 s retry for problems nothing solved.
3. Computed cheap features (a few milliseconds per problem) and trained models covering the four
   course units: classifiers and regressors with grouped cross-validation, PCA/K-means/GMM, and
   an MLP.
4. Turned the predictions into a decision rule: run RRTConnect for 0.5 s, and only if that fails,
   compute features and either give up or let the run continue.

## Main results (2,000 held-out test problems)

- 17% of problems were never solved by any planner, even with the retry.
- The probe-then-decide rule cut total planning cost by 50% against always running RRTConnect,
  counting its own feature and inference time (95% scene-bootstrap interval for the saving:
  199 to 328 s per 100 problems).
- Picking the best planner, which is what earlier learned selectors do, is worth little here.
  A perfect planner choice would save only 9%, and a GNN selector in the style of prior work
  picked RRTConnect for 1,894 of the 2,000 problems and saved 0.8%.
- Real-arm check: 161,035 joint readings logged on the physical arm (21 Nov and 4 Dec 2026)
  give 11,412 distinct poses, and our collision model accepts all of them. The 0.5 s RRTConnect
  try solved all 188 real moves between stops (median 8.5 ms), so the rule never gave up on a
  move the real arm made. The base joint only covered -33 to 64 degrees, so its 168 degree
  limit is still untested.

Every number in the report and slides is generated from `results/*.json` by
`scripts/24_report_numbers.py` and `deck/build_submission.js`; none are typed by hand.

## Running it

Development is on WSL2 + Ubuntu, because OMPL's Python bindings are Linux only.
Setup is in [`docs/SETUP-WSL2.md`](docs/SETUP-WSL2.md); non-obvious details (data schema, OMPL
wheel quirks, robot mesh fixes, collision gotchas) are in [`docs/DEV_NOTES.md`](docs/DEV_NOTES.md).

```bash
python scripts/00_check_env.py          # check OMPL + PyBullet
python scripts/01_prepare_urdf.py       # build the collision URDF
python scripts/05_generate_problems.py  # scenes and problems
python scripts/06_run_batch.py          # solve with all five planners (long)
python scripts/17_build_dataset.py      # features and labels
python scripts/18_models_and_eval.py    # Unit 1-4 models
python scripts/19_budget_eval.py        # decision rule and baselines
python scripts/25b_export_real_arm_csv.py <log folder>  # real-arm joint logs -> data/real_arm
python scripts/25_real_arm_pose_check.py   # real poses through our collision model
python scripts/27_real_moves_probe.py      # real moves through the 0.5 s probe
python scripts/24_report_numbers.py     # numbers.tex for the report
pytest tests/
```

Run each script with `--help` for its options.

## Layout

```
configs/    frozen generation settings, difficulty mixes, test split
robot/      myCobot 280 Pi URDF and meshes (collision hulls, gripper, visual model)
src/
  sim/        PyBullet world, collision checker, scene generator
  planning/   OMPL setup, planner runner, batch runner
  features/   cheap feature extraction
  data/       problem tables, run logs, labels
  models/     models, CV utilities, decision rule
  eval/       baselines, oracle/SBS, evaluation
  viz/        MuJoCo replay and recording
scripts/    numbered entry points, in pipeline order
results/    metrics, figures and slides
tests/      unit tests for the core utilities
docs/       setup notes, developer notes, report
deck/       slide generator
```

## Ground rules we kept

- Raw runs are append-only; scenes and solution paths are never deleted.
- Cross-validation is grouped by scene (`GroupKFold`), never split by problem.
- Timings are only compared within one machine at one worker count; both are logged per run.
- Reported savings include the cost of computing features and running the model.
