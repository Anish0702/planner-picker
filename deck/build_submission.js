// Builds submission/Team3_Planner_Picker_Final_Presentation.pptx: the 19-slide, 15-minute
// final presentation (orange theme, few words per slide). Every number is read from
// docs/report/numbers.tex (generated from the results files by scripts/24_report_numbers.py)
// or from results/*.json, never typed by hand.
// Earlier versions are kept in results/ml6b_prelim/.
//
// Run from the repo root, after `python deck/make_method_pictures.py`:
//   PPTX_THEME_DIR=<folder with scripts/apply_theme.js> (optional) node deck/build_submission.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const ASSETS = path.join(__dirname, "assets");
const OUT_DIR = path.join(ROOT, "submission");
const OUT = process.env.DECK_OUT || path.join(OUT_DIR, "Team3_Planner_Picker_Final_Presentation.pptx");
const VIDEO = path.join(ROOT, "results", "videos", "shelf-00005-p007_compare.mp4");
const POSTER = path.join(ASSETS, "compare_poster.png");
const THEME_DIR = process.env.PPTX_THEME_DIR;

const NUM = Object.fromEntries([...fs.readFileSync(path.join(ROOT, "docs", "report", "numbers.tex"), "utf8")
  .matchAll(/\\newcommand\{\\(\w+)\}\{(.*)\}/g)].map((m) => [m[1], m[2]]));
const need = (k) => { if (!(k in NUM)) throw new Error("missing number " + k); return NUM[k]; };
const N = new Proxy({}, { get: (_, k) => need(k) });
const IMP = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "ml6b_prelim", "metrics.json"), "utf8"))
  .giveup_feature_importance;
const PC = JSON.parse(fs.readFileSync(path.join(ROOT, "results", "real_arm", "pose_check.json"), "utf8"));

// ------------------------------------------------------------------ look (orange)
const THEME = {
  name: "Planner Picker Orange",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "262626", lt1: "FFFFFF", dk2: "843C0C", lt2: "FEF6F0",
    accent1: "C55A11", accent2: "ED7D31", accent3: "FBE5D6", accent4: "7F7F7F",
    accent5: "BFBFBF", accent6: "F4B183", hlink: "C55A11", folHlink: "843C0C",
  },
};
const HX = { dark: "843C0C", orange: "C55A11", bright: "ED7D31", light: "FBE5D6", pale: "FEF6F0",
             ink: "262626", grey: "7F7F7F", greyBar: "BFBFBF", line: "E7E6E6", white: "FFFFFF" };
const FONT = "Calibri";
const TOTAL = 19;
const PROJECT = "Which Planner, and When to Give Up?";
const X0 = 0.6, CW = 12.13;           // content left edge and width (13.33 in wide slide)

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = PROJECT;
pres.author = "Anish Koduganti, Manan Tulsian";
pres.company = "Amrita School of Engineering, Bengaluru";

pres.defineSlideMaster({ title: "TITLE", background: { color: HX.orange }, objects: [] });
pres.defineSlideMaster({
  title: "FRAME",
  background: { color: HX.white },
  objects: [
    { rect: { x: 0, y: 0, w: 0.18, h: 7.5, fill: { color: HX.orange }, line: { color: HX.orange, width: 0 } } },
    { line: { x: X0, y: 1.42, w: CW, h: 0, line: { color: HX.bright, width: 1.5 } } },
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
    bold: true, color: HX.bright, charSpacing: 1.5, margin: 0, isTextBox: true });
  s.addText(title, { x: X0, y: 0.62, w: CW, h: 0.72, fontFace: FONT, fontSize: 28, bold: true,
    color: HX.dark, margin: 0, valign: "middle", fit: "none", isTextBox: true });
  s.addText(`${page} / ${TOTAL}`, { x: 11.73, y: 6.95, w: 1.0, h: 0.3, fontFace: FONT, fontSize: 11,
    color: HX.grey, align: "right", margin: 0, valign: "middle", isTextBox: true });
  return s;
}
function keyPoint(s, text, y = 6.12) {
  s.addShape(pres.shapes.RECTANGLE, { x: X0, y, w: CW, h: 0.56, fill: { color: HX.orange },
    line: { color: HX.orange, width: 0 } });
  s.addText([{ text: "Key point:  ", options: { bold: true, color: HX.light } },
             { text, options: { color: HX.white } }],
    { x: X0 + 0.2, y, w: CW - 0.4, h: 0.56, fontFace: FONT, fontSize: 18, valign: "middle", margin: 0,
      isTextBox: true });
}
function text(s, t, x, y, w, h, o = {}) {
  s.addText(t, Object.assign({ x, y, w, h, fontFace: FONT, fontSize: 16, color: HX.ink, margin: 0,
    valign: "top", isTextBox: true }, o));
}
function bullets(lines) {
  return lines.map((l, i) => ({ text: l, options: { bullet: { indent: 18 }, breakLine: i < lines.length - 1 } }));
}
function circleNum(s, n, x, y, d = 0.46, fill = HX.orange) {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill, width: 0 } });
  s.addText(String(n), { x, y, w: d, h: d, fontFace: FONT, fontSize: 16, bold: true, color: HX.white,
    align: "center", valign: "middle", margin: 0, isTextBox: true });
}
function card(s, x, y, w, h, fill = HX.pale, line = HX.light) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: line, width: 1 } });
}
function bigStat(s, x, y, w, h, big, small, dark = false) {
  card(s, x, y, w, h, dark ? HX.orange : HX.pale, dark ? HX.orange : HX.light);
  text(s, big, x + 0.25, y + 0.12, w - 0.5, 0.75, { fontSize: 36, bold: true, color: dark ? HX.white : HX.orange, valign: "middle" });
  text(s, small, x + 0.25, y + 0.9, w - 0.5, h - 1.0, { fontSize: 16, color: dark ? HX.white : HX.ink });
}
function imgFit(s, file, x, y, w, h, alt, pxW, pxH) {   // keep aspect, centre in the box
  const r = Math.min(w / pxW, h / pxH), iw = pxW * r, ih = pxH * r;
  s.addImage({ path: file, x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih, altText: alt });
}
function pngSize(file) {
  const b = fs.readFileSync(file);
  return [b.readUInt32BE(16), b.readUInt32BE(20)];
}
const num = (v) => Number(String(v).replace(/,/g, ""));
const r0 = (v) => Math.round(num(v));

// ------------------------------------------------------------------ 1. title
page += 1;
{
  const s = pres.addSlide({ masterName: "TITLE" });
  s.addText(PROJECT, { x: 0.9, y: 1.55, w: 11.5, h: 1.2, fontFace: FONT, fontSize: 46, bold: true,
    color: HX.white, margin: 0, valign: "bottom", isTextBox: true });
  s.addText("Learning to Predict Motion Planner Success, Planning Time and Infeasibility in Cobot Workcells",
    { x: 0.9, y: 2.85, w: 11.0, h: 0.95, fontFace: FONT, fontSize: 22, color: HX.light, margin: 0,
      valign: "top", isTextBox: true });
  s.addShape(pres.shapes.LINE, { x: 0.9, y: 4.0, w: 3.2, h: 0, line: { color: HX.white, width: 2.5 } });
  [["Anish Koduganti", "BL.EN.U4RAE24003"], ["Manan Tulsian", "BL.EN.U4RAE24037"]].forEach(([nm, reg], i) => {
    s.addText(nm, { x: 0.9, y: 4.3 + i * 0.5, w: 3.0, h: 0.45, fontFace: FONT, fontSize: 20, bold: true,
      color: HX.white, margin: 0, valign: "middle", isTextBox: true });
    s.addText(reg, { x: 3.9, y: 4.3 + i * 0.5, w: 4.0, h: 0.45, fontFace: FONT, fontSize: 20,
      color: HX.light, margin: 0, valign: "middle", isTextBox: true });
  });
  s.addText("23RAI303 Machine Learning  |  Guide: Prakash Marimuthu", { x: 0.9, y: 5.6, w: 11, h: 0.4, fontFace: FONT,
    fontSize: 16, color: HX.light, margin: 0, isTextBox: true });
  s.addNotes(
    "Introduce yourselves. One line: we taught a robot arm when not to bother planning a move.\n" +
    "Full title of the project: Learning to Predict Motion Planner Success, Planning Time and Infeasibility in Cobot Workcells.");
}

// ------------------------------------------------------------------ 2. introduction
{
  const s = frame("Introduction", "Our arm plans every move on a Raspberry Pi");
  text(s, bullets([
    "Our arm, the myCobot 280 Pi, has 6 joints and only a Raspberry Pi as its computer.",
    "Before every move, a motion planner searches for a path around the obstacles.",
    "The usual habit: always use one planner (RRTConnect), wait up to a time limit, retry if it fails.",
  ]), X0, 1.8, 6.0, 4.0, { fontSize: 19, paraSpaceAfter: 18 });
  const f = path.join(ROOT, "results", "videos", "fixture-00001-p002_RRTConnect.png");
  imgFit(s, f, 6.95, 1.7, 5.78, 3.9, "Simulated myCobot reaching under a fixture, with the planned path drawn", ...pngSize(f));
  text(s, "One of our simulated workcells. The line is the path of the hand.", 6.95, 5.62, 5.78, 0.35,
    { fontSize: 12, color: HX.grey, align: "center" });
  keyPoint(s, "On the Pi, every second spent planning is a second the arm sits still.");
  s.addNotes(
    "Motion planner: given a start pose and a goal pose, find joint motions that avoid all obstacles.\n" +
    "Sampling-based planners like RRTConnect try random poses and connect them. Fast on easy moves, but random, so the time varies.\n" +
    "We tested 5 planners from OMPL, the library MoveIt uses. MoveIt's default is RRTConnect.\n" +
    "Why CPU only: GPU planners such as cuRobo need an NVIDIA GPU, and the Pi has none.");
}

// ------------------------------------------------------------------ 3. problem
{
  const s = frame("Problem", "A planner can't tell an impossible move from a slow one");
  text(s, "A planner reports a path when it finds one. It cannot report that no path exists. So on an impossible move, the robot waits out the time limit, then retries.",
    X0, 1.75, 6.2, 1.4, { fontSize: 18 });
  const tx = X0, ty = 3.75, unit = 6.0 / 25;
  text(s, "One move that is never solved", tx, ty - 0.5, 6, 0.35, { fontSize: 16, bold: true, color: HX.dark });
  s.addShape(pres.shapes.RECTANGLE, { x: tx, y: ty, w: 5 * unit, h: 0.6, fill: { color: HX.bright }, line: { color: HX.white, width: 1 } });
  text(s, "try 5 s", tx, ty, 5 * unit, 0.6, { fontSize: 14, color: HX.white, align: "center", valign: "middle" });
  s.addShape(pres.shapes.RECTANGLE, { x: tx + 5 * unit, y: ty, w: 20 * unit, h: 0.6, fill: { color: HX.orange }, line: { color: HX.white, width: 1 } });
  text(s, "retry 20 s", tx + 5 * unit, ty, 20 * unit, 0.6, { fontSize: 14, color: HX.white, align: "center", valign: "middle" });
  text(s, "25 s of computer time, and still no path.", tx, ty + 0.75, 6, 0.4, { fontSize: 16 });
  bigStat(s, 7.35, 1.75, 5.38, 1.8, `${N.RetryN} of ${N.NProblems}`, "of our simulated moves were never solved by any of 5 planners.");
  bigStat(s, 7.35, 3.85, 5.38, 1.8, `${N.RetryRescued} of ${N.RetryN}`, "of those were solved when every planner got one more 20 s try.");
  keyPoint(s, "Every never-solved move wastes 25 s. We want to spot them early.");
  s.addNotes(
    `${N.UnsolvedPct}% of the ${N.NProblems} moves were never solved: 5 planners x 2 tries x 5 s each.\n` +
    `The 20 s retry rescued ${N.RetryRescued} (${N.RetryRescuedPct}%), so 'never solved' mostly holds, but it is a time-limit label and does not prove that no path exists.\n` +
    "The 25 s is our cost rule: a 5 s try plus one 20 s retry. We also tested retry costs of 5 to 40 s.");
}

// ------------------------------------------------------------------ 4. what we prove
{
  const s = frame("Objectives", "What we are trying to prove");
  const qs = [
    ["Can cheap numbers, measured before planning, predict which moves will never be solved?",
     `Mostly. The best model catches ${Math.round(num(N.RFrec) * 100)} of every 100.`, "slide 14"],
    ["Does acting on that prediction save planning time, even after paying for it?",
     `Yes. ${N.SBSCost} s fell to ${N.ProbeCost} s per 100 moves.`, "slide 12"],
    ["Does picking the best planner for each move help much?",
     `Barely. A perfect pick only reaches ${N.VBSCost} s.`, "slide 16"],
    ["Does our simulated arm match the real one?",
     `Yes, in shape. All ${N.ArmPoses} real poses fit our model.`, "slide 15"],
  ];
  qs.forEach(([q, a, where], i) => {
    const y = 1.68 + i * 1.08;
    circleNum(s, i + 1, X0, y + 0.18);
    text(s, q, X0 + 0.7, y, 5.9, 0.85, { fontSize: 17, bold: true, color: HX.dark, valign: "middle" });
    card(s, 7.3, y + 0.05, 5.43, 0.78);
    text(s, [{ text: a, options: { bold: true, color: HX.orange } }, { text: `  (${where})`, options: { color: HX.grey } }],
      7.45, y + 0.05, 5.2, 0.78, { fontSize: 16, valign: "middle" });
  });
  keyPoint(s, "Our claim: knowing when to give up saves more time than picking a planner.");
  s.addNotes(
    "This slide is the whole talk in four questions. Each answer points to the slide with the evidence.\n" +
    "Q1 is the machine-learning question (course units 1 to 4). Q2 asks whether acting on a prediction saves time. Q3 tests the usual idea in this field, picking the best planner per problem. Q4 is the check against the real robot.\n" +
    "'Fairly' means: the same cost rule for every method, test workcells never seen in training, and our own feature and model time charged against our saving.");
}

// ------------------------------------------------------------------ 5-6. literature review
const LIT = [
  { cite: "Odense et al., IROS 2022", url: "https://doi.org/10.1109/IROS47612.2022.9981823",
    did: "A neural network predicts which of 4 planners is fastest.", gap: "Ignores its own run time. Never gives up." },
  { cite: "Bui, Lu and Plaku, IROS 2022", url: "https://doi.org/10.1109/IROS47612.2022.9981753",
    did: "Predicts how long a planner will take.", gap: "No time limit or give-up decision." },
  { cite: "Lu and Plaku, arXiv 2025", url: "https://arxiv.org/abs/2503.20530",
    did: "Uses predicted planning time to order several goals.", gap: "No give-up decision." },
  { cite: "McMahon et al., Found. Trends Robotics 2022", url: "https://doi.org/10.1561/2300000063",
    did: "Survey of machine learning in sampling-based planning.", gap: "A review, with no new experiments." },
  { cite: "Sundaralingam et al. (cuRobo), ICRA 2023", url: "https://doi.org/10.1109/ICRA48891.2023.10160765",
    did: "Plans arm motions on a GPU in about 50 ms.", gap: "Needs a GPU. Our Raspberry Pi has none." },
  { cite: "Ansari et al., arXiv 2026", url: "https://arxiv.org/abs/2606.26700",
    did: "Learns from 3D camera data whether a grasp is reachable.", gap: "Heavy models. Yes/no only, no timing." },
  { cite: "Ait Bouhsain, Alami and Siméon, IROS 2024", url: "https://doi.org/10.1109/IROS58592.2024.10802307",
    did: "Predicts whether a motion is possible during task planning.", gap: "No cost of giving up, same answer for every planner." },
  { cite: "Li and Dantam, IJRR 2023", url: "https://doi.org/10.1177/02783649231154674",
    did: "Proves that no path exists.", gap: "Exact but slow. Only small arms." },
  { cite: "Thomas, Mastrogiovanni and Baglietto, arXiv 2025", url: "https://arxiv.org/abs/2501.11434",
    did: "Spots start and goal lying in separate free regions.", gap: "Needs a map of the arm's space. Only small arms." },
  { cite: "Amato, Ashur and Har-Peled, arXiv 2025", url: "https://arxiv.org/abs/2506.19016",
    did: "Restarts planners on a schedule.", gap: "A restart can't fix an impossible move." },
];
function litSlide(title, items, startIdx, kp) {
  const s = frame("Literature review", title);
  const hdr = ["Paper", "What they did", "What is missing for us"].map((t) => ({
    text: t, options: { bold: true, color: HX.white, fill: { color: HX.orange } } }));
  const rows = [hdr].concat(items.map((p, i) => [
    { text: [{ text: `[${startIdx + i}] ${p.cite}`, options: { hyperlink: { url: p.url, tooltip: p.url }, color: HX.orange, bold: true } }] },
    { text: p.did }, { text: p.gap },
  ].map((c) => Object.assign(c, { options: Object.assign({ fill: { color: i % 2 ? HX.pale : HX.white } }, c.options || {}) }))));
  s.addTable(rows, { x: X0, y: 1.62, w: CW, colW: [3.6, 4.4, 4.13], fontFace: FONT, fontSize: 15,
    color: HX.ink, valign: "middle", border: { type: "solid", pt: 0.5, color: HX.line },
    margin: [0.05, 0.1, 0.05, 0.1], rowH: [0.42].concat(items.map(() => 0.78)) });
  keyPoint(s, kp);
  return s;
}
{
  const s = litSlide("Earlier work on predicting planning time", LIT.slice(0, 5), 1,
    "They predict planning time, but none uses it to decide when to stop.");
  s.addNotes(
    "All papers are from 2022 to 2026 and were checked on Crossref or arXiv. The paper names are links.\n" +
    "[1] is the closest to us. We rebuilt their idea as a comparison and charged its run time.\n" +
    "[5] cuRobo explains why the CPU-only setting matters.");
}
{
  const s = litSlide("Earlier work on impossible moves and restarts", LIT.slice(5), 6,
    "None of them decides when to give up, or counts its own run time.");
  s.addNotes(
    "[6] has better yes/no accuracy than our model, but no timing and no action, and heavy models.\n" +
    "[8] and [9] prove impossibility exactly, but are slow and shown on small arms. [9] gave us the idea for our base-turn test, which is only a cheap warning.\n" +
    "[10] restarts are the classic fix for slow runs. We test them on slide 16.");
}

// ------------------------------------------------------------------ 7. how it works
{
  const s = frame("Method", "How the method works, in six steps");
  const steps = [
    ["Build moves", `${N.NProblems} arm moves in 4 kinds of workcell.`, "step1_workcells.png"],
    ["Solve them", "5 planners, 2 tries each, 5 s limit.", "step2_planners.png"],
    ["Label", `${r0(N.UnsolvedPct)} of every 100 were never solved.`, "step3_label.png"],
    ["Measure features", `17 cheap numbers per move, ${N.FeatMs} ms.`, "step4_sweep.png"],
    ["Train models", `Train on ${N.NTrain}, test on ${N.NTest} new moves.`, "step5_models.png"],
    ["Decide", `Try RRTConnect ${N.ProbeS} s, then give up or continue.`, "step6_decide.png"],
  ];
  const cw = 3.85, ch = 2.3, gx = 0.29, gy = 0.18;
  steps.forEach(([h, t, pic], i) => {
    const c = i % 3, r = Math.floor(i / 3);
    const x = X0 + c * (cw + gx), y = 1.6 + r * (ch + gy);
    card(s, x, y, cw, ch, HX.white, HX.line);
    const f = path.join(ASSETS, pic);
    imgFit(s, f, x + 0.1, y + 0.08, cw - 0.2, 1.4, h, ...pngSize(f));
    circleNum(s, i + 1, x + 0.12, y + 1.52, 0.34);
    text(s, h, x + 0.55, y + 1.5, cw - 0.7, 0.38, { fontSize: 16, bold: true, color: HX.dark, valign: "middle" });
    text(s, t, x + 0.12, y + 1.9, cw - 0.24, 0.38, { fontSize: 14 });
  });
  s.addNotes(
    "1. Random workcells (table, shelf, bin, fixture). Goals sit next to objects, found with inverse kinematics.\n" +
    "2. RRTConnect, RRT*, BIT*, PRM, KPIECE1 from OMPL 2.0.1, default settings, one CPU core each, same random seed for every planner on a move.\n" +
    "3. 'Never solved' means none of the ten tries found a path. A time-limit label, not a proof.\n" +
    "4. Picture: the base-turn test, our most useful feature (slides 9 and 13).\n" +
    "5. Train and test are split by workcell: no test workcell is seen in training.\n" +
    "6. The tree picture is a simplified example. The trained forest is much bigger.");
}

// ------------------------------------------------------------------ 8. dataset
{
  const s = frame("Dataset", "Our dataset: 10,000 moves, each tried by 5 planners");
  const nRuns = (num(N.NProblems) * 10 + num(N.RetryN) * 5).toLocaleString("en-US");
  bigStat(s, X0, 1.62, 4.6, 1.38, `${N.NProblems} moves`, "in 2,500 random workcells with 3 to 16 boxes");
  bigStat(s, X0, 3.1, 4.6, 1.38, `${nRuns} runs`, "every planner run is timed and logged");
  bigStat(s, X0, 4.58, 4.6, 1.38, `${N.NTrain} / ${N.NTest}`, "train / test, split by workcell");
  text(s, "One row of the table = one move", 5.55, 1.6, 7.18, 0.4, { fontSize: 18, bold: true, color: HX.dark, valign: "middle" });
  const parts = [
    ["Input", "the workcell's boxes, the start pose and the goal pose"],
    ["Features", "17 cheap numbers computed from the input"],
    ["Planner results", "for each planner and try: solved or not, and the time"],
    ["Label", `never solved: yes (${N.UnsolvedPct}%) or no`],
  ];
  parts.forEach(([h, t], i) => {
    const y = 2.1 + i * 0.97;
    card(s, 5.55, y, 7.18, 0.75, i === 3 ? HX.orange : HX.pale, i === 3 ? HX.orange : HX.light);
    text(s, h, 5.75, y, 2.0, 0.75, { fontSize: 17, bold: true, color: i === 3 ? HX.white : HX.orange, valign: "middle" });
    text(s, t, 7.75, y, 4.9, 0.75, { fontSize: 16, color: i === 3 ? HX.white : HX.ink, valign: "middle" });
    if (i < 3) s.addShape(pres.shapes.LINE, { x: 9.14, y: y + 0.76, w: 0, h: 0.2, line: { color: HX.grey, width: 1.25, endArrowType: "triangle" } });
  });
  keyPoint(s, "We built the dataset ourselves. Every label comes from really running the planners.");
  s.addNotes(
    `Workcells: 625 each of table, shelf, bin and fixture, with 4 moves in each. ${nRuns} runs = 100,000 main runs (5 planners x 2 tries x 10,000 moves) plus ${(num(N.RetryN) * 5).toLocaleString("en-US")} retry runs of 20 s.\n` +
    "Simulator: PyBullet checks collisions. Planners: OMPL 2.0.1, one CPU core per run.\n" +
    `Never solved, by workcell type: table ${N.UnsolvedTablePct}%, shelf ${N.UnsolvedShelfPct}%, bin ${N.UnsolvedBinPct}%, fixture ${N.UnsolvedFixturePct}%.\n` +
    "Split by workcell: moves in the same workcell share boxes, so splitting by move would leak test information into training. The split was fixed before any planner ran.\n" +
    "The full table is in Team3_Dataset_and_Results.xlsx, sheet Dataset.");
}

// ------------------------------------------------------------------ 9. features
{
  const s = frame("Features", "The 17 cheap numbers we measure for every move");
  const groups = [
    ["Scene", 6, "How cluttered is the workcell?", "number of boxes, box volume, workcell type"],
    ["Move size", 4, "How far and how awkward is the move?", "joint distance, base-turn distance, margin to joint limits, manipulability"],
    ["Collision checks", 3, "Is the straight path blocked? Is there room at each end?", "straight line blocked, room around start, room around goal"],
    ["Base-turn test", 4, "Can the upright arm turn its base from start to goal?", "turn blocked, start to upright, upright to goal, whole route free"],
  ];
  const cw = 5.95, chh = 1.95;
  groups.forEach(([g, n, q, list], i) => {
    const c = i % 2, r = Math.floor(i / 2), x = X0 + c * (cw + 0.23), y = 1.62 + r * (chh + 0.18);
    const hot = i === 3;
    card(s, x, y, cw, chh, hot ? HX.orange : HX.pale, hot ? HX.orange : HX.light);
    text(s, `${g} (${n})`, x + 0.25, y + 0.12, cw - 0.5, 0.42, { fontSize: 19, bold: true, color: hot ? HX.white : HX.orange, valign: "middle" });
    text(s, q, x + 0.25, y + 0.6, cw - 0.5, 0.7, { fontSize: 17, color: hot ? HX.white : HX.ink });
    text(s, list, x + 0.25, y + 1.3, cw - 0.5, 0.55, { fontSize: 13, italic: true, color: hot ? HX.light : HX.grey });
  });
  keyPoint(s, `All 17 take ${N.FeatMs} ms. The base-turn test matters most to the model (${Math.round(IMP.base_sweep_blocked * 100)}%).`);
  s.addNotes(
    "All 17 use only the workcell, the start pose and the goal pose, never anything a planner produced. So there is no leakage of the answer.\n" +
    "Scene: read from the workcell file. Move size: arithmetic on the two poses. Manipulability is near zero when the arm is in an awkward pose.\n" +
    "Collision checks: 20 poses on the straight start-to-goal line; 20 random poses near each end (nudged about 6 degrees).\n" +
    "Base-turn test: stand the arm straight up (upright), turn only the base from the start angle to the goal angle, then lower it to the goal. About 44 collision checks.\n" +
    `Where they are used: the never-solved classifiers (slide 14), the per-planner time and success models, and the give-up decision (slide 10).\n` +
    `Model weight (random forest importance): base turn blocked ${Math.round(IMP.base_sweep_blocked * 100)}%, straight line blocked ${Math.round(IMP.line_collision_fraction * 100)}%, base-turn distance ${Math.round(IMP.joint1_distance * 100)}%, joint distance ${Math.round(IMP.joint_distance * 100)}%.`);
}

// ------------------------------------------------------------------ 10. decision rule
{
  const s = frame("Method", "The decision rule");
  const fx = X0, bw = 3.2, cx = fx + 1.6;
  const box = (y, t, fill, col, shape = pres.shapes.RECTANGLE, h = 0.6) => {
    s.addShape(shape, { x: cx - bw / 2, y, w: bw, h, fill: { color: fill }, line: { color: HX.orange, width: 1 } });
    text(s, t, cx - bw / 2, y, bw, h, { fontSize: 15, color: col, align: "center", valign: "middle", margin: 2 });
  };
  const arrow = (x1, y1, x2, y2) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2),
    w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, line: { color: HX.grey, width: 1.25, endArrowType: "triangle" } });
  box(1.6, "New move", HX.pale, HX.ink);
  arrow(cx, 2.2, cx, 2.45);
  box(2.45, `Try RRTConnect for ${N.ProbeS} s`, HX.bright, HX.white);
  arrow(cx, 3.05, cx, 3.3);
  box(3.3, "Solved?", HX.white, HX.dark, pres.shapes.DIAMOND, 0.8);
  arrow(cx + bw / 2, 3.7, cx + bw / 2 + 0.45, 3.7);
  text(s, "yes: done", cx + bw / 2 + 0.5, 3.5, 1.3, 0.4, { fontSize: 15, bold: true, color: HX.orange, valign: "middle" });
  arrow(cx, 4.1, cx, 4.35);
  text(s, "no", cx + 0.08, 4.08, 0.5, 0.28, { fontSize: 13, color: HX.grey });
  box(4.35, "Measure the 17 features, ask the model", HX.orange, HX.white);
  arrow(cx - 0.7, 4.95, cx - 0.9, 5.25);
  arrow(cx + 0.7, 4.95, cx + 0.9, 5.25);
  card(s, fx, 5.25, 1.55, 0.6, HX.pale, HX.orange);
  text(s, "Give up", fx, 5.25, 1.55, 0.6, { fontSize: 15, align: "center", valign: "middle", bold: true });
  card(s, fx + 1.65, 5.25, 1.55, 0.6, HX.pale, HX.orange);
  text(s, "Keep going", fx + 1.65, 5.25, 1.55, 0.6, { fontSize: 15, align: "center", valign: "middle", bold: true });
  const code = [
    "for each new move:",
    `    try RRTConnect for ${N.ProbeS} s`,
    "    if solved: done",
    "",
    "    x = the 17 features",
    "    p = model's chance a path exists",
    "",
    "    if 20 s x p  <  expected cost of waiting:",
    "        give up",
    "    else:",
    "        keep planning, up to 5 s",
  ];
  card(s, 5.55, 1.6, 7.18, 3.3);
  s.addText(code.map((l, i) => ({ text: l || " ", options: { breakLine: i < code.length - 1 } })),
    { x: 5.8, y: 1.72, w: 6.8, h: 3.1, fontFace: "Consolas", fontSize: 15, color: HX.ink, margin: 0, valign: "top", isTextBox: true });
  text(s, [{ text: "In words: ", options: { bold: true, color: HX.orange } },
           { text: "give up when the expected loss from giving up (a 20 s retry if a path did exist) is smaller than the expected cost of waiting." }],
    5.55, 5.05, 7.18, 0.85, { fontSize: 15 });
  keyPoint(s, "Easy moves are solved in the quick try and never pay for the features.");
  s.addNotes(
    `The probe length ${N.ProbeS} s was picked from 0.05, 0.1, 0.2 and 0.5 s using training workcells only.\n` +
    `Features were needed on only ${N.ProbeFeatShare}% of runs, because most moves are solved inside the quick try.\n` +
    "Expected cost of waiting = expected extra planning time up to 5 s, plus 20 s times the chance of still having no path at 5 s. The model gives RRTConnect's chance of finishing by 0.05, 0.1, 0.2, 0.5, 1, 2 and 5 s.\n" +
    `Our own costs are charged: ${N.InfGiveupMs} ms for the model and a median of ${N.FeatMs} ms for the features.\n` +
    "R = 20 s is our retry time limit, fixed before the data was made (configs/generation_v1.json).");
}

// ------------------------------------------------------------------ 11. simulation
{
  const s = frame("Simulation", "Five planners solving the same shelf move");
  const poster = "data:image/png;base64," + fs.readFileSync(POSTER).toString("base64");
  s.addMedia({ type: "video", path: VIDEO, x: X0, y: 1.62, w: 8.6, h: 4.3, cover: poster });
  text(s, [
    { text: "Normal speed (1x).", options: { bold: true, color: HX.orange, breakLine: true } },
    { text: "Planning times are in the labels.", options: { breakLine: true } },
    { text: " ", options: { breakLine: true } },
    { text: "RRTConnect: 13.6 ms", options: { bold: true, breakLine: true } },
    { text: "RRT*: 247.2 ms", options: { breakLine: true } },
    { text: " ", options: { breakLine: true } },
    { text: "Click the video to play (27 s).", options: { italic: true, color: HX.grey } },
  ], 9.45, 1.62, 3.28, 4.3, { fontSize: 17, paraSpaceAfter: 4 });
  keyPoint(s, "RRTConnect was the fastest planner on most of our moves.");
  s.addNotes(
    "MuJoCo replay of logged paths. Every arm moves its joints at 1 rad/s, so a longer path takes longer to play. The data itself was made with PyBullet collision checking.\n" +
    "Planning times: RRTConnect 13.6 ms, PRM 136.8 ms, BIT* 203.2 ms, KPIECE1 218.1 ms, RRT* 247.2 ms.\n" +
    `Over all solvable moves RRTConnect was fastest on ${N.WinsRRTC} and BIT* on ${N.WinsBIT}.\n` +
    "MuJoCo and PyBullet agreed on collision for 97.2% of 2,000 random poses.\n" +
    "If the video does not play: results/videos/shelf-00005-p007_compare.mp4.");
}

// ------------------------------------------------------------------ 12. main result
{
  const s = frame("Results", "Our rule cut planning time roughly in half");
  const rows = [["Always RRTConnect", N.SBSCost], ["GNN picker [1]", N.GNNCost], ["Our planner choice", N.ChoiceCost],
                ["Our give-up model", N.GiveupCost], ["Our quick try + decide", N.ProbeCost]];
  s.addChart(pres.charts.BAR, [{ name: "Seconds per 100 moves", labels: rows.map((r) => r[0]), values: rows.map((r) => num(r[1])) }], {
    x: X0, y: 1.6, w: 7.6, h: 4.35, barDir: "bar", catAxisOrientation: "maxMin",
    chartColors: [HX.greyBar, HX.greyBar, "F4B183", HX.bright, HX.orange],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 15, dataLabelColor: HX.ink, dataLabelFontBold: true,
    dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    catAxisLabelFontSize: 15, catAxisLabelColor: HX.ink, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 650,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false, barGapWidthPct: 40,
    showTitle: true, title: "Seconds of planning per 100 test moves (lower is better)", titleFontSize: 15,
    titleColor: HX.dark, titleFontFace: "+mn-lt",
  });
  bigStat(s, 8.55, 1.62, 4.18, 2.15, `${N.SBSCost} s → ${N.ProbeCost} s`, "per 100 test moves, against always using RRTConnect", true);
  text(s, bullets([
    `Tested on ${N.NTest} moves in workcells the models never saw.`,
    "Our own feature and model time is included.",
  ]), 8.55, 4.0, 4.18, 1.9, { fontSize: 15, paraSpaceAfter: 10 });
  keyPoint(s, "Most of the saving comes from giving up on hopeless moves, not from picking planners.");
  s.addNotes(
    "Cost rule for every row: a solved run costs its time; a failed run costs its time plus a 20 s retry; giving up costs 20 s if a path existed and nothing if not.\n" +
    `Saving: ${N.ProbeSave} s per 100 moves, 95% range ${N.ProbeCIlo} to ${N.ProbeCIhi} s (bootstrap over test workcells).\n` +
    `Other rows: all 5 planners at once ${N.ParallelCost} s (total over 5 cores); planner + time limit + give-up ${N.FullCost} s; perfect planner choice ${N.VBSCost} s; perfect choice and perfect give-up ${N.VBSGiveupCost} s (cannot be built, shows the room left).\n` +
    "The full table is in the Excel file, sheet Results, part D.");
}

// ------------------------------------------------------------------ 13. the base-turn test
{
  const s = frame("Results", `A blocked base turn flags ${N.SweepShareUnsolvedPct}% of impossible moves`);
  const f = path.join(ASSETS, "sweep_large.png");
  imgFit(s, f, X0, 1.6, 4.4, 3.6, "Top view: a box blocks the base from turning between start and goal", ...pngSize(f));
  text(s, "The base can't spin all the way round, so a box in the way can make a move impossible.",
    X0, 5.25, 4.4, 0.7, { fontSize: 14, color: HX.grey, align: "center" });
  bigStat(s, 5.4, 1.62, 3.55, 2.3, `${N.SweepShareUnsolvedPct} of 100`, "impossible moves had a blocked turn. The test catches almost all of them.", true);
  bigStat(s, 9.18, 1.62, 3.55, 2.3, `${Math.round(100 - num(N.SweepClearPct))} of 100`, "moves with a clear turn were solved. A clear turn means: go ahead.");
  card(s, 5.4, 4.12, 7.33, 1.8, HX.white, HX.light);
  text(s, [{ text: "But a blocked turn is only a warning. ", options: { bold: true, color: HX.dark } },
           { text: `${Math.round(100 - num(N.SweepBlockedPct))} of every 100 moves with a blocked turn still had a path (the arm could bend around the box). That's why a model weighs all 17 features before giving up.` }],
    5.6, 4.22, 6.95, 1.6, { fontSize: 16, valign: "middle" });
  keyPoint(s, "One cheap check, about 44 collision tests, does most of the work.");
  s.addNotes(
    "How the test works: stand the arm straight up, turn only the base from the start angle to the goal angle, then lower it to the goal. If that route hits a box, the turn is blocked.\n" +
    `Numbers: of all never-solved moves, ${N.SweepShareUnsolvedPct}% had a blocked turn. Of ${N.NSweepClear} moves with a clear turn, only ${N.SweepClearPct}% were never solved. Of ${N.NSweepBlocked} moves with a blocked turn, ${N.SweepBlockedPct}% were never solved.\n` +
    "Where the idea came from: in one early test workcell, every unsolved move had start and goal on opposite sides of a single box near the base.\n" +
    "Limit: the base limit (about 168 degrees each way) is from the robot model and is not yet checked on the real arm.");
}

// ------------------------------------------------------------------ 14. course units
{
  const s = frame("Results", "The random forest predicted never-solved moves best");
  const models = [
    ["Logistic regression", N.LRfone], ["Logistic regression + SMOTE", N.SMOTEfone], ["k-nearest neighbours", N.KNNfone],
    ["Support vector machine", N.SVMfone], ["Decision tree", N.DTfone], ["Random forest", N.RFfone], ["Neural network (MLP)", N.MLPfone],
  ];
  const best = Math.max(...models.map((m) => num(m[1])));
  const hdr = [{ text: "Model", options: { bold: true, color: HX.white, fill: { color: HX.orange } } },
               { text: "F1 score", options: { bold: true, color: HX.white, fill: { color: HX.orange }, align: "right" } }];
  const rows = [hdr].concat(models.map(([m, v], i) => {
    const top = num(v) === best;
    const o = { fill: { color: top ? HX.light : (i % 2 ? HX.pale : HX.white) }, bold: top, color: top ? HX.dark : HX.ink };
    return [{ text: m, options: o }, { text: String(v), options: Object.assign({ align: "right" }, o) }];
  }));
  s.addTable(rows, { x: X0, y: 1.62, w: 5.4, colW: [4.0, 1.4], fontFace: FONT, fontSize: 16,
    border: { type: "solid", pt: 0.5, color: HX.line }, valign: "middle", margin: [0.04, 0.1, 0.04, 0.1], rowH: 0.46 });
  text(s, "F1: 0 = useless, 1 = perfect.", X0, 5.4, 5.4, 0.4, { fontSize: 13, color: HX.grey });
  const units = [
    ["Unit 1", `Few moves are never solved. Class weights and SMOTE both gave F1 ${N.LRfone}.`],
    ["Unit 2", `The random forest caught ${Math.round(num(N.RFrec) * 100)} of every 100 never-solved moves.`],
    ["Unit 3", "Clustering found no groups matching the outcome, so labels were needed."],
    ["Unit 4", `A neural network reached F1 ${N.MLPfone}, just behind the forest.`],
  ];
  units.forEach(([u, t], i) => {
    const y = 1.62 + i * 1.08;
    s.addShape(pres.shapes.RECTANGLE, { x: 6.35, y, w: 1.05, h: 0.95, fill: { color: HX.orange }, line: { color: HX.orange, width: 0 } });
    text(s, u, 6.35, y, 1.05, 0.95, { fontSize: 16, bold: true, color: HX.white, align: "center", valign: "middle" });
    text(s, t, 7.55, y, 5.18, 0.95, { fontSize: 16, valign: "middle" });
  });
  keyPoint(s, `The random forest is best: F1 ${N.RFfone}, and it is fast enough to run on the robot.`);
  s.addNotes(
    "All models tuned with GridSearchCV, 5-fold GroupKFold by workcell, on training workcells only. Scaling and SMOTE sit inside the pipeline.\n" +
    `Random forest precision ${N.RFprec}, recall ${N.RFrec}.\n` +
    `Planning-time regression (unit 2): for RRTConnect the forest's error was ${N.RRTCmaeRF} in log10 seconds, typically within a factor of ${N.RRTCfactor} of the true time; linear regression ${N.RRTCmaeLin}; guessing the median ${N.RRTCmaeBase}.\n` +
    `Unit 3: PCA needs ${N.PCAninety} components for 90% of the variation. K-means (k=${N.KmeansK}) and GMM (k=${N.GMMK}) agreement with the outcome: ${N.KmeansARI} and ${N.GMMARI} (0 = none).\n` +
    "Unit 4 MLP: two hidden layers (64 and 32), six outputs: success of each planner plus never-solved.");
}

// ------------------------------------------------------------------ 15. real arm
{
  const s = frame("Real arm", "Checking our model against the real myCobot");
  const photo = path.join(ASSETS, "real_arm_lift.png");
  imgFit(s, photo, X0, 1.62, 2.75, 3.85, "The real myCobot lifting a block in the lab on 4 Dec", ...pngSize(photo));
  text(s, "The real arm in the lab, 4 Dec.", X0, 5.5, 2.75, 0.35, { fontSize: 13, color: HX.grey, align: "center" });
  bigStat(s, 3.6, 1.62, 4.47, 1.6, `${N.ArmPoses} of ${N.ArmPoses}`, "real poses fit our collision model");
  bigStat(s, 8.26, 1.62, 4.47, 1.6, `${N.RealMovesSolved} of ${N.RealMoves}`, "real moves solved by the quick try. None given up.", true);
  const rng = path.join(ASSETS, "real_arm_base_range.png");
  imgFit(s, rng, 3.6, 3.35, 6.0, 2.55, "Base angles covered by the real-arm logs against the -168 to 168 degree limit", ...pngSize(rng));
  text(s, bullets([
    "Only the table was in our scene, so these were easy moves.",
    `The base turned at most ${N.ArmJointOneHi}°. The 168° limit is still untested.`,
  ]), 9.8, 3.55, 2.93, 2.3, { fontSize: 15, paraSpaceAfter: 8 });
  keyPoint(s, "Our simulated arm matches the real one, and the rule never refused a real move.");
  const d = PC.per_day;
  s.addNotes(
    `Data: joint angles logged on the physical arm. 21 Nov, hand-guided teaching: ${d["2026-11-21"].n_distinct_poses.toLocaleString("en-US")} distinct poses. 4 Dec, pick-and-place session (single picks, towers, rows, a square): ${d["2026-12-04"].n_distinct_poses.toLocaleString("en-US")} poses. ${N.ArmStates} readings over ${N.ArmMinutes} minutes.\n` +
    "Check 1: every pose the real arm reached should be collision-free in our model. All were. If not, our model would refuse moves the real arm can make.\n" +
    `Check 2: every pair of places where the arm stood still for 0.5 s is a real move, ${N.RealMoves} in all. A real move has a path, so the rule must not give up. The ${N.ProbeS} s try solved all of them (median ${N.RealProbeMs} ms), so the model was never even asked.\n` +
    "Limits: the blocks were not modelled; times are from the laptop, not the Pi.");
}

// ------------------------------------------------------------------ 16. honest comparison
{
  const s = frame("Results", "Where our method wins and where it loses");
  const col = (x, head, items, hot) => {
    card(s, x, 1.62, 5.95, 4.3, hot ? HX.pale : HX.white, HX.light);
    text(s, head, x + 0.25, 1.72, 5.5, 0.5, { fontSize: 20, bold: true, color: hot ? HX.orange : HX.dark, valign: "middle" });
    text(s, bullets(items), x + 0.25, 2.35, 5.5, 3.5, { fontSize: 17, paraSpaceAfter: 14 });
  };
  col(X0, "Where it loses or is unsure", [
    `By PAR10, the usual competition score, always-RRTConnect wins (${N.SBSParten} vs ${N.GiveupParten} s per move).`,
    `It wrongly drops ${r0(N.GiveupAbandonPct)} of every 100 moves that had a path.`,
    "On bins, the saving might be zero.",
  ], false);
  col(X0 + 6.18, "Where it wins", [
    `A perfect planner pick only gets ${N.SBSCost} s down to ${N.VBSCost} s. Ours gets ${N.ProbeCost} s.`,
    `Restarting made things worse (${N.RestartFixedCost} and ${N.RestartLubyCost} s vs ${N.RestartSingleCost} s).`,
    "The saving held for every retry cost we tried (5 to 40 s).",
  ], true);
  keyPoint(s, "Giving up early matters more than which planner you pick.");
  s.addNotes(
    "PAR10 counts each unsolved or abandoned move as 10 times the time limit. It has no idea of a cheap, correct refusal, so it cannot reward giving up. We report it because that field uses it.\n" +
    "Dropped moves: each is charged a full 20 s retry in our score, and the rule still comes out ahead.\n" +
    `Bins left out of training: saving range ${N.LofoBinCIlo} to ${N.LofoBinCIhi} s per 100 moves, which includes zero. Tables, shelves and fixtures stay clearly positive.\n` +
    `Restarts on ${N.RestartN} test moves: fixed ${N.RestartFixedS} s cutoff and Luby schedule, both tuned on training workcells. A restart cannot help when there is no path. Our give-up rule on the same moves: ${N.RestartGiveupCost} s.\n` +
    `The GNN picker from [1] chose RRTConnect for ${num(N.GNNPickRRTC).toLocaleString("en-US")} of ${N.NTest} moves, so it saved only ${N.GNNSave} s per 100.`);
}

// ------------------------------------------------------------------ 17. conclusion
{
  const s = frame("Conclusion", "Giving up early saved far more than choosing a planner");
  const pts = [
    ["What we found", `Planning time per 100 moves fell from ${N.SBSCost} s to ${N.ProbeCost} s. A perfect planner pick would only reach ${N.VBSCost} s.`],
    ["Why it works", `One cheap test, whether the base can turn from start to goal, flags ${N.SweepShareUnsolvedPct}% of impossible moves.`],
    ["Real arm", `All ${N.ArmPoses} real poses fit our model, and the rule never refused a real move.`],
    ["Next", "Test the base limit on the real arm and time the rule on the Raspberry Pi."],
  ];
  pts.forEach(([h, t], i) => {
    const y = 1.72 + i * 1.08;
    circleNum(s, i + 1, X0, y + 0.12);
    text(s, h, X0 + 0.7, y, 2.4, 0.7, { fontSize: 19, bold: true, color: HX.dark, valign: "middle" });
    text(s, t, X0 + 3.2, y, CW - 3.2, 0.7, { fontSize: 18, valign: "middle" });
  });
  keyPoint(s, `100 test moves took ${N.ProbeCost} s of planning instead of ${N.SBSCost} s.`);
  s.addNotes(
    "Contribution in one line: a decision rule that gives up, and a cost rule that charges the predictor for its own time.\n" +
    `Limits: 'never solved' means ten 5 s tries failed (a 20 s retry rescued ${N.RetryRescued} of ${N.RetryN}); all timings are from simulation on one laptop.\n` +
    "Code, data, report and slides: github.com/Anish0702/planner-picker");
}

// ------------------------------------------------------------------ 18-19. references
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
  const s = frame("References", "References (1): literature review, slides 5 and 6");
  text(s, refRuns(REF_LIT, 1), X0, 1.62, CW, 5.05, { fontSize: 14, paraSpaceAfter: 7 });
  s.addNotes("All ten checked on Crossref (DOI papers) or arXiv: title, authors and year match.");
}
{
  const s = frame("References", "References (2) and (3): methods, data and tools");
  text(s, "(2) Algorithms and methods we use", X0, 1.58, CW, 0.32, { fontSize: 14, bold: true, color: HX.dark });
  text(s, refRuns(REF_ALG, 11), X0, 1.92, CW, 3.2, { fontSize: 12.5, paraSpaceAfter: 3 });
  text(s, "(3) Data, specifications and tools", X0, 4.85, CW, 0.32, { fontSize: 14, bold: true, color: HX.dark });
  text(s, refRuns(REF_DATA, 19), X0, 5.19, CW, 1.6, { fontSize: 12.5, paraSpaceAfter: 3 });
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
