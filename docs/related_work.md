# Related work and positioning (drafted 18 Nov 2026)

Working notes for the paper's related-work section. Facts below were checked against the
papers' abstracts or full text on 18 Nov 2026; anything marked *unverified* still needs a
proper read before it goes into the paper. Write the final section in our own words.

## Closest work, one line each

| Work | What it does | Stronger than us | Gap we can fill |
|---|---|---|---|
| Odense, Gupta, Macready, IROS 2022 [1] | GNN predicts runtime of 4 OMPL planners (RRT, RRTConnect, TRRT, lazyRRT; 40 repeats); picks the fastest. 2D block + 7-DOF Fetch in iGibson. | 2D portfolio: GNN 389 s vs always-RRTConnect 429 s vs oracle 368 s (≈10% gain, ≈6% from oracle). | GNN inference time not charged; timeout handling not described; no give-up; only "a small number" of infeasible problems; no optimizing planners. |
| MPRP, IEEE 2022 [2]; multi-goal follow-up 2025 [3] | Supervised runtime prediction for planning with dynamics; 2025 uses it as a difficulty proxy. | Dynamics; downstream use. | No give-up, no budget, no CPU-only cost accounting. |
| Ansari et al. 2026 [4] | Point-cloud classifier: can an SBMP reach this grasp pose? 2.7M labels, AUROC 0.996. | Far better feasibility accuracy than our F1 0.66. | Binary only: no timing, no planner choice, no action; heavy models. |
| Ait Bouhsain et al., IROS 2024 [5] | Feasibility prediction inside TAMP. | Integrated in a planner. | Not per planner, no time budget. |
| Li & Dantam, IJRR 2023 [6]; 2025 follow-up [7] | Proves infeasibility (sampling + learning). | Real certificates. | 3–5 DOF, slow; not a millisecond pre-check. |
| Wedge & Branicky, AAAI 2008 [8]; Amato, Ashur, Har-Peled 2025 [9] | RRT runtimes are heavy-tailed; restarts cut mean and variance; 2025 reports ~3x speedups. | The non-learned rival to a learned budget, with zero model cost. | One schedule for every query; no give-up. |
| Morales et al., WAFR 2004/05 [10]; Choudhury et al. 2015 [11] | Planner selection by decision tree; list prediction of planners. | Prior art for the core idea. | No runtime model, no budget. |
| Algorithm selection: ASlib, Hutter et al. 2014, AS competitions [12–14] | Mature methodology: SBS/VBS, PAR10, "closed gap", runtime models with capped runs. | Standard, comparable evaluation. | Rarely used for motion planning: we adopt it. |

## Our honest position (preliminary, 2,089 problems)

- Planner choice: oracle headroom is only ~7% (131 → 122 s per 100 test problems); our
  11-forest selector costs more than it saves. On selection alone we would lose to [1].
- Feasibility: our give-up F1 0.66 is far below [4]'s AUROC 0.996 (different label, but a
  reviewer will compare).
- The opening: perfect give-up saves ~77%. No paper above combines per-planner time
  distributions, a give-up decision and full overhead accounting on CPU-only hardware.

## What makes ours better (the plan)

1. **Overhead-aware by construction**: tiny models (one tree ~0.26 ms vs one forest ~8.7 ms),
   every gain net of features + inference, timed on the Raspberry Pi.
2. **Targeted cheap features** for the dominant failure mechanism (joint 1 cannot wrap
   around, ±2.93 rad): an upright base-sweep test.
3. **Learned compute budgeting**: predict each planner's solve-time CDF up to the cap and
   choose (planner, budget) or give up by expected cost. Every run has the same 5 s cap, so
   the CDF below 5 s is observed without censoring bias; survival models are needed only
   for the 5–20 s retry region.
4. **Algorithm-selection rigor**: PAR10, closed gap, SBS/VBS, restart baselines [8, 9],
   scene-bootstrap CIs, frozen test scenes, pre-registration.
5. **Reusable assets**: the dataset in ASlib format with scenes, seeds and paths; the
   PyBullet/MuJoCo cross-engine check. (*Unverified*: no ASlib scenario for manipulator
   motion planning found in a quick search; check before claiming "first".)

## Sources

1. https://arxiv.org/abs/2207.14422 (full text: https://arxiv.org/html/2207.14422)
2. https://ieeexplore.ieee.org/document/9981753/
3. https://arxiv.org/pdf/2503.20530
4. https://arxiv.org/abs/2606.26700
5. https://www.researchgate.net/publication/387422655
6. https://dx.doi.org/10.1177/02783649231154674
7. https://arxiv.org/pdf/2501.11434
8. https://www.researchgate.net/publication/228577388
9. https://arxiv.org/abs/2506.19016
10. https://link.springer.com/chapter/10.1007/978-3-540-68405-3_18 (RESAMPL line; Morales et al. in WAFR VI, Springer 2005, pp. 361–376)
11. https://publications.ri.cmu.edu/storage/publications/pub_files/2016/5/main1.pdf
12. https://arxiv.org/pdf/1805.01214
13. https://www.cs.ubc.ca/~hoos/Publ/HutEtAl14-preprint.pdf
14. https://arxiv.org/pdf/2211.08368 (survey)
