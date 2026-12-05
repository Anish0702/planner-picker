"""Build submission/Team3_Dataset_and_Results.xlsx: the dataset as tables, the features we
extract from it, the models we run, the results and what we compare against.

Step 1 (WSL planner venv, reads the parquet files):
    python scripts/28_dataset_workbook.py export
Step 2 (any Python with openpyxl):
    python scripts/28_dataset_workbook.py build
Every result number is read from results/*.json. Summary statistics are Excel formulas over
the Dataset sheet, so they can be checked in the file itself.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / "data" / "dev" / "xl"
OUT = Path(__import__("os").environ.get("XL_OUT", ROOT / "submission" / "Team3_Dataset_and_Results.xlsx"))
PLANNERS = ["RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"]


def export():
    import numpy as np
    import pandas as pd
    d = ROOT / "data" / "ml6b"
    pp = pd.read_parquet(d / "processed/per_problem.parquet")
    pr = pd.read_parquet(d / "problems/problems.parquet").set_index("problem_id")
    pl = pd.read_parquet(d / "processed/per_planner.parquet")
    df = pp.copy()
    for side in ["start", "goal"]:
        q = np.degrees(np.stack(pr.loc[df.problem_id, side + "_q"].to_numpy()))
        for j in range(6):
            df[f"{side}_j{j + 1}_deg"] = q[:, j].round(2)
    for p in PLANNERS:
        s = pl[pl.planner == p].set_index("problem_id").loc[df.problem_id]
        df[f"{p}_solved_of_2"] = s.n_solved.to_numpy()
        df[f"{p}_median_time_s"] = s.median_time_s.to_numpy()
    TMP.mkdir(parents=True, exist_ok=True)
    df.to_csv(TMP / "dataset.csv", index=False)
    r = pd.read_parquet(d / "processed/main_runs.parquet")
    r[["run_id", "problem_id", "scene_id", "planner", "repeat", "timeout_s", "seed", "solved", "time_s",
       "path_length", "n_waypoints", "n_validity_checks", "cost_s"]].to_csv(TMP / "runs.csv", index=False)
    print("exported", df.shape, r.shape)


# ---------------------------------------------------------------------------------- build
FEATURES = [
    # code, group, plain name, how it is computed, unit, cost
    ("n_obstacles", "Scene", "Number of boxes", "Count of boxes in the workcell file", "count", "read from file"),
    ("obstacle_volume", "Scene", "Total box volume", "Sum of the boxes' volumes", "m^3", "read from file"),
    ("family_table", "Scene", "Workcell is a table", "1 if the workcell type is table, else 0", "0/1", "read from file"),
    ("family_shelf", "Scene", "Workcell is a shelf", "1 if the workcell type is shelf, else 0", "0/1", "read from file"),
    ("family_bin", "Scene", "Workcell is a bin", "1 if the workcell type is bin, else 0", "0/1", "read from file"),
    ("family_fixture", "Scene", "Workcell is a fixture", "1 if the workcell type is fixture, else 0", "0/1", "read from file"),
    ("joint_distance", "Move size", "Total joint distance", "Length of the goal-minus-start vector of the 6 joint angles", "rad", "arithmetic"),
    ("joint1_distance", "Move size", "Base-turn distance", "|goal angle - start angle| of joint 1 (the base)", "rad", "arithmetic"),
    ("goal_limit_margin", "Move size", "Goal margin to joint limits", "Smallest distance of any goal joint angle to its limit", "rad", "arithmetic"),
    ("goal_manipulability", "Move size", "Goal manipulability", "sqrt(det(J J^T)) of the hand's linear Jacobian at the goal; near 0 = awkward pose", "m^3 (scale)", "1 Jacobian"),
    ("line_collision_fraction", "Collision checks", "Straight line blocked", "Share of 20 poses on the straight start-to-goal line that collide", "0..1", "20 checks"),
    ("start_free", "Collision checks", "Free space around start", "Share of 20 random poses near the start (spread 0.1 rad) that are collision-free", "0..1", "20 checks"),
    ("goal_free", "Collision checks", "Free space around goal", "Share of 20 random poses near the goal (spread 0.1 rad) that are collision-free", "0..1", "20 checks"),
    ("base_sweep_blocked", "Base-turn test", "Base turn blocked", "Arm upright, turn only the base from start angle to goal angle: share of 24 poses that collide", "0..1", "24 checks"),
    ("start_to_upright_blocked", "Base-turn test", "Start to upright blocked", "Share of 10 poses from the start to the upright pose that collide", "0..1", "10 checks"),
    ("upright_to_goal_blocked", "Base-turn test", "Upright to goal blocked", "Share of 10 poses from the upright pose to the goal that collide", "0..1", "10 checks"),
    ("upright_route_free", "Base-turn test", "Whole upright route free", "1 if all three legs above are free, else 0", "0/1", "from the three above"),
]
USED_IN = "Never-solved classifiers (M1-M7), success and time models (M8-M9), clustering (M10-M11), MLP (M12), decision rule (M13-M15)"

NAVY, BLUE, LIGHT, PALE, WHITE = "C55A11", "C55A11", "FBE5D6", "FEF6F0", "FFFFFF"   # orange theme
GROUP_FILL = {"ID": "E7E6E6", "Input": "FFF2CC", "Feature": "F8CBAD", "Planner results": "FBE5D6", "Label": "C55A11"}


def build():
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as L

    F = lambda **k: Font(name="Arial", size=k.pop("size", 10), **k)
    fill = lambda c: PatternFill("solid", start_color=c, end_color=c)
    thin = Side(style="thin", color="D9D9D9")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    J = lambda p: json.loads((ROOT / p).read_text())
    pre, bud = J("results/ml6b_prelim/metrics.json"), J("results/ml6b_budget/metrics.json")
    gnn, rst = J("results/ml6b_gnn_baseline/metrics.json"), J("results/ml6b_dist_restarts/metrics.json")
    pc, rm = J("results/real_arm/pose_check.json"), J("results/real_arm/real_moves.json")

    wb = Workbook()
    wb.remove(wb.active)

    def sheet(name, title, sub=None):
        ws = wb.create_sheet(name)
        ws["A1"] = title
        ws["A1"].font = F(size=14, bold=True, color=NAVY)
        if sub:
            ws["A2"] = sub
            ws["A2"].font = F(italic=True, color="595959")
        ws.sheet_view.showGridLines = False
        return ws

    def table(ws, r0, headers, rows, widths=None, num_fmt=None, bold_first=False, c0=0):
        for j, h in enumerate(headers, 1):
            c = ws.cell(r0, j + c0, h)
            c.font, c.fill, c.alignment, c.border = F(bold=True, color=WHITE), fill(NAVY), Alignment(wrap_text=True, vertical="center"), box
        for i, row in enumerate(rows, 1):
            for j, v in enumerate(row, 1):
                c = ws.cell(r0 + i, j + c0, v)
                c.font = F(bold=bold_first and j == 1)
                c.alignment, c.border = wrap, box
                if i % 2 == 0:
                    c.fill = fill(PALE)
                if num_fmt and j in num_fmt:
                    c.number_format = num_fmt[j]
        if widths:
            for j, w in enumerate(widths, 1):
                ws.column_dimensions[L(j)].width = w
        return r0 + len(rows) + 1

    def heading(ws, r, text):
        ws.cell(r, 1, text).font = F(size=12, bold=True, color=BLUE)
        return r + 1

    def note(ws, r, text):
        ws.cell(r, 1, text).font = F(italic=True, color="595959", size=9)
        return r + 1

    # ------------------------------------------------------------------ Dataset
    with open(TMP / "dataset.csv", newline="") as f:
        data = list(csv.DictReader(f))
    for row in data:   # the parquet fills these for never-solved moves (argmin over all-failed runs): blank them
        if row["unsolved"] in ("1", "1.0"):
            row["best_planner"], row["oracle_s"] = "", ""
    cols = ([("problem_id", "ID"), ("scene_id", "ID"), ("family", "ID"), ("split", "ID")]
            + [(f"start_j{j}_deg", "Input") for j in range(1, 7)] + [(f"goal_j{j}_deg", "Input") for j in range(1, 7)]
            + [(c[0], "Feature") for c in FEATURES] + [("feat_time_ms", "Feature")]
            + [(f"{p}_{k}", "Planner results") for p in PLANNERS for k in ("solved_of_2", "median_time_s")]
            + [("unsolved", "Label"), ("best_planner", "Label"), ("oracle_s", "Label"), ("retried", "Label"),
               ("solved_in_retry", "Label"), ("unsolved_after_retry", "Label")])
    COL = {c: L(i + 1) for i, (c, _) in enumerate(cols)}
    NROW = len(data)
    first, last = 4, 3 + NROW
    rng = lambda c: f"Dataset!${COL[c]}${first}:${COL[c]}${last}"

    ws = sheet("Dataset", f"Dataset: one row per simulated move ({NROW:,} rows)",
               "Row 2 = column group, row 3 = column name (meanings in Data_dictionary). Use the filter arrows to sort and filter.")
    # group band
    start = 1
    for i in range(1, len(cols) + 1):
        if i == len(cols) or cols[i][1] != cols[start - 1][1]:
            g = cols[start - 1][1]
            ws.merge_cells(start_row=2, start_column=start, end_row=2, end_column=i)
            c = ws.cell(2, start, {"ID": "ID", "Input": "INPUT: start and goal pose (degrees)", "Feature": "FEATURES: 17 cheap numbers we extract",
                                   "Planner results": "PLANNER RESULTS: 2 tries x 5 s each", "Label": "LABELS: what the models predict"}[g])
            c.font, c.fill, c.alignment = F(bold=True, color=WHITE if g == "Label" else "000000"), fill(GROUP_FILL[g]), Alignment(horizontal="center")
            start = i + 1
    ws["A2"].font = F(bold=True)
    for j, (c, g) in enumerate(cols, 1):
        cell = ws.cell(3, j, c)
        cell.font, cell.fill, cell.border = F(bold=True, color=WHITE if g == "Label" else "000000"), fill(GROUP_FILL[g]), box
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[L(j)].width = 16 if j > 1 else 18
    ints = {"n_obstacles", "family_table", "family_shelf", "family_bin", "family_fixture", "upright_route_free", "unsolved",
            "unsolved_after_retry"} | {f"{p}_solved_of_2" for p in PLANNERS}
    for i, row in enumerate(data):
        r = first + i
        for j, (c, g) in enumerate(cols, 1):
            v = row.get(c, "")
            if v in ("", "nan", "NaN"):
                v = None
            elif c in ("problem_id", "scene_id", "family", "split", "best_planner"):
                pass
            elif c in ints:
                v = int(float(v))
            elif c in ("retried", "solved_in_retry"):
                v = int(float(v))
            else:
                v = round(float(v), 4)
            ws.cell(r, j, v)
    ws.freeze_panes = "B4"
    ws.auto_filter.ref = f"A3:{L(len(cols))}{last}"
    ws.row_dimensions[3].height = 42

    # ------------------------------------------------------------------ Planner runs
    wr = sheet("Planner_runs", "Raw planner runs: one row per run (5 planners x 2 tries x 10,000 moves = 100,000 rows)",
               "time_s = planning time; cost_s = time, or the 5 s limit if unsolved. Same random seed for every planner on a move and try.")
    with open(TMP / "runs.csv", newline="") as f:
        rr = csv.reader(f)
        hdr = next(rr)
        for j, h in enumerate(hdr, 1):
            c = wr.cell(3, j, h)
            c.font, c.fill, c.border = F(bold=True, color=WHITE), fill(NAVY), box
            wr.column_dimensions[L(j)].width = 14
        wr.column_dimensions["A"].width = 34
        nums = {"repeat", "seed", "solved", "n_waypoints", "n_validity_checks"}
        for i, row in enumerate(rr):
            out = []
            for h, v in zip(hdr, row):
                if v in ("", "nan"):
                    out.append(None)
                elif h in nums:
                    out.append(int(float(v)))
                elif h in ("timeout_s", "time_s", "path_length", "cost_s"):
                    out.append(round(float(v), 5))
                else:
                    out.append(v)
            wr.append(out)
        n_runs = i + 1
    wr.freeze_panes = "A4"
    wr.auto_filter.ref = f"A3:{L(len(hdr))}{3 + n_runs}"

    # ------------------------------------------------------------------ Data dictionary
    wd = sheet("Data_dictionary", "Data dictionary: every column of the Dataset sheet")
    feat = {c[0]: c for c in FEATURES}
    rows = []
    desc = {
        "problem_id": ("ID", "Move name: <workcell>-p<n>", "-", "-"),
        "scene_id": ("ID", "Workcell name: <type>-<number>. 2,500 workcells, 4 moves each", "-", "-"),
        "family": ("ID", "Workcell type: table, shelf, bin or fixture", "-", "-"),
        "split": ("ID", "train or test. Split by workcell, frozen before any planner ran", "-", "Train/test split"),
        "feat_time_ms": ("Feature cost", "Time taken to compute all 17 features for this move", "ms", "Charged as overhead in the decision rule"),
        "unsolved": ("Label", "1 if none of the 10 runs (5 planners x 2 tries x 5 s) found a path", "0/1", "Target of M1-M7, M12, M14"),
        "best_planner": ("Label", "Planner with the lowest median time on this move (blank if never solved)", "-", "Target of the planner-choice models"),
        "oracle_s": ("Label", "Fastest time any planner took on this move", "s", "Oracle (best possible) reference"),
        "retried": ("Label", "1 if the move went to the 20 s retry stage (it was never solved)", "0/1", "Retry check of the label"),
        "solved_in_retry": ("Label", "1 if a 20 s run of any planner solved it in the retry stage", "0/1", "Shows how often 'never solved' was wrong"),
        "unsolved_after_retry": ("Label", "1 if still unsolved after the retry stage", "0/1", "Stricter version of the label"),
    }
    for c, g in cols:
        if c in feat:
            f = feat[c]
            rows.append([c, f"Feature ({f[1]})", f"{f[2]}: {f[3]}", f[4], USED_IN])
        elif c in desc:
            d = desc[c]
            rows.append([c, d[0], d[1], d[2], d[3]])
        elif c.startswith(("start_j", "goal_j")):
            side, j = c.split("_j")[0], c.split("_j")[1][0]
            rows.append([c, "Input", f"Joint {j} angle of the {side} pose (joint 1 = base)", "degrees",
                         "Input to the feature extraction and to the planners"])
        else:
            p, k = c.split("_", 1)
            rows.append([c, "Planner results", f"{p}: " + ("how many of its 2 tries found a path" if k == "solved_of_2"
                         else "median planning time of its solved tries (blank if none)"), "count" if k == "solved_of_2" else "s",
                         "Targets of the success (M8) and time (M9) models"])
    r = table(wd, 3, ["Column", "Group", "Meaning", "Unit", "Used for"], rows, [26, 22, 70, 12, 50])
    note(wd, r + 1, "Generated with PyBullet collision checking and OMPL 2.0.1 planners (default settings, one CPU core per run).")

    # ------------------------------------------------------------------ Summary (formulas)
    wsu = sheet("Summary", "Dataset summary (all numbers are formulas over the Dataset sheet)")
    fam = ["table", "shelf", "bin", "fixture"]
    hdr = ["Workcell type", "Workcells", "Moves", "Train moves", "Test moves", "Never solved", "Never solved %",
           "Avg boxes", "Solved by 20 s retry"]
    wsu_rows = []
    for k, fm in enumerate(fam):
        rr_ = 4 + k
        wsu_rows.append([fm, f"=C{rr_}/4", f'=COUNTIFS({rng("family")},A{rr_})',
                         f'=COUNTIFS({rng("family")},A{rr_},{rng("split")},"train")',
                         f'=COUNTIFS({rng("family")},A{rr_},{rng("split")},"test")',
                         f'=COUNTIFS({rng("family")},A{rr_},{rng("unsolved")},1)', f"=F{rr_}/C{rr_}",
                         f'=AVERAGEIFS({rng("n_obstacles")},{rng("family")},A{rr_})',
                         f'=COUNTIFS({rng("family")},A{rr_},{rng("solved_in_retry")},1)'])
    wsu_rows.append(["All", "=SUM(B4:B7)", "=SUM(C4:C7)", "=SUM(D4:D7)", "=SUM(E4:E7)", "=SUM(F4:F7)", "=F8/C8",
                     f'=AVERAGE({rng("n_obstacles")})', "=SUM(I4:I7)"])
    table(wsu, 3, hdr, wsu_rows, [18, 12, 12, 12, 12, 13, 15, 11, 18],
          num_fmt={2: "#,##0", 3: "#,##0", 4: "#,##0", 5: "#,##0", 6: "#,##0", 7: "0.0%", 8: "0.0", 9: "#,##0"})
    for j in range(1, 10):
        wsu.cell(8, j).font = F(bold=True)
    r = heading(wsu, 11, "Which planner was fastest (moves that were solved)")
    rows = [[p, f'=COUNTIFS({rng("best_planner")},A{r + 1 + i})', f"=B{r + 1 + i}/SUM($B${r + 1}:$B${r + 5})",
             f'=SUM({rng(p + "_solved_of_2")})/(2*COUNT({rng(p + "_solved_of_2")}))',
             f'=MEDIAN({rng(p + "_median_time_s")})'] for i, p in enumerate(PLANNERS)]
    r = table(wsu, r, ["Planner", "Fastest on (moves)", "Share", "Runs solved %", "Median time when solved (s)"], rows,
              num_fmt={2: "#,##0", 3: "0.0%", 4: "0.0%", 5: "0.000"})
    r = heading(wsu, r + 1, "Size of the data")
    rows = [["Moves (rows in Dataset)", f'=COUNTA({rng("problem_id")})'],
            ["Planner runs (rows in Planner_runs)", f"=COUNTA(Planner_runs!A4:A{3 + n_runs})"],
            ["Retry runs of 20 s (5 planners x never-solved moves)", f'=5*SUM({rng("retried")})'],
            ["Median feature time, all 10,000 moves (ms)", f'=MEDIAN({rng("feat_time_ms")})']]
    table(wsu, r, ["Quantity", "Value"], rows, num_fmt={2: "#,##0"})
    wsu.cell(r + 4, 2).number_format = "0.0"

    # ------------------------------------------------------------------ Features
    wf = sheet("Features", "The 17 features we extract from each move",
               "Computed only from the workcell, start and goal, never from anything a planner produced (no label leakage).")
    imp = pre["giveup_feature_importance"]
    QUESTION = {"Scene": "How cluttered is the workcell?", "Move size": "How far and how awkward is the move?",
                "Collision checks": "Is the straight path blocked? Is there room at each end?",
                "Base-turn test": "Can the upright arm turn its base from start to goal?"}
    rows = []
    for i, (c, g, name, how, unit, cost) in enumerate(FEATURES, 1):
        rows.append([i, g, QUESTION[g], name, c, how, unit, imp.get(c),
                     f'=AVERAGEIFS({rng(c)},{rng("unsolved")},0)', f'=AVERAGEIFS({rng(c)},{rng("unsolved")},1)'])
    r = table(wf, 3, ["#", "Group", "Question it answers", "Feature", "Column in Dataset", "How it is computed", "Unit",
                      "Weight in the model", "Average on solved moves", "Average on never-solved moves"], rows,
              [4, 16, 30, 24, 24, 58, 10, 12, 14, 14],
              num_fmt={8: "0.0%", 9: "0.00#", 10: "0.00#"})
    r = note(wf, r, "Weight in the model: how much the random forest that predicts 'never solved' relies on each feature (impurity importance, sums to 100%).")
    r = note(wf, r, "Read across: Base turn blocked averages 0.39 on solved moves but 0.87 on never-solved moves. That gap is why it is the most useful feature.")
    r = heading(wf, r + 1, "Where the features are used")
    table(wf, r, ["Use", "Models", "When computed"], [
        ["Predict never-solved moves", "M1-M7 (slide 14)", "Offline, every move"],
        ["Predict each planner's success and time", "M8, M9", "Offline, every move"],
        ["Look for natural groups", "M10, M11 (PCA, k-means, GMM)", "Offline, every move"],
        ["Give-up decision on the robot", "M13-M15", "Only when the 0.5 s RRTConnect try fails (33% of runs)"],
    ], c0=1)

    # ------------------------------------------------------------------ Models
    wm = sheet("Models", "Models we run on the dataset",
               "Training: 8,000 moves (2,000 workcells). Test: 2,000 moves (500 workcells never seen in training). Tuning: GridSearchCV, 5-fold GroupKFold by workcell, training data only.")
    gc = pre["giveup_classifiers"]
    bp = lambda n: ", ".join(f"{k.split('__')[1]}={v}" for k, v in gc[n]["best_params"].items())
    rows = [
        ["M1", "Logistic regression (class weights)", "Unit 1-2", "Classification", "unsolved", "17 features, scaled", "C in {0.1, 1, 10}", bp("Logistic regression"), "F1, precision, recall"],
        ["M2", "Logistic regression + SMOTE", "Unit 1", "Classification (class imbalance)", "unsolved", "17 features, scaled, SMOTE inside each fold", "same as M1", "C=1", "F1"],
        ["M3", "k-nearest neighbours", "Unit 2", "Classification", "unsolved", "17 features, scaled", "k in {5, 15, 31}, weights", bp("KNN"), "F1"],
        ["M4", "Support vector machine (RBF)", "Unit 2", "Classification", "unsolved", "17 features, scaled", "C in {1, 10}, gamma", bp("SVM (RBF)"), "F1"],
        ["M5", "Decision tree", "Unit 2", "Classification", "unsolved", "17 features", "max_depth in {3, 5, 8}", bp("Decision tree"), "F1"],
        ["M6", "Random forest (200 trees)", "Unit 2", "Classification", "unsolved", "17 features", "max_depth, min_samples_leaf", bp("Random forest"), "F1 (best model)"],
        ["M7", "Gradient-boosted trees", "Unit 2", "Classification", "unsolved", "17 features", "150 rounds, 15 leaves", "fixed", "F1, used in the decision rule"],
        ["M8", "Random forest, one per planner", "Unit 2", "Classification", "<planner>_solved_of_2 > 0", "17 features", "100 trees, min leaf 5", "fixed", "F1 vs base rate"],
        ["M9", "Linear regression (OLS) and random forest regressor, one per planner", "Unit 2", "Regression", "log10 of <planner>_median_time_s", "17 features", "RF: 200 trees, min leaf 5", "fixed", "MAE in log10 s, R^2, p-values"],
        ["M10", "PCA", "Unit 3", "Dimension reduction", "none (unsupervised)", "17 features, scaled", "-", "-", "Explained variance"],
        ["M11", "k-means and Gaussian mixture", "Unit 3", "Clustering", "none, then compared with unsolved", "17 features, scaled", "k by silhouette (k-means), by BIC (GMM)", f"k-means k={pre['unit3']['kmeans_k_by_silhouette']}, GMM k={pre['unit3']['gmm_k_by_bic']}", "Adjusted Rand index vs outcome"],
        ["M12", "Neural network (MLP 64-32)", "Unit 4", "Multi-output classification", "unsolved + 5 planner successes", "17 features, scaled", "2 hidden layers", "thresholds tuned on held-out training workcells", "F1 per output"],
        ["M13", "Gradient-boosted time-budget models", "Decision rule", "Classification", "P(planner solves within b), b = 0.02 to 5 s", "17 features", "one per planner and budget", "fixed", "Feeds the expected-cost rule"],
        ["M14", "Give-up rule", "Decision rule", "Decision", "give up or keep planning", "M7 + M13 outputs, retry cost R = 20 s", "-", "-", "Seconds of planning per 100 moves"],
        ["M15", "Probe rule (ours, final)", "Decision rule", "Decision", "try RRTConnect 0.5 s, then M14", "17 features only if the probe fails", "probe length from {0.05, 0.1, 0.2, 0.5} s on training data", "0.5 s", "Seconds of planning per 100 moves"],
    ]
    table(wm, 4, ["ID", "Model", "Course unit", "Task", "Target (Dataset column)", "Inputs", "Settings searched", "Chosen settings", "Scored by"],
          rows, [6, 34, 13, 20, 30, 30, 30, 34, 26])

    # ------------------------------------------------------------------ Results
    wres = sheet("Results", "Results on the 2,000 test moves (workcells never seen in training)",
                 "Sources: results/ml6b_prelim/metrics.json (models), results/ml6b_budget/metrics.json (decision rules).")
    r = heading(wres, 4, "A. Can we predict which moves will never be solved? (models M1-M7)")
    names = [("M1", "Logistic regression", gc["Logistic regression"]), ("M2", "Logistic regression + SMOTE", pre["giveup_smote_lr"]),
             ("M3", "k-nearest neighbours", gc["KNN"]), ("M4", "SVM (RBF)", gc["SVM (RBF)"]), ("M5", "Decision tree", gc["Decision tree"]),
             ("M6", "Random forest", gc["Random forest"]), ("M7", "Gradient-boosted trees", bud["giveup_hgb"])]
    rows = [[i, n, m["precision"], m["recall"], m["f1"], m.get("pr_auc"), m.get("cv_f1")] for i, n, m in names]
    r0 = r
    r = table(wres, r, ["ID", "Model", "Precision", "Recall", "F1", "PR-AUC", "CV F1 (training)"], rows,
              [8, 34, 12, 12, 12, 12, 16], num_fmt={3: "0.00", 4: "0.00", 5: "0.00", 6: "0.00", 7: "0.00"})
    wres.cell(r, 2, "Best F1").font = F(bold=True)
    wres.cell(r, 5, f"=MAX(E{r0 + 1}:E{r0 + 7})").number_format = "0.00"
    wres.cell(r, 6, f'=INDEX(B{r0 + 1}:B{r0 + 7},MATCH(E{r},E{r0 + 1}:E{r0 + 7},0))')
    r = note(wres, r + 1, "Precision: of the moves flagged 'never solved', the share that were. Recall: of the never-solved moves, the share flagged. F1 combines both.")
    r = heading(wres, r + 1, "B. How much planning time does each rule take? (seconds per 100 test moves, lower is better)")
    pol = bud["policies"]
    rows = [["Always RRTConnect, 5 s limit (usual practice)", "baseline", pol["SBS (RRTConnect, 5 s)"]["cost_per_100"], pol["SBS (RRTConnect, 5 s)"]["par10"], 0.0],
            ["All 5 planners at once (total over 5 cores)", "baseline", pol["Parallel all 5 (core-seconds)"]["cost_per_100"], None, None],
            ["GNN planner picker (prior work, our rebuild)", "baseline", gnn["cost_per_100"]["GNN selector (charged)"], None, 0.0],
            ["Learned planner choice (M8, M9)", "ours", pol["Learned: planner choice only"]["cost_per_100"], pol["Learned: planner choice only"]["par10"], 0.0],
            ["Give-up model (M7 + M14)", "ours", pol["Learned: SBS + give-up"]["cost_per_100"], pol["Learned: SBS + give-up"]["par10"], pol["Learned: SBS + give-up"]["solvable_abandoned"]],
            ["Planner + time limit + give-up (M13 + M14)", "ours", pol["Learned: planner + budget + give-up"]["cost_per_100"], pol["Learned: planner + budget + give-up"]["par10"], pol["Learned: planner + budget + give-up"]["solvable_abandoned"]],
            ["Probe 0.5 s, then decide (M15, final)", "ours", bud["probe_policy"]["cost_per_100"], None, None],
            ["Oracle: perfect planner choice", "reference", pol["VBS (oracle planner)"]["cost_per_100"], pol["VBS (oracle planner)"]["par10"], 0.0],
            ["Oracle: perfect choice + perfect give-up", "reference", pol["VBS + perfect give-up"]["cost_per_100"], None, 0.0]]
    rd = r + 1
    rows = [row[:3] + [f"=C${rd}-C{rd + i}", f"=D{rd + i}/C${rd}"] + row[3:] for i, row in enumerate(rows)]
    r = table(wres, r, ["Rule", "Whose", "s per 100 moves", "Saving vs always RRTConnect (s)", "Saving %", "PAR10 (s per move)",
                        "Solvable moves wrongly dropped"], rows,
              num_fmt={3: "0.0", 4: "0.0", 5: "0.0%", 6: "0.00", 7: "0.0%"})
    r = note(wres, r, "Cost rule for every row: a solved run costs its time; a failed run costs its time plus a 20 s retry; giving up costs 20 s if a path existed, 0 if not. Our rows include feature and model time.")
    ci = bud["probe_policy"]["saving_ci95_per_100"]
    r = note(wres, r, f"95% range of the probe rule's saving (bootstrap over test workcells): {ci[0]:.0f} to {ci[1]:.0f} s per 100 moves.")

    # ---- extra results, kept out of the main Results sheet so it stays short
    wmore = sheet("More_results", "More results: per-planner models, clustering, neural network, robustness checks")
    r = 3
    r = heading(wmore, r + 1, "A. Predicting each planner's success (M8) and planning time (M9)")
    rows = []
    for p in PLANNERS:
        sc, tr = pre["success_classifiers"][p], pre["time_regressors"][p]
        rows.append([p, sc["base_rate"], sc["f1_success"], tr["baseline_mae_log10"], tr["linear_mae_log10"], tr["rf_mae_log10"],
                     tr["linear_r2_train"], f"=10^F{r + 1 + len(rows)}"])
    r = table(wmore, r, ["Planner", "Success rate (test)", "Success F1 (RF)", "Time MAE: guess median", "Time MAE: linear", "Time MAE: random forest",
                        "Linear R^2 (train)", "RF error as a factor"], rows,
              num_fmt={2: "0.0%", 3: "0.00", 4: "0.00", 5: "0.00", 6: "0.00", 7: "0.00", 8: "0.0x"})
    r = note(wmore, r, "MAE is in log10 seconds: 0.34 means the prediction is typically off by a factor of 10^0.34 = 2.2.")
    r = heading(wmore, r + 1, "B. Clustering and neural network (M10-M12)")
    u3, u4 = pre["unit3"], pre["unit4_mlp"]
    rows = [["PCA: variance explained by 2 components", sum(u3["pca_explained_variance_2"])],
            ["PCA: components needed for 90% variance", u3["pca_components_for_90pct"]],
            [f"k-means (k={u3['kmeans_k_by_silhouette']}): agreement with outcome (ARI, 0 = none)", u3["ari_kmeans_vs_outcome"]],
            [f"Gaussian mixture (k={u3['gmm_k_by_bic']}): agreement with outcome (ARI)", u3["ari_gmm_vs_outcome"]],
            ["MLP: F1 for never solved", u4["f1_unsolved"]]] + \
           [[f"MLP: F1 for {p} success", u4["f1_success_by_planner"][p]] for p in PLANNERS]
    r = table(wmore, r, ["Quantity", "Value"], rows, num_fmt={2: "0.0##"})
    r = heading(wmore, r + 1, "C. Does the saving depend on the 20 s retry cost?")
    rows = [[float(k), v["sbs_per_100"], v["learned_giveup_per_100"], f"=B{r + 1 + i}-C{r + 1 + i}", f"=D{r + 1 + i}/B{r + 1 + i}", v["saving_ci95_per_100"][0]]
            for i, (k, v) in enumerate(bud["retry_cost_sensitivity"].items())]
    r = table(wmore, r, ["Retry cost R (s)", "Always RRTConnect", "Give-up model", "Saving (s)", "Saving %", "Lower end of 95% range"], rows,
              num_fmt={2: "0.0", 3: "0.0", 4: "0.0", 5: "0.0%", 6: "0.0"})
    r = heading(wmore, r + 1, "D. Leave one workcell type out of training")
    rows = [[k, v["n_test"], v["sbs_per_100"], v["learned_giveup_per_100"], f"=C{r + 1 + i}-D{r + 1 + i}", v["saving_ci95_per_100"][0], v["saving_ci95_per_100"][1]]
            for i, (k, v) in enumerate(bud["leave_one_family_out"].items())]
    r = table(wmore, r, ["Left-out type", "Test moves", "Always RRTConnect", "Give-up model", "Saving (s)", "95% range low", "95% range high"], rows,
              num_fmt={3: "0.0", 4: "0.0", 5: "0.0", 6: "0.0", 7: "0.0"})
    r = note(wmore, r, "Only bins have a range that includes zero, so the saving there is uncertain.")
    r = heading(wmore, r + 1, f"E. Restarts (Amato et al. 2025 [10]; Luby et al. 1993) on a {rst['n_problems']}-move test subset, RRTConnect, {rst['runs_per_problem']} runs per move")
    rp = rst["policies"]
    rows = [[k, v["cost_per_100"]] for k, v in rp.items()]
    rows = [row + [f"=B{r + 1 + i}-B${r + 1}"] for i, row in enumerate(rows)]
    r = table(wmore, r, ["Rule", "s per 100 moves", "vs one 5 s run (s)"], rows, num_fmt={2: "0.0", 3: "0.0"})
    r = note(wmore, r, "Positive = slower than a single run. Restarts made things worse here, because restarting cannot fix a move that has no path.")

    # ------------------------------------------------------------------ Comparison
    wc = sheet("Comparison", "Who we compare against",
               "A: rules we ran on our own test moves. B: where ours loses. C: published work and how ours differs.")
    r = heading(wc, 4, "A. Head-to-head on the same 2,000 test moves (seconds per 100 moves, lower is better)")
    rows = [["Always RRTConnect, 5 s", "Usual practice: MoveIt's default planner with a fixed limit", pol["SBS (RRTConnect, 5 s)"]["cost_per_100"]],
            ["All 5 planners in parallel", "Run every planner, keep the first answer (cost = all 5 cores)", pol["Parallel all 5 (core-seconds)"]["cost_per_100"]],
            ["GNN planner picker", "Odense et al., IROS 2022 [1], rebuilt by us, its run time charged", gnn["cost_per_100"]["GNN selector (charged)"]],
            ["Oracle planner choice", "Knows the fastest planner in advance (cannot be built)", pol["VBS (oracle planner)"]["cost_per_100"]],
            ["Ours: probe 0.5 s, then decide", "This project", bud["probe_policy"]["cost_per_100"]]]
    ro = r + 5
    rows = [row + [f"=C{r + 1 + i}-C${ro}", f'=IF(D{r + 1 + i}=0,"(ours)",IF(D{r + 1 + i}>0,"slower than ours","faster than ours"))'] for i, row in enumerate(rows)]
    r = table(wc, r, ["Rule", "Source", "s per 100 moves", "Extra time vs ours (s)", "Verdict"], rows, [34, 60, 16, 20, 20],
              num_fmt={3: "0.0", 4: "0.0"})
    r = note(wc, r, f"The GNN picker chose RRTConnect on {gnn['choice_counts']['RRTConnect']:,} of 2,000 moves, so it behaves almost like always-RRTConnect.")
    r = heading(wc, r + 1, "B. Where our rule loses")
    rows = [["PAR10 score (algorithm-selection competitions)", f"Always RRTConnect {pol['SBS (RRTConnect, 5 s)']['par10']:.2f} s per move, our give-up model {pol['Learned: SBS + give-up']['par10']:.2f}",
             "PAR10 counts every give-up as a failure worth 10x the limit"],
            ["Solvable moves dropped", f"{pol['Learned: SBS + give-up']['solvable_abandoned'] * 100:.1f} of every 100 solvable moves", "Each is charged a 20 s retry in our score"],
            ["Bins left out of training", "saving range includes zero", "See More_results, part D"]]
    r = table(wc, r, ["Measure", "Numbers", "Why"], rows)
    r = heading(wc, r + 1, "C. Published work (all checked on Crossref or arXiv)")
    lit = [
        ("[1] Odense, Gupta, Macready", "IROS 2022", "https://doi.org/10.1109/IROS47612.2022.9981823", "A graph neural network predicts four OMPL planners' run times and picks the fastest", "Leaves out the network's own run time; few impossible problems; never gives up", "Rebuilt as our GNN baseline and charged its run time"),
        ("[2] Bui, Lu, Plaku", "IROS 2022", "https://doi.org/10.1109/IROS47612.2022.9981753", "Predicts planner run time for robots with dynamics", "No time budget and no give-up decision", "We also predict time, then act on it"),
        ("[3] Lu, Plaku", "arXiv 2025", "https://arxiv.org/abs/2503.20530", "Uses predicted run time to order several goals", "No give-up or time-budget decision", "We use predicted time to decide when to stop"),
        ("[4] McMahon et al.", "Found. Trends Robotics 2022", "https://doi.org/10.1561/2300000063", "Survey of machine learning with sampling-based planners", "A review, no new experiments", "Places our work: we learn around the planner"),
        ("[5] Sundaralingam et al. (cuRobo)", "ICRA 2023", "https://doi.org/10.1109/ICRA48891.2023.10160765", "Plans arm motions on a GPU in about 50 ms", "Needs an NVIDIA GPU, which the Raspberry Pi lacks", "Why we target CPU-only robots"),
        ("[6] Ansari et al.", "arXiv 2026", "https://arxiv.org/abs/2606.26700", "Learns from 3D camera data whether a 7-joint arm can reach a grasp", "Yes/no answer with heavy models; no planning time or planner choice", "We use cheap features and output an action"),
        ("[7] Ait Bouhsain, Alami, Simeon", "IROS 2024", "https://doi.org/10.1109/IROS58592.2024.10802307", "Predicts whether a motion is feasible inside task-and-motion planning", "One answer for all planners; no time limit or cost of giving up", "We price giving up against waiting"),
        ("[8] Li, Dantam", "IJRR 2023", "https://doi.org/10.1177/02783649231154674", "Proves that no path exists, using sampling plus learning", "Exact but slow; arms with 3 to 5 joints", "Our base-turn test is a cheap warning, not a proof"),
        ("[9] Thomas, Mastrogiovanni, Baglietto", "arXiv 2025", "https://arxiv.org/abs/2501.11434", "Detects impossibility when start and goal sit in separate free regions", "Builds a map of the joint space; few joints", "Idea behind our base-turn test"),
        ("[10] Amato, Ashur, Har-Peled", "arXiv 2025", "https://arxiv.org/abs/2506.19016", "Restarts PRM and RRT runs on a schedule", "One schedule for every move; cannot fix an impossible move", "Tested as a baseline in Part A"),
    ]
    r0 = r
    r = table(wc, r, ["Paper", "Venue", "Link", "What they did", "Limitation", "How we compare"], [list(x) for x in lit])
    for i in range(len(lit)):
        c = wc.cell(r0 + 1 + i, 3)
        c.hyperlink, c.font = c.value, F(color=BLUE, underline="single")
    for col, w in zip("ABCDEF", [34, 60, 44, 50, 46, 40]):
        wc.column_dimensions[col].width = w

    # ------------------------------------------------------------------ Real arm
    wa = sheet("Real_arm", "Check against the real myCobot 280 Pi (lab logs, 21 Nov and 4 Dec 2026)")
    r = heading(wa, 3, "A. Real poses through our collision model (script 25)")
    rows = [[d, v["what"], v["n_joint_states"], v["n_distinct_poses"], v["minutes"], v["joint1_range_deg"][0], v["joint1_range_deg"][1]]
            for d, v in pc["per_day"].items()]
    r0 = r
    r = table(wa, r, ["Day", "What the arm did", "Joint readings", "Distinct poses", "Minutes", "Base angle min (deg)", "Base angle max (deg)"],
              rows, [14, 46, 16, 16, 12, 18, 18], num_fmt={3: "#,##0", 4: "#,##0", 5: "0.0", 6: "0.0", 7: "0.0"})
    rows = [["Distinct poses, both days (0.1 deg grid)", pc["n_distinct_poses"]], ["Accepted as collision-free", pc["n_free"]],
            ["Self-collision", pc["n_self"]], ["Floor collision", pc["n_floor"]], ["Outside joint limits", pc["n_outside_limits"]],
            ["Share accepted", f"=B{r + 2}/B{r + 1}"]]
    r = table(wa, r, ["Pose check", "Value"], rows, num_fmt={2: "#,##0"})
    wa.cell(r - 1, 2).number_format = "0.0%"
    r = heading(wa, r + 1, "B. Real moves through the first step of our rule (script 27)")
    mv = rm["moves"]
    rows = [[i + 1, m["day"], m["probe_solved"], m["probe_ms"], m["feat_ms"], m["base_turn_deg"], m["joint_distance"],
             m["base_sweep_blocked"], m["line_collision_fraction"]] for i, m in enumerate(mv)]
    rs = r + 1
    r = table(wa, r, ["Move", "Day", "Solved by 0.5 s RRTConnect", "Probe time (ms)", "Feature time (ms)", "Base turn (deg)",
                      "Joint distance (rad)", "Base turn blocked", "Straight line blocked"], rows,
              num_fmt={4: "0.0", 5: "0.0", 6: "0.0", 7: "0.00", 8: "0.00", 9: "0.00"})
    re_ = r - 1
    rows = [["Moves", f"=COUNT(A{rs}:A{re_})"], ["Solved by the probe", f'=COUNTIF(C{rs}:C{re_},TRUE)'],
            ["Median probe time (ms)", f"=MEDIAN(D{rs}:D{re_})"], ["Longest probe time (ms)", f"=MAX(D{rs}:D{re_})"],
            ["Moves where the base turn was blocked", f'=COUNTIF(H{rs}:H{re_},">0")']]
    r = table(wa, r + 1, ["Summary", "Value"], rows, num_fmt={2: "0.0"})
    note(wa, r, "Only the table was modelled (the blocks were not in our scene format), so these are easy moves. Times are from the laptop, not the Pi. The base only turned -33 to 64 degrees, so the 168-degree limit is untested.")

    # ------------------------------------------------------------------ README (first)
    wi = wb.create_sheet("README", 0)
    wi.sheet_view.showGridLines = False
    probe = bud["probe_policy"]["cost_per_100"]
    sbs = pol["SBS (RRTConnect, 5 s)"]["cost_per_100"]
    lines = [
        ("Which Planner, and When to Give Up?", F(size=18, bold=True, color=NAVY)),
        ("Dataset and results.  Team 3: Anish Koduganti, Manan Tulsian.  23RAI303 Machine Learning.", F(color="595959")),
        ("", None),
        ("The idea in one line", F(size=12, bold=True, color=NAVY)),
        ("A robot arm wastes time trying to plan moves that are impossible. We predict those moves from 17 cheap numbers and give up on them early.", F(size=12)),
        ("", None),
        ("The result in one line", F(size=12, bold=True, color=NAVY)),
        (f"Planning time per 100 test moves fell from {sbs:.0f} s (always RRTConnect) to {probe:.0f} s (our rule), counting our own model time.", F(size=12, bold=True)),
        ("", None),
        ("Start here: the orange tabs, left to right", F(size=12, bold=True, color=NAVY)),
        ("1.  Dataset       10,000 rows, one per simulated move. Colour bands: ID, input, features, planner results, label.", F(size=11)),
        ("2.  Features      The 17 numbers we take from each move, what question each answers, and how much the model uses it.", F(size=11)),
        ("3.  Models        The models we train (course units 1 to 4) and the decision rule.", F(size=11)),
        ("4.  Results       How well each model predicts, and how much planning time each rule takes.", F(size=11)),
        ("5.  Comparison    The methods we compare against, where ours loses, and the published papers.", F(size=11)),
        ("6.  Real_arm      Our model checked against poses and moves from the real robot.", F(size=11)),
        ("", None),
        ("Grey tabs (backup detail): Summary (counts, as formulas), Data_dictionary (every column explained), More_results (extra checks), Planner_runs (all 100,000 raw runs).", F(color="595959")),
        ("", None),
        ("How the data was made: 2,500 random workcells (table, shelf, bin, fixture) with 3 to 16 boxes and 4 moves each. Five planners try every move twice, up to 5 s each. Train on 8,000 moves, test on 2,000 moves from workcells never used in training.", F(color="595959")),
        ("Code: github.com/Anish0702/planner-picker", F(color="595959")),
    ]
    for i, (t, f) in enumerate(lines, 1):
        c = wi.cell(i, 1, t)
        if f:
            c.font = f
        c.alignment = Alignment(wrap_text=True, vertical="top")
    wi.column_dimensions["A"].width = 140
    legend_r = len(lines) + 2
    wi.cell(legend_r, 1, "Colour key for the Dataset sheet").font = F(bold=True, color=BLUE)
    for k, (g, col) in enumerate(GROUP_FILL.items()):
        c = wi.cell(legend_r + 1 + k, 1, g)
        c.fill, c.font = fill(col), F()

    # long labels sit in column A of these sheets
    for name, widths in {"Results": {"A": 46, "B": 30}, "Summary": {"A": 46}, "Real_arm": {"A": 40}}.items():
        for col, w in widths.items():
            wb[name].column_dimensions[col].width = w
    order = ["README", "Dataset", "Features", "Models", "Results", "Comparison", "Real_arm",
             "Summary", "Data_dictionary", "More_results", "Planner_runs"]
    wb._sheets = [wb[n] for n in order]
    for n in ["Summary", "Data_dictionary", "More_results", "Planner_runs"]:
        wb[n].sheet_properties.tabColor = "BFBFBF"
    for n in order[:7]:
        wb[n].sheet_properties.tabColor = "C55A11"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    {"export": export, "build": build}[sys.argv[1]]()
