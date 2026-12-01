"""Learned compute budgeting vs baselines, with algorithm-selection metrics.

Cost model (applied identically to every policy, see docs/report_notes.md, 18 Nov note).
The pipeline being modelled: plan with a budget; if that fails, retry (20 s budget).
    run that solves              -> time spent
    run that fails               -> time spent + 20 s (one retry at the retry budget;
                                    an upper bound, applied to every policy alike)
    give up, problem solvable    -> 20 s (pre-registered: the abandoned retry)
    give up, problem unsolvable  -> 0
(A first version charged a failed run on a solvable problem only the fastest logged solve.
That handed out an oracle-quality retry, and both the cutoff baseline and the learned
policy exploited it by failing on purpose after 0.02 s. Rejected, 18 Nov.)
plus overhead (features + inference) for learned policies. "Solvable" = some main run of
some planner solved it (the timeout proxy).

Learned policy: one gradient-boosted model per planner predicts F_p(b) = P(solve within b)
for a grid of budgets b (monotone in b by construction), one model predicts P(unsolvable).
For each (planner p, budget b) the expected cost is
    E[min(T, b)] + 20 * max(P(solvable) - F_p(b), 0),   and giving up costs 20 * P(solvable).
The policy takes the minimum (see expected_cost_actions for the exact terms). Every run has the same 5 s cap, so F_p(b) for b <= 5 s is
observed without censoring bias.

Everything is trained on TRAIN scenes only; the frozen TEST scenes are scored once.
Run with OMP_NUM_THREADS=1 (single core, as on a robot):
    OMP_NUM_THREADS=1 python scripts/19_budget_eval.py --data-root data/ml6b
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score  # noqa: E402
from sklearn.tree import DecisionTreeClassifier  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.features.cheap import FEATURE_COLUMNS  # noqa: E402

PLANNERS = ["RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"]
TIMEOUT = 5.0
PENALTY = 20.0
BUDGETS = np.array([0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0])
HGB = dict(max_iter=150, learning_rate=0.06, max_leaf_nodes=15, l2_regularization=1.0,
           random_state=0)


# ---------------------------------------------------------------- data

def load(root: Path):
    prob = pd.read_parquet(root / "processed" / "per_problem.parquet").set_index("problem_id")
    runs = pd.read_parquet(root / "processed" / "main_runs.parquet")
    runs["repeat"] = runs["repeat"].astype(int)
    solved = runs.pivot_table(index="problem_id", columns=["planner", "repeat"], values="solved")
    times = runs.pivot_table(index="problem_id", columns=["planner", "repeat"], values="cost_s")
    solved, times = solved.loc[prob.index], times.loc[prob.index]
    S = np.stack([solved[p].to_numpy() for p in PLANNERS], axis=1).astype(bool)  # (n, 5, R)
    T = np.stack([times[p].to_numpy() for p in PLANNERS], axis=1)               # failures = 5
    return prob, S, T


# ---------------------------------------------------------------- policy evaluation

def run_outcome(S, T, i, p, b):
    """Per repeat: (compute spent, solved) for planner p with budget b on problem i."""
    ok = S[i, p] & (T[i, p] <= b + 1e-12)
    return np.where(ok, T[i, p], b), ok


def best_logged_time(S, T):
    """Fastest successful run per problem (any planner, any repeat); inf if none."""
    return np.where(S, T, np.inf).reshape(len(S), -1).min(axis=1)


def evaluate(actions, S, T, solvable, overhead, penalty=PENALTY):
    """actions[i] = (planner, budget) or None for give-up. Returns per-problem cost
    (mean over repeats) and per-problem 'solved' rate."""
    n = len(actions)
    best = best_logged_time(S, T)
    cost, solved = np.zeros(n), np.zeros(n)
    for i, a in enumerate(actions):
        if a is None:
            cost[i] = (penalty if solvable[i] else 0.0) + overhead[i]
            continue
        spent, ok = run_outcome(S, T, i, *a)
        cost[i] = np.where(ok, spent, spent + penalty).mean() + overhead[i]
        solved[i] = ok.mean()
    return cost, solved


def par10(S, T, actions):
    """ASlib-style PAR10 for the chosen actions: solved time, else 10 x timeout.
    Give-up counts as unsolved (PAR10 has no notion of a cheap give-up)."""
    vals = []
    for i, a in enumerate(actions):
        if a is None:
            vals.append(10 * TIMEOUT)
            continue
        spent, ok = run_outcome(S, T, i, *a)
        vals.append(np.where(ok, spent, 10 * TIMEOUT).mean())
    return float(np.mean(vals))


# ---------------------------------------------------------------- models

def cdf_training_rows(X, S, T):
    """Stack (features, log budget) -> solved-within-budget, for every run and budget."""
    rows, labels = [], []
    for b in BUDGETS:
        ok = (S & (T <= b + 1e-12))                       # (n, 5, R)
        for r in range(S.shape[2]):
            rows.append(np.c_[X, np.full(len(X), np.log10(b))])
            labels.append(ok[:, :, r])
    return np.vstack(rows), np.vstack(labels)            # labels (n*B*R, 5)


def fit_cdf_models(X, S, T):
    Xs, Y = cdf_training_rows(X, S, T)
    monotone = [0] * X.shape[1] + [1]                     # increasing in budget
    return [HistGradientBoostingClassifier(monotonic_cst=monotone, **HGB).fit(Xs, Y[:, p])
            for p in range(len(PLANNERS))]


def predict_cdf(models, X):
    """(n, 5, len(BUDGETS)) monotone CDF estimates."""
    n = len(X)
    grid = np.repeat(X, len(BUDGETS), axis=0)
    grid = np.c_[grid, np.tile(np.log10(BUDGETS), n)]
    F = np.stack([m.predict_proba(grid)[:, 1].reshape(n, len(BUDGETS)) for m in models], axis=1)
    return np.maximum.accumulate(F, axis=2)


def expected_cost_actions(F, p_solvable, quick_retry_s, penalty=PENALTY, planners=None,
                          budget_idx=None):
    """Pick (planner, budget) or give-up by expected cost, mirroring evaluate():
        give up:        penalty * P(solvable)
        run p with b:   E[min(T, b)] + penalty * P(p fails within b)
    quick_retry_s is unused (kept for the record of the rejected first cost model).
    budget_idx restricts which budgets may be CHOSEN; the full CDF is still used for
    E[min(T, b)]. (Zeroing the CDF below 5 s instead overstated a 5 s run's cost as a
    full 5 s and made give-up look cheap: a bug caught by the penalty sweep, 18 Nov.)
    """
    edges = np.r_[0.0, BUDGETS]
    widths = np.diff(edges)
    planners = range(F.shape[1]) if planners is None else planners
    actions = []
    for i in range(F.shape[0]):
        best, best_a = penalty * p_solvable[i], None          # give up
        for p in planners:
            surv = 1.0 - np.r_[0.0, F[i, p, :-1]]             # P(T > left edge)
            e_spent = np.cumsum(widths * surv)                # E[min(T, b)] (upper Riemann)
            e = e_spent + penalty * (1.0 - F[i, p])
            allowed = range(len(BUDGETS)) if budget_idx is None else budget_idx
            k = min(allowed, key=lambda j: e[j])
            if e[k] < best:
                best, best_a = e[k], (p, float(BUDGETS[k]))
        actions.append(best_a)
    return actions


def latency_ms(fn, reps=30):
    fn()
    began = time.perf_counter()
    for _ in range(reps):
        fn()
    return (time.perf_counter() - began) / reps * 1000


def scene_bootstrap(diff, scenes, reps=2000, seed=0):
    """95% CI of the mean per-problem difference, resampling scenes (not problems)."""
    rng = np.random.default_rng(seed)
    uniq = np.unique(scenes)
    by_scene = {s: diff[scenes == s] for s in uniq}
    means = []
    for _ in range(reps):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        means.append(np.concatenate([by_scene[s] for s in pick]).mean())
    return [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]


# ---------------------------------------------------------------- probe-then-decide policy

PROBES = [0.05, 0.1, 0.2, 0.5]


def conditional_continue_cost(F_row, b0, penalty):
    """Expected extra cost of letting the probed planner run on to 5 s, given it has
    not solved within b0: E[min(T, 5) - b0 | T > b0] + penalty * P(fail by 5 s | T > b0)."""
    k0 = int(np.searchsorted(BUDGETS, b0))               # BUDGETS[k0] == b0
    surv0 = max(1.0 - F_row[k0], 1e-6)
    edges = BUDGETS[k0:]
    extra = sum((edges[j + 1] - edges[j]) * (1.0 - F_row[k0 + j]) / surv0
                for j in range(len(edges) - 1))
    fail = (1.0 - F_row[-1]) / surv0
    return extra + penalty * min(fail, 1.0)


def probe_costs(S, T, solvable, p_solv_cond, F_sbs, sbs, b0, overhead, penalty=PENALTY):
    """Per problem: probe the SBS for b0. Solved -> done, no features computed at all.
    Otherwise compute features (pay overhead) and either give up or let the run continue."""
    cost = np.zeros(len(S))
    for i in range(len(S)):
        give_up = penalty * p_solv_cond[i] < conditional_continue_cost(F_sbs[i], b0, penalty)
        per_rep = []
        for r in range(S.shape[2]):
            ok, t = S[i, sbs, r], T[i, sbs, r]
            if ok and t <= b0:
                per_rep.append(t)
            elif give_up:
                per_rep.append(b0 + overhead[i] + (penalty if solvable[i] else 0.0))
            else:
                per_rep.append(overhead[i] + (t if ok else TIMEOUT + penalty))
        cost[i] = np.mean(per_rep)
    return cost


def fit_probe_model(X, S, T, unsolved, sbs, b0):
    """P(unsolvable | features, the SBS did not solve within b0), trained on failed probes."""
    rows = [(i, r) for i in range(len(X)) for r in range(S.shape[2])
            if not (S[i, sbs, r] and T[i, sbs, r] <= b0)]
    idx = np.array([i for i, _ in rows])
    return HistGradientBoostingClassifier(**HGB).fit(X[idx], unsolved[idx])


def choose_probe(X, S, T, unsolved, groups, cdf_models, sbs):
    """Pick b0 on TRAIN scenes with out-of-fold probe models (GroupKFold by scene)."""
    from sklearn.model_selection import GroupKFold
    F = predict_cdf(cdf_models, X)[:, sbs]
    costs = {}
    for b0 in PROBES:
        p_solv = np.zeros(len(X))
        for fit_i, val_i in GroupKFold(5).split(X, groups=groups):
            m = fit_probe_model(X[fit_i], S[fit_i], T[fit_i], unsolved[fit_i], sbs, b0)
            p_solv[val_i] = 1 - m.predict_proba(X[val_i])[:, 1]
        costs[b0] = probe_costs(S, T, ~unsolved, p_solv, F, sbs, b0, np.zeros(len(X))).mean()
    return min(costs, key=costs.get), costs


# ---------------------------------------------------------------- leave one family out

def leave_one_family_out(prob, X, S, T, unsolved, tr, te):
    """Pre-registered generalisation check: train on the other three families (train
    scenes only), test on the held-out family's frozen test scenes."""
    fam = prob["family"].to_numpy()
    out = {}
    for f in ["table", "shelf", "bin", "fixture"]:
        trn, tst = tr & (fam != f), te & (fam == f)
        if tst.sum() < 10:
            continue
        gu = HistGradientBoostingClassifier(**HGB).fit(X[trn], unsolved[trn])
        cdf = fit_cdf_models(X[trn], S[trn], T[trn])
        sbs = int(np.argmin([evaluate([(p, TIMEOUT)] * trn.sum(), S[trn], T[trn], ~unsolved[trn],
                                      np.zeros(trn.sum()))[0].sum() for p in range(5)]))
        F = predict_cdf(cdf, X[tst])
        pu = gu.predict_proba(X[tst])[:, 1]
        over = prob.loc[tst, "feat_time_ms"].to_numpy() / 1000
        base = evaluate([(sbs, TIMEOUT)] * tst.sum(), S[tst], T[tst], ~unsolved[tst], np.zeros(tst.sum()))[0]
        acts = expected_cost_actions(F, 1 - pu, 0.0, planners=[sbs], budget_idx=[len(BUDGETS) - 1])
        lrn = evaluate(acts, S[tst], T[tst], ~unsolved[tst], over)[0]
        ci = scene_bootstrap(base - lrn, prob.loc[tst, "scene_id"].to_numpy())
        out[f] = {"n_test": int(tst.sum()), "sbs": PLANNERS[sbs],
                  "sbs_per_100": 100 * base.mean(), "learned_giveup_per_100": 100 * lrn.mean(),
                  "saving_pct": 100 * (1 - lrn.mean() / base.mean()),
                  "saving_ci95_per_100": [100 * v for v in ci]}
        print(f"  LOFO {f:<8} n={tst.sum():>3}  SBS {100 * base.mean():6.1f}  learned give-up "
              f"{100 * lrn.mean():6.1f}  saving {out[f]['saving_pct']:5.1f}%  CI {100 * ci[0]:.0f}..{100 * ci[1]:.0f}")
    return out


# ---------------------------------------------------------------- main

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    out = REPO_ROOT / "results" / f"{root.name}_budget"
    out.mkdir(parents=True, exist_ok=True)

    prob, S, T = load(root)
    X = prob[FEATURE_COLUMNS].to_numpy(float)
    unsolved = prob["unsolved"].to_numpy().astype(bool)
    solvable = ~unsolved
    tr = (prob["split"] == "train").to_numpy()
    te = ~tr
    scenes_te = prob.loc[te, "scene_id"].to_numpy()
    n_te = int(te.sum())
    print(f"{len(prob)} problems ({tr.sum()} train, {n_te} test), unsolved {unsolved.mean():.1%}")

    # ---- models (train scenes only)
    gu = HistGradientBoostingClassifier(**HGB).fit(X[tr], unsolved[tr])
    gu_tree = DecisionTreeClassifier(max_depth=5, class_weight="balanced",
                                     random_state=0).fit(X[tr], unsolved[tr])
    cdf = fit_cdf_models(X[tr], S[tr], T[tr])
    pu = gu.predict_proba(X[te])[:, 1]
    pred = pu >= 0.5
    giveup_cls = {"precision": precision_score(unsolved[te], pred, zero_division=0),
                  "recall": recall_score(unsolved[te], pred), "f1": f1_score(unsolved[te], pred),
                  "pr_auc": average_precision_score(unsolved[te], pu)}
    pt = gu_tree.predict(X[te])
    giveup_tree = {"precision": precision_score(unsolved[te], pt, zero_division=0),
                   "recall": recall_score(unsolved[te], pt), "f1": f1_score(unsolved[te], pt)}
    print(f"give-up HGB  F1 {giveup_cls['f1']:.3f}  P {giveup_cls['precision']:.3f}  "
          f"R {giveup_cls['recall']:.3f}  PR-AUC {giveup_cls['pr_auc']:.3f}")
    print(f"give-up tree F1 {giveup_tree['f1']:.3f}  P {giveup_tree['precision']:.3f}  "
          f"R {giveup_tree['recall']:.3f}")

    # ---- overhead: measured features (per problem) + single-problem inference latency
    x1 = X[te][:1]
    inf_ms = latency_ms(lambda: (gu.predict_proba(x1), predict_cdf(cdf, x1)))
    inf_gu_ms = latency_ms(lambda: gu.predict_proba(x1))
    feat_s = prob.loc[te, "feat_time_ms"].to_numpy() / 1000
    over_full = feat_s + inf_ms / 1000
    over_gu = feat_s + inf_gu_ms / 1000
    zero = np.zeros(n_te)
    print(f"overhead: features median {np.median(feat_s) * 1000:.1f} ms, inference {inf_ms:.2f} ms "
          f"(give-up model alone {inf_gu_ms:.2f} ms)")

    S_te, T_te, solv_te = S[te], T[te], solvable[te]
    F_te = predict_cdf(cdf, X[te])

    # ---- baselines
    def fixed(p, b=TIMEOUT):
        return [(p, b)] * n_te

    train_cost = lambda acts, Ssub, Tsub, sv: evaluate(acts, Ssub, Tsub, sv, np.zeros(len(acts)))[0].sum()  # noqa: E731
    sbs = int(np.argmin([train_cost([(p, TIMEOUT)] * tr.sum(), S[tr], T[tr], solvable[tr])
                         for p in range(5)]))
    # Non-learned budget: SBS with the cutoff that minimises train cost (no features, no model)
    cut_costs = {b: train_cost([(sbs, b)] * tr.sum(), S[tr], T[tr], solvable[tr]) for b in BUDGETS}
    best_cut = float(min(cut_costs, key=cut_costs.get))
    mean_cost = T_te.mean(axis=2)
    vbs = [None if not solv_te[i] else (int(np.argmin(mean_cost[i])), TIMEOUT) for i in range(n_te)]
    vbs_no_giveup = [(int(np.argmin(mean_cost[i])), TIMEOUT) for i in range(n_te)]

    # Expected cost of a retry on a solvable problem: median fastest solve on TRAIN scenes.
    quick_retry = float(np.median(best_logged_time(S[tr], T[tr])[solvable[tr]]))
    learned = expected_cost_actions(F_te, 1 - pu, quick_retry)
    # Give-up only: SBS at 5 s unless giving up is cheaper in expectation (same rule).
    last = [len(BUDGETS) - 1]                                 # only the 5 s budget may be chosen
    giveup_only = expected_cost_actions(F_te, 1 - pu, quick_retry, planners=[sbs], budget_idx=last)
    # Planner choice only: most likely to solve within 5 s, no budget, no give-up
    choice_only = [(int(np.argmax(F_te[i, :, -1])), TIMEOUT) for i in range(n_te)]

    policies = {
        f"SBS ({PLANNERS[sbs]}, 5 s)": (fixed(sbs), zero),
        f"SBS with tuned cutoff ({best_cut:g} s)": (fixed(sbs, best_cut), zero),
        "Parallel all 5 (core-seconds)": None,
        "Learned: planner choice only": (choice_only, over_full),
        "Learned: SBS + give-up": (giveup_only, over_gu),
        "Learned: planner + budget + give-up": (learned, over_full),
        "Learned, before overhead": (learned, zero),
        "VBS (oracle planner)": (vbs_no_giveup, zero),
        "VBS + perfect give-up": (vbs, zero),
    }
    rows, per_problem = {}, {}
    for name, spec in policies.items():
        if spec is None:   # parallel: all five run until the first success (repeat-wise)
            first = np.where(S_te.any(axis=1), np.where(S_te, T_te, np.inf).min(axis=1), TIMEOUT)
            pen = np.where(solv_te[:, None] & ~S_te.any(axis=1), PENALTY, 0.0)
            cost = (5 * first + pen).mean(axis=1)
            rows[name] = {"cost_per_100": 100 * cost.mean(), "wall_per_100": 100 * (first + pen).mean(axis=1).mean()}
            continue
        acts, over = spec
        cost, solved = evaluate(acts, S_te, T_te, solv_te, over)
        per_problem[name] = cost
        rows[name] = {"cost_per_100": 100 * cost.mean(),
                      "solvable_abandoned": float(np.mean([a is None for a, s in zip(acts, solv_te) if s])),
                      "unsolvable_skipped": float(np.mean([a is None for a, s in zip(acts, solv_te) if not s])) if (~solv_te).any() else None,
                      "par10": par10(S_te, T_te, acts)}

    sbs_name, vbs_name = list(policies)[0], "VBS + perfect give-up"
    m_sbs, m_vbs = rows[sbs_name]["cost_per_100"], rows[vbs_name]["cost_per_100"]
    for name, r in rows.items():
        r["closed_gap"] = (m_sbs - r["cost_per_100"]) / (m_sbs - m_vbs)
    for name in ["Learned: planner + budget + give-up", "Learned: SBS + give-up",
                 "Learned: planner choice only"]:
        diff = per_problem[sbs_name] - per_problem[name]          # > 0 = learned is cheaper
        rows[name]["saving_per_100_ci95"] = [100 * v for v in scene_bootstrap(diff, scenes_te)]

    # Which actions did the learned policy take?
    mix = pd.Series(["give up" if a is None else f"{PLANNERS[a[0]]} @ {a[1]:g}s" for a in learned])
    summary = {
        "n_problems": len(prob), "n_train": int(tr.sum()), "n_test": n_te,
        "unsolved_rate": float(unsolved.mean()), "penalty_s": PENALTY, "budgets_s": BUDGETS.tolist(),
        "sbs": PLANNERS[sbs], "sbs_tuned_cutoff_s": best_cut, "quick_retry_s": quick_retry,
        "giveup_hgb": giveup_cls, "giveup_tree": giveup_tree,
        "overhead_ms": {"features_median": float(np.median(feat_s) * 1000),
                        "inference_full": inf_ms, "inference_giveup_only": inf_gu_ms,
                        "note": "features timed while ML-6b ran on 7 cores: re-time on a quiet machine"},
        "policies": rows,
        "learned_action_mix": mix.value_counts().head(12).to_dict(),
    }
    # Sensitivity: the 20 s retry cost drives the result, so sweep it. The decision rule
    # uses the same penalty it is scored with.
    sens = {}
    for pen in [5.0, 10.0, 20.0, 40.0]:
        base = evaluate(fixed(sbs), S_te, T_te, solv_te, zero, pen)[0]
        acts = expected_cost_actions(F_te, 1 - pu, quick_retry, penalty=pen, planners=[sbs],
                                     budget_idx=last)
        lrn = evaluate(acts, S_te, T_te, solv_te, over_gu, pen)[0]
        sens[str(pen)] = {"sbs_per_100": 100 * base.mean(), "learned_giveup_per_100": 100 * lrn.mean(),
                          "saving_pct": 100 * (1 - lrn.mean() / base.mean()),
                          "saving_ci95_per_100": [100 * v for v in scene_bootstrap(base - lrn, scenes_te)],
                          "solvable_abandoned": float(np.mean([a is None for a, s_ in zip(acts, solv_te) if s_]))}
        print(f"retry cost {pen:>4g} s: SBS {100 * base.mean():6.1f}  learned give-up {100 * lrn.mean():6.1f}  "
              f"saving {sens[str(pen)]['saving_pct']:5.1f}%  CI {sens[str(pen)]['saving_ci95_per_100'][0]:.0f}.."
              f"{sens[str(pen)]['saving_ci95_per_100'][1]:.0f}  abandoned {sens[str(pen)]['solvable_abandoned']:.1%}")
    summary["retry_cost_sensitivity"] = sens

    # Probe-then-decide: features are only computed when a short SBS probe fails.
    b0, probe_train = choose_probe(X[tr], S[tr], T[tr], unsolved[tr],
                                   prob.loc[tr, "scene_id"].to_numpy(), cdf, sbs)
    pm = fit_probe_model(X[tr], S[tr], T[tr], unsolved[tr], sbs, b0)
    cdf_sbs = [cdf[sbs]]
    probe_inf_ms = latency_ms(lambda: (pm.predict_proba(x1), predict_cdf(cdf_sbs, x1)))
    p_solv_c = 1 - pm.predict_proba(X[te])[:, 1]
    probe = probe_costs(S_te, T_te, solv_te, p_solv_c, F_te[:, sbs], sbs, b0,
                        feat_s + probe_inf_ms / 1000)
    base = per_problem[sbs_name]
    feats_needed = float(np.mean([not (S_te[i, sbs, r] and T_te[i, sbs, r] <= b0)
                                  for i in range(n_te) for r in range(S_te.shape[2])]))
    summary["probe_policy"] = {
        "probe_s": b0, "train_cost_per_problem_by_probe": probe_train,
        "cost_per_100": 100 * probe.mean(), "closed_gap": (m_sbs - 100 * probe.mean()) / (m_sbs - m_vbs),
        "saving_ci95_per_100": [100 * v for v in scene_bootstrap(base - probe, scenes_te)],
        "inference_ms": probe_inf_ms, "share_of_runs_needing_features": feats_needed}
    print(f"probe policy: probe {b0:g} s, {100 * probe.mean():.1f} s/100 (closed gap "
          f"{summary['probe_policy']['closed_gap']:.2f}), features needed on {feats_needed:.0%} of runs, "
          f"CI {summary['probe_policy']['saving_ci95_per_100'][0]:.0f}.."
          f"{summary['probe_policy']['saving_ci95_per_100'][1]:.0f}")

    # How well the base-sweep test separates solvable from unsolvable (all problems).
    sweep_blocked = prob["base_sweep_blocked"].to_numpy() > 0
    route_free = prob["upright_route_free"].to_numpy() == 1
    summary["sweep_diagnostics"] = {
        "unsolved_rate_sweep_clear": float(unsolved[~sweep_blocked].mean()),
        "n_sweep_clear": int((~sweep_blocked).sum()),
        "unsolved_rate_sweep_blocked": float(unsolved[sweep_blocked].mean()),
        "n_sweep_blocked": int(sweep_blocked.sum()),
        "unsolved_rate_route_free": float(unsolved[route_free].mean()),
        "n_route_free": int(route_free.sum()),
        "share_of_unsolved_with_sweep_blocked": float(sweep_blocked[unsolved].mean())}

    print("leave-one-family-out (learned give-up vs SBS):")
    summary["leave_one_family_out"] = leave_one_family_out(prob, X, S, T, unsolved, tr, te)
    (out / "metrics.json").write_text(json.dumps(summary, indent=1, default=float))
    print(f"\n{'policy':<42}{'s/100':>8}{'closed gap':>11}{'PAR10':>8}{'abandon':>9}")
    for name, r in rows.items():
        print(f"{name:<42}{r['cost_per_100']:8.1f}{r['closed_gap']:11.2f}"
              f"{r.get('par10', float('nan')):8.2f}{r.get('solvable_abandoned', float('nan')):9.1%}")
    for name in ["Learned: planner + budget + give-up", "Learned: SBS + give-up", "Learned: planner choice only"]:
        lo, hi = rows[name]["saving_per_100_ci95"]
        print(f"saving vs SBS, 95% scene-bootstrap CI, {name}: [{lo:.1f}, {hi:.1f}] s per 100")
    print("learned action mix:", summary["learned_action_mix"])
    print(f"wrote {out.relative_to(REPO_ROOT)}/metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
