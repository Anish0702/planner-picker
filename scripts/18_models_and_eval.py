"""Units 1-4 models, the decision rule, and the baseline comparison.

Model selection uses only TRAIN scenes with GroupKFold by scene_id. The frozen TEST
scenes (configs/split_v1.json) are used once, at the end, for every reported number.

Policy simulation replays the logged runs (both repeats, averaged): a planner given a
budget T "solves" a problem only if its logged run solved it within T. Pre-registered
costs (docs/report_notes.md): giving up on a solvable problem costs 20 s; every learned
policy is charged its feature-extraction + inference time.

Run:  python scripts/18_models_and_eval.py --data-root data/ml6b
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (adjusted_rand_score, average_precision_score, f1_score,
                             mean_absolute_error, precision_score, recall_score,
                             silhouette_score)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import GridSearchCV, GroupKFold, cross_val_predict, learning_curve
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.features.cheap import FEATURE_COLUMNS  # noqa: E402

warnings.filterwarnings("ignore")
PLANNERS = ["RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"]
TIMEOUT = 5.0
GIVEUP_PENALTY = 20.0
CV = GroupKFold(n_splits=5)


def load(root: Path):
    prob = pd.read_parquet(root / "processed" / "per_problem.parquet").set_index("problem_id")
    runs = pd.read_parquet(root / "processed" / "main_runs.parquet")
    # problem x planner x repeat arrays of (solved, time)
    runs["repeat"] = runs["repeat"].astype(int)
    solved = runs.pivot_table(index="problem_id", columns=["planner", "repeat"], values="solved")
    times = runs.pivot_table(index="problem_id", columns=["planner", "repeat"], values="cost_s")
    solved, times = solved.loc[prob.index], times.loc[prob.index]
    S = np.stack([solved[p].to_numpy() for p in PLANNERS], axis=1)   # (n, 5, 2)
    T = np.stack([times[p].to_numpy() for p in PLANNERS], axis=1)
    # Per planner labels: success = solved on >=1 of 2 repeats; time = mean log10 of solved runs
    succ = (S.sum(axis=2) >= 1).astype(int)
    with np.errstate(divide="ignore", invalid="ignore"):
        logt = np.where(S == 1, np.log10(T), np.nan)
        mean_logt = np.nanmean(logt, axis=2)
    return prob, S, T, succ, mean_logt


# ---------------------------------------------------------------- Unit 1 + 2: give-up classifier

def giveup_models(Xtr, ytr, gtr, Xte, yte) -> tuple[dict, dict]:
    grids = {
        "Logistic regression": (LogisticRegression(class_weight="balanced", max_iter=2000),
                                {"logisticregression__C": [0.1, 1, 10]}),
        "KNN": (KNeighborsClassifier(), {"kneighborsclassifier__n_neighbors": [5, 15, 31],
                                         "kneighborsclassifier__weights": ["uniform", "distance"]}),
        "SVM (RBF)": (SVC(class_weight="balanced", probability=True),
                      {"svc__C": [1, 10], "svc__gamma": ["scale", 0.1]}),
        "Decision tree": (DecisionTreeClassifier(class_weight="balanced", random_state=0),
                          {"decisiontreeclassifier__max_depth": [3, 5, 8]}),
        "Random forest": (RandomForestClassifier(n_estimators=200, class_weight="balanced",
                                                 random_state=0, n_jobs=-1),
                          {"randomforestclassifier__max_depth": [6, 10, None],
                           "randomforestclassifier__min_samples_leaf": [1, 5]}),
    }
    results, fitted = {}, {}
    for name, (model, grid) in grids.items():
        # Scaling sits inside the pipeline, so it is refit within every CV fold.
        search = GridSearchCV(make_pipeline(StandardScaler(), model), grid, cv=CV,
                              scoring="f1", n_jobs=-1)
        search.fit(Xtr, ytr, groups=gtr)
        prob = search.predict_proba(Xte)[:, 1]
        pred = (prob >= 0.5).astype(int)
        results[name] = {"precision": precision_score(yte, pred, zero_division=0),
                         "recall": recall_score(yte, pred), "f1": f1_score(yte, pred),
                         "pr_auc": average_precision_score(yte, prob),
                         "cv_f1": search.best_score_, "best_params": search.best_params_}
        fitted[name] = search.best_estimator_
        print(f"  give-up {name:<20} test F1 {results[name]['f1']:.3f}  "
              f"P {results[name]['precision']:.3f}  R {results[name]['recall']:.3f}", flush=True)
    return results, fitted


def smote_variant(Xtr, ytr, gtr, Xte, yte) -> dict:
    """Unit 1: SMOTE instead of class weights, fitted inside the CV folds (imblearn pipeline)."""
    from imblearn.over_sampling import SMOTE
    from imblearn.pipeline import make_pipeline as imb_pipeline
    pipe = imb_pipeline(StandardScaler(), SMOTE(random_state=0),
                        LogisticRegression(max_iter=2000))
    search = GridSearchCV(pipe, {"logisticregression__C": [0.1, 1, 10]}, cv=CV, scoring="f1")
    search.fit(Xtr, ytr, groups=gtr)
    pred = search.predict(Xte)
    return {"f1": f1_score(yte, pred), "precision": precision_score(yte, pred),
            "recall": recall_score(yte, pred)}


# ---------------------------------------------------------------- Unit 2: time regression

def time_regression(Xtr, Xte, ytr_log, yte_log, columns) -> dict:
    """Linear regression on log10(time) with statsmodels (R^2, p-values) vs random forest."""
    import statsmodels.api as sm

    tr, te = ~np.isnan(ytr_log), ~np.isnan(yte_log)
    # family dummies sum to 1 with the constant: drop the last one (fixture = reference)
    Xtr_full, Xte_full = Xtr, Xte
    Xtr, Xte, columns = Xtr[:, :-1], Xte[:, :-1], list(columns)[:-1]
    scaler = StandardScaler().fit(Xtr[tr])
    ols = sm.OLS(ytr_log[tr], sm.add_constant(scaler.transform(Xtr[tr]))).fit()
    lin_pred = ols.predict(sm.add_constant(scaler.transform(Xte[te]), has_constant="add"))
    rf = RandomForestRegressor(n_estimators=200, min_samples_leaf=5, random_state=0, n_jobs=-1)
    rf.fit(Xtr_full[tr], ytr_log[tr])
    rf_pred = rf.predict(Xte_full[te])
    pvals = dict(zip(["const"] + list(columns), np.round(ols.pvalues, 4)))
    return {"n_train": int(tr.sum()), "n_test": int(te.sum()),
            "linear_r2_train": ols.rsquared, "linear_mae_log10": mean_absolute_error(yte_log[te], lin_pred),
            "rf_mae_log10": mean_absolute_error(yte_log[te], rf_pred),
            "baseline_mae_log10": mean_absolute_error(yte_log[te], np.full(te.sum(), np.median(ytr_log[tr]))),
            "linear_pvalues": pvals, "_rf": rf, "_scatter": (yte_log[te], rf_pred)}


# ---------------------------------------------------------------- policies

def run_cost(S, T, idx, planner, budget):
    """Mean over repeats of (cost, solved) when `planner` is run with `budget` on problem idx."""
    ok = (S[idx, planner] == 1) & (T[idx, planner] <= budget)
    cost = np.where(ok, T[idx, planner], budget)
    return cost.mean(), ok.mean()


def simulate(policy, S, T, unsolved, overhead_s):
    """Total compute (s) over problems for a policy: list of (planner order, budgets, give_up)."""
    total, abandoned_solvable, n_solvable = 0.0, 0, int((unsolved == 0).sum())
    for i, (order, budgets, give_up) in enumerate(policy):
        if give_up:
            total += 0.0 if unsolved[i] else GIVEUP_PENALTY
            abandoned_solvable += int(not unsolved[i])
        else:
            # Repeat-wise: try first planner; if it fails within its budget, the fallback.
            for r in range(S.shape[2]):
                c1 = T[i, order[0], r] if (S[i, order[0], r] and T[i, order[0], r] <= budgets[0]) else None
                if c1 is not None:
                    total += c1 / S.shape[2]
                    continue
                cost = budgets[0]
                c2 = T[i, order[1], r] if (S[i, order[1], r] and T[i, order[1], r] <= budgets[1]) else budgets[1]
                total += (cost + c2) / S.shape[2]
        total += overhead_s[i]
    return total, abandoned_solvable / max(n_solvable, 1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    out = REPO_ROOT / "results" / f"{root.name}_prelim"
    out.mkdir(parents=True, exist_ok=True)

    prob, S, T, succ, mean_logt = load(root)
    X = prob[FEATURE_COLUMNS].to_numpy(float)
    y = prob["unsolved"].to_numpy()
    g = prob["scene_id"].to_numpy()
    tr = (prob["split"] == "train").to_numpy()
    te = ~tr
    metrics: dict = {"n_problems": len(prob), "n_train": int(tr.sum()), "n_test": int(te.sum()),
                     "n_scenes": int(prob["scene_id"].nunique()),
                     "unsolved_rate": float(y.mean()),
                     "unsolved_rate_by_family": prob.groupby("family")["unsolved"].mean().round(4).to_dict(),
                     "best_planner_counts": prob.loc[prob["unsolved"] == 0, "best_planner"].value_counts().to_dict(),
                     "feat_time_ms_median": float(prob["feat_time_ms"].median()),
                     "feat_time_ms_p90": float(prob["feat_time_ms"].quantile(0.9))}
    print(f"{len(prob)} problems, train {tr.sum()}, test {te.sum()}, unsolved {y.mean():.1%}")

    # ---- Unit 1 + 2: give-up classifier
    print("Unit 1-2: give-up classifiers (GridSearchCV, GroupKFold by scene)")
    gu, fitted = giveup_models(X[tr], y[tr], g[tr], X[te], y[te])
    metrics["giveup_classifiers"] = gu
    metrics["giveup_smote_lr"] = smote_variant(X[tr], y[tr], g[tr], X[te], y[te])
    rf_gu = fitted["Random forest"]
    sizes, tr_scores, cv_scores = learning_curve(rf_gu, X[tr], y[tr], groups=g[tr], cv=CV,
                                                 scoring="f1", train_sizes=np.linspace(0.15, 1, 6),
                                                 n_jobs=-1)
    metrics["learning_curve"] = {"sizes": sizes.tolist(), "train_f1": tr_scores.mean(1).tolist(),
                                 "cv_f1": cv_scores.mean(1).tolist()}
    imp = rf_gu[-1].feature_importances_
    metrics["giveup_feature_importance"] = dict(sorted(zip(FEATURE_COLUMNS, imp.round(4)),
                                                       key=lambda kv: -kv[1]))

    # ---- Unit 2: per-planner success classifiers and time regressors (for the decision rule)
    print("Unit 2: per-planner success classifiers and log-time regressors")
    succ_models, time_models, reg_metrics, succ_metrics = {}, {}, {}, {}
    for k, planner in enumerate(PLANNERS):
        clf = make_pipeline(StandardScaler(), RandomForestClassifier(
            n_estimators=100, min_samples_leaf=5, class_weight="balanced", random_state=0, n_jobs=-1))
        clf.fit(X[tr], succ[tr, k])
        pred = clf.predict(X[te])
        succ_metrics[planner] = {"f1_success": f1_score(succ[te, k], pred),
                                 "base_rate": float(succ[te, k].mean())}
        reg = time_regression(X[tr], X[te], mean_logt[tr, k], mean_logt[te, k], FEATURE_COLUMNS)
        succ_models[planner], time_models[planner] = clf, reg.pop("_rf")
        scatter = reg.pop("_scatter")
        if planner == "RRTConnect":
            rrtc_scatter = scatter
        reg_metrics[planner] = reg
        print(f"  {planner:<10} success F1 {succ_metrics[planner]['f1_success']:.3f}  "
              f"log-time MAE: linear {reg['linear_mae_log10']:.3f}  RF {reg['rf_mae_log10']:.3f}  "
              f"median-baseline {reg['baseline_mae_log10']:.3f}", flush=True)
    metrics["success_classifiers"] = succ_metrics
    metrics["time_regressors"] = reg_metrics

    # ---- Unit 3: PCA, K-means, GMM
    print("Unit 3: PCA, K-means, GMM")
    Z = StandardScaler().fit_transform(X)
    pca = PCA().fit(Z)
    Z2 = pca.transform(Z)[:, :2]
    sil = {k: silhouette_score(Z, KMeans(k, n_init=10, random_state=0).fit_predict(Z), sample_size=1500,
                               random_state=0) for k in range(2, 9)}
    k_best = max(sil, key=sil.get)
    km = KMeans(k_best, n_init=10, random_state=0).fit_predict(Z)
    bic = {k: GaussianMixture(k, random_state=0).fit(Z).bic(Z) for k in range(2, 9)}
    gm_k = min(bic, key=bic.get)
    gm = GaussianMixture(gm_k, random_state=0).fit_predict(Z)
    label = np.where(prob["unsolved"] == 1, "unsolved", prob["best_planner"])
    metrics["unit3"] = {
        "pca_explained_variance_2": pca.explained_variance_ratio_[:2].round(4).tolist(),
        "pca_components_for_90pct": int(np.searchsorted(np.cumsum(pca.explained_variance_ratio_), 0.9) + 1),
        "kmeans_k_by_silhouette": int(k_best), "silhouette": {int(k): round(v, 4) for k, v in sil.items()},
        "gmm_k_by_bic": int(gm_k),
        "ari_kmeans_vs_outcome": adjusted_rand_score(label, km),
        "ari_gmm_vs_outcome": adjusted_rand_score(label, gm),
        "unsolved_rate_by_kmeans_cluster": pd.Series(y).groupby(km).mean().round(3).to_dict(),
    }

    # ---- Unit 4: multi-task MLP (success of all 5 planners + unsolved, one network)
    print("Unit 4: multi-task MLP")
    Y = np.column_stack([succ, y])
    mlp = make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(64, 32), alpha=1e-3,
                                                        early_stopping=True, max_iter=500,
                                                        random_state=0))
    from sklearn.model_selection import GroupShuffleSplit
    fit_i, val_i = next(GroupShuffleSplit(1, test_size=0.2, random_state=0).split(X[tr], groups=g[tr]))
    mlp.fit(X[tr][fit_i], Y[tr][fit_i])
    pv = mlp.predict_proba(X[tr][val_i])
    grid = np.linspace(0.05, 0.95, 19)
    thr = [grid[np.argmax([f1_score(Y[tr][val_i][:, j], pv[:, j] >= t, zero_division=0) for t in grid])]
           for j in range(Y.shape[1])]
    Yp = (mlp.predict_proba(X[te]) >= np.array(thr)).astype(int)
    metrics["unit4_mlp"] = {"f1_unsolved": f1_score(Y[te, -1], Yp[:, -1]),
                            "f1_success_by_planner": {p: f1_score(Y[te, k], Yp[:, k])
                                                      for k, p in enumerate(PLANNERS)},
                            "thresholds": [round(float(t), 2) for t in thr],
                            "note": "2 hidden layers (64, 32), 6 sigmoid outputs; per-output threshold tuned on held-out train scenes"}
    print(f"  MLP F1 unsolved {metrics['unit4_mlp']['f1_unsolved']:.3f}")

    # ---- Decision rule
    print("Decision rule vs baselines on TEST scenes")
    # Threshold for giving up: tuned on out-of-fold predictions of TRAIN scenes only.
    oof = cross_val_predict(rf_gu, X[tr], y[tr], groups=g[tr], cv=CV, method="predict_proba")[:, 1]

    def learned_policy(P_unsolved, P_succ, t_pred, theta):
        policy = []
        for i in range(len(P_unsolved)):
            budget = np.minimum(3 * t_pred[i], TIMEOUT)
            E = P_succ[i] * t_pred[i] + (1 - P_succ[i]) * budget
            order = np.argsort(E)
            policy.append(((order[0], order[1]), (budget[order[0]], TIMEOUT), P_unsolved[i] > theta))
        return policy

    def predictions(Xs):
        P_succ = np.column_stack([succ_models[p].predict_proba(Xs)[:, 1] for p in PLANNERS])
        t_pred = np.column_stack([10 ** time_models[p].predict(Xs) for p in PLANNERS])
        return P_succ, t_pred

    # train-side OOF-ish: success/time models are fit on all train; only theta uses OOF give-up probs
    P_tr, t_tr = predictions(X[tr])
    S_tr, T_tr, u_tr = S[tr], T[tr], y[tr]
    zero = np.zeros(tr.sum())
    thetas = np.linspace(0.05, 0.95, 19)
    train_cost = [simulate(learned_policy(oof, P_tr, t_tr, th), S_tr, T_tr, u_tr, zero)[0] for th in thetas]
    theta = float(thetas[int(np.argmin(train_cost))])

    # Deployed one problem at a time on one core: no thread pools.
    for model in [rf_gu, *succ_models.values()]:
        model[-1].set_params(n_jobs=1)
    for model in time_models.values():
        model.set_params(n_jobs=1)
    # Test: real overhead = feature time + measured single-problem inference time.
    x_one = X[te][:1]
    began = time.perf_counter()
    for _ in range(20):
        rf_gu.predict_proba(x_one)
        predictions(x_one)
    infer_s = (time.perf_counter() - began) / 20
    feat_s = prob.loc[te, "feat_time_ms"].to_numpy() / 1000
    overhead = feat_s + infer_s

    def latency(model):
        model.predict_proba(x_one)
        began = time.perf_counter()
        for _ in range(50):
            model.predict_proba(x_one)
        return (time.perf_counter() - began) / 50

    # Give-up-only policies run one model, so they are charged for one model only.
    dt_gu = fitted["Decision tree"]
    gu_models = {"RF": (rf_gu, latency(rf_gu)), "DT": (dt_gu, latency(dt_gu))}
    oof_dt = cross_val_predict(dt_gu, X[tr], y[tr], groups=g[tr], cv=CV, method="predict_proba")[:, 1]
    P_te, t_te = predictions(X[te])
    pdt_te = dt_gu.predict_proba(X[te])[:, 1]
    gu_cost = lambda pu, th: simulate([((0, 0), (TIMEOUT, 0.0), pu[i] > th) for i in range(tr.sum())],  # noqa: E731
                                      S_tr, T_tr, u_tr, zero)[0]
    theta_dt = float(thetas[int(np.argmin([gu_cost(oof_dt, th) for th in thetas]))])
    theta_gu = float(thetas[int(np.argmin([gu_cost(oof, th) for th in thetas]))])
    pu_te = rf_gu.predict_proba(X[te])[:, 1]
    S_te, T_te, u_te = S[te], T[te], y[te]
    n = te.sum()
    none = np.zeros(n)

    sbs = int(np.argmin([simulate([((k, k), (TIMEOUT, 0.0), False)] * tr.sum(), S_tr, T_tr, u_tr, zero)[0]
                         for k in range(5)]))
    fixed = lambda k: [((k, k), (TIMEOUT, 0.0), False)] * n   # noqa: E731 - one attempt, 5 s
    mean_cost = T_te.mean(axis=2)                              # (n, 5) failures already = 5 s
    oracle_choice = mean_cost.argmin(axis=1)
    per100 = lambda total: 100 * total / n                     # noqa: E731
    parallel_wall = np.where(S_te.max(axis=1) == 1, T_te.min(axis=1), TIMEOUT).mean(axis=1)

    policies = {
        "Always RRTConnect": simulate(fixed(0), S_te, T_te, u_te, none),
        f"Single best ({PLANNERS[sbs]})": simulate(fixed(sbs), S_te, T_te, u_te, none),
        "Learned: planner + budget": simulate(learned_policy(pu_te, P_te, t_te, 2.0), S_te, T_te, u_te, overhead),
        "Learned: + give-up": simulate(learned_policy(pu_te, P_te, t_te, theta), S_te, T_te, u_te, overhead),
        "Learned planner choice only (5 s)": simulate(
            [((int(np.argmax(P_te[i] - t_te[i] / TIMEOUT)),) * 2, (TIMEOUT, 0.0), False) for i in range(n)],
            S_te, T_te, u_te, overhead),
        "RRTConnect + RF give-up": simulate(
            [((0, 0), (TIMEOUT, 0.0), pu_te[i] > theta_gu) for i in range(n)], S_te, T_te, u_te,
            feat_s + gu_models["RF"][1]),
        "RRTConnect + tree give-up": simulate(
            [((0, 0), (TIMEOUT, 0.0), pdt_te[i] > theta_dt) for i in range(n)], S_te, T_te, u_te,
            feat_s + gu_models["DT"][1]),
        "Oracle planner": simulate([((c, c), (TIMEOUT, 0.0), False) for c in oracle_choice],
                                   S_te, T_te, u_te, none),
        "Oracle + perfect give-up": simulate([((c, c), (TIMEOUT, 0.0), bool(u_te[i]))
                                              for i, c in enumerate(oracle_choice)], S_te, T_te, u_te, none),
    }
    metrics["decision_rule"] = {
        "theta_from_train_oof": theta, "theta_giveup_rf": theta_gu, "theta_giveup_tree": theta_dt,
        "inference_ms_per_problem": infer_s * 1000,
        "giveup_latency_ms": {k: v[1] * 1000 for k, v in gu_models.items()},
        "feature_ms_median": float(np.median(feat_s) * 1000),
        "overhead_ms_per_problem_median": float(np.median(overhead) * 1000),
        "compute_s_per_100": {k: round(per100(v[0]), 2) for k, v in policies.items()},
        "solvable_abandoned_frac": {k: round(v[1], 4) for k, v in policies.items()},
        "parallel_all5": {"wall_s_per_100": round(per100(parallel_wall.sum()), 2),
                          "core_s_per_100": round(per100(5 * parallel_wall.sum()), 2)},
    }
    for k, v in metrics["decision_rule"]["compute_s_per_100"].items():
        print(f"  {k:<34} {v:8.1f} s per 100 problems   abandoned solvable "
              f"{metrics['decision_rule']['solvable_abandoned_frac'][k]:.1%}")
    print(f"  parallel all-5: wall {metrics['decision_rule']['parallel_all5']['wall_s_per_100']:.1f} s, "
          f"core-s {metrics['decision_rule']['parallel_all5']['core_s_per_100']:.1f}")

    # Pre-registered headline: compute saved vs % solvable abandoned, swept over theta.
    base = policies["Always RRTConnect"][0]
    sweep = []
    for th in np.linspace(0.02, 0.98, 49):
        c, a = simulate([((0, 0), (TIMEOUT, 0.0), pu_te[i] > th) for i in range(n)], S_te, T_te, u_te,
                        feat_s + gu_models["RF"][1])
        sweep.append({"theta": round(float(th), 3), "saved_frac": (base - c) / base, "abandoned": a})
    metrics["giveup_sweep_vs_rrtconnect"] = sweep

    (out / "metrics.json").write_text(json.dumps(metrics, indent=1, default=lambda o: o.item()
                                                 if hasattr(o, "item") else str(o)))
    np.savez(out / "plotdata.npz", pca=Z2, label=label, km=km, rrtc_true=rrtc_scatter[0],
             rrtc_pred=rrtc_scatter[1], unsolved=y)
    print(f"wrote {out.relative_to(REPO_ROOT)}/metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
