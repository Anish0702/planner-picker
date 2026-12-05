# Prep sheet: Which Planner, and When to Give Up?

Final presentation. 19 slides, 15 minutes. Speakers: Anish Koduganti (A), Manan Tulsian (M).
The details behind each slide are in its speaker notes.

## The story in five lines

1. **Problem:** a planner can't say "no path exists", so on an impossible move the robot wastes 25 s.
2. **Dataset:** we simulated 10,000 arm moves and ran 5 planners on each (108,505 timed runs). 17% were never solved.
3. **Features:** 17 cheap numbers per move, measured in 16.5 ms before planning. The most useful is whether the upright arm can turn its base from start to goal.
4. **Use:** try RRTConnect for 0.5 s. If that fails, the features go into a model that says give up or keep going.
5. **Proof:** planning time fell from 528 s to 266 s per 100 test moves, with our own costs counted. Picking a planner barely helped. On the real arm, all 11,412 poses passed our collision model and all 188 real moves passed the quick try.

## One line per slide, with timing

| # | Slide title | Who | Time | Say this |
|---|---|---|---|---|
| 1 | Which Planner, and When to Give Up? | A | 0:20 | "We taught a robot arm when not to bother planning a move." |
| 2 | Our arm plans every move on a Raspberry Pi | A | 0:40 | "The usual habit is one planner, a fixed time limit, and a retry if it fails." |
| 3 | A planner can't tell an impossible move from a slow one | A | 0:50 | "A planner cannot say there's no path, so 1,701 of our 10,000 moves each burned 25 s and still failed." |
| 4 | What we are trying to prove | A | 0:50 | "Four questions: can we predict it, does acting on it save time, does planner choice matter, does it hold on the real arm. Answers on slides 12 to 16." |
| 5 | Earlier work on predicting planning time | A | 0:35 | "Others predict planner time or use a GPU, but nobody uses the prediction to decide when to stop." |
| 6 | Earlier work on impossible moves and restarts | A | 0:35 | "Others predict or prove a move is impossible, but they don't act on it or count their own time." |
| 7 | How the method works, in six steps | A | 0:50 | "Build moves, solve with five planners, label, measure cheap features, train, decide." |
| 8 | Our dataset: 10,000 moves, each tried by 5 planners | A | 1:00 | "10,000 moves in 2,500 workcells, 108,505 planner runs. One row is one move: input, features, planner results, label. Split by workcell." |
| 9 | The 17 cheap numbers we measure for every move | A | 1:00 | "Four groups, all measured in about 16 ms before planning. The base-turn test matters most." |
| 10 | The decision rule | A | 0:50 | "Try RRTConnect for half a second. Only if that fails do we measure features and ask the model: give up or keep going." |
| 11 | Five planners solving the same shelf move | M | 0:45 | "Same move, five planners, real speed: RRTConnect finds a path in 13.6 ms, RRT* takes 247 ms." |
| 12 | Our rule cut planning time roughly in half | M | 1:10 | "528 s down to 266 s per 100 test moves, counting our own feature and model time. Picking a planner barely moved it." |
| 13 | A blocked base turn flags 98% of impossible moves | M | 1:00 | "Of every 100 moves nobody could solve, 98 had the base turn blocked. When the turn was clear, 99 of 100 were solved. But blocked is only a warning: 71 of 100 still had a path." |
| 14 | The random forest predicted never-solved moves best | M | 0:50 | "Seven models, F1 from 0.54 to 0.67. Random forest best; clustering found no natural groups, so supervised models were needed." |
| 15 | Checking our model against the real myCobot | M | 1:00 | "Two lab days: all 11,412 real poses passed our collision model, and the quick try solved all 188 real moves, so the rule never refused a real move." |
| 16 | Where our method wins and where it loses | M | 0:50 | "PAR10 prefers always-RRTConnect, bins are uncertain, and the base limit is untested on hardware." |
| 17 | Giving up early saved far more than choosing a planner | M | 0:40 | "Next: test the base limit on the arm and time the rule on the Pi." |
| 18-19 | References | M | 0:10 | "Grouped as literature review, then methods, data and tools." |

**Total 13:55**: Anish 7:30 (slides 1-10), Manan 6:25 (slides 11-19), plus 1:05 spare for questions in a 15-minute slot. Hand over at slide 11: "Manan will show it running."

Before starting, click the video on slide 11 once in slideshow mode to make sure it plays. If it doesn't, talk over the still frame. The planning times are printed on it.

## Likely questions, short answers

**Where does your dataset come from?**
We generated it. Random workcells of four types (table, shelf, bin, fixture), 625 of each, with 3 to 16 boxes. Four moves per workcell, with goals next to objects found by inverse kinematics. PyBullet checks collisions, and OMPL's five planners each try every move twice for up to 5 s. That gives 100,000 runs, plus 8,505 retry runs of 20 s.

**What exactly is one data point?**
One move: a workcell, a start pose and a goal pose (6 joint angles each). Its row holds the 17 features, every planner's result and time, and the labels (never solved, fastest planner, retry result).

**What are the features, and why those?**
Four groups: the scene (box count, box volume, workcell type), the move size (joint distance, base-turn distance, goal's margin to the limits, manipulability), collision checks (straight line, space around start and goal), and the base-turn test. All are cheap and use only the workcell, start and goal, never anything a planner produced, so there is no leakage.

**Where are the features used?**
Three places: the 7 classifiers that predict never-solved moves (slide 14), the per-planner time and success models, and the give-up decision. The decision only computes them when the 0.5 s RRTConnect try fails, which is 33% of runs.

**What are you trying to prove?**
That on a robot that plans on a CPU, knowing when to give up saves more planning time than picking the best planner. Slide 4 lists the four questions and where each answer is.

**Why not just use a GPU planner like cuRobo?**
The arm's only computer is a Raspberry Pi, which has no NVIDIA GPU. We target CPU-only robots on purpose.

**Is "never solved" really impossible?**
Not proven. It means ten 5 s runs failed. A 20 s retry with all five planners rescued 149 of the 1,701, so the label mostly holds. It is a time-limit label, and we say so.

**Where does the 20 s retry cost come from? Isn't the result just your choice of cost?**
It is our retry time limit, fixed before the data was generated. We also scored it at 5, 10, 20 and 40 s, and the saving stayed above zero every time.

**Did you count the model's own time?**
Yes. Feature time (16.5 ms median) and model time are charged against our saving. Features are only computed when the 0.5 s probe fails, which is 33% of runs.

**Why is choosing a planner worth so little?**
RRTConnect is already fastest on most moves (5,299 of the solvable ones). Even perfect hindsight choice only gets from 528 s to 481 s per 100 moves.

**How did you avoid testing on training data?**
Train and test are split by workcell, so no test workcell appears in training. Cross-validation is GroupKFold by workcell. The test split was frozen before any planner ran.

**What is the base-turn test exactly?**
Put the arm upright and turn only the base from the start angle to the goal angle. That is about 44 collision checks. The base cannot turn all the way round (about ±168°), so a box in the way can make a move impossible.

**Your give-up model drops some solvable moves. Isn't that bad?**
It drops 9.9 of every 100 solvable moves. Each one is charged a full 20 s retry in our score, and the policy still comes out ahead.

**Why is PAR10 worse for you?**
PAR10 counts every give-up as a failure costing 10 times the time limit. It has no notion of a cheap, correct "no". We report it anyway because the algorithm-selection field uses it.

**Did you test it on the real robot?**
Yes, for geometry. We logged 161,035 joint readings on the physical arm over two lab days (21 Nov teaching, 4 Dec pick-and-place). All 11,412 distinct poses passed our collision model, none outside the joint limits. We also took the 188 moves between places where the arm stopped and ran our rule: the 0.5 s RRTConnect try solved every one (median 8.5 ms), so it never gave up on a move the arm really made.

**What did the real-arm test not cover?**
Only the table was in the scene, so those moves were easy. The base turned from -33° to 64°, so the ±168° limit is still untested. Times were measured on the laptop, not on the Pi.

**Why these five planners?**
They are standard OMPL planners of different kinds: RRTConnect (fast, two trees), RRT* and BIT* (path-optimizing), PRM (roadmap) and KPIECE1 (cell exploration). All ran with default settings.

**Why random forest over the neural network?**
It scored a slightly higher F1 (0.67 vs 0.65), is cheaper to run, and needs no tuning of a network architecture.

**Is the data simulated? Which simulator?**
Yes. PyBullet checks collisions for all data. MuJoCo is only used for replay videos. The two agreed on collision in 97.2% of 2,000 random poses, and MuJoCo never found a collision PyBullet missed.

**Where is the code?**
github.com/Anish0702/planner-picker. It has the code, data pipeline, report and slides.

## Showing the data (Team3_Dataset_and_Results.xlsx)

The orange tabs are the main story, in order. The grey tabs are extra detail.
1. **README**: the idea and the result in one line each.
2. **Dataset**: 10,000 rows, one per move. Point at the coloured column groups: ID, input (start and goal angles), the 17 features, planner results, label. Filter `unsolved = 1` to show the never-solved moves.
3. **Features**: what question each feature answers, how it is computed, its weight in the model, and its average for solved vs never-solved moves. `base_sweep_blocked` is 0.39 on solved moves and 0.87 on never-solved ones. The bottom table shows where the features are used.
4. **Models**: M1 to M15, which course unit, target column, settings.
5. **Results**: A. can we predict never-solved moves (M1-M7, best F1 0.67), B. seconds per 100 moves for every rule (528 s down to 266 s).
6. **Comparison**: head-to-head with always-RRTConnect, all 5 in parallel, the GNN picker, restarts; where ours loses; the published papers.
7. **Real_arm**: the two lab days.

Grey tabs: Summary (Excel formulas over the Dataset sheet, so sir can click a cell and see where it comes from), Data_dictionary, More_results (per-planner results, clustering, retry-cost check, unseen workcell types, restarts), Planner_runs (all 100,000 runs).

## Saying the 98% point clearly (slide 13)

"Put the arm upright and turn only the base. Of every 100 moves no planner could solve, 98 had that turn blocked. When the turn was clear, 99 of 100 moves were solved. But a blocked turn is only a warning: 71 of 100 blocked moves still had a path. So the model uses it together with the other features instead of giving up on it alone."
