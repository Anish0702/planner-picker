"""GNN planner-selector baseline in the style of Odense, Gupta & Macready (IROS 2022).

Their method: a graph neural network over the scene predicts each planner's runtime and
the portfolio picks the fastest; no give-up, and inference time was not charged. This is a
re-implementation in that spirit (not their code), so the paper can compare against the
closest published approach on our data, under our cost model, WITH its inference charged.

Graph per problem: nodes = obstacles (centre, size, yaw as sin/cos) + robot link
positions at the start and at the goal (from forward kinematics); node type one-hot
{obstacle, start link, goal link}; edges = 4 nearest neighbours by position. Model: two
mean-aggregation message-passing layers, mean+max pooling, concatenated with an MLP on the
start/goal joint vectors -> 5 outputs = log10 expected cost per planner (failures count as
the 5 s cap). Selector = argmin, 5 s budget, no give-up. Single CPU thread.

Run:  OMP_NUM_THREADS=1 python scripts/23_gnn_selector_baseline.py --data-root data/ml6b
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pybullet as p  # noqa: E402
import torch  # noqa: E402
from torch import nn  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.data.problems import load_problems  # noqa: E402
from src.sim.robot import load_robot, set_config  # noqa: E402
from src.sim.scene import Scene  # noqa: E402

_spec = importlib.util.spec_from_file_location("budget", REPO_ROOT / "scripts" / "19_budget_eval.py")
budget = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(budget)

torch.set_num_threads(1)
K_NEIGHBOURS = 4
NODE_DIM = 3 + 3 + 2 + 3          # position, size, yaw sin/cos, type one-hot


def link_positions(robot, q) -> list[list[float]]:
    set_config(robot, q)
    return [list(p.getLinkState(robot.body_id, i, physicsClientId=robot.client)[4])
            for i in range(p.getNumJoints(robot.body_id, physicsClientId=robot.client))]


def build_graphs(root: Path, problem_ids: list[str]) -> tuple[list[np.ndarray], np.ndarray, np.ndarray]:
    """Node features, joint vectors and per-problem FK time (seconds)."""
    problems = {pr["problem_id"]: pr for pr in load_problems(root / "problems" / "problems.parquet")}
    client = p.connect(p.DIRECT)
    robot = load_robot(client, REPO_ROOT / "robot" / "mycobot_280_pi.urdf")
    nodes, joints, fk_time, scenes = [], [], [], {}
    try:
        for pid in problem_ids:
            pr = problems[pid]
            sid = pr["scene_id"]
            if sid not in scenes:
                scenes[sid] = Scene.load(root / "scenes" / f"{sid}.json")
            began = time.perf_counter()
            start, goal = link_positions(robot, pr["start_q"]), link_positions(robot, pr["goal_q"])
            fk_time.append(time.perf_counter() - began)
            rows = []
            for b in scenes[sid].objects:
                yaw = 2 * math.atan2(b.orientation[2], b.orientation[3])
                rows.append([*b.position, *b.size, math.sin(yaw), math.cos(yaw), 1, 0, 0])
            rows += [[*pos, 0, 0, 0, 0, 0, 0, 1, 0] for pos in start]
            rows += [[*pos, 0, 0, 0, 0, 0, 0, 0, 1] for pos in goal]
            nodes.append(np.asarray(rows, dtype=np.float32))
            joints.append(np.r_[pr["start_q"], pr["goal_q"]].astype(np.float32))
    finally:
        p.disconnect(client)
    return nodes, np.stack(joints), np.asarray(fk_time)


def batch(nodes: list[np.ndarray]):
    """Pad to a batch with a mask and a k-nearest-neighbour adjacency per graph."""
    n_max = max(len(x) for x in nodes)
    X = np.zeros((len(nodes), n_max, NODE_DIM), np.float32)
    mask = np.zeros((len(nodes), n_max), np.float32)
    A = np.zeros((len(nodes), n_max, n_max), np.float32)
    for g, x in enumerate(nodes):
        n = len(x)
        X[g, :n], mask[g, :n] = x, 1
        d = np.linalg.norm(x[:, None, :3] - x[None, :, :3], axis=2) + np.eye(n) * 1e9
        nbr = np.argsort(d, axis=1)[:, :min(K_NEIGHBOURS, n - 1)]
        for i in range(n):
            A[g, i, nbr[i]] = 1
        A[g, :n, :n] = np.maximum(A[g, :n, :n], A[g, :n, :n].T)       # undirected
    return torch.from_numpy(X), torch.from_numpy(mask), torch.from_numpy(A)


class GNNSelector(nn.Module):
    def __init__(self, hidden: int = 64, n_planners: int = 5):
        super().__init__()
        self.embed = nn.Linear(NODE_DIM, hidden)
        self.msg = nn.ModuleList([nn.Linear(2 * hidden, hidden) for _ in range(2)])
        self.joint = nn.Sequential(nn.Linear(12, hidden), nn.ReLU(), nn.Linear(hidden, hidden))
        self.head = nn.Sequential(nn.Linear(3 * hidden, hidden), nn.ReLU(), nn.Linear(hidden, n_planners))

    def forward(self, X, mask, A, J):
        h = torch.relu(self.embed(X))
        deg = A.sum(-1, keepdim=True).clamp(min=1)
        for layer in self.msg:
            h = torch.relu(layer(torch.cat([h, A @ h / deg], -1))) * mask[..., None]
        mean = h.sum(1) / mask.sum(1, keepdim=True)
        mx = (h + (mask[..., None] - 1) * 1e9).max(1).values
        return self.head(torch.cat([mean, mx, self.joint(J)], -1))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=150)
    args = parser.parse_args()
    root = args.data_root if args.data_root.is_absolute() else REPO_ROOT / args.data_root
    torch.manual_seed(0)

    prob, S, T = budget.load(root)
    tr = (prob["split"] == "train").to_numpy()
    te = ~tr
    y = np.log10(T.mean(axis=2)).astype(np.float32)                 # (n, 5) log10 mean censored cost
    nodes, J, fk_time = build_graphs(root, list(prob.index))
    # Normalise joints and targets with train statistics only.
    j_mu, j_sd = J[tr].mean(0), J[tr].std(0) + 1e-6
    y_mu, y_sd = y[tr].mean(0), y[tr].std(0) + 1e-6
    Jn, yn = (J - j_mu) / j_sd, (y - y_mu) / y_sd

    # Early stopping on 15% of the TRAIN scenes.
    scenes = prob["scene_id"].to_numpy()
    tr_scenes = np.unique(scenes[tr])
    val_scenes = set(np.random.default_rng(0).choice(tr_scenes, int(0.15 * len(tr_scenes)), replace=False))
    val = tr & np.isin(scenes, list(val_scenes))
    fit = tr & ~val
    data = {name: (batch([nodes[i] for i in np.where(m)[0]]), torch.from_numpy(Jn[m]), torch.from_numpy(yn[m]))
            for name, m in [("fit", fit), ("val", val), ("test", te)]}

    model = GNNSelector()
    opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    best, best_state, bad = np.inf, None, 0
    (Xf, Mf, Af), Jf, yf = data["fit"]
    (Xv, Mv, Av), Jv, yv = data["val"]
    began = time.perf_counter()
    for epoch in range(args.epochs):
        model.train()
        perm = torch.randperm(len(yf))
        for k in range(0, len(perm), 64):
            idx = perm[k:k + 64]
            loss = nn.functional.mse_loss(model(Xf[idx], Mf[idx], Af[idx], Jf[idx]), yf[idx])
            opt.zero_grad(); loss.backward(); opt.step()
        model.eval()
        with torch.no_grad():
            v = nn.functional.mse_loss(model(Xv, Mv, Av, Jv), yv).item()
        if v < best - 1e-4:
            best, best_state, bad = v, {k: t.clone() for k, t in model.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= 20:
                break
    model.load_state_dict(best_state)
    print(f"trained {epoch + 1} epochs in {time.perf_counter() - began:.0f} s, best val MSE {best:.3f}")

    (Xt, Mt, At), Jt, _ = data["test"]
    with torch.no_grad():
        pred = model(Xt, Mt, At, Jt).numpy() * y_sd + y_mu
    mae = float(np.mean(np.abs(pred - y[te])))
    choice = pred.argmin(axis=1)
    # Inference latency for ONE problem (graph build + forward pass), single thread.
    one = [nodes[np.where(te)[0][0]]]
    j1 = torch.from_numpy(Jn[te][:1])
    def infer():
        with torch.no_grad():
            model(*batch(one), j1)
    infer_ms = budget.latency_ms(infer)
    overhead = fk_time[te] + infer_ms / 1000

    S_te, T_te = S[te], T[te]
    solv = ~prob["unsolved"].to_numpy().astype(bool)[te]
    n = int(te.sum())
    sbs_cost = budget.evaluate([(0, budget.TIMEOUT)] * n, S_te, T_te, solv, np.zeros(n))[0]
    gnn_cost = budget.evaluate([(int(c), budget.TIMEOUT) for c in choice], S_te, T_te, solv, overhead)[0]
    gnn_free = budget.evaluate([(int(c), budget.TIMEOUT) for c in choice], S_te, T_te, solv, np.zeros(n))[0]
    orc = budget.evaluate([(int(c), budget.TIMEOUT) for c in T_te.mean(axis=2).argmin(axis=1)],
                          S_te, T_te, solv, np.zeros(n))[0]
    ci = budget.scene_bootstrap(sbs_cost - gnn_cost, prob.loc[te, "scene_id"].to_numpy())
    summary = {"n_test": n, "test_mae_log10_cost": mae, "inference_ms": infer_ms,
               "fk_ms_median": float(np.median(fk_time[te]) * 1000),
               "choice_counts": pd.Series(np.array(budget.PLANNERS)[choice]).value_counts().to_dict(),
               "cost_per_100": {"always RRTConnect": 100 * sbs_cost.mean(),
                                "GNN selector (charged)": 100 * gnn_cost.mean(),
                                "GNN selector (uncharged, as in the paper)": 100 * gnn_free.mean(),
                                "oracle planner": 100 * orc.mean()},
               "saving_vs_rrtconnect_ci95_per_100": [100 * v for v in ci]}
    for k, v in summary["cost_per_100"].items():
        print(f"  {k:<44} {v:7.1f} s/100")
    print(f"  GNN test MAE {mae:.3f} log10 s, inference {infer_ms:.2f} ms, choices {summary['choice_counts']}")
    out = REPO_ROOT / "results" / f"{root.name}_gnn_baseline"
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(summary, indent=1, default=float))
    print(f"wrote {out.relative_to(REPO_ROOT)}/metrics.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
