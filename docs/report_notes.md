# Report notes and pre-registration (written 19 Oct 2026, before the ML-6 main run)

These notes are fixed before any ML-6 data exists, so the evaluation can't be tuned
after seeing the results. Anything changed later gets a dated note below, not an edit.

## Framing

The main result is **learned compute budgeting**: from cheap features, predict how long
planning will take (as a distribution) and when to give up. Picking a planner is the
second result.

## Pre-registered evaluation

- **Cost of giving up on a solvable problem = 20 s**, the same as the retry budget. So a
  wrong give-up costs as much as running the full retry.
- **Headline plot:** compute saved vs % of solvable problems abandoned, swept over the
  give-up threshold. Picking one point on that curve is only done on validation scenes.
- **Test scenes are frozen** in `configs/split_v1.json` (20% of scenes per family x
  difficulty level, chosen by crc32 of the scene id, before any run). No model choice or
  threshold is tuned on them.
- **Leave-one-family-out** folds are the four families (table, shelf, bin, fixture).
- **CV is always grouped by scene.** Unsolved problems cluster by scene (pilot v3: ICC
  about 0.35-0.38), so every rate in the report gets a scene-bootstrap confidence
  interval, not a problem-level binomial one.
- All gains are reported **net of feature extraction + inference time**.

## Limitations to state in the report

- **Informative censoring above 5 s.** The 20 s retry only happens when all 10 main runs
  of a problem failed. So we only ever see 5-20 s behaviour on problems that already
  looked hopeless. Because of this, every time model is capped at 5 s and never uses the
  retry runs.
- **Give-up is a protocol label, not a fact about the problem.** `unsolved_within_budget`
  means "no planner solved it in 2 x 5 s, then 1 x 20 s each". It is not a proof that no
  path exists. Problems solved by any planner within 5 s were never given the longer
  budget, so the label says nothing about how planners behave between 5 and 20 s on them.
- We did **not** run an "audit retry" (20 s runs for failed planners on a random 5% of
  problems), which would have let us estimate the 5-20 s tail without bias. It needed a
  run-schema change on the freeze day, so we left it out.
- **No end effector is modelled.** IK goals put the bare flange 1-4 cm from an object.
  A real gripper adds about 6-10 cm, so real pick goals would sit closer to obstacles.
- **Random starts.** Half of the problems start from a random valid configuration, the
  other half (`ik_pair`) from an IK pose next to an object. In pilot v3 about 60% of
  give-up cases came from random starts stuck in disconnected pockets, which a real robot
  rarely is in. Give-up results are reported split by start type.
- **Runs are correlated through common random numbers.** All planners on the same problem
  and repeat share a seed. That is good for paired comparisons, but problem x planner rows
  are never counted as independent.
- **Restart overhead** (setting up the planner again) is not inside
  `getLastPlanComputationTime`. It gets measured separately and charged per restart in any
  restart-based budget rule.
- **The `1-5s` band in the pilot reports mixes two things:** slow solves, and planners that
  solved one repeat fast and failed the other (mean cost then lands near 2.5 s). The final
  report splits these.
- **Planner defaults:** all OMPL planners run with default parameters.
- **Single robot, single simulator, timings from one machine.**

## Changes after this date

- **20 Oct 2026, 06:15 (during the ML-6 main stage, before any analysis).** Night 1 stopped
  at 05:48 after 7,000 of 10,000 problems: the run-time check found one problem's start in
  collision, and that exception took down the whole worker pool. A re-check of all 10,000
  starts and goals in a fresh world (`scripts/13_check_endpoints.py`, each endpoint checked
  from three different previous joint states) found **0 invalid problems**, so nothing was
  excluded (`data/ml6/invalid_problems.json`). The five problems in flight at the crash are
  also valid from 300 random previous states. So the failure came from the worker's world
  after thousands of scene rebuilds, not from the problem itself; the exact cause is not
  known yet. Fix (commit after 7923d7e): a failed endpoint check now logs a diagnosis to
  `errors.jsonl`, rebuilds that worker's PyBullet world and tries once more; any other
  per-problem error is logged and the problem skipped, so one problem can't stop the run.
  Planning, timing and labels are unchanged. Main-stage rows from before and after the fix
  carry different commits, which `PROVENANCE.jsonl` lists per session.
- **20 Oct 2026, 06:30 — collision checker fixed, ML-6 re-run as `data/ml6b`.** The
  diagnosis logged by the fix above showed the real cause: `in_collision` counted *any*
  PyBullet contact point, and PyBullet also reports non-penetrating contacts (here
  +1.72 mm) for a pair it touched recently. So a configuration within about 2 mm of an
  obstacle could be free in a fresh world but "in collision" after a planner had worked
  near it, and the same seeded run could use a different number of checks depending on
  what ran before (21,806 vs 22,977 in the repro). The checker now counts only real
  penetration (distance < 0), which is history-independent. Effects:
  - The old rule only ever *added* false collisions 0-2 mm from obstacles (conservative,
    consistent with the MuJoCo cross-check, where every disagreement was PyBullet-only
    within ±2 mm). The new rule drops that accidental margin; the convex-hull geometry is
    already conservative.
  - All 10,000 ML-6 problems are re-run under the new rule in `data/ml6b` (same problems,
    split and seeds). `data/ml6` (old rule, 7,000+ problems) is kept untouched as a
    robustness comparison.
  - Integrity check (`scripts/14_integrity_check.py`, `results/ml6b/integrity_check*.json`):
    300 sampled runs executed twice in different orders. New rule: every non-PRM run is
    identical, or differs only through the 5 s wall-clock budget (no inconsistent runs).
    The old rule also showed 0 inconsistent runs in that sample, so its history effect is
    rare (seen twice in about 71,000 runs), but only the new rule guarantees it can't happen.
    PRM is not reproducible from its seed with either rule (known OMPL behaviour).
- **20 Oct 2026, 11:30 — the wrist collision hull was misplaced; ml6b regenerated.** The URDF
  build used M5 meshes with the Pi URDF's mesh origins, so the joint5 hull sat ~39 mm beside the
  real wrist (and joint1's was turned 90°). Fixed in commit d53c200 (URDF sha256 934ec2fc... ->
  a1dd433c...). Under the fixed wrist, 1,072 of the 10,000 ml6b problems had a colliding
  endpoint, so the problems were regenerated with the corrected robot (same generator, seeds,
  scene ids and levels; split_v1 unchanged; 0 invalid endpoints). All earlier data (pilots,
  `data/ml6`) used the wrong wrist and is development history / comparison only.

- **18 Nov 2026 — first analysis on a partial ML-6b (about 2,100 of 10,000 problems), and the
  cost model made explicit.** The pre-registered note above prices giving up on a solvable
  problem at 20 s, "the same as the retry budget", i.e. the modelled robot retries after a
  failed plan. The first evaluation (`scripts/18_models_and_eval.py`) left that retry out, so
  a baseline that timed out on an unsolvable problem paid only 5 s. `scripts/19_budget_eval.py`
  applies one rule to every policy: a failed attempt costs the time spent + one 20 s retry
  (upper bound); giving up costs 20 s if the problem was solvable, 0 if not; learned policies
  also pay feature + inference time. Two intermediate versions were rejected and are recorded
  in the script's docstring: (a) charging a failure on a solvable problem only the fastest
  logged solve, which handed out an oracle retry that both the cutoff baseline and the learned
  policy exploited by failing on purpose after 0.02 s; (b) a bug that zeroed the predicted CDF
  below 5 s for the give-up-only policy, caught by the retry-cost sensitivity sweep. Because the
  20 s figure drives the result, every report of the give-up gain comes with the sweep over
  retry costs 5/10/20/40 s (`results/ml6b_budget/metrics.json`, `retry_cost_sensitivity`).
  Also new since 19 Oct, decided before looking at test results: the base-sweep features
  (`src/features/cheap.py`, v2), gradient-boosted single-core models, and the expected-cost
  (planner, budget, give-up) rule. Feature times in this partial analysis were measured while
  ML-6b ran on 7 cores and must be re-timed on a quiet machine before they are reported.

## 22 Nov 2026: sleep-inflated rows

The laptop slept twice on 18 Nov while ML-6b ran. The runs in progress at those moments were
logged with wall-clock times of 2,364 s and 7,712 s (13 main-stage rows, all "unsolved"). They
were moved to `data/ml6b/quarantine/sleep_inflated_rows.csv` (originals kept in
`quarantine/originals/`) and rerun by the resumable runner; 3 of the 13 then solved. Rule
applied: a main-stage row whose `time_s` exceeds its `timeout_s` by more than 3 s. Rows that
overshoot the 5 s timeout by about 1 s (236 from 20 Oct, under load) were kept. No retry-stage
row exceeded 21 s. This decision was made after the main run and before looking at results.
