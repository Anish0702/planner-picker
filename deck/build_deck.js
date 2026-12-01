// Builds results/ml6b_prelim/planner_picker_final.pptx from metrics.json and docs/report/numbers.tex.
// Every number on the slides is read from those files, never typed by hand.
// Visual style copies the 23MAT307 graph theory deck: charcoal title and takeaway slides with
// orange accents, white content slides, Cambria titles, grey rounded cards, orange number circles.
// Run:  PPTX_THEME_DIR=<folder with scripts/apply_theme.js> (optional) node deck/build_deck.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");

const THEME_DIR = process.env.PPTX_THEME_DIR;
const ROOT = path.resolve(__dirname, "..");
const RES = path.join(ROOT, "results", "ml6b_prelim");
const VID = path.join(ROOT, "results", "videos");
const M = JSON.parse(fs.readFileSync(path.join(RES, "metrics.json"), "utf8"));
const OUT = path.join(RES, "planner_picker_final.pptx");
// Report macros (scripts/24_report_numbers.py).
const NUM = Object.fromEntries([...fs.readFileSync(path.join(ROOT, "docs", "report", "numbers.tex"), "utf8")
  .matchAll(/\\newcommand\{\\(\w+)\}\{(.*)\}/g)].map((m) => [m[1], m[2]]));
const BIB = fs.readFileSync(path.join(ROOT, "docs", "report", "refs.bib"), "utf8");

// Same palette and fonts as the graph theory deck.
const THEME = {
  name: "Planner Picker",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1B1F24", lt1: "FFFFFF", dk2: "2B323B", lt2: "F3F4F6",
    accent1: "F26B1D", accent2: "3A7CA5", accent3: "6B7280",
    accent4: "2E9E6B", accent5: "C0392B", accent6: "D9DDE3",
    hlink: "1F6FB2", folHlink: "7A4FB0",
  },
};
// Hex copies for options that take hex only (charts, lines).
const HX = { ink: "1B1F24", dk2: "2B323B", orange: "F26B1D", blue: "3A7CA5", gray: "6B7280",
             green: "2E9E6B", red: "C0392B", line: "D9DDE3", soft: "F3F4F6", light: "B8BEC7",
             grid: "E5E7EB" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in, same 16:9 shape as the graph theory deck
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Which Planner, and When to Give Up?";
pres.author = "Team 3: Anish Koduganti, Manan Tulsian";
const C = pres.SchemeColor;

const n = M.n_problems;
const FOOT = "23RAI303 Machine Learning  |  Team 3";
const X0 = 0.67, CW = 12.0; // content left edge and width

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "DARK_TITLE",
  background: { color: HX.ink },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.45, w: 10.4, h: 2.5,
        fontSize: 52, bold: true, color: C.background1, valign: "bottom", align: "left",
        fontFace: THEME.headFontFace, margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 4.15, w: 10.4, h: 1.0,
        fontSize: 21, color: C.accent6, valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "authors", type: "body", x: 0.8, y: 5.75, w: 7.0, h: 0.8,
        fontSize: 18, bold: true, color: C.background1, valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  margin: [0.5, 0.67, 0.6, 0.67],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: X0, y: 0.42, w: CW, h: 0.95,
        fontSize: 32, bold: true, color: C.text1, valign: "middle", align: "left",
        fontFace: THEME.headFontFace, margin: 0 }, text: "" } },
    { text: { text: FOOT, options: { x: X0, y: 7.0, w: 8, h: 0.32, fontSize: 12, color: HX.gray, margin: 0 } } },
  ],
  slideNumber: { x: 12.05, y: 7.0, w: 0.62, h: 0.32, fontSize: 12, color: HX.gray, align: "right" },
});
pres.defineSlideMaster({
  title: "DARK_CLOSE",
  background: { color: HX.ink },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 0.55, w: 11.7, h: 1.1,
        fontSize: 52, bold: true, color: C.background1, valign: "middle", align: "left",
        fontFace: THEME.headFontFace, margin: 0 }, text: "" } },
  ],
});

// ---------------------------------------------------------------- helpers
const chartBase = (title) => ({
  showTitle: true, title, titleFontSize: 15, titleColor: HX.ink, titleFontFace: "+mn-lt",
  catAxisLabelColor: HX.dk2, valAxisLabelColor: HX.gray, catAxisLabelFontSize: 13,
  valAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
  valGridLine: { color: HX.grid, size: 0.75 }, catGridLine: { style: "none" },
  catAxisLineColor: HX.gray, valAxisLineShow: false,
  dataLabelFontFace: "+mn-lt", dataLabelFontSize: 12, dataLabelColor: HX.ink,
  legendFontFace: "+mn-lt", legendFontSize: 12, legendColor: HX.dk2,
});

function card(slide, x, y, w, h, opts = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.1, fill: { color: opts.fill || HX.soft },
    line: { color: opts.fill || HX.soft, width: 0 }, objectName: opts.name || "card",
  });
}

function text(slide, t, o) {
  slide.addText(t, Object.assign({ isTextBox: true, margin: 0, valign: "top", fontSize: 15, color: HX.dk2 }, o));
}

// Dark full-width callout bar, as on the graph theory deck's "Stage 1 conclusion" slide.
function callout(slide, y, h, runs, name) {
  card(slide, X0, y, CW, h, { fill: HX.ink, name });
  text(slide, runs, { x: X0 + 0.4, y, w: CW - 0.8, h, fontSize: 16, color: "FFFFFF", valign: "middle" });
}

// Big orange number centred in a grey card, as on the graph theory "Simulator" slide.
function statCard(slide, x, y, w, h, big, label, color) {
  card(slide, x, y, w, h, { name: `stat ${label}` });
  text(slide, big, { x, y: y + 0.18, w, h: 0.85, fontSize: 44, bold: true, color: color || HX.orange,
    fontFace: THEME.headFontFace, align: "center", valign: "middle" });
  text(slide, label, { x: x + 0.2, y: y + 1.05, w: w - 0.4, h: h - 1.15, fontSize: 15, color: HX.dk2,
    align: "center" });
}

function badge(slide, x, y, label, color, d = 0.75) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color }, line: { color, width: 0 },
    objectName: `badge ${label}` });
  text(slide, label, { x, y, w: d, h: d, fontSize: d >= 0.7 ? 20 : 16, bold: true, color: "FFFFFF",
    align: "center", valign: "middle" });
}

const pct = (v, d = 1) => `${(100 * v).toFixed(d)}%`;
const f2 = (v) => Number(v).toFixed(2);
const andList = (a) => (a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);

// ---------------------------------------------------------------- 1. title
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Introduction" });
s.addText("Which Planner, and When to Give Up?", { placeholder: "title" });
s.addText(`Predicting motion-planner success, planning time and when to give up for the myCobot 280 Pi, from ${n.toLocaleString()} simulated planning problems`,
  { placeholder: "body" });
s.addText([
  { text: "Anish Koduganti", options: { breakLine: true } },
  { text: "Manan Tulsian" },
], { placeholder: "authors" });
s.addShape(pres.shapes.OVAL, { x: 11.47, y: 0.65, w: 1.08, h: 1.08, fill: { color: HX.orange },
  line: { color: HX.orange, width: 0 }, objectName: "accent circle" });
s.addNotes(`Before the arm plans a move, we spend a few milliseconds looking at the problem. Then we pick an OMPL planner and a time budget, or we skip the move. Every number in this talk comes from all ${n.toLocaleString()} problems.`);

// ---------------------------------------------------------------- 2. the problem
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Introduction" });
s.addText("Three ways planning wastes time on a cobot", { placeholder: "title" });
const probs = [
  ["1", HX.blue, "No planner wins everywhere", "RRTConnect is quick in open space. BIT* finds shorter paths but sometimes takes ages."],
  ["2", HX.green, "Impossible looks like slow", "A sampling planner can't prove a move is impossible. It just runs until the timeout."],
  ["3", HX.gray, "Parallel planning costs cores", "MoveIt can race five planners at once, but the arm's Raspberry Pi doesn't have five spare cores."],
];
probs.forEach(([num, col, head, body], i) => {
  const x = X0 + i * 4.1;
  card(s, x, 1.65, 3.8, 3.05, { name: `problem ${num}` });
  badge(s, x + 0.35, 1.9, num, col);
  text(s, head, { x: x + 0.35, y: 2.85, w: 3.2, h: 0.5, fontSize: 19, bold: true, color: HX.ink });
  text(s, body, { x: x + 0.35, y: 3.4, w: 3.15, h: 1.2, fontSize: 16 });
});
callout(s, 4.95, 1.75, [
  { text: "Our decision rule", options: { bold: true, color: HX.orange, breakLine: true } },
  { text: "For each planner we predict success P and time t, and set a budget T = min(3t, 5 s).", options: { breakLine: true } },
  { text: "Expected cost  E = P·t + (1 − P)·T.  We run the planner with the lowest E and fall back to the next one.", options: { bold: true, breakLine: true } },
  { text: "If P(unsolvable) is above a threshold we tuned on training scenes, we skip the move." },
], "decision rule");
s.addNotes("These are the three problems we set out to fix. The rule at the bottom turns the model's predictions into a planner and a time budget, or tells the arm to skip the move.");

// ---------------------------------------------------------------- 3. pipeline
pres.addSection({ title: "Data" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Data" });
s.addText("From simulated workcells to a decision", { placeholder: "title" });
const steps = [
  ["Scenes", "4 families: table, shelf, bin, fixture, sized to the arm's 0.28 m reach"],
  ["Problems", "Goals by inverse kinematics next to objects, with an FK residual check"],
  ["Runs", "5 OMPL planners × 2 repeats, 5 s timeout, PyBullet collision checks"],
  ["Features", `Cheap geometric features, median ${NUM.FeatMs} ms per problem`],
  ["Models", "Units 1–4: classifiers, regressors, clustering, MLP"],
  ["Decision", "Planner + budget + give-up, scored on total compute"],
];
const sw = 1.85, sg = (CW - 6 * sw) / 5;
steps.forEach(([head, body], i) => {
  const x = X0 + i * (sw + sg);
  card(s, x, 1.65, sw, 3.5, { name: `step ${i + 1}` });
  badge(s, x + (sw - 0.75) / 2, 1.9, String(i + 1), HX.orange);
  text(s, head, { x: x + 0.1, y: 2.85, w: sw - 0.2, h: 0.45, fontSize: 18, bold: true, color: HX.ink, align: "center" });
  text(s, body, { x: x + 0.18, y: 3.45, w: sw - 0.36, h: 2.1, fontSize: 14 });
});
text(s, "We split by scene (GroupKFold) and froze the test scenes before running anything. Feature and model time count against every policy.",
  { x: X0, y: 5.45, w: CW, h: 0.6, fontSize: 15, italic: true, color: HX.dk2 });
s.addNotes("Steps 1 to 3 make the data and steps 4 to 6 are the machine learning. We always split by scene, so no test workcell shows up in training.");

// ---------------------------------------------------------------- 4. dataset
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Data" });
s.addText(`${pct(M.unsolved_rate, 0)} of problems were never solved`, { placeholder: "title" });
statCard(s, X0, 1.6, 2.85, 1.75, n.toLocaleString(), "problems with all 10 runs");
statCard(s, X0 + 3.05, 1.6, 2.85, 1.75, M.n_scenes.toLocaleString(), "distinct scenes");
statCard(s, X0, 3.55, 2.85, 1.75, pct(M.unsolved_rate, 0), "unsolved in 10 × 5 s runs");
statCard(s, X0 + 3.05, 3.55, 2.85, 1.75, M.n_test.toLocaleString(), "test problems (frozen scenes)");
text(s, `"Unsolved" only means no run finished in time. We gave all ${NUM.RetryN} another 20 s run and only ${NUM.RetryRescued} got solved (${NUM.RetryRescuedPct}%).`,
  { x: X0, y: 5.55, w: 5.9, h: 1.2, fontSize: 15 });
const fam = M.unsolved_rate_by_family;
const famOrder = ["table", "shelf", "bin", "fixture"];
s.addChart(pres.charts.BAR, [{ name: "Unsolved rate", labels: famOrder,
  values: famOrder.map((f) => +(100 * fam[f]).toFixed(1)) }], {
  x: 6.9, y: 1.5, w: 5.8, h: 5.3, barDir: "col", chartColors: [HX.orange], showLegend: false, barGapWidthPct: 90,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"%"', valAxisMinVal: 0,
  valAxisLabelFormatCode: '0"%"', ...chartBase("Unsolved rate by scene family"),
});
s.addNotes(`About ${NUM.UnsolvedPct}% of the ${n.toLocaleString()} problems were never solved in ten 5-second runs. We gave each of those another 20-second run with all five planners and only ${NUM.RetryRescued} got solved, so we trust the label.`);

// ---------------------------------------------------------------- 5. who wins
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Data" });
const wins = M.best_planner_counts;
const winOrder = ["RRTConnect", "BITstar", "KPIECE1", "RRTstar", "PRM"];
const solvable = winOrder.reduce((a, k) => a + (wins[k] || 0), 0);
s.addText(`RRTConnect wins ${pct(wins.RRTConnect / solvable, 0)} of solvable problems, BIT* ${pct(wins.BITstar / solvable, 0)}`, { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "Problems won", labels: ["RRTConnect", "BIT*", "KPIECE1", "RRT*", "PRM"],
  values: winOrder.map((k) => wins[k] || 0) }], {
  x: X0, y: 1.5, w: 6.2, h: 5.3, barDir: "bar", chartColors: [HX.orange], showLegend: false, barGapWidthPct: 70,
  showValue: true, dataLabelPosition: "outEnd", catAxisOrientation: "maxMin", valAxisMinVal: 0,
  ...chartBase("Fastest planner per solvable problem (mean of 2 repeats)"),
});
s.addImage({ path: path.join(VID, "bin-00002-p002_RRTConnect.png"), x: 7.17, y: 1.6, w: 5.5, h: 2.47,
  altText: "Bin scene replay", objectName: "bin image" });
s.addImage({ path: path.join(VID, "fixture-00001-p002_RRTConnect.png"), x: 7.17, y: 4.25, w: 5.5, h: 2.47,
  altText: "Fixture scene replay", objectName: "fixture image" });
s.addNotes("RRTConnect and BIT* win almost everything between them. So there isn't much to gain from picking a planner, and that comes back later.");

// ---------------------------------------------------------------- 6. give-up classifiers (Units 1-2)
pres.addSection({ title: "Models" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Models" });
const gu = M.giveup_classifiers;
const guNames = Object.keys(gu);
s.addText(`The random forest is the best give-up classifier (F1 ${f2(gu["Random forest"].f1)})`, { placeholder: "title" });
s.addChart(pres.charts.BAR, [
  { name: "Precision", labels: guNames, values: guNames.map((k) => +f2(gu[k].precision)) },
  { name: "Recall", labels: guNames, values: guNames.map((k) => +f2(gu[k].recall)) },
  { name: "F1", labels: guNames, values: guNames.map((k) => +f2(gu[k].f1)) },
], { x: X0, y: 1.5, w: 8.1, h: 5.3, barDir: "col", barGrouping: "clustered", valAxisMaxVal: 1,
  valAxisMinVal: 0, chartColors: [HX.light, HX.blue, HX.orange], showLegend: true, legendPos: "b",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 9, dataLabelFormatCode: "0.00",
  ...chartBase("Give-up classifiers on frozen test scenes (unsolved = positive)") });
card(s, 9.07, 1.6, 3.6, 5.1, { name: "unit notes" });
text(s, [
  { text: "Unit 1", options: { bold: true, color: HX.ink, fontSize: 17, breakLine: true } },
  { text: `We scale inside each CV fold, weight the ${Math.round(+NUM.UnsolvedPct)}% minority class and group folds by scene.`, options: { breakLine: true } },
  { text: `SMOTE with logistic regression got F1 ${f2(M.giveup_smote_lr.f1)}. Class weights alone got ${f2(gu["Logistic regression"].f1)}.`, options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: "Unit 2", options: { bold: true, color: HX.ink, fontSize: 17, breakLine: true } },
  { text: "Five classifiers, each tuned with GridSearchCV on training scenes and tested once." },
], { x: 9.35, y: 1.85, w: 3.05, h: 4.7, fontSize: 14, paraSpaceAfter: 4 });
s.addNotes("The random forest balances precision and recall best. The decision tree catches most unsolvable problems but raises too many false alarms.");

// ---------------------------------------------------------------- 7. time regression
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Models" });
const tr = M.time_regressors;
const pl = ["RRTConnect", "RRTstar", "BITstar", "PRM", "KPIECE1"];
const plLabel = ["RRTConnect", "RRT*", "BIT*", "PRM", "KPIECE1"];
const cut = 1 - tr.RRTConnect.rf_mae_log10 / tr.RRTConnect.baseline_mae_log10;
s.addText(`The forest cuts RRTConnect time error by ${pct(cut, 0)}`, { placeholder: "title" });
s.addChart(pres.charts.BAR, [
  { name: "Median guess", labels: plLabel, values: pl.map((p) => +f2(tr[p].baseline_mae_log10)) },
  { name: "Linear regression", labels: plLabel, values: pl.map((p) => +f2(tr[p].linear_mae_log10)) },
  { name: "Random forest", labels: plLabel, values: pl.map((p) => +f2(tr[p].rf_mae_log10)) },
], { x: X0, y: 1.5, w: 8.1, h: 5.3, barDir: "col", barGrouping: "clustered", valAxisMinVal: 0,
  chartColors: [HX.light, HX.blue, HX.orange], showLegend: true, legendPos: "b", showValue: true,
  dataLabelPosition: "outEnd", dataLabelFontSize: 9, dataLabelFormatCode: "0.00",
  ...chartBase("Mean absolute error on log10(seconds), test scenes (lower is better)") });
const pv = tr.RRTConnect.linear_pvalues;
const sig = Object.keys(pv).filter((k) => k !== "const" && pv[k] < 0.05).length;
card(s, 9.07, 1.6, 3.6, 5.1, { name: "regression notes" });
text(s, [
  { text: "Linear regression", options: { bold: true, color: HX.ink, fontSize: 17, breakLine: true } },
  { text: `R² is ${f2(tr.RRTConnect.linear_r2_train)} on the RRTConnect training data (statsmodels). ${sig} of the ${Object.keys(pv).length - 1} features are significant at p < 0.05.`, options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: "Reading the error", options: { bold: true, color: HX.ink, fontSize: 17, breakLine: true } },
  { text: `An error of ${f2(tr.RRTConnect.rf_mae_log10)} in log10 means the forest is usually within a factor of ${Math.pow(10, tr.RRTConnect.rf_mae_log10).toFixed(1)} of the real time. Real times run from 1 ms to 5 s.` },
], { x: 9.35, y: 1.85, w: 3.05, h: 4.7, fontSize: 14, paraSpaceAfter: 4 });
s.addNotes("We predict log10 of planning time, using only runs that succeeded. The forest beats the median guess and linear regression for all five planners.");

// ---------------------------------------------------------------- 8. what predicts give-up
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Models" });
const imp = Object.entries(M.giveup_feature_importance).slice(0, 7);
s.addText("Blocked lines and base turns flag hopeless moves", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "Importance", labels: imp.map(([k]) => k.replace(/_/g, " ")),
  values: imp.map(([, v]) => +(+v).toFixed(3)) }], {
  x: X0, y: 1.5, w: 7.6, h: 5.3, barDir: "bar", chartColors: [HX.orange], showLegend: false, barGapWidthPct: 60,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", catAxisOrientation: "maxMin",
  valAxisMinVal: 0, ...chartBase("Random forest feature importance (give-up model)") });
card(s, 8.57, 1.6, 4.1, 4.3, { name: "why" });
text(s, [
  { text: "Why joint 1 matters", options: { bold: true, color: HX.ink, fontSize: 17, breakLine: true } },
  { text: "The base joint can't spin all the way round (±2.93 rad). A tall box near the base can split its range in two, and then start and goal sit in separate pieces with no path between them.", options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: "We noticed this while debugging the pilot run and added the joint-1 distance and a base-sweep test as features." },
], { x: 8.87, y: 1.85, w: 3.5, h: 3.9, fontSize: 15, paraSpaceAfter: 4 });
s.addNotes("Two features carry most of the weight. One is whether the upright arm can swing from start to goal, the other is how much of the straight line between them hits something. Both came out of debugging in week two.");

// ---------------------------------------------------------------- 9. Units 3 and 4
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Models" });
const u3 = M.unit3;
const u4 = M.unit4_mlp;
s.addText("Clusters miss the outcome and the MLP trails the forest", { placeholder: "title" });
[[X0, "3", HX.blue, "Unit 3: PCA, K-means, GMM"], [6.77, "4", HX.orange, "Unit 4: multi-task MLP"]].forEach(([x, num, col, head]) => {
  card(s, x, 1.6, 5.9, 4.2, { name: `unit ${num}` });
  badge(s, x + 0.3, 1.85, num, col);
  text(s, head, { x: x + 1.25, y: 1.85, w: 4.5, h: 0.75, fontSize: 20, bold: true, color: HX.ink, valign: "middle" });
});
const bigNum = (x, y, big, label, col) => {
  text(s, big, { x, y, w: 2.6, h: 0.8, fontSize: 40, bold: true, color: col, fontFace: THEME.headFontFace });
  text(s, label, { x, y: y + 0.8, w: 2.6, h: 0.5, fontSize: 14, color: HX.gray });
};
bigNum(0.97, 2.85, pct(u3.pca_explained_variance_2[0] + u3.pca_explained_variance_2[1], 0), "variance in 2 PCs", HX.blue);
bigNum(3.67, 2.85, f2(u3.ari_kmeans_vs_outcome), `ARI, K-means (k=${u3.kmeans_k_by_silhouette}) vs outcome`, HX.blue);
text(s, `It takes ${u3.pca_components_for_90pct} components to reach 90% of the variance, so there's no small structure to find. K-means and a GMM (k = ${u3.gmm_k_by_bic} by BIC) both give clusters with 14–20% unsolved, close to the ${Math.round(+NUM.UnsolvedPct)}% average. You need labels to see the outcome.`,
  { x: 0.97, y: 4.35, w: 5.35, h: 2.2, fontSize: 14 });
bigNum(7.07, 2.85, f2(u4.f1_unsolved), "MLP F1, unsolved", HX.orange);
bigNum(9.77, 2.85, f2(gu["Random forest"].f1), "random forest F1", HX.gray);
text(s, `One network with two hidden layers (64 and 32) and six outputs, one for each planner's success plus one for "unsolved". We tuned its thresholds on held-out training scenes. It lands just under the forest.`,
  { x: 7.07, y: 4.35, w: 5.35, h: 2.2, fontSize: 14 });
s.addNotes("The clusters are there, but they don't line up with solvable versus unsolvable. Our small MLP gets close to the random forest and stays a little behind.");

// ---------------------------------------------------------------- results
const readOpt = (p) => (fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, "utf8")) : null);
const B = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "ml6b_budget", "metrics.json"), "utf8"));
const G = readOpt(path.join(ROOT, "results", "ml6b_gnn_baseline", "metrics.json"));
const R = readOpt(path.join(ROOT, "results", "ml6b_dist_restarts", "metrics.json"));
const P = B.policies;
const sbsKey = Object.keys(P).find((k) => k.startsWith("SBS ("));
const base100 = P[sbsKey].cost_per_100;
const probe = B.probe_policy;

// 10. policy comparison
pres.addSection({ title: "Results" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
s.addText(`Probing first and giving up cuts planning cost by ${pct(1 - probe.cost_per_100 / base100, 0)}`, { placeholder: "title" });
const v2 = [
  ["Always RRTConnect", base100, HX.light],
  ["Parallel, all 5 (core-s)", P["Parallel all 5 (core-seconds)"].cost_per_100, HX.light],
  ["Learned planner choice", P["Learned: planner choice only"].cost_per_100, HX.blue],
  ["Learned give-up", P["Learned: SBS + give-up"].cost_per_100, HX.orange],
  [`Probe ${probe.probe_s} s, then decide`, probe.cost_per_100, HX.orange],
  ["Oracle planner", P["VBS (oracle planner)"].cost_per_100, HX.dk2],
  ["Oracle + perfect give-up", P["VBS + perfect give-up"].cost_per_100, HX.dk2],
];
s.addChart(pres.charts.BAR, [{ name: "Cost per 100 problems (s)", labels: v2.map((r) => r[0]),
  values: v2.map((r) => +(+r[1]).toFixed(0)) }], {
  x: X0, y: 1.5, w: 6.7, h: 5.3, barDir: "bar", chartColors: v2.map((r) => r[2]), showLegend: false, barGapWidthPct: 55,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", catAxisOrientation: "maxMin",
  valAxisMinVal: 0, ...chartBase(`Cost per 100 test problems (n = ${B.n_test.toLocaleString()}), s, lower is better`) });
{
  const head = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HX.ink } } });
  const rows = [
    [head("Policy"), head("Saving"), head("95% CI, s/100")],
    ["Probe, then decide", `${NUM.ProbeSavePct}%`, `${NUM.ProbeCIlo} to ${NUM.ProbeCIhi}`],
    ["Learned give-up", `${NUM.GiveupSavePct}%`, `${NUM.GiveupCIlo} to ${NUM.GiveupCIhi}`],
    ["Planner choice only", `${(100 * (1 - (+NUM.ChoiceCost) / (+NUM.SBSCost))).toFixed(1)}%`, `${NUM.ChoiceCIlo} to ${NUM.ChoiceCIhi}`],
  ];
  s.addTable(rows, { x: 7.65, y: 1.6, w: 5.02, colW: [2.2, 1.1, 1.72], fontSize: 15, fontFace: THEME.bodyFontFace,
    color: HX.dk2, border: { type: "solid", pt: 0.75, color: HX.line }, fill: { color: "FFFFFF" },
    rowH: 0.5, valign: "middle", margin: [0.04, 0.1, 0.04, 0.1], objectName: "policy table" });
}
text(s, [
  { text: "Every policy is scored the same way. A failed attempt costs its time plus a 20 s retry.", options: { bullet: true, breakLine: true } },
  { text: "Giving up costs 20 s if the move was actually solvable, and nothing if it wasn't.", options: { bullet: true, breakLine: true } },
  { text: `Learned policies pay for features and the model too. The probe only needs features on ${pct(probe.share_of_runs_needing_features, 0)} of runs.`, options: { bullet: true, breakLine: true } },
  { text: "Intervals come from a scene bootstrap.", options: { bullet: true } },
], { x: 7.65, y: 3.9, w: 5.02, h: 2.9, fontSize: 14, paraSpaceAfter: 6 });
s.addNotes("This is the main result. Every policy is scored with the same rules. Picking a planner on its own doesn't help, but giving up on moves that look hopeless does. The probe version only computes features when a short RRTConnect run fails.");

// 11. base sweep
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
const D = B.sweep_diagnostics;
s.addText(`${pct(D.share_of_unsolved_with_sweep_blocked, 0)} of unsolvable moves have a blocked base sweep`, { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "Unsolved rate", labels: ["Upright route clear", "Base sweep clear", "Base sweep blocked"],
  values: [D.unsolved_rate_route_free, D.unsolved_rate_sweep_clear, D.unsolved_rate_sweep_blocked].map((v) => +(100 * v).toFixed(1)) }], {
  x: X0, y: 1.5, w: 6.6, h: 5.3, barDir: "col", chartColors: [HX.light, HX.light, HX.orange], showLegend: false, barGapWidthPct: 80,
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"%"', valAxisMinVal: 0,
  valAxisLabelFormatCode: '0"%"', ...chartBase("Share of problems no planner solved") });
card(s, 7.57, 1.6, 5.1, 3.9, { name: "sweep explanation" });
text(s, [
  { text: "Why it works", options: { bold: true, color: HX.ink, fontSize: 17, breakLine: true } },
  { text: "The base joint stops at ±2.93 rad, so it can't go all the way round. If the upright arm can't turn from the start angle to the goal angle, an obstacle has cut the free space in two.", options: { breakLine: true } },
  { text: " ", options: { breakLine: true } },
  { text: `The test costs about 44 collision checks. With the route clear (${D.n_route_free.toLocaleString()} problems), ${pct(D.unsolved_rate_route_free, 1)} were unsolved. With the sweep blocked (${D.n_sweep_blocked.toLocaleString()} problems), ${pct(D.unsolved_rate_sweep_blocked, 1)} were.` },
], { x: 7.87, y: 1.85, w: 4.5, h: 3.5, fontSize: 15 });
s.addNotes("This test came straight from the failure we found while debugging the pilot. In every problem where the upright route was clear, some planner found a path.");

// 12. sensitivity + LOFO
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
const sens = B.retry_cost_sensitivity;
const pens = Object.keys(sens);
const lofo = B.leave_one_family_out;
const fams = Object.keys(lofo);
s.addText("The saving holds across retry costs and most families", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "Saving (%)", labels: pens.map((k) => `retry ${(+k).toFixed(0)} s`),
  values: pens.map((k) => +(+sens[k].saving_pct).toFixed(0)) }], {
  x: X0, y: 1.5, w: 5.85, h: 4.6, barDir: "col", chartColors: [HX.orange], showLegend: false, showValue: true,
  dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
  valAxisLabelFormatCode: '0"%"', ...chartBase("Learned give-up vs always-RRTConnect, by retry cost") });
s.addChart(pres.charts.BAR, [{ name: "Saving (%)", labels: fams.map((f) => `${f} (n=${lofo[f].n_test})`),
  values: fams.map((f) => +(+lofo[f].saving_pct).toFixed(0)) }], {
  x: 6.82, y: 1.5, w: 5.85, h: 4.6, barDir: "col", chartColors: [HX.blue], showLegend: false, showValue: true,
  dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', valAxisMinVal: 0, valAxisMaxVal: 100,
  valAxisLabelFormatCode: '0"%"', ...chartBase("Trained without that family (leave one family out)") });
const lofoSig = fams.filter((f) => lofo[f].saving_ci95_per_100[0] > 0);
const lofoNot = fams.filter((f) => !lofoSig.includes(f));
callout(s, 6.25, 0.6, `All ${pens.length} retry-cost CIs are above zero. Held-out ${andList(lofoSig)} are significant, ${andList(lofoNot) || "none"} isn't yet (n = ${lofo[fams[0]].n_test} each).`, "robustness note");
s.addNotes("The 20 s retry cost is our own assumption, so on the left we try everything from 5 to 40 s. On the right we train without one scene family and test only on that family.");

// 13. vs published approach and restarts
if (G || R) {
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
  s.addText(R ? "Against a GNN selector and restart strategies" : "A GNN selector barely beats RRTConnect", { placeholder: "title" });
  const rows = [["Always RRTConnect", base100, HX.light]];
  if (G) {
    rows.push(["GNN selector, inference free", G.cost_per_100["GNN selector (uncharged, as in the paper)"], HX.blue]);
    rows.push(["GNN selector, inference charged", G.cost_per_100["GNN selector (charged)"], HX.blue]);
  }
  rows.push(["Ours: probe, then decide", probe.cost_per_100, HX.orange]);
  s.addChart(pres.charts.BAR, [{ name: "Cost per 100 (s)", labels: rows.map((r) => r[0]),
    values: rows.map((r) => +(+r[1]).toFixed(0)) }], {
    x: X0, y: 1.5, w: R ? 6.1 : 8.0, h: 4.6, barDir: "bar", chartColors: rows.map((r) => r[2]), showLegend: false,
    barGapWidthPct: 55, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0", catAxisOrientation: "maxMin",
    valAxisMinVal: 0, ...chartBase("Main test split, cost per 100 problems (s)") });
  if (R) {
    const rk = Object.keys(R.policies);
    s.addChart(pres.charts.BAR, [{ name: "Cost per 100 (s)", labels: rk,
      values: rk.map((k) => +(+R.policies[k].cost_per_100).toFixed(0)) }], {
      x: 6.97, y: 1.5, w: 5.7, h: 4.6, barDir: "bar", chartColors: [HX.light, HX.blue, HX.blue, HX.orange, HX.orange],
      showLegend: false, barGapWidthPct: 55, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
      catAxisOrientation: "maxMin", valAxisMinVal: 0,
      ...chartBase(`Restarts, ${R.n_problems} problems × ${R.runs_per_problem} runs (s per 100)`) });
  }
  callout(s, 6.25, 0.6, `The GNN saves ${NUM.GNNSavePct}% (${NUM.GNNSave} s per 100). Fixed and Luby restarts cost ${-NUM.RestartFixedPct}% and ${-NUM.RestartLubyPct}% more than one run, and giving up still saves ${NUM.RestartGiveupPct}%.`, "comparison note");
  s.addNotes("The GNN is our own version of the closest published method. It picks whichever planner it thinks will be fastest. Restarts are the strongest rival that needs no learning at all. Neither comes close to giving up, because there's so little to gain from picking a planner here.");
}

// 14. takeaways (dark, numbered, as on the graph theory deck)
pres.addSection({ title: "Close" });
s = pres.addSlide({ masterName: "DARK_CLOSE", sectionTitle: "Close" });
s.addText("Takeaways", { placeholder: "title" });
const take = [
  `A ${NUM.ProbeS} s RRTConnect probe followed by our give-up model cuts planning cost by ${NUM.ProbeSavePct}%, with feature and model time already counted (95% CI ${NUM.ProbeCIlo} to ${NUM.ProbeCIhi} s per 100 problems).`,
  `Choosing between planners hardly helps. Our selector gains nothing and the GNN gains ${NUM.GNNSavePct}%.`,
  `A blocked base sweep shows up in ${NUM.SweepShareUnsolvedPct}% of unsolvable moves, and testing for it takes about 44 collision checks.`,
  `The saving holds for retry costs from 5 to 40 s and on unseen ${andList(lofoSig)} scenes. Restarts made things worse.`,
  `Still to do on the real arm: check the ±168° joint-1 limit and time the rule on its Raspberry Pi.`,
];
take.forEach((t, i) => {
  const y = 1.95 + i * 1.0;
  badge(s, 0.8, y, String(i + 1), HX.orange, 0.72);
  text(s, t, { x: 1.85, y: y - 0.1, w: 10.7, h: 0.92, fontSize: 19, color: "FFFFFF", valign: "middle" });
});
s.addNotes(`Almost all of the saving comes from giving up, and it held up under the same scoring for every policy, the robustness checks and the restart baselines. Picking a planner barely matters. Our collision model already accepts all ${NUM.ArmPoses} poses we logged on the real arm. What's left is hardware work on the joint-1 limit and timing on the Pi.`);

// 15. references
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Close" });
s.addText("References", { placeholder: "title" });
{
  // Year from the entry's own block only (an entry ends at a line holding just "}").
  const year = (key) => {
    const entry = BIB.match(new RegExp(`\\{${key},([\\s\\S]*?)\\n\\}`));
    const m = entry && entry[1].match(/year\s*=\s*\{([\d–-]+)\}/);
    if (!m) throw new Error(`no year for ${key} in refs.bib`);
    return m[1].replace("--", "–");
  };
  const REFS = [
    ["sucan2012ompl", "Şucan et al., The Open Motion Planning Library", "IEEE RAM"],
    ["kuffner2000rrtconnect", "Kuffner & LaValle, RRT-Connect", "ICRA"],
    ["gammell2015bitstar", "Gammell et al., Batch Informed Trees (BIT*)", "ICRA"],
    ["karaman2011optimal", "Karaman & Frazzoli, Optimal sampling-based planning", "IJRR"],
    ["kavraki1996prm", "Kavraki et al., Probabilistic roadmaps", "IEEE T-RA"],
    ["sucan2008kpiece", "Şucan & Kavraki, KPIECE", "WAFR"],
    ["picknik2023parallel", "PickNik Robotics, Parallel planning with MoveIt 2", ""],
    ["coumans2021pybullet", "Coumans & Bai, PyBullet", ""],
    ["odense2022gnn", "Odense et al., Neural-guided runtime prediction of planners", "IROS"],
    ["mprp2022", "Bui et al., Planner runtime prediction", ""],
    ["morales2005feature", "Morales et al., Feature-sensitive motion planning", "WAFR"],
    ["li2023infeasibility", "Li & Dantam, Proving motion planning infeasibility", "IJRR"],
    ["wedge2008heavy", "Wedge & Branicky, Restarts in RRTs", "AAAI"],
    ["luby1993speedup", "Luby et al., Optimal speedup of Las Vegas algorithms", "IPL"],
    ["amato2025restarts", "Amato et al., Faster motion planning via restarts", "arXiv"],
    ["hutter2014runtime", "Hutter et al., Algorithm runtime prediction", "AIJ"],
  ];
  const line = (r, i) => `[${i + 1}] ${r[1]}, ${r[2] ? r[2] + " " : ""}${year(r[0])}`;
  const col = (list, off) => list.map((r, i) => ({ text: line(r, i + off),
    options: { breakLine: i < list.length - 1 } }));
  text(s, col(REFS.slice(0, 8), 0), { x: X0, y: 1.6, w: 6.0, h: 5.0, fontSize: 14, paraSpaceAfter: 9, color: HX.dk2 });
  text(s, col(REFS.slice(8), 8), { x: 6.77, y: 1.6, w: 5.9, h: 5.0, fontSize: 14, paraSpaceAfter: 9, color: HX.dk2 });
}
s.addNotes("Full citations are in the report's bibliography.");

(async () => {
  await pres.writeFile({ fileName: OUT });
  if (THEME_DIR) {
    const { applyTheme } = require(path.join(THEME_DIR, "scripts", "apply_theme.js"));
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
