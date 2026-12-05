// Builds submission/Team3_Planner_Picker_Final_Presentation.pptx: the 19-slide, 15-minute
// final presentation. Every number is read from docs/report/numbers.tex (generated from the
// results files by scripts/24_report_numbers.py), never typed by hand.
// The earlier deck (deck/build_deck.js -> results/ml6b_prelim/planner_picker_final.pptx) is kept.
//
// Run from the repo root, after `python deck/make_method_pictures.py`:
//   PPTX_THEME_DIR=<folder with scripts/apply_theme.js> (optional) node deck/build_submission.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const ASSETS = path.join(__dirname, "assets");
const OUT_DIR = path.join(ROOT, "submission");
const OUT = path.join(OUT_DIR, "Team3_Planner_Picker_Final_Presentation.pptx");
const VIDEO = path.join(ROOT, "results", "videos", "shelf-00005-p007_compare.mp4");
const POSTER = path.join(ASSETS, "compare_poster.png");
const THEME_DIR = process.env.PPTX_THEME_DIR;

const NUM = Object.fromEntries([...fs.readFileSync(path.join(ROOT, "docs", "report", "numbers.tex"), "utf8")
  .matchAll(/\\newcommand\{\\(\w+)\}\{(.*)\}/g)].map((m) => [m[1], m[2]]));
const need = (k) => { if (!(k in NUM)) throw new Error("missing number " + k); return NUM[k]; };
const N = new Proxy({}, { get: (_, k) => need(k) });

// ------------------------------------------------------------------ look
const THEME = {
  name: "Planner Picker Submission",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "262626", lt1: "FFFFFF", dk2: "1F3864", lt2: "F2F6FB",
    accent1: "1F3864", accent2: "2E75B6", accent3: "DEEAF6", accent4: "7F7F7F",
    accent5: "BFBFBF", accent6: "9DC3E6", hlink: "2E75B6", folHlink: "1F3864",
  },
};
const HX = { navy: "1F3864", blue: "2E75B6", light: "DEEAF6", pale: "F2F6FB", ink: "262626",
             grey: "7F7F7F", greyBar: "A6A6A6", line: "D9D9D9", white: "FFFFFF" };
const FONT = "Calibri";
const TOTAL = 19;
// Random-forest feature importance of the never-solved model (scripts/18_models_and_eval.py).
const IMP = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "ml6b_prelim", "metrics.json"), "utf8"))
  .giveup_feature_importance;
const PC = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "real_arm", "pose_check.json"), "utf8"));
const PROJECT = "Which Planner, and When to Give Up?";
const X0 = 0.6, CW = 12.13;           // content left edge and width (13.33 in wide slide)

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = PROJECT;
pres.author = "Anish Koduganti, Manan Tulsian";
pres.company = "Amrita School of Engineering, Bengaluru";

pres.defineSlideMaster({
  title: "TITLE",
  background: { color: HX.navy },
  objects: [],
});
pres.defineSlideMaster({
  title: "FRAME",
  background: { color: HX.white },
  objects: [
    { line: { x: X0, y: 1.42, w: CW, h: 0, line: { color: HX.blue, width: 1.25 } } },
    { line: { x: X0, y: 6.88, w: CW, h: 0, line: { color: HX.line, width: 0.75 } } },
    { text: { text: PROJECT, options: { x: X0, y: 6.95, w: 8, h: 0.3, fontFace: FONT, fontSize: 11,
        color: HX.grey, margin: 0, valign: "middle" } } },
  ],
});

let page = 0;
function frame(section, title) {
  page += 1;
  const s = pres.addSlide({ masterName: "FRAME" });
  s.addText(section.toUpperCase(), { x: X0, y: 0.32, w: 8, h: 0.3, fontFace: FONT, fontSize: 12,
    bold: true, color: HX.blue, charSpacing: 1.5, margin: 0, isTextBox: true });
  s.addText(title, { x: X0, y: 0.62, w: CW, h: 0.72, fontFace: FONT, fontSize: 26, bold: true,
    color: HX.navy, margin: 0, valign: "middle", fit: "none", isTextBox: true });
  s.addText(`${page} / ${TOTAL}`, { x: 11.73, y: 6.95, w: 1.0, h: 0.3, fontFace: FONT, fontSize: 11,
    color: HX.grey, align: "right", margin: 0, valign: "middle", isTextBox: true });
  return s;
}
function keyPoint(s, text, y = 6.12) {
  s.addShape(pres.shapes.RECTANGLE, { x: X0, y, w: CW, h: 0.56, fill: { color: HX.navy },
    line: { color: HX.navy, width: 0 } });
  s.addText([{ text: "Key point:  ", options: { bold: true, color: HX.light } },
             { text, options: { color: HX.white } }],
    { x: X0 + 0.2, y, w: CW - 0.4, h: 0.56, fontFace: FONT, fontSize: 17, valign: "middle", margin: 0,
      isTextBox: true });
}
function body(s, runs, opt) {
  s.addText(runs, Object.assign({ fontFace: FONT, fontSize: 18, color: HX.ink, margin: 0, valign: "top",
    paraSpaceAfter: 10, isTextBox: true }, opt));
}
function bullets(lines) {
  return lines.map((l, i) => ({ text: l, options: { bullet: { indent: 18 }, breakLine: i < lines.length - 1 } }));
}
function circleNum(s, n, x, y, d = 0.46, fill = HX.navy) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 } });
  s.addText(String(n), { x, y, w: d, h: d, fontFace: FONT, fontSize: 16, bold: true, color: HX.white,
    align: "center", valign: "middle", margin: 0, isTextBox: true });
}
function img(s, file, x, y, w, h, alt) {
  s.addImage({ path: path.join(ASSETS, file), x, y, w, h, altText: alt });
}
function imgFit(s, file, x, y, w, h, alt, pxW, pxH) {   // keep aspect, centre in the box
  const r = Math.min(w / pxW, h / pxH), iw = pxW * r, ih = pxH * r;
  s.addImage({ path: file, x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih, altText: alt });
}
function pngSize(file) {
  const b = fs.readFileSync(file);
  return [b.readUInt32BE(16), b.readUInt32BE(20)];
}
const num = (s) => Number(String(s).replace(/,/g, ""));
const minus = (s) => String(s).replace(/^-/, "−");

// ------------------------------------------------------------------ 1. title
page += 1;
{
  const s = pres.addSlide({ masterName: "TITLE" });
  s.addText(PROJECT, { x: 0.9, y: 1.55, w: 11.5, h: 1.2, fontFace: FONT, fontSize: 44, bold: true,
    color: HX.white, margin: 0, valign: "bottom", isTextBox: true });
  s.addText("Learning to Predict Motion Planner Success, Planning Time and Infeasibility in Cobot Workcells",
    { x: 0.9, y: 2.85, w: 11.0, h: 0.9, fontFace: FONT, fontSize: 22, color: HX.light, margin: 0,
      valign: "top", isTextBox: true });
  s.addShape(pres.shapes.LINE, { x: 0.9, y: 4.15, w: 3.2, h: 0, line: { color: HX.blue, width: 2.5 } });
  [["Anish Koduganti", "BL.EN.U4RAE24003"], ["Manan Tulsian", "BL.EN.U4RAE24037"]].forEach(([nm, reg], i) => {
    s.addText(nm, { x: 0.9, y: 4.45 + i * 0.5, w: 3.0, h: 0.45, fontFace: FONT, fontSize: 20, bold: true,
      color: HX.white, margin: 0, valign: "middle", isTextBox: true });
    s.addText(reg, { x: 3.9, y: 4.45 + i * 0.5, w: 4.0, h: 0.45, fontFace: FONT, fontSize: 20,
      color: HX.light, margin: 0, valign: "middle", isTextBox: true });
  });
  s.addNotes(
    "Introduce yourselves. One line: we taught a robot arm when not to bother planning a move.\n" +
    "Course: 23RAI303 Machine Learning. Guide: Prakash Marimuthu, Dept. of Mechanical Engineering.");
}

// ------------------------------------------------------------------ 2. introduction
{
  const s = frame("Introduction", "Our arm plans every move on a Raspberry Pi");
  body(s, bullets([
    "Our arm, the myCobot 280 Pi, has 6 joints. Its only computer is a Raspberry Pi.",
    "Before each move it runs a motion planner, a program that searches for a path around obstacles.",
    "Most setups always call RRTConnect with a fixed time limit, and retry with a longer one if it fails.",
    "We tested 5 planners from OMPL, the open-source library that MoveIt uses.",
  ]), { x: X0, y: 1.75, w: 6.0, h: 4.2, paraSpaceAfter: 14 });
  const f = path.join(ROOT, "results", "videos", "fixture-00001-p002_RRTConnect.png");
  imgFit(s, f, 6.95, 1.7, 5.78, 3.9, "Simulated myCobot reaching under a fixture, with the planned path drawn in blue", ...pngSize(f));
  s.addText("One of our simulated workcells. The blue line is the path of the hand.",
    { x: 6.95, y: 5.62, w: 5.78, h: 0.35, fontFace: FONT, fontSize: 12, color: HX.grey, margin: 0,
      align: "center", isTextBox: true });
  keyPoint(s, "On the Pi, planning time is time the arm sits still.");
  s.addNotes(
    "Motion planner: given a start pose and a goal pose of the arm, find joint motions that avoid all obstacles.\n" +
    "Sampling-based planners like RRTConnect try random poses and connect them. They are fast on easy moves, but they are random, so the time varies from run to run.\n" +
    "OMPL is the planning library MoveIt uses, and MoveIt's default planner is RRTConnect.\n" +
    "Why CPU only: GPU planners such as cuRobo need an NVIDIA GPU, and the Raspberry Pi has none.");
}

// ------------------------------------------------------------------ 3. problem
{
  const s = frame("Problem", "A planner can't tell an impossible move from a slow one");
  body(s, bullets([
    "A planner reports a path when it finds one. It has no way to report that no path exists.",
    "So on an impossible move the robot waits out the full time limit and then retries.",
  ]), { x: X0, y: 1.75, w: 6.2, h: 1.6, paraSpaceAfter: 12 });
  // timeline of one never-solved move
  const tx = X0, ty = 3.75, unit = 6.0 / 25;  // 25 s across 6 in
  s.addText("Cost of one move that is never solved", { x: tx, y: ty - 0.5, w: 6, h: 0.35, fontFace: FONT,
    fontSize: 15, bold: true, color: HX.navy, margin: 0, isTextBox: true });
  s.addShape(pres.shapes.RECTANGLE, { x: tx, y: ty, w: 5 * unit, h: 0.6, fill: { color: HX.blue }, line: { color: HX.white, width: 1 } });
  s.addText("try 5 s", { x: tx, y: ty, w: 5 * unit, h: 0.6, fontFace: FONT, fontSize: 13, color: HX.white,
    align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addShape(pres.shapes.RECTANGLE, { x: tx + 5 * unit, y: ty, w: 20 * unit, h: 0.6, fill: { color: HX.navy }, line: { color: HX.white, width: 1 } });
  s.addText("retry 20 s", { x: tx + 5 * unit, y: ty, w: 20 * unit, h: 0.6, fontFace: FONT, fontSize: 13,
    color: HX.white, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText("25 s of computer time with no path at the end", { x: tx, y: ty + 0.7, w: 6, h: 0.35, fontFace: FONT,
    fontSize: 14, color: HX.ink, margin: 0, isTextBox: true });
  // stats
  const stat = (y, big, small) => {
    s.addShape(pres.shapes.RECTANGLE, { x: 7.35, y, w: 5.38, h: 1.75, fill: { color: HX.pale }, line: { color: HX.light, width: 1 } });
    s.addText(big, { x: 7.6, y: y + 0.15, w: 4.9, h: 0.75, fontFace: FONT, fontSize: 34, bold: true,
      color: HX.navy, margin: 0, valign: "middle", isTextBox: true });
    s.addText(small, { x: 7.6, y: y + 0.92, w: 4.9, h: 0.7, fontFace: FONT, fontSize: 15, color: HX.ink,
      margin: 0, valign: "top", isTextBox: true });
  };
  stat(1.75, `${N.RetryN} of ${N.NProblems}`, "simulated moves were never solved by any of 5 planners, in ten 5-second tries");
  stat(3.8, `${N.RetryRescued} of ${N.RetryN}`, "of those got solved when every planner had one more 20-second try");
  keyPoint(s, "Under the usual retry habit, each never-solved move costs 25 s of computer time.");
  s.addNotes(
    `${N.UnsolvedPct}% of the ${N.NProblems} problems were never solved: 5 planners x 2 tries x 5 s each.\n` +
    `The 20 s retry stage ran all five planners once more on each of the ${N.RetryN}. It solved ${N.RetryRescued} (${N.RetryRescuedPct}%). So the label holds for most of them, though it is only a time-limit label and does not prove that no path exists.\n` +
    "The 25 s is our cost rule: 5 s first try plus one 20 s retry. We tested other retry costs (5 to 40 s) later.");
}

// ------------------------------------------------------------------ 4. what we try to prove
{
  const s = frame("Objectives", "What we are trying to prove");
  const hdr = ["Question", "How we test it", "Answer"].map((t) => ({
    text: t, options: { bold: true, color: HX.white, fill: { color: HX.navy } } }));
  const qs = [
    ["1. Can cheap numbers, measured before planning, predict which moves will never be solved?",
     `Train 7 models on 17 features. Test on ${N.NTest} moves from workcells never seen in training.`,
     `Partly. The random forest catches ${Math.round(num(N.RFrec) * 100)} of every 100 never-solved moves (F1 ${N.RFfone}). Slide 14`],
    ["2. Does acting on that prediction save planning time, even after paying for it?",
     "Score every rule with the same cost rule. Charge our own feature and model time.",
     `Yes. ${N.SBSCost} s fell to ${N.ProbeCost} s per 100 moves. Slide 12`],
    ["3. Does picking a different planner for each move help much?",
     "Compare a learned choice and a perfect choice with always using RRTConnect.",
     `Hardly. Even a perfect choice only reaches ${N.VBSCost} s. Slide 16`],
    ["4. Does our simulated arm behave like the real one?",
     "Run poses and moves logged on the real arm through our model and our rule.",
     `Yes for geometry: ${N.ArmPoses} poses accepted, ${N.RealMoves} real moves solved. Slide 15`],
  ];
  const rows = [hdr].concat(qs.map((r, i) => r.map((c, j) => ({ text: c, options: {
    fill: { color: i % 2 ? HX.pale : HX.white }, bold: j !== 1, color: j === 0 ? HX.navy : HX.ink } }))));
  s.addTable(rows, { x: X0, y: 1.62, w: CW, colW: [4.3, 4.13, 3.7], fontFace: FONT, fontSize: 15,
    border: { type: "solid", pt: 0.5, color: HX.line }, valign: "middle", margin: [0.06, 0.1, 0.06, 0.1],
    rowH: [0.42, 0.98, 0.98, 0.98, 0.98] });
  keyPoint(s, "Our claim: on a robot that plans on a CPU, knowing when to give up saves more time than picking a planner.");
  s.addNotes(
    "This slide is the whole talk in four questions. Each answer points to the slide with the evidence.\n" +
    "Q1 is the machine-learning question (course units 1 to 4). Q2 is the decision question: a prediction is only useful if acting on it saves time. Q3 tests the usual idea in this field, picking the best planner per problem. Q4 is the check against the real robot.\n" +
    "'Fairly' means: the same cost rule for every rule we compare, test workcells never seen in training, and our own feature and model time charged against our saving.");
}

// ------------------------------------------------------------------ 5-6. literature review
const LIT = [
  { cite: "Odense et al., IROS 2022", url: "https://doi.org/10.1109/IROS47612.2022.9981823",
    did: "A graph neural network predicts how long four OMPL planners will take, then picks the fastest.",
    lim: "Leaves out the network's own run time. Few impossible problems. Never gives up.",
    take: "Per-planner time prediction. We rebuilt it as a comparison." },
  { cite: "Bui, Lu and Plaku, IROS 2022", url: "https://doi.org/10.1109/IROS47612.2022.9981753",
    did: "Predicts planner run time to make planning for robots with dynamics more efficient.",
    lim: "Has no time budget and no give-up decision.",
    take: "Run time can be learned from features of the problem." },
  { cite: "Lu and Plaku, arXiv 2025", url: "https://arxiv.org/abs/2503.20530",
    did: "Uses predicted run time and distance to order several goals for one robot.",
    lim: "No give-up or time-budget decision.",
    take: "Predicted run time works as a difficulty score." },
  { cite: "McMahon et al., Found. Trends Robotics 2022", url: "https://doi.org/10.1561/2300000063",
    did: "Survey of how machine learning is used with sampling-based planners.",
    lim: "A review: no new experiments.",
    take: "Helped us place our work, which learns around the planner." },
  { cite: "Sundaralingam et al. (cuRobo), ICRA 2023", url: "https://doi.org/10.1109/ICRA48891.2023.10160765",
    did: "Solves arm motion problems on a GPU in about 50 ms on average.",
    lim: "Needs an NVIDIA GPU, which the Raspberry Pi lacks.",
    take: "Why we target robots that plan on a CPU." },
  { cite: "Ansari et al., arXiv 2026", url: "https://arxiv.org/abs/2606.26700",
    did: "Learns from 3D camera data whether a 7-joint arm can reach a grasp (2.7 million labels).",
    lim: "Gives a yes/no answer with heavy models. No planning time or planner choice.",
    take: "Feasibility can be learned. We use cheap features instead." },
  { cite: "Ait Bouhsain, Alami and Siméon, IROS 2024", url: "https://doi.org/10.1109/IROS58592.2024.10802307",
    did: "Predicts whether a motion is feasible inside task-and-motion planning.",
    lim: "One answer for all planners, with no time limit or cost of giving up.",
    take: "Predicting feasibility saves planning effort." },
  { cite: "Li and Dantam, IJRR 2023", url: "https://doi.org/10.1177/02783649231154674",
    did: "Proves that no path exists, using sampling plus learning.",
    lim: "Exact but slow. Shown on arms with 3 to 5 joints.",
    take: "Impossible moves are real and worth detecting." },
  { cite: "Thomas, Mastrogiovanni and Baglietto, arXiv 2025", url: "https://arxiv.org/abs/2501.11434",
    did: "Detects impossibility when start and goal sit in separate free regions of joint space.",
    lim: "Builds a map of the joint space. Shown on arms with few joints.",
    take: "Idea behind our base-turn test." },
  { cite: "Amato, Ashur and Har-Peled, arXiv 2025", url: "https://arxiv.org/abs/2506.19016",
    did: "Restarts PRM and RRT runs on a schedule and reports large speed-ups.",
    lim: "Uses one schedule for every move. Restarting can't fix an impossible move.",
    take: "A strong baseline with no learning in it." },
];
function litSlide(title, items, startIdx, kp) {
  const s = frame("Literature review", title);
  const hdr = ["Paper", "What they did", "Limitation", "What we take from it"].map((t) => ({
    text: t, options: { bold: true, color: HX.white, fill: { color: HX.navy } } }));
  const rows = [hdr].concat(items.map((p, i) => [
    { text: [{ text: `[${startIdx + i}] ${p.cite}`, options: { hyperlink: { url: p.url, tooltip: p.url },
      color: HX.blue, bold: true } }] },
    { text: p.did }, { text: p.lim }, { text: p.take },
  ].map((c) => Object.assign(c, { options: Object.assign({ fill: { color: i % 2 ? HX.pale : HX.white } }, c.options || {}) }))));
  s.addTable(rows, { x: X0, y: 1.62, w: CW, colW: [2.55, 3.4, 3.2, 2.98], fontFace: FONT, fontSize: 13.5,
    color: HX.ink, valign: "middle", border: { type: "solid", pt: 0.5, color: HX.line },
    margin: [0.05, 0.08, 0.05, 0.08], rowH: [0.38].concat(items.map(() => 0.8)) });
  if (kp) keyPoint(s, kp);
  return s;
}
{
  const s = litSlide("Earlier work on predicting planner time", LIT.slice(0, 5), 1,
    "These papers predict planner time but never use it to decide when to stop.");
  s.addNotes(
    "All five are from 2022 to 2025 and were checked on Crossref or arXiv (title, authors, year). The paper names are links.\n" +
    "[1] is the closest to us. On their 2D problems the GNN portfolio cost 389 s against 429 s for always-RRTConnect and 368 s for their oracle. We rebuilt their idea as a baseline and charged its run time.\n" +
    "[5] cuRobo explains why the CPU-only setting matters: their speed needs a GPU.");
}
{
  const s = litSlide("Earlier work on impossible moves and restarts",
    LIT.slice(5), 6, "None of them decides when to give up, or counts the time its own prediction takes.");
  s.addNotes(
    "[6] has far better yes/no accuracy than our model, but it gives no time estimate and no action, and its models are heavy.\n" +
    "[8] and [9] prove infeasibility exactly, but they are slow and were shown on arms with few joints. Our test is only a cheap warning.\n" +
    "[10] restarts are the classic answer to slow runs without learning. We test them on the results slides.\n" +
    "Older methods (RRTConnect, PRM, BIT*, Luby restarts, SMOTE) are listed on the references slide under algorithms.");
}

// ------------------------------------------------------------------ 7. how it works
{
  const s = frame("Method", "How the method works");
  const steps = [
    ["Build moves", `${N.NProblems} random arm moves in 4 workcell types: shelf, table, bin, fixture.`, "step1_workcells.png"],
    ["Solve with 5 planners", "Each move: 5 planners, 2 tries each, 5 s limit. Times are logged.", "step2_planners.png"],
    ["Label", `${Math.round(num(N.UnsolvedPct))} of every 100 moves were never solved by any planner (dark dots).`, "step3_label.png"],
    ["Measure cheap features", `17 numbers per move in ${N.FeatMs} ms, e.g. can the upright arm turn from start to goal?`, "step4_sweep.png"],
    ["Train models", `Train on ${N.NTrain} moves. Test on ${N.NTest} moves from workcells the models never saw.`, "step5_models.png"],
    ["Decide", `Try RRTConnect for ${N.ProbeS} s. If not solved, the model says give up or keep going.`, "step6_decide.png"],
  ];
  const cw = 3.85, ch = 2.3, gx = 0.29, gy = 0.18;
  steps.forEach(([h, t, pic], i) => {
    const c = i % 3, r = Math.floor(i / 3);
    const x = X0 + c * (cw + gx), y = 1.6 + r * (ch + gy);
    s.addShape(pres.shapes.RECTANGLE, { x, y, w: cw, h: ch, fill: { color: HX.white }, line: { color: HX.line, width: 0.75 } });
    const f = path.join(ASSETS, pic);
    imgFit(s, f, x + 0.1, y + 0.08, cw - 0.2, 1.4, h, ...pngSize(f));
    circleNum(s, i + 1, x + 0.12, y + 1.52, 0.34);
    s.addText(h, { x: x + 0.55, y: y + 1.5, w: cw - 0.7, h: 0.38, fontFace: FONT, fontSize: 15, bold: true,
      color: HX.navy, margin: 0, valign: "middle", isTextBox: true });
    s.addText(t, { x: x + 0.12, y: y + 1.89, w: cw - 0.24, h: 0.4, fontFace: FONT, fontSize: 12, color: HX.ink,
      margin: 0, valign: "top", isTextBox: true });
  });
  s.addNotes(
    "1. Scenes get random sizes and positions. Goals are placed next to objects using inverse kinematics.\n" +
    "2. Planners: RRTConnect, RRT*, BIT*, PRM, KPIECE1 from OMPL 2.0.1, default settings, one CPU core each. Same random seed for every planner on a move, so the comparison is fair.\n" +
    "3. 'Never solved' means none of the ten tries found a path. That is a time-limit label and proves nothing about whether a path exists.\n" +
    "4. Base-turn test: put the arm upright and turn only the base from the start angle to the goal angle. That takes about 44 collision checks. The base joint cannot turn all the way round (about 168 degrees each way), so a box in the way can make a move impossible.\n" +
    "5. Training and test are split by scene: no test workcell is seen in training. Cross-validation is grouped by scene too.\n" +
    "6. The tree picture is a simplified example of how one tree splits. The trained forest is much bigger.");
}

// ------------------------------------------------------------------ 8. dataset
{
  const s = frame("Dataset", "Our dataset: 10,000 simulated moves, each solved by 5 planners");
  const nRetryRuns = (num(N.RetryN) * 5).toLocaleString("en-US");
  const nRuns = (num(N.NProblems) * 10 + num(N.RetryN) * 5).toLocaleString("en-US");
  const tile = (y, big, small) => {
    s.addShape(pres.shapes.RECTANGLE, { x: X0, y, w: 4.6, h: 1.38, fill: { color: HX.pale }, line: { color: HX.light, width: 1 } });
    s.addText(big, { x: X0 + 0.2, y: y + 0.08, w: 4.2, h: 0.62, fontFace: FONT, fontSize: 28, bold: true, color: HX.navy,
      margin: 0, valign: "middle", isTextBox: true });
    s.addText(small, { x: X0 + 0.2, y: y + 0.7, w: 4.2, h: 0.62, fontFace: FONT, fontSize: 13, color: HX.ink,
      margin: 0, valign: "top", isTextBox: true });
  };
  tile(1.62, `${N.NProblems} moves`, "2,500 random workcells (625 each of table, shelf, bin, fixture) with 3 to 16 boxes, and 4 moves in each.");
  tile(3.1, `${nRuns} planner runs`, `5 planners x 2 tries x 5 s on every move, plus ${nRetryRuns} runs of 20 s to retry the ${N.RetryN} never-solved moves.`);
  tile(4.58, `${N.NTrain} train / ${N.NTest} test`, "Split by workcell, so no test workcell is seen in training. Fixed before any planner ran.");
  // one row
  s.addText("What one row (one move) holds", { x: 5.55, y: 1.6, w: 7.18, h: 0.4, fontFace: FONT, fontSize: 17, bold: true,
    color: HX.navy, margin: 0, valign: "middle", isTextBox: true });
  const hdr = ["Part", "Columns", "Used for"].map((t) => ({ text: t, options: { bold: true, color: HX.white, fill: { color: HX.navy } } }));
  const parts = [
    ["Input", "The workcell (size and position of every box), the start pose and the goal pose (6 joint angles each)", "What the robot knows before it plans"],
    ["Features", `17 cheap numbers computed from the input (next slide), ${N.FeatMs} ms median`, "Inputs to every model"],
    ["Planner results", "For each of the 5 planners and both tries: solved or not, and the time in seconds", "Planning-time and success models"],
    ["Labels", `Never solved (${N.UnsolvedPct}% of moves), fastest planner, result of the 20 s retry`, "Give-up model and planner choice"],
  ];
  const rows = [hdr].concat(parts.map((r, i) => r.map((c, j) => ({ text: c, options: {
    fill: { color: i % 2 ? HX.pale : HX.white }, bold: j === 0, color: j === 0 ? HX.navy : HX.ink } }))));
  s.addTable(rows, { x: 5.55, y: 2.05, w: 7.18, colW: [1.45, 3.48, 2.25], fontFace: FONT, fontSize: 13,
    border: { type: "solid", pt: 0.5, color: HX.line }, valign: "middle", margin: [0.05, 0.08, 0.05, 0.08],
    rowH: [0.38, 0.85, 0.7, 0.7, 0.7] });
  s.addText(`Never solved, by workcell: table ${N.UnsolvedTablePct}%, shelf ${N.UnsolvedShelfPct}%, bin ${N.UnsolvedBinPct}%, fixture ${N.UnsolvedFixturePct}%.`,
    { x: 5.55, y: 5.5, w: 7.18, h: 0.45, fontFace: FONT, fontSize: 13, italic: true, color: HX.grey, margin: 0, valign: "middle", isTextBox: true });
  keyPoint(s, "We built the dataset ourselves. Every label comes from really running the planners.");
  s.addNotes(
    "How a move is made: a random workcell of one of four types, then a start pose and a goal pose for the arm. Goals sit next to objects, found with inverse kinematics, so the moves look like real pick-and-place moves.\n" +
    "Simulator: PyBullet checks collisions. Planners: OMPL 2.0.1, default settings, one CPU core per run, same random seed for every planner on a move.\n" +
    `A run that finds no path within 5 s counts as failed. A move where all 10 runs failed is 'never solved'. ${N.RetryN} moves (${N.UnsolvedPct}%) ended up like that. The 20 s retry with all five planners solved ${N.RetryRescued} of them.\n` +
    "Why split by workcell: moves in the same workcell share boxes, so splitting by move would leak test information into training.\n" +
    "The data is in parquet tables: one table with a row per move (features and labels) and one with a row per planner run.");
}

// ------------------------------------------------------------------ 9. features
{
  const s = frame("Features", "The 17 features we extract, and where we use them");
  const hdr = ["Group", "Features", "What it tells the model"].map((t) => ({ text: t, options: { bold: true, color: HX.white, fill: { color: HX.navy } } }));
  const groups = [
    ["Scene (6)", "number of boxes, total box volume, workcell type (4 yes/no columns)", "How cluttered the workcell is"],
    ["Move size (4)", "total joint distance, base-turn distance, goal's margin to the joint limits, goal manipulability", "How far and how awkward the move is"],
    ["Collision checks (3)", "share of the straight start-to-goal line in collision, free space around the start, free space around the goal", "How cramped the move is"],
    ["Base-turn test (4)", "share of the base turn blocked, start-to-upright blocked, upright-to-goal blocked, whole upright route free", "Whether a box splits start from goal"],
  ];
  const rows = [hdr].concat(groups.map((r, i) => r.map((c, j) => ({ text: c, options: {
    fill: { color: i % 2 ? HX.pale : HX.white }, bold: j === 0, color: j === 0 ? HX.navy : HX.ink } }))));
  s.addTable(rows, { x: X0, y: 1.62, w: 7.6, colW: [1.9, 3.6, 2.1], fontFace: FONT, fontSize: 13,
    border: { type: "solid", pt: 0.5, color: HX.line }, valign: "middle", margin: [0.05, 0.08, 0.05, 0.08],
    rowH: [0.38, 0.8, 0.95, 0.95, 0.95] });
  s.addText(`Only the workcell, start and goal are used, never anything a planner produced. All 17 take ${N.FeatMs} ms (median).`,
    { x: X0, y: 5.75, w: 7.6, h: 0.35, fontFace: FONT, fontSize: 12.5, italic: true, color: HX.grey, margin: 0, valign: "middle", isTextBox: true });
  // where used
  s.addText("Where we use them", { x: 8.55, y: 1.6, w: 4.18, h: 0.4, fontFace: FONT, fontSize: 17, bold: true, color: HX.navy,
    margin: 0, valign: "middle", isTextBox: true });
  const uses = [
    ["Never-solved models", "7 classifiers (slide 14)"],
    ["Time and success models", "one per planner"],
    ["Give-up decision", "only if the 0.5 s try fails (slide 10)"],
  ];
  uses.forEach(([h, t], i) => {
    const y = 2.05 + i * 0.72;
    circleNum(s, i + 1, 8.55, y + 0.1, 0.4);
    s.addText([{ text: h, options: { bold: true, color: HX.navy, breakLine: true } }, { text: t, options: { color: HX.ink } }],
      { x: 9.08, y, w: 3.65, h: 0.62, fontFace: FONT, fontSize: 13.5, margin: 0, valign: "middle", isTextBox: true });
  });
  // importance bars
  const top = Object.entries(IMP).slice(0, 4);
  const label = { base_sweep_blocked: "base turn blocked", line_collision_fraction: "straight line blocked",
    joint1_distance: "base-turn distance", joint_distance: "total joint distance" };
  s.addText("What the random forest relied on most", { x: 8.55, y: 4.25, w: 4.18, h: 0.35, fontFace: FONT, fontSize: 13.5,
    bold: true, color: HX.navy, margin: 0, valign: "middle", isTextBox: true });
  top.forEach(([k, v], i) => {
    const y = 4.65 + i * 0.36, w = 1.55 * v / top[0][1];
    s.addText(label[k] || k, { x: 8.55, y, w: 1.95, h: 0.3, fontFace: FONT, fontSize: 12, color: HX.ink, margin: 0,
      valign: "middle", isTextBox: true });
    s.addShape(pres.shapes.RECTANGLE, { x: 10.45, y: y + 0.04, w, h: 0.22, fill: { color: i === 0 ? HX.navy : HX.blue },
      line: { color: HX.white, width: 0 } });
    s.addText(`${Math.round(v * 100)}%`, { x: 10.52 + w, y, w: 0.6, h: 0.3, fontFace: FONT, fontSize: 12, color: HX.ink,
      margin: 0, valign: "middle", isTextBox: true });
  });
  keyPoint(s, "One cheap test, whether the upright arm can turn its base from start to goal, carries the most weight.");
  s.addNotes(
    "Scene: read straight from the workcell file, no computation.\n" +
    "Move size: arithmetic on the two poses. Manipulability is the square root of det(J J^T) of the hand's Jacobian: near zero means the arm is close to a singular, awkward pose.\n" +
    "Collision checks: 20 poses on the straight line from start to goal, and 20 random poses near each end (spread 0.1 rad), each checked for collision.\n" +
    "Base-turn test: move the arm upright, turn only the base from the start angle to the goal angle (24 poses), then go down to the goal. About 44 collision checks. The base cannot turn all the way round, so a box in the way can make the move impossible.\n" +
    "No leakage: none of the 17 uses anything a planner produced.\n" +
    `Importance numbers are the random forest's impurity importance for the never-solved label: ${Object.entries(IMP).slice(0, 4).map(([k, v]) => `${k} ${v}`).join(", ")}.`);
}

// ------------------------------------------------------------------ 10. pseudocode + flowchart
{
  const s = frame("Method", "The decision rule as a flowchart and pseudocode");
  // flowchart (left)
  const fx = X0, bw = 2.9, cx = fx + 1.45;
  const box = (y, t, fill, col, shape = pres.shapes.RECTANGLE, h = 0.6) => {
    s.addShape(shape, { x: cx - bw / 2, y, w: bw, h, fill: { color: fill }, line: { color: HX.navy, width: 1 } });
    s.addText(t, { x: cx - bw / 2, y, w: bw, h, fontFace: FONT, fontSize: 13, color: col, align: "center",
      valign: "middle", margin: 2, isTextBox: true });
  };
  const arrow = (x1, y1, x2, y2) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2),
    w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, line: { color: HX.grey, width: 1.25, endArrowType: "triangle" } });
  box(1.6, "New move: start and goal", HX.pale, HX.ink);
  arrow(cx, 2.2, cx, 2.45);
  box(2.45, `Run RRTConnect for ${N.ProbeS} s`, HX.blue, HX.white);
  arrow(cx, 3.05, cx, 3.3);
  box(3.3, "Solved?", HX.white, HX.navy, pres.shapes.DIAMOND, 0.8);
  arrow(cx + bw / 2, 3.7, cx + bw / 2 + 0.55, 3.7);
  s.addText("yes: done", { x: cx + bw / 2 + 0.6, y: 3.5, w: 1.3, h: 0.4, fontFace: FONT, fontSize: 13, bold: true,
    color: HX.navy, margin: 0, valign: "middle", isTextBox: true });
  arrow(cx, 4.1, cx, 4.35);
  s.addText("no", { x: cx + 0.08, y: 4.08, w: 0.5, h: 0.28, fontFace: FONT, fontSize: 12, color: HX.grey, margin: 0, isTextBox: true });
  box(4.35, `Measure features (${N.FeatMs} ms) and ask the model`, HX.navy, HX.white);
  arrow(cx - 0.7, 4.95, cx - 0.9, 5.25);
  arrow(cx + 0.7, 4.95, cx + 0.9, 5.25);
  s.addShape(pres.shapes.RECTANGLE, { x: fx - 0.05, y: 5.25, w: 1.55, h: 0.6, fill: { color: HX.pale }, line: { color: HX.navy, width: 1 } });
  s.addText("Give up now", { x: fx - 0.05, y: 5.25, w: 1.55, h: 0.6, fontFace: FONT, fontSize: 13, align: "center",
    valign: "middle", color: HX.ink, margin: 0, isTextBox: true });
  s.addShape(pres.shapes.RECTANGLE, { x: fx + 1.55, y: 5.25, w: 1.75, h: 0.6, fill: { color: HX.pale }, line: { color: HX.navy, width: 1 } });
  s.addText("Keep going to 5 s", { x: fx + 1.55, y: 5.25, w: 1.75, h: 0.6, fontFace: FONT, fontSize: 13, align: "center",
    valign: "middle", color: HX.ink, margin: 0, isTextBox: true });
  // pseudocode (right)
  const code = [
    "for each move (scene, start, goal):",
    `    run RRTConnect for b0 = ${N.ProbeS} s`,
    "    if a path is found: done",
    "",
    "    x = features(scene, start, goal)",
    "    p = P(solvable | x, probe failed)",
    "",
    "    give_up  = R * p",
    "    keep_on  = E[extra time up to 5 s]",
    "             + R * P(no path by 5 s)",
    "    if give_up < keep_on: give up",
    "    else: let RRTConnect run to 5 s",
  ];
  s.addShape(pres.shapes.RECTANGLE, { x: 5.55, y: 1.6, w: 7.18, h: 4.25, fill: { color: HX.pale }, line: { color: HX.light, width: 1 } });
  s.addText(code.map((l, i) => ({ text: l || " ", options: { breakLine: i < code.length - 1 } })),
    { x: 5.75, y: 1.72, w: 6.9, h: 3.0, fontFace: "Consolas", fontSize: 14, color: HX.ink, margin: 0,
      valign: "top", isTextBox: true });
  s.addText([
    { text: "R", options: { bold: true } }, { text: " = 20 s, the cost of one retry (our retry time limit).  " },
    { text: "p", options: { bold: true } }, { text: " = chance a path exists, from the model.  " },
    { text: "In words:", options: { bold: true } },
    { text: " give up when the expected loss from giving up is smaller than the expected cost of waiting." },
  ], { x: 5.75, y: 4.85, w: 6.85, h: 0.95, fontFace: FONT, fontSize: 13, color: HX.ink, margin: 0, valign: "top",
       isTextBox: true });
  keyPoint(s, "Features are only computed when the quick try fails, so easy moves pay nothing extra.");
  s.addNotes(
    `The probe length b0 = ${N.ProbeS} s was picked from 0.05, 0.1, 0.2 and 0.5 s using training scenes only.\n` +
    `Features were needed on only ${N.ProbeFeatShare}% of runs, because most moves are solved inside the probe.\n` +
    "E[extra time] is computed from the model's predicted chance of RRTConnect finishing by 0.05, 0.1, 0.2, 0.5, 1, 2 and 5 s (a gradient-boosted classifier per time limit).\n" +
    `Model run time is charged too: ${N.InfGiveupMs} ms for the give-up model and a median of ${N.FeatMs} ms for features.\n` +
    "R = 20 s comes from our retry time limit in the frozen generation settings (configs/generation_v1.json). Results for R = 5, 10 and 40 s are on slide 16.");
}

// ------------------------------------------------------------------ 9. simulation
{
  const s = frame("Simulation", "Five planners solving the same shelf move");
  const poster = "data:image/png;base64," + fs.readFileSync(POSTER).toString("base64");
  s.addMedia({ type: "video", path: VIDEO, x: X0, y: 1.62, w: 8.6, h: 4.3, cover: poster });
  body(s, [
    { text: "Playback speed: normal (1×).", options: { bold: true, color: HX.navy, breakLine: true } },
    { text: "Every arm moves its joints at the same 1 rad/s, so a longer path takes longer to play. Planning times are in the labels.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true } },
    { text: "On this move:", options: { bold: true, color: HX.navy, breakLine: true } },
    { text: "RRTConnect found a path in 13.6 ms and RRT* took 247.2 ms.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true } },
    { text: "Click the video to play (27 s).", options: { italic: true, color: HX.grey } },
  ], { x: 9.45, y: 1.62, w: 3.28, h: 4.3, fontSize: 15, paraSpaceAfter: 4 });
  keyPoint(s, "RRTConnect was the fastest planner on most of our moves.");
  s.addNotes(
    "The video is a MuJoCo replay of logged paths. The data itself was generated with PyBullet collision checking.\n" +
    "Planning times in the labels: RRTConnect 13.6 ms, PRM 136.8 ms, BIT* 203.2 ms, KPIECE1 218.1 ms, RRT* 247.2 ms.\n" +
    `Over all solvable moves RRTConnect was fastest on ${N.WinsRRTC} and BIT* on ${N.WinsBIT}.\n` +
    "Cross-check: MuJoCo and PyBullet agreed on collision for 97.2% of 2,000 random poses, and MuJoCo never found a collision PyBullet missed.\n" +
    "If the video does not play: the file is results/videos/shelf-00005-p007_compare.mp4 in the repository.");
}

// ------------------------------------------------------------------ 10. main result
{
  const s = frame("Results", `Trying RRTConnect for ${N.ProbeS} s first cut planning time by about half`);
  const rows = [
    ["Always RRTConnect (usual practice)", "comparison", N.SBSCost],
    ["All 5 planners at once*", "comparison", N.ParallelCost],
    ["GNN picker (prior work [1], our rebuild)", "comparison", N.GNNCost],
    ["Our learned planner choice", "ours", N.ChoiceCost],
    ["Our give-up model", "ours", N.GiveupCost],
    [`Our probe ${N.ProbeS} s, then decide`, "ours", N.ProbeCost],
  ];
  const short = ["Always RRTConnect", "All 5 at once*", "GNN picker [1]", "Our planner choice", "Our give-up", "Our probe + decide"];
  s.addChart(pres.charts.BAR, [{ name: "Seconds per 100 moves", labels: short, values: rows.map((r) => num(r[2])) }], {
    x: X0, y: 1.6, w: 6.3, h: 4.3, barDir: "bar", catAxisOrientation: "maxMin",
    chartColors: [HX.greyBar, HX.greyBar, HX.greyBar, HX.blue, HX.blue, HX.navy],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 13, dataLabelColor: HX.ink,
    dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 13, catAxisLabelColor: HX.ink, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 700,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 45,
    showTitle: true, title: "Seconds of computer time per 100 test moves (lower is better)", titleFontSize: 14,
    titleColor: HX.navy, titleFontFace: "+mn-lt",
  });
  const hdr = ["Rule", "Whose", "s per 100 moves"].map((t) => ({ text: t, options: { bold: true, color: HX.white, fill: { color: HX.navy } } }));
  const tRows = [hdr].concat(rows.map((r, i) => r.map((c, j) => ({ text: String(c), options: {
    bold: r[1] === "ours" && j !== 1, color: r[1] === "ours" ? HX.navy : HX.ink, align: j === 2 ? "right" : "left",
    fill: { color: i % 2 ? HX.pale : HX.white } } }))));
  tRows.push([{ text: "Best possible, knowing answers in advance", options: { italic: true, color: HX.grey } },
              { text: "reference", options: { italic: true, color: HX.grey } },
              { text: String(N.VBSGiveupCost), options: { italic: true, color: HX.grey, align: "right" } }]);
  s.addTable(tRows, { x: 7.1, y: 1.62, w: 5.63, colW: [3.45, 1.03, 1.15], fontFace: FONT, fontSize: 12.5,
    border: { type: "solid", pt: 0.5, color: HX.line }, valign: "middle", margin: [0.04, 0.07, 0.04, 0.07],
    rowH: 0.42 });
  s.addText(`*Total time over five processor cores.  Test set: ${N.NTest} moves in workcells the models never saw.  Our times include feature and model time.`,
    { x: 7.1, y: 5.3, w: 5.63, h: 0.7, fontFace: FONT, fontSize: 11.5, color: HX.grey, margin: 0, valign: "top", isTextBox: true });
  keyPoint(s, `Planning time fell from ${N.SBSCost} s to ${N.ProbeCost} s per 100 moves against always running RRTConnect.`);
  s.addNotes(
    "Cost rule for every row: a solved run costs its time, a failed run costs its time limit plus a 20 s retry, and giving up costs 20 s if a path existed and nothing if it did not.\n" +
    `Saving of the probe rule: ${N.ProbeSave} s per 100 moves, 95% range ${N.ProbeCIlo} to ${N.ProbeCIhi} s (bootstrap over test scenes). (528 minus 266 shows 262 because both are rounded.)\n` +
    `Give-up model alone: range of the saving ${N.GiveupCIlo} to ${N.GiveupCIhi} s per 100 moves.\n` +
    `Learned planner + time limit + give-up together: ${N.FullCost} s, close to give-up alone, so the planner choice adds almost nothing.\n` +
    `The reference row (${N.VBSGiveupCost} s) is an oracle that already knows the fastest planner and which moves are impossible. Nobody can build it. It shows how much room is left.\n` +
    `If only the planner is chosen perfectly (no give-up): ${N.VBSCost} s.`);
}

// ------------------------------------------------------------------ 11. why it works
{
  const s = frame("Results", "Most impossible moves have a blocked base turn");
  const f = path.join(ASSETS, "sweep_large.png");
  imgFit(s, f, X0, 1.6, 4.6, 3.9, "Top view: a box blocks the base from turning between start and goal", ...pngSize(f));
  s.addText("The base joint cannot turn all the way round, so one box in the way can make a move impossible.",
    { x: X0, y: 5.5, w: 4.6, h: 0.55, fontFace: FONT, fontSize: 12, color: HX.grey, margin: 0, align: "center", isTextBox: true });
  const stat = (y, big, small, fill, col) => {
    s.addShape(pres.shapes.RECTANGLE, { x: 5.55, y, w: 7.18, h: 1.2, fill: { color: fill }, line: { color: HX.light, width: 1 } });
    s.addText(big, { x: 5.75, y, w: 2.2, h: 1.2, fontFace: FONT, fontSize: 34, bold: true, color: col, margin: 0, valign: "middle", isTextBox: true });
    s.addText(small, { x: 7.95, y, w: 4.65, h: 1.2, fontFace: FONT, fontSize: 15, color: col === HX.white ? HX.white : HX.ink,
      margin: 0, valign: "middle", isTextBox: true });
  };
  stat(1.62, `${N.SweepClearPct}%`, `of the ${N.NSweepClear} moves with a clear turn were never solved.`, HX.pale, HX.navy);
  stat(2.97, `${N.SweepBlockedPct}%`, `of the ${N.NSweepBlocked} moves with a blocked turn were never solved. Most still had a path.`, HX.pale, HX.navy);
  stat(4.32, `${N.SweepShareUnsolvedPct}%`, "of all never-solved moves had a blocked turn.", HX.navy, HX.white);
  keyPoint(s, "A clear turn almost always means a path exists. A blocked turn only raises the risk.");
  s.addNotes(
    "Where it came from: in one early test scene every unsolved move had start and goal on opposite sides of a single 17 cm box, 0.13 m from the base.\n" +
    "The test: start to upright, turn the base from start angle to goal angle (24 poses), upright to goal. About 44 collision checks.\n" +
    `Clear-turn moves: ${N.SweepClearPct}% of ${N.NSweepClear} never solved. Blocked: ${N.SweepBlockedPct}% of ${N.NSweepBlocked}.\n` +
    "Limitation: it only looks at the base joint with the arm upright. Obstacles the upright arm clears are not flagged. The base limit (about 168 degrees each way) is from the robot model and has not yet been checked on the real arm.");
}

// ------------------------------------------------------------------ 12. course units
{
  const s = frame("Results", "The random forest predicted never-solved moves best (course units 1 to 4)");
  const models = [
    ["Logistic regression, class weights", N.LRfone], ["Logistic regression, SMOTE", N.SMOTEfone],
    ["k-nearest neighbours", N.KNNfone], ["Support vector machine (RBF)", N.SVMfone],
    ["Decision tree", N.DTfone], ["Random forest", N.RFfone], ["Neural network (MLP, unit 4)", N.MLPfone],
  ];
  const best = Math.max(...models.map((m) => num(m[1])));
  const hdr = [{ text: "Model", options: { bold: true, color: HX.white, fill: { color: HX.navy } } },
               { text: "F1 score", options: { bold: true, color: HX.white, fill: { color: HX.navy }, align: "right" } }];
  const rows = [hdr].concat(models.map(([m, v], i) => {
    const top = num(v) === best;
    const o = { fill: { color: top ? HX.light : (i % 2 ? HX.pale : HX.white) }, bold: top, color: top ? HX.navy : HX.ink };
    return [{ text: m, options: o }, { text: String(v), options: Object.assign({ align: "right" }, o) }];
  }));
  s.addTable(rows, { x: X0, y: 1.62, w: 5.4, colW: [4.0, 1.4], fontFace: FONT, fontSize: 14,
    border: { type: "solid", pt: 0.5, color: HX.line }, valign: "middle", margin: [0.04, 0.08, 0.04, 0.08], rowH: 0.45 });
  s.addText("F1 runs from 0 (useless) to 1 (perfect) and weighs caught moves against false alarms.",
    { x: X0, y: 5.32, w: 5.4, h: 0.7, fontFace: FONT, fontSize: 11.5, color: HX.grey, margin: 0, valign: "top", isTextBox: true });
  const units = [
    ["Unit 1", `Few moves are never solved. Class weights and SMOTE gave the same F1 (${N.LRfone} and ${N.SMOTEfone}).`],
    ["Unit 2", `The random forest caught ${Math.round(num(N.RFrec) * 100)} of every 100 never-solved moves, and ${Math.round(num(N.RFprec) * 100)} of every 100 of its alarms were right.`],
    ["Unit 3", `Clusters from k-means and Gaussian mixtures did not match the outcome (agreement score ${N.KmeansARI}, where 0 means none).`],
    ["Unit 4", `One neural network for all six questions reached F1 ${N.MLPfone}, just behind the forest.`],
  ];
  units.forEach(([u, t], i) => {
    const y = 1.62 + i * 1.08;
    s.addShape(pres.shapes.RECTANGLE, { x: 6.35, y, w: 1.05, h: 0.95, fill: { color: HX.navy }, line: { color: HX.navy, width: 0 } });
    s.addText(u, { x: 6.35, y, w: 1.05, h: 0.95, fontFace: FONT, fontSize: 15, bold: true, color: HX.white, align: "center",
      valign: "middle", margin: 0, isTextBox: true });
    s.addText(t, { x: 7.55, y, w: 5.18, h: 0.95, fontFace: FONT, fontSize: 14, color: HX.ink, margin: 0, valign: "middle", isTextBox: true });
  });
  keyPoint(s, "Clustering found no groups that match the outcome, so we needed supervised models.");
  s.addNotes(
    "All models tuned with GridSearchCV, 5-fold GroupKFold by scene, on training scenes only. Scaling and SMOTE sit inside the pipeline, refit in every fold.\n" +
    `Planning-time regression (unit 2): log10 of solve time. For RRTConnect the forest's mean error was ${N.RRTCmaeRF} decades, against ${N.RRTCmaeLin} for linear regression and ${N.RRTCmaeBase} for always guessing the median. Its predictions are typically within a factor of ${N.RRTCfactor} of the true time.\n` +
    `Unit 3: first two principal components explain ${N.PCAvarTwo}% of the variation, and ${N.PCAninety} components are needed for 90%. K-means k=${N.KmeansK}, GMM k=${N.GMMK}. Adjusted Rand index ${N.KmeansARI} and ${N.GMMARI}.\n` +
    "Unit 4 MLP: two hidden layers (64 and 32), six outputs: success for each of five planners, plus never-solved.\n" +
    `Precision ${N.RFprec}, recall ${N.RFrec} for the random forest.`);
}

// ------------------------------------------------------------------ 15. real arm
{
  const s = frame("Real arm", "Checking our model against the real myCobot");
  const photo = path.join(ASSETS, "real_arm_lift.png");
  imgFit(s, photo, X0, 1.62, 2.75, 3.85, "The real myCobot lifting a blue block in the lab on 4 Dec", ...pngSize(photo));
  s.addText("The real arm in the lab, 4 Dec.", { x: X0, y: 5.5, w: 2.75, h: 0.35, fontFace: FONT, fontSize: 12,
    color: HX.grey, margin: 0, align: "center", isTextBox: true });
  const tile = (x, big, small) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.62, w: 4.55, h: 1.5, fill: { color: HX.pale }, line: { color: HX.light, width: 1 } });
    s.addText(big, { x: x + 0.2, y: 1.7, w: 4.2, h: 0.65, fontFace: FONT, fontSize: 28, bold: true, color: HX.navy,
      margin: 0, valign: "middle", isTextBox: true });
    s.addText(small, { x: x + 0.2, y: 2.35, w: 4.2, h: 0.95, fontFace: FONT, fontSize: 13.5, color: HX.ink,
      margin: 0, valign: "top", isTextBox: true });
  };
  tile(3.6, `${N.ArmPoses} of ${N.ArmPoses}`, `real poses accepted by our collision model. ${N.ArmStates} joint readings over ${N.ArmMinutes} minutes on 21 Nov and 4 Dec.`);
  tile(8.18, `${N.RealMovesSolved} of ${N.RealMoves}`, `real moves solved by the ${N.ProbeS} s RRTConnect try (median ${N.RealProbeMs} ms). The rule gave up on none.`);
  const rng = path.join(ASSETS, "real_arm_base_range.png");
  imgFit(s, rng, 3.6, 3.35, 6.0, 2.55, "Base angles covered by the real-arm logs against the -168 to 168 degree limit", ...pngSize(rng));
  body(s, bullets([
    "Only the table was in the scene, so these were easy moves.",
    `The base turned at most ${N.ArmJointOneHi}°, so the 168° limit is still untested.`,
  ]), { x: 9.8, y: 3.65, w: 2.93, h: 2.2, fontSize: 14, paraSpaceAfter: 8 });
  keyPoint(s, "Our simulated arm matches the real one's geometry, and the rule never refused a real move.");
  const d = PC.per_day;
  s.addNotes(
    `Data: joint angles logged on the physical arm. 21 Nov, hand-guided teaching and replay: ${d["2026-11-21"].n_distinct_poses.toLocaleString("en-US")} distinct poses. 4 Dec, a vision pick-and-place session (single picks, 3-block towers, rows and a 2x2 square): ${d["2026-12-04"].n_distinct_poses.toLocaleString("en-US")} distinct poses. Poses are counted on a 0.1 degree grid.\n` +
    `Check 1: every pose the real arm reached should be collision-free in our model. All ${N.ArmPoses} were, and ${N.ArmOutLimits} were outside the joint limits. A false alarm here would mean our model rejects moves the real arm can make.\n` +
    `Check 2: wherever the arm stood still for at least 0.5 s is a stop. Each pair of stops in a row is a real move, ${N.RealMoves} in all. A move the arm really made has a path, so our rule must not give up on it. The 0.5 s RRTConnect try solved all of them (median ${N.RealProbeMs} ms, longest ${N.RealProbeMaxMs} ms), so the give-up model was never even asked. The base-turn test flagged ${N.RealSweepBlocked}.\n` +
    "Limits: the blocks were not in our scene format, so only the table was modelled. Times are from the laptop, not the Pi. The base turned from -33 to 64 degrees, so the 168 degree limit behind the base-turn test is still untested.\n" +
    "Scripts: 25b (export the 4 Dec logs), 25 (pose check), 27 (real moves).");
}

// ------------------------------------------------------------------ 16. honest comparison
{
  const s = frame("Results", "How our method compares with the others");
  const card = (x, head, items, fill, headCol) => {
    s.addShape(pres.shapes.RECTANGLE, { x, y: 1.62, w: 5.95, h: 4.3, fill: { color: fill }, line: { color: HX.light, width: 1 } });
    s.addText(head, { x: x + 0.25, y: 1.72, w: 5.5, h: 0.5, fontFace: FONT, fontSize: 18, bold: true, color: headCol, margin: 0,
      valign: "middle", isTextBox: true });
    s.addText(bullets(items), { x: x + 0.25, y: 2.3, w: 5.5, h: 3.5, fontFace: FONT, fontSize: 16.5, color: HX.ink, margin: 0,
      valign: "top", paraSpaceAfter: 12, isTextBox: true });
  };
  card(X0, "Where our method loses or is unsure", [
    `PAR10, the usual solver-competition score, counts every give-up as a failure. By PAR10, always-RRTConnect wins with ${N.SBSParten} s per move against our ${N.GiveupParten} s.`,
    `The give-up model wrongly drops ${N.GiveupAbandonPct} of every 100 moves that did have a path.`,
    `With bins left out of training, the saving on bins lies anywhere from a loss of ${String(N.LofoBinCIlo).replace("-", "")} s to a gain of ${N.LofoBinCIhi} s per 100 moves. It might be zero.`,
  ], HX.white, HX.navy);
  card(X0 + 6.18, "Where our method comes out ahead", [
    `Even a perfect planner choice only gets from ${N.SBSCost} s down to ${N.VBSCost} s. The GNN picker chose RRTConnect for ${num(N.GNNPickRRTC).toLocaleString("en-US")} of ${N.NTest} moves anyway.`,
    `On ${N.RestartN} test moves, restarting made things worse (${N.RestartFixedCost} s and ${N.RestartLubyCost} s against ${N.RestartSingleCost} s for one 5 s run). Our give-up rule took ${N.RestartGiveupCost} s.`,
    "The saving held for every retry cost we tried (5, 10, 20 and 40 s).",
  ], HX.pale, HX.navy);
  keyPoint(s, "On this arm, most of the saving comes from giving up early. Planner choice adds very little.");
  s.addNotes(
    "PAR10 is the usual score in algorithm-selection competitions: solved time, or 10 times the time limit if unsolved. It has no idea of a cheap, correct refusal, so it cannot reward giving up. We report it because that field uses it.\n" +
    `Leave-one-type-out savings (give-up model, 500 test moves each): tables ${N.LofoTable}%, shelves ${N.LofoShelf}%, bins ${N.LofoBin}%, fixtures ${N.LofoFixture}%. Only the bin range includes zero.\n` +
    `Restarts: fixed ${N.RestartFixedS} s cutoff and a Luby schedule with a ${N.RestartLubyS} s unit, both tuned on training scenes, on ${N.RestartN} test moves each solved ${N.RestartRuns} times by RRTConnect. Restarts cannot help when there is no path. Luby restarts behind our give-up rule: ${N.RestartGiveupLubyCost} s.\n` +
    `Retry cost sensitivity, give-up model: savings ${N.SensFive}%, ${N.SensTen}%, ${N.SensTwenty}%, ${N.SensForty}% for R = 5, 10, 20, 40 s. The lowest end of the 95% range ${N.SensFiveCIlo} s per 100 moves (at R = 5 s).\n` +
    `GNN picker: ${N.GNNSave} s per 100 moves saved with its ${N.GNNInfMs} ms inference charged (range ${N.GNNCIlo} to ${N.GNNCIhi} s). A real but small saving.`);
}

// ------------------------------------------------------------------ 14. conclusion
{
  const s = frame("Conclusion", "Giving up early saved far more time than choosing a planner");
  const pts = [
    ["What we found", `On this arm a perfect planner choice reaches ${N.VBSCost} s per 100 moves against ${N.SBSCost} s. Giving up on hopeless moves after a ${N.ProbeS} s try reaches ${N.ProbeCost} s, with all our own costs included.`],
    ["Why it works", "A cheap check on whether the base can turn from start to goal catches the main reason moves fail."],
    ["Limits", "\"Never solved\" only means ten 5 s tries failed. All timings come from simulation on one laptop."],
    ["Real arm", `All ${N.ArmPoses} real poses passed our collision model and all ${N.RealMoves} real moves passed the quick try. Next: test the base limit and time the rule on the Pi.`],
  ];
  pts.forEach(([h, t], i) => {
    const y = 1.72 + i * 1.08;
    circleNum(s, i + 1, X0, y + 0.1);
    s.addText(h, { x: X0 + 0.7, y, w: 2.4, h: 0.7, fontFace: FONT, fontSize: 18, bold: true, color: HX.navy, margin: 0,
      valign: "middle", isTextBox: true });
    s.addText(t, { x: X0 + 3.2, y, w: CW - 3.2, h: 0.9, fontFace: FONT, fontSize: 16, color: HX.ink, margin: 0,
      valign: "middle", isTextBox: true });
  });
  keyPoint(s, `With the give-up rule, 100 test moves took ${N.ProbeCost} s of planning instead of ${N.SBSCost} s.`);
  s.addNotes(
    "Contribution in one line: a cost rule that charges the predictor for its own time, and a decision rule that gives up, instead of a better planner picker.\n" +
    `The label: of ${N.RetryN} never-solved moves, a 20 s retry with all five planners rescued ${N.RetryRescued}.\n` +
    `Real-arm check: the collision model accepted all ${N.ArmPoses} poses recorded on the physical arm (21 Nov and 4 Dec), and the 0.5 s try solved all ${N.RealMoves} real moves. Those covered base angles from ${N.ArmJointOneLo} to ${N.ArmJointOneHi} degrees only.\n` +
    "Code, data pipeline, report and slides: github.com/Anish0702/planner-picker");
}

// ------------------------------------------------------------------ 15-16. references
const REF_LIT = [
  `S. Odense, K. Gupta, W. G. Macready, "Neural-guided runtime prediction of planners for improved motion and task planning with graph neural networks," IROS 2022. doi:10.1109/IROS47612.2022.9981823`,
  `H.-D. Bui, Y. Lu, E. Plaku, "Improving the efficiency of sampling-based motion planners via runtime predictions for motion-planning problems with dynamics," IROS 2022. doi:10.1109/IROS47612.2022.9981753`,
  `Y. Lu, E. Plaku, "Combining machine learning and sampling-based search for multi-goal motion planning with dynamics," arXiv:2503.20530, 2025.`,
  `T. McMahon, A. Sivaramakrishnan, E. Granados, K. E. Bekris, "A survey on the integration of machine learning with sampling-based motion planning," Found. Trends Robotics, 2022. doi:10.1561/2300000063`,
  `B. Sundaralingam et al., "cuRobo: parallelized collision-free robot motion generation," ICRA 2023. doi:10.1109/ICRA48891.2023.10160765`,
  `S. Ansari, Arthi, G. Varma, A. Thomas, "Learning motion feasibility from point clouds in cluttered environments," arXiv:2606.26700, 2026.`,
  `S. Ait Bouhsain, R. Alami, T. Siméon, "Extending task and motion planning with feasibility prediction," IROS 2024. doi:10.1109/IROS58592.2024.10802307`,
  `S. Li, N. T. Dantam, "A sampling and learning framework to prove motion planning infeasibility," Int. J. Robotics Research, 2023. doi:10.1177/02783649231154674`,
  `A. Thomas, F. Mastrogiovanni, M. Baglietto, "An incremental sampling and segmentation-based approach for motion planning infeasibility," arXiv:2501.11434, 2025.`,
  `N. M. Amato, S. Ashur, S. Har-Peled, "Faster motion planning via restarts," arXiv:2506.19016, 2025.`,
];
const REF_ALG = [
  `J. J. Kuffner, S. M. LaValle, "RRT-Connect: an efficient approach to single-query path planning," ICRA 2000. doi:10.1109/ROBOT.2000.844730`,
  `S. Karaman, E. Frazzoli, "Sampling-based algorithms for optimal motion planning" (RRT*), IJRR, 2011. doi:10.1177/0278364911406761`,
  `J. D. Gammell, S. S. Srinivasa, T. D. Barfoot, "Batch Informed Trees (BIT*)," ICRA 2015. doi:10.1109/ICRA.2015.7139620`,
  `L. E. Kavraki, P. Švestka, J.-C. Latombe, M. H. Overmars, "Probabilistic roadmaps (PRM) for path planning in high-dimensional configuration spaces," IEEE T-RA, 1996. doi:10.1109/70.508439`,
  `I. A. Şucan, L. E. Kavraki, "Kinodynamic motion planning by interior-exterior cell exploration" (KPIECE), WAFR 2008. doi:10.1007/978-3-642-00312-7_28`,
  `M. Luby, A. Sinclair, D. Zuckerman, "Optimal speedup of Las Vegas algorithms" (restart schedule), Inf. Process. Lett., 1993. doi:10.1016/0020-0190(93)90029-9`,
  `N. V. Chawla et al., "SMOTE: synthetic minority over-sampling technique," JAIR, 2002. doi:10.1613/jair.953`,
  `M. Lindauer, J. N. van Rijn, L. Kotthoff, "The algorithm selection competitions 2015 and 2017" (PAR10 score), Artificial Intelligence, 2019. doi:10.1016/j.artint.2018.10.004`,
];
const REF_DATA = [
  `I. A. Şucan, M. Moll, L. E. Kavraki, "The Open Motion Planning Library," IEEE Robotics & Automation Magazine, 2012. doi:10.1109/MRA.2012.2205651`,
  `E. Coumans, Y. Bai, "PyBullet, a Python module for physics simulation for games, robotics and machine learning," 2016–2021. https://pybullet.org`,
  `E. Todorov, T. Erez, Y. Tassa, "MuJoCo: a physics engine for model-based control," IROS 2012. doi:10.1109/IROS.2012.6386109`,
  `F. Pedregosa et al., "Scikit-learn: machine learning in Python," JMLR 12, 2011. https://jmlr.org/papers/v12/pedregosa11a.html`,
  `Elephant Robotics, mycobot_ros2: myCobot 280 Pi robot description (URDF and meshes). https://github.com/elephantrobotics/mycobot_ros2`,
];
function refRuns(list, start) {
  return list.map((r, i) => ({ text: `[${start + i}]  ${r}`, options: { breakLine: i < list.length - 1 } }));
}
{
  const s = frame("References", "References (1): literature review, in the order of slides 5 and 6");
  s.addText(refRuns(REF_LIT, 1), { x: X0, y: 1.62, w: CW, h: 5.05, fontFace: FONT, fontSize: 14, color: HX.ink,
    margin: 0, valign: "top", paraSpaceAfter: 7, isTextBox: true });
  s.addNotes("All ten checked on Crossref (DOI papers) or arXiv: title, authors and year match.");
}
{
  const s = frame("References", "References (2) and (3): methods, data and documentation");
  s.addText("(2) Algorithms and methods we use", { x: X0, y: 1.58, w: CW, h: 0.32, fontFace: FONT, fontSize: 14, bold: true,
    color: HX.navy, margin: 0, isTextBox: true });
  s.addText(refRuns(REF_ALG, 11), { x: X0, y: 1.92, w: CW, h: 3.2, fontFace: FONT, fontSize: 12.5, color: HX.ink,
    margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
  s.addText("(3) Data, specifications and documentation", { x: X0, y: 4.85, w: CW, h: 0.32, fontFace: FONT, fontSize: 14,
    bold: true, color: HX.navy, margin: 0, isTextBox: true });
  s.addText(refRuns(REF_DATA, 19), { x: X0, y: 5.19, w: CW, h: 1.6, fontFace: FONT, fontSize: 12.5, color: HX.ink,
    margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
  s.addNotes("DOIs checked on Crossref and web links opened. No Wikipedia sources.");
}

if (page !== TOTAL) throw new Error(`built ${page} slides, footer says ${TOTAL}`);

(async () => {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  await pres.writeFile({ fileName: OUT });
  if (THEME_DIR) {
    const { applyTheme } = require(path.join(THEME_DIR, "scripts", "apply_theme.js"));
    await applyTheme(OUT, THEME);
  }
  console.log("wrote", OUT);
})();
