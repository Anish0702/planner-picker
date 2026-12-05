"""Write every number the report uses as a LaTeX macro, straight from results/*.json.

The report (docs/report/main.tex) never types a result by hand: it \\input{numbers.tex}.
Rerunning the analysis and then this script updates the whole report. Also copies the
figures the report includes into docs/report/figures/ so it compiles on Overleaf.

Run:  python scripts/24_report_numbers.py --data-root data/ml6b
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT = REPO_ROOT / "docs" / "report"


def load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def fmt(v, digits=1):
    return f"{v:,.{digits}f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=Path("data/ml6b"))
    args = parser.parse_args()
    name = args.data_root.name
    res = REPO_ROOT / "results"
    B = load(res / f"{name}_budget" / "metrics.json")
    M = load(res / f"{name}_prelim" / "metrics.json")
    G = load(res / f"{name}_gnn_baseline" / "metrics.json")
    R = load(res / f"{name}_dist_restarts" / "metrics.json")
    if B is None or M is None:
        raise SystemExit("run scripts 18 and 19 first")

    m: dict[str, str] = {}
    P = B["policies"]
    sbs = next(k for k in P if k.startswith("SBS ("))
    base = P[sbs]["cost_per_100"]
    probe = B["probe_policy"]
    gu = P["Learned: SBS + give-up"]
    m.update({
        "NProblems": f"{B['n_problems']:,}", "NTrain": f"{B['n_train']:,}", "NTest": f"{B['n_test']:,}",
        "UnsolvedPct": fmt(100 * B["unsolved_rate"]), "SBSName": B["sbs"],
        "SBSCost": fmt(base, 0), "ParallelCost": fmt(P["Parallel all 5 (core-seconds)"]["cost_per_100"], 0),
        "ChoiceCost": fmt(P["Learned: planner choice only"]["cost_per_100"], 0),
        "GiveupCost": fmt(gu["cost_per_100"], 0),
        "FullCost": fmt(P["Learned: planner + budget + give-up"]["cost_per_100"], 0),
        "VBSCost": fmt(P["VBS (oracle planner)"]["cost_per_100"], 0),
        "VBSGiveupCost": fmt(P["VBS + perfect give-up"]["cost_per_100"], 0),
        "OracleChoicePct": fmt(100 * (1 - P["VBS (oracle planner)"]["cost_per_100"] / base), 0),
        "ProbeCost": fmt(probe["cost_per_100"], 0), "ProbeS": f"{probe['probe_s']:g}",
        "ProbeSavePct": fmt(100 * (1 - probe["cost_per_100"] / base), 0),
        "ProbeCIlo": fmt(probe["saving_ci95_per_100"][0], 0), "ProbeCIhi": fmt(probe["saving_ci95_per_100"][1], 0),
        "ProbeGap": fmt(probe["closed_gap"], 2), "ProbeFeatShare": fmt(100 * probe["share_of_runs_needing_features"], 0),
        "GiveupSavePct": fmt(100 * (1 - gu["cost_per_100"] / base), 0),
        "GiveupCIlo": fmt(gu["saving_per_100_ci95"][0], 0), "GiveupCIhi": fmt(gu["saving_per_100_ci95"][1], 0),
        "GiveupGap": fmt(gu["closed_gap"], 2), "GiveupAbandonPct": fmt(100 * gu["solvable_abandoned"], 1),
        "ChoiceCIlo": fmt(P["Learned: planner choice only"]["saving_per_100_ci95"][0], 0),
        "ChoiceCIhi": fmt(P["Learned: planner choice only"]["saving_per_100_ci95"][1], 0),
        "SBSParten": fmt(P[sbs]["par10"], 2), "GiveupParten": fmt(gu["par10"], 2),
        "VBSParten": fmt(P["VBS (oracle planner)"]["par10"], 2),
        "HGBprec": fmt(B["giveup_hgb"]["precision"], 2), "HGBrec": fmt(B["giveup_hgb"]["recall"], 2),
        "HGBfone": fmt(B["giveup_hgb"]["f1"], 2), "HGBprauc": fmt(B["giveup_hgb"]["pr_auc"], 2),
        "FeatMs": fmt(B["overhead_ms"]["features_median"], 1),
        "InfFullMs": fmt(B["overhead_ms"]["inference_full"], 1),
        "InfGiveupMs": fmt(B["overhead_ms"]["inference_giveup_only"], 1),
    })
    sens = B["retry_cost_sensitivity"]
    for key, label in [("5.0", "Five"), ("10.0", "Ten"), ("20.0", "Twenty"), ("40.0", "Forty")]:
        m[f"Sens{label}"] = fmt(sens[key]["saving_pct"], 0)
        m[f"Sens{label}CIlo"] = fmt(sens[key]["saving_ci95_per_100"][0], 0)
    lofo = B["leave_one_family_out"]
    for fam, r in lofo.items():
        cap = fam.capitalize()
        m[f"Lofo{cap}"] = fmt(r["saving_pct"], 0)
        m[f"Lofo{cap}N"] = str(r["n_test"])
        m[f"Lofo{cap}CIlo"] = fmt(r["saving_ci95_per_100"][0], 0)
        m[f"Lofo{cap}CIhi"] = fmt(r["saving_ci95_per_100"][1], 0)
    D = B["sweep_diagnostics"]
    m.update({
        "SweepClearPct": fmt(100 * D["unsolved_rate_sweep_clear"], 1), "NSweepClear": f"{D['n_sweep_clear']:,}",
        "SweepBlockedPct": fmt(100 * D["unsolved_rate_sweep_blocked"], 1), "NSweepBlocked": f"{D['n_sweep_blocked']:,}",
        "RouteFreePct": fmt(100 * D["unsolved_rate_route_free"], 1), "NRouteFree": f"{D['n_route_free']:,}",
        "SweepShareUnsolvedPct": fmt(100 * D["share_of_unsolved_with_sweep_blocked"], 0),
    })
    # Course units (scripts/18_models_and_eval.py)
    gc = M["giveup_classifiers"]
    tr = M["time_regressors"]["RRTConnect"]
    u3, u4 = M["unit3"], M["unit4_mlp"]
    m.update({
        "UnitNProblems": f"{M['n_problems']:,}", "UnitNTest": f"{M['n_test']:,}",
        "LRfone": fmt(gc["Logistic regression"]["f1"], 2), "KNNfone": fmt(gc["KNN"]["f1"], 2),
        "SVMfone": fmt(gc["SVM (RBF)"]["f1"], 2), "DTfone": fmt(gc["Decision tree"]["f1"], 2),
        "RFfone": fmt(gc["Random forest"]["f1"], 2), "RFprec": fmt(gc["Random forest"]["precision"], 2),
        "RFrec": fmt(gc["Random forest"]["recall"], 2), "SMOTEfone": fmt(M["giveup_smote_lr"]["f1"], 2),
        "MLPfone": fmt(u4["f1_unsolved"], 2),
        "RRTCmaeRF": fmt(tr["rf_mae_log10"], 2), "RRTCmaeLin": fmt(tr["linear_mae_log10"], 2),
        "RRTCmaeBase": fmt(tr["baseline_mae_log10"], 2), "OLSRtwo": fmt(tr["linear_r2_train"], 2),
        "RRTCfactor": fmt(10 ** tr["rf_mae_log10"], 1),
        "PCAvarTwo": fmt(100 * sum(u3["pca_explained_variance_2"]), 0),
        "PCAninety": str(u3["pca_components_for_90pct"]), "KmeansK": str(u3["kmeans_k_by_silhouette"]),
        "KmeansARI": fmt(u3["ari_kmeans_vs_outcome"], 3), "GMMK": str(u3["gmm_k_by_bic"]),
        "GMMARI": fmt(u3["ari_gmm_vs_outcome"], 3),
        "WinsRRTC": str(M["best_planner_counts"].get("RRTConnect", 0)),
        "WinsBIT": str(M["best_planner_counts"].get("BITstar", 0)),
    })
    for planner, key in [("RRTstar", "RRTstar"), ("BITstar", "BIT"), ("PRM", "PRM"), ("KPIECE1", "KPIECE")]:
        r = M["time_regressors"][planner]
        m[f"{key}maeRF"], m[f"{key}maeBase"] = fmt(r["rf_mae_log10"], 2), fmt(r["baseline_mae_log10"], 2)
    for fam, v in M["unsolved_rate_by_family"].items():
        m[f"Unsolved{fam.capitalize()}Pct"] = fmt(100 * v, 1)
    if G:
        m.update({"GNNCost": fmt(G["cost_per_100"]["GNN selector (charged)"], 0),
                  "GNNFreeCost": fmt(G["cost_per_100"]["GNN selector (uncharged, as in the paper)"], 0),
                  "GNNPickRRTC": str(G["choice_counts"].get("RRTConnect", 0)),
                  "GNNInfMs": fmt(G["inference_ms"], 1), "GNNmae": fmt(G["test_mae_log10_cost"], 2),
                  "GNNSave": fmt(G["cost_per_100"]["always RRTConnect"] - G["cost_per_100"]["GNN selector (charged)"], 0),
                  "GNNSavePct": fmt(100 * (1 - G["cost_per_100"]["GNN selector (charged)"]
                                           / G["cost_per_100"]["always RRTConnect"]), 1),
                  "GNNCIlo": fmt(G["saving_vs_rrtconnect_ci95_per_100"][0], 1),
                  "GNNCIhi": fmt(G["saving_vs_rrtconnect_ci95_per_100"][1], 1),
                  "ProbeSave": fmt(base - probe["cost_per_100"], 0)})
    m["HaveRestarts"] = "1" if R else "0"
    if R:
        RP = R["policies"]
        fixed = next(k for k in RP if k.startswith("fixed-cutoff"))
        luby = next(k for k in RP if k.startswith("Luby"))
        m.update({
            "RestartN": f"{R['n_problems']:,}", "RestartRuns": str(R["runs_per_problem"]),
            "RestartSingleCost": fmt(RP["single RRTConnect 5 s"]["cost_per_100"], 0),
            "RestartFixedS": f"{R['tuned_fixed_cutoff_s']:g}", "RestartLubyS": f"{R['tuned_luby_unit_s']:g}",
            "RestartFixedCost": fmt(RP[fixed]["cost_per_100"], 0),
            "RestartFixedPct": fmt(RP[fixed]["saving_pct"], 0),
            "RestartLubyCost": fmt(RP[luby]["cost_per_100"], 0),
            "RestartLubyPct": fmt(RP[luby]["saving_pct"], 0),
            "RestartGiveupCost": fmt(RP["learned give-up, single run"]["cost_per_100"], 0),
            "RestartGiveupPct": fmt(RP["learned give-up, single run"]["saving_pct"], 0),
            "RestartGiveupLubyCost": fmt(RP["learned give-up + Luby restarts"]["cost_per_100"], 0),
            "RestartGiveupLubyPct": fmt(RP["learned give-up + Luby restarts"]["saving_pct"], 0),
        })

    # Retry stage: how many timeout-proxy "unsolved" problems a 20 s run rescues.
    pp_path = args.data_root / "processed" / "per_problem.parquet"
    if pp_path.exists():
        import pandas as pd
        pp = pd.read_parquet(pp_path)
        if "retried" in pp:
            n_retried = int(pp["retried"].sum())
            n_rescued = int(pp["solved_in_retry"].sum())
            m.update({"RetryN": f"{n_retried:,}", "RetryRescued": f"{n_rescued:,}",
                      "RetryRescuedPct": fmt(100 * n_rescued / max(n_retried, 1), 1),
                      "UnsolvedAfterRetryPct": fmt(100 * pp["unsolved_after_retry"].mean(), 1)})

    # Real-arm pose check (data/real_arm/check_real_poses.py)
    A = load(res / "real_arm" / "pose_check.json")
    if A:
        m.update({"ArmStates": f"{A['n_joint_states']:,}", "ArmPoses": f"{A['n_distinct_poses']:,}",
                  "ArmFreePct": fmt(100 * A["n_free"] / A["n_distinct_poses"], 1),
                  "ArmOutLimits": str(A["n_outside_limits"]), "ArmWaypoints": str(A["n_waypoints"]),
                  "ArmJointOneLo": fmt(A["joint1_range_deg"][0], 1),
                  "ArmJointOneHi": fmt(A["joint1_range_deg"][1], 1),
                  "ArmMinutes": fmt(A["duration_min"], 0)})
        days = A.get("per_day", {})
        if "2026-12-04" in days:
            m.update({"ArmPosesNov": f"{days['2026-11-21']['n_distinct_poses']:,}",
                      "ArmPosesDec": f"{days['2026-12-04']['n_distinct_poses']:,}"})

    # Real moves through the probe (scripts/27_real_moves_probe.py)
    M = load(res / "real_arm" / "real_moves.json")
    if M:
        m.update({"RealMoves": str(M["n_moves"]), "RealMovesSolved": str(M["n_probe_solved"]),
                  "RealMovesGaveUp": str(M["n_gave_up"]),
                  "RealProbeMs": fmt(M["probe_ms_median"], 1), "RealProbeMaxMs": fmt(M["probe_ms_max"], 1),
                  "RealFeatMs": fmt(M["feat_ms_median"], 1),
                  "RealSweepBlocked": str(M["n_base_sweep_blocked"]),
                  "RealTurnMaxDeg": fmt(M["base_turn_deg_max"], 0)})

    lines = ["% Generated by scripts/24_report_numbers.py from results/*.json. Do not edit."]
    lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in sorted(m.items())]
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / "numbers.tex").write_text("\n".join(lines) + "\n")

    figs = REPORT / "figures"
    figs.mkdir(exist_ok=True)
    for src in [res / "videos" / "shelf-00005-p007_BITstar.png"]:
        if src.exists():
            shutil.copy2(src, figs / src.name)
    print(f"wrote {len(m)} macros to {(REPORT / 'numbers.tex').relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
