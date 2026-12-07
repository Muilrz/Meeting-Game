// 批次 03 进展汇报 PPT 生成脚本（内容来自 ../FULL_REPORT.md）
// 运行：NODE_PATH=<装有 pptxgenjs 的 node_modules> node claude_analysis/slides/build_deck.js
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL_SCRIPTS + "/apply_theme.js");
const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
const fs = require("fs");

const OUT = path.join(__dirname, "batch03_progress_report.pptx");
const FIG = (t, f) => path.join(__dirname, "..", "results", t, "figures", f);
const FONT = "Microsoft YaHei";

const THEME = {
  name: "Research Minimal",
  headFontFace: FONT,
  bodyFontFace: FONT,
  colors: {
    dk1: "1F2933", lt1: "FFFFFF", dk2: "17324D", lt2: "F2F4F7",
    accent1: "2F6690", accent2: "B5482A", accent3: "8A96A3",
    accent4: "3A7D6E", accent5: "E2A64B", accent6: "6C5B7B",
    hlink: "2F6690", folHlink: "6C5B7B",
  },
};
const HEX = THEME.colors;
const GRID = "E3E7EC";
const RULE = "D5DBE1";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = "批次 03 进展汇报：Task 1–3";
pres.author = "Claude（独立重做）";
const C = pres.SchemeColor;

// ---------------------------------------------------------------- layouts
const footer = () => ({
  text: {
    text: "批次 03 进展汇报 · Task 1–3 独立重做",
    options: { x: 0.6, y: 7.0, w: 8, h: 0.3, fontSize: 10, color: C.accent3, margin: 0, fontFace: FONT },
  },
});
pres.defineSlideMaster({
  title: "TITLE",
  background: { color: HEX.dk2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.2, w: 11.5, h: 1.5, fontSize: 38, bold: true, fontFace: FONT, align: "left", color: C.background1, valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "subtitle", type: "body", fontFace: FONT, align: "left", x: 0.9, y: 3.95, w: 11.5, h: 0.7, fontSize: 20, color: C.accent5, valign: "top", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "meta", type: "body", fontFace: FONT, align: "left", x: 0.9, y: 5.6, w: 11.5, h: 0.9, fontSize: 14, color: C.background2, valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "SECTION",
  background: { color: HEX.dk2 },
  objects: [
    { placeholder: { options: { name: "num", type: "body", fontFace: FONT, align: "left", x: 0.9, y: 1.9, w: 3, h: 1.1, fontSize: 60, bold: true, color: C.accent5, valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 3.15, w: 11.5, h: 1.0, fontSize: 36, bold: true, fontFace: FONT, align: "left", color: C.background1, valign: "middle", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "desc", type: "body", fontFace: FONT, align: "left", x: 0.9, y: 4.35, w: 11.0, h: 1.0, fontSize: 18, color: C.background2, valign: "top", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.1, y: 6.95, w: 0.7, h: 0.3, fontSize: 10, color: "B8C4D0", align: "right", fontFace: FONT },
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: HEX.lt1 },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", fontFace: FONT, align: "left", x: 0.6, y: 0.38, w: 10, h: 0.32, fontSize: 13, bold: true, color: C.accent2, valign: "middle", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.72, w: 12.1, h: 0.75, fontSize: 28, bold: true, fontFace: FONT, align: "left", color: C.text2, valign: "middle", margin: 0 }, text: "" } },
    footer(),
  ],
  slideNumber: { x: 12.1, y: 6.95, w: 0.7, h: 0.3, fontSize: 10, color: HEX.accent3, align: "right", fontFace: FONT },
});

// ---------------------------------------------------------------- helpers
let section = "";
function content(kicker, title, notes) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(kicker, { placeholder: "kicker", lang: "zh-CN" });
  s.addText(title, { placeholder: "title", lang: "zh-CN" });
  if (notes) s.addNotes(notes);
  return s;
}
function divider(num, title, desc, notes) {
  section = title;
  pres.addSection({ title });
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: section });
  s.addText(num, { placeholder: "num" });
  s.addText(title, { placeholder: "title", lang: "zh-CN" });
  s.addText(desc, { placeholder: "desc", lang: "zh-CN" });
  if (notes) s.addNotes(notes);
  return s;
}
function T(s, text, o) {
  s.addText(text, Object.assign({ isTextBox: true, margin: 0, lang: "zh-CN", fontSize: 16, color: C.text1, valign: "top", fontFace: FONT }, o));
}
function bullets(s, items, o) {
  const runs = items.map((it, i) => {
    const base = { bullet: { indent: 14 }, paraSpaceAfter: 8, breakLine: i < items.length - 1 };
    if (typeof it === "string") return { text: it, options: base };
    return { text: it.text, options: Object.assign(base, it.options || {}) };
  });
  T(s, runs, o);
}
function card(s, x, y, w, h, fill, name) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { type: "none" }, objectName: name || "card" });
}
function dot(s, x, y, label, fill) {
  s.addShape(pres.shapes.OVAL, { x, y, w: 0.42, h: 0.42, fill: { color: fill || C.accent1 }, line: { type: "none" }, objectName: "num-dot" });
  T(s, label, { x, y, w: 0.42, h: 0.42, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
}
function arrow(s, x, y, w) {
  s.addShape(pres.shapes.RIGHT_ARROW, { x, y, w, h: 0.36, fill: { color: C.accent3 }, line: { type: "none" }, objectName: "arrow" });
}
function img(s, file, x, y, w, aspect, alt) {
  s.addImage({ path: file, x, y, w, h: w / aspect, altText: alt });
}
// research-style table: header tinted, thin horizontal rules only
function table(s, rows, o) {
  const none = { type: "none" };
  const rule = () => ({ type: "solid", pt: 0.75, color: RULE });
  const out = rows.map((r, i) =>
    r.map((cell, j) => {
      const isObj = typeof cell === "object" && cell !== null;
      const text = isObj ? cell.text : String(cell);
      const opt = Object.assign(
        {
          fontFace: FONT, fontSize: o.fontSize || 13, color: HEX.dk1, valign: "middle",
          align: (o.leftCols || [0]).includes(j) ? "left" : (o.align || "center"),
          border: [i === 0 ? rule() : none, none, rule(), none],
          margin: [0.04, 0.08, 0.04, 0.08],
        },
        i === 0 ? { bold: true, fill: { color: HEX.lt2 }, color: HEX.dk2 } : {},
        isObj ? cell.options || {} : {}
      );
      return { text, options: opt };
    })
  );
  s.addTable(out, Object.assign({ x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH || 0.34 }, {}));
}
const axisFont = () => ({
  catAxisLabelFontFace: FONT, valAxisLabelFontFace: FONT, dataLabelFontFace: FONT, titleFontFace: FONT, legendFontFace: FONT,
  catAxisLabelColor: "4B5563", valAxisLabelColor: "4B5563", dataLabelColor: "374151", titleColor: HEX.dk2,
  catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 11, titleFontSize: 13, legendFontSize: 11,
  valGridLine: { color: GRID, size: 0.75 }, catGridLine: { style: "none" },
  catAxisLineShow: false, valAxisLineShow: false,
});

// ================================================================ slides
// 1 title
pres.addSection({ title: "封面与要点" });
section = "封面与要点";
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: section });
  s.addText("团队协调与调度机制：批次 03 实验进展汇报", { placeholder: "title", lang: "zh-CN" });
  s.addText("Task 1 实测行为 → Task 2 结构估计 → Task 3 调度优化", { placeholder: "subtitle", lang: "zh-CN" });
  s.addText("Meeting Game · GPT-6 Luna / en_v1 / low · 规则 × 信息 2×2 设计，每条件 30 局\nClaude 独立重做版（只用原始日志与 src/meeting_game/）· 2026 年 12 月", { placeholder: "meta", lang: "zh-CN" });
  s.addNotes("本次汇报第一个正式批次 03 的完整分析：先看 LLM 团队在四个条件下的实际行为，再用结构模型估计成员偏好，最后用估计出的成员模型做调度机制的优化。整套分析独立于之前 Codex 的版本，只用原始日志和项目已有的环境代码。");
}

// 2 key findings
{
  const s = content("汇报要点", "三条主要发现，以及一个需要新实验验证的假设",
    "一页概括。Task 1：规则是关键，PC 每轮比 PP 多 0.223 的团队福利，PP 下近九成该开的会没开成。Task 2：成员把队友产出按自身约 71% 计入效用。Task 3：能看到 issue 的自适应编排达到社会最优的 99.4%，最优静态规则是 2 票即开会加公开信息。唯一会改变静态结论的是 K=2 时成员的投票倾向，需要新批次验证。");
  const cols = [
    { tag: "Task 1 · 行为", big: "+0.223", unit: "每轮团队福利", lab: "PC 相对 PP 的规则主效应", pts: ["PP 下 89% 该开的会没开成", "四个条件都好于各自的理性均衡"] },
    { tag: "Task 2 · 结构估计", big: "α = 0.71", unit: "λ = 1.41", lab: "队友产出按自身产出约 71% 计入", pts: ["真诚投票模型优于关键票模型", "回放可复现四个条件的团队结果"] },
    { tag: "Task 3 · 调度", big: "99.4%", unit: "相对社会最优", lab: "能看到 issue 的自适应编排", pts: ["最优静态规则：2 票即开会 + 公开（97.6%）", "只按时间切换几乎没有额外收益"] },
  ];
  cols.forEach((c, i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.75, 3.8, 3.75);
    T(s, c.tag, { x: x + 0.3, y: 1.95, w: 3.2, h: 0.3, fontSize: 13, bold: true, color: C.accent1 });
    T(s, c.big, { x: x + 0.3, y: 2.3, w: 3.2, h: 0.8, fontSize: 40, bold: true, color: C.text2, valign: "middle" });
    T(s, c.unit, { x: x + 0.3, y: 3.1, w: 3.2, h: 0.3, fontSize: 13, color: C.accent3 });
    T(s, c.lab, { x: x + 0.3, y: 3.45, w: 3.2, h: 0.35, fontSize: 15, bold: true });
    bullets(s, c.pts, { x: x + 0.3, y: 3.95, w: 3.25, h: 1.4, fontSize: 14 });
  });
  card(s, 0.6, 5.75, 12.0, 0.95, "FBEFEA", "caveat-card");
  T(s, "待验证", { x: 0.9, y: 5.9, w: 1.2, h: 0.65, fontSize: 15, bold: true, color: C.accent2, valign: "middle" });
  T(s, "「4 人中 2 票即开会」时成员的投票倾向（K=2/3 截距）只能插值，是 Task 3 最关键的假设，需要一批新的 LLM 实验检验。", { x: 2.1, y: 5.9, w: 10.2, h: 0.65, fontSize: 15, valign: "middle" });
}

// 3 roadmap
{
  const s = content("研究路线", "三个任务环环相扣：从观测行为到机制设计",
    "三个任务的关系：Task 1 描述行为，为 Task 2 提供识别 α 的变化来源；Task 2 得到可外推的成员模型；Task 3 把成员模型放进模拟器，比较不同调度规则。");
  const boxes = [
    { n: "1", h: "实测行为", q: "规则与信息如何影响投票和团队结果？", i: "输入：29,836 次 LLM 投票决策", o: "输出：规则 / 信息效应、行为规律、数据问题" },
    { n: "2", h: "结构估计", q: "成员在多大程度上为团队着想？", i: "模型：U = (1−α)·π + α·W，logit 选择", o: "输出：α、λ 与可外推的成员模型" },
    { n: "3", h: "调度优化", q: "组织应如何设定开会规则？", i: "编排者选择 u = (K, m, M, I, θ)", o: "输出：最优静态规则与自适应策略" },
  ];
  boxes.forEach((b, i) => {
    const x = 0.6 + i * 4.25;
    card(s, x, 1.85, 3.6, 4.1);
    dot(s, x + 0.3, 2.1, b.n);
    T(s, b.h, { x: x + 0.85, y: 2.1, w: 2.5, h: 0.42, fontSize: 20, bold: true, color: C.text2, valign: "middle" });
    T(s, b.q, { x: x + 0.3, y: 2.8, w: 3.0, h: 0.9, fontSize: 16, bold: true, color: C.accent1 });
    T(s, b.i, { x: x + 0.3, y: 3.85, w: 3.0, h: 0.9, fontSize: 14 });
    T(s, b.o, { x: x + 0.3, y: 4.8, w: 3.0, h: 0.9, fontSize: 14 });
    if (i < 2) arrow(s, x + 3.7, 3.7, 0.45);
  });
  T(s, "全部分析只用原始日志与项目已有的环境 / DP 代码，没有使用 Codex 的结果和脚本。", { x: 0.6, y: 6.25, w: 12, h: 0.4, fontSize: 13, color: C.accent3 });
}

// 4 section: data
divider("01", "实验与数据", "Meeting Game 设定、2×2 实验设计与数据质量");

// 5 game & design
{
  const s = content("实验设计", "Meeting Game：在积压问题与停工开会之间权衡",
    "环境按 Roels 与 Corbett 2024 和项目 Phase 1.1–1.2 的校准。两个基准都是研究者后台计算的，不进入提示词。实验是 2×2：规则 PC/PP 乘以信息 私有/公开，每个条件 30 局，四个条件在第 e 局共用同一组随机冲击，所以可以按种子配对比较。");
  T(s, "博弈设定", { x: 0.6, y: 1.75, w: 5.6, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
  bullets(s, [
    "4 名成员并行生产，有 x 个未解决问题时产出 0.5^x",
    "生产轮中每人以 0.10 的概率新增一个问题",
    "开会轮：全员产出为 0，所有问题清零",
    "每轮以 0.98 的概率继续，平均 50 轮",
    "状态 (x, τ)：τ 为上次会议后已生产的轮数",
  ], { x: 0.6, y: 2.25, w: 4.9, h: 2.5, fontSize: 14 });
  T(s, "两个基准", { x: 0.6, y: 4.75, w: 4.9, h: 0.4, fontSize: 18, bold: true, color: C.text2 });
  bullets(s, [
    "社会最优 FB：3 个问题或 2 人有问题时开会",
    "理性均衡 EQ：「自己有问题就投 C」",
  ], { x: 0.6, y: 5.2, w: 4.9, h: 1.2, fontSize: 14 });

  // 2x2 grid
  const gx = 7.3, gy = 2.25, cw = 2.6, ch = 1.45;
  T(s, "私有信息", { x: gx, y: 1.8, w: cw, h: 0.35, fontSize: 14, bold: true, color: C.accent1, align: "center" });
  T(s, "公开信息", { x: gx + cw + 0.15, y: 1.8, w: cw, h: 0.35, fontSize: 14, bold: true, color: C.accent1, align: "center" });
  const rows = [["PC", "K=1，一票即开会", ["6,896", "7,124"]], ["PP", "K=4，全员同意", ["7,932", "7,884"]]];
  rows.forEach((r, i) => {
    const y = gy + i * (ch + 0.15);
    T(s, [{ text: r[0], options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } }, { text: r[1], options: { fontSize: 12, color: C.accent3 } }],
      { x: 5.75, y, w: 1.45, h: ch, valign: "middle" });
    r[2].forEach((n, j) => {
      const x = gx + j * (cw + 0.15);
      card(s, x, y, cw, ch);
      T(s, [{ text: n, options: { fontSize: 24, bold: true, color: C.text2, breakLine: true } }, { text: "次决策 · 30 局 · 2,143 轮", options: { fontSize: 12, color: C.accent3 } }],
        { x: x + 0.2, y, w: cw - 0.4, h: ch, valign: "middle", align: "center" });
    });
  });
  bullets(s, [
    "四条件共用同一批 30 条随机路径，按种子配对",
    "提示词 en_v1：中性描述规则，不告诉得分与目标",
    "29,836 次调用全部解析成功，无重试，约 4.3 美元",
  ], { x: 5.75, y: 5.4, w: 6.95, h: 1.3, fontSize: 14 });
}

// 6 tau=1 misread
{
  const s = content("数据质量", "τ=1 时规则被系统性误读，需要在估计中单独控制",
    "通读理由时发现：τ=1 也就是会后已工作 1 轮、按规则可以开会时，大量理由写着本轮不能开会。人工抽查 40 条标记，38 条确实是误读。很可能是措辞问题：规则写会后那一轮不能开会，状态又显示已工作 1 轮。处理方式是所有模型加 τ=1 虚拟变量，并做剔除样本的稳健性；下一批应改写这句规则。");
  img(s, FIG("task1", "fig2_tau_misread_period.png"), 0.75, 1.6, 11.8, 3.4375, "按 τ 的投 C 率、声称不能开会的比例、投 C 率随局内轮次的变化");
  const rates = [["PC-private", "18.2%"], ["PC-public", "44.8%"], ["PP-private", "27.2%"], ["PP-public", "59.5%"]];
  T(s, "τ=1 时声称「本轮不能开会」的比例", { x: 0.6, y: 5.18, w: 7.4, h: 0.3, fontSize: 13, bold: true, color: C.accent3 });
  rates.forEach((r, i) => {
    const x = 0.6 + i * 1.88;
    card(s, x, 5.55, 1.72, 1.15);
    T(s, r[1], { x, y: 5.62, w: 1.72, h: 0.6, fontSize: 24, bold: true, color: C.accent2, align: "center", valign: "middle" });
    T(s, r[0], { x, y: 6.22, w: 1.72, h: 0.35, fontSize: 12, color: C.text1, align: "center" });
  });
  bullets(s, [
    "τ≥2 时只有 2%–5%",
    "人工抽查 40 条：38 条确为误读",
    "处理：τ=1 虚拟变量 + 剔除样本稳健性",
    "下一批改写「会后那一轮」的措辞",
  ], { x: 8.3, y: 5.2, w: 4.4, h: 1.6, fontSize: 14 });
}

// 7 section task1
divider("02", "Task 1：实测行为与团队结果", "规则和信息如何影响投票与团队结果；与社会最优、理性均衡在同一批路径上对照");

// 8 efficiency
{
  const s = content("Task 1 · 团队结果", "四个条件都好于理性均衡，PC-public 接近社会最优",
    "效率是相对社会最优在同一批冲击上的福利。四个 LLM 条件都高于各自规则的理性均衡，PP 的提升最大，因为 PP 的理性均衡几乎从不开会。区间是按种子的配对自助法。");
  s.addChart(pres.charts.BAR, [{ name: "效率", labels: ["PC-private", "PC-public", "PP-private", "PP-public", "EQ-PC", "EQ-PP"], values: [95.7, 97.7, 89.5, 90.0, 92.7, 81.3] }],
    Object.assign(axisFont(), {
      x: 0.6, y: 1.7, w: 6.6, h: 5.0, barDir: "col", barGapWidthPct: 60,
      chartColors: [HEX.accent1, HEX.accent1, HEX.accent1, HEX.accent1, HEX.accent3, HEX.accent3],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
      valAxisMinVal: 75, valAxisMaxVal: 100, valAxisMajorUnit: 5,
      showTitle: true, title: "相对社会最优的效率（%）  蓝：LLM 团队 · 灰：理性均衡",
      showLegend: false,
    }));
  T(s, "相对各自理性均衡的每轮福利增益", { x: 7.6, y: 1.8, w: 5.1, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  table(s, [
    ["条件", "每轮福利", "增益 [95% 区间]"],
    ["PC-private", "3.078", "+0.095 [0.063, 0.126]"],
    ["PC-public", "3.143", "+0.160 [0.124, 0.203]"],
    ["PP-private", "2.878", "+0.262 [0.156, 0.357]"],
    ["PP-public", "2.896", "+0.279 [0.184, 0.372]"],
  ], { x: 7.6, y: 2.3, w: 5.1, colW: [1.35, 1.05, 2.7], rowH: 0.4, fontSize: 13 });
  bullets(s, [
    "社会最优每轮福利 3.217；EQ-PC 2.983，EQ-PP 2.616",
    "LLM 成员比理性均衡更克制，又没有达到团队最优",
  ], { x: 7.6, y: 4.65, w: 5.1, h: 1.6, fontSize: 14 });
}

// 9 rule effect
{
  const s = content("Task 1 · 规则与信息效应", "规则决定个人投票能否变成团队会议；公开信息让会开得更准",
    "PC 下所有 C 票都变成会议；PP 下只有 17%–24% 的 C 票落在会议里，近九成该开的会没开成。信息主效应较小，主要体现为误协调减少，也就是会开得更准，开会次数并没有增加。");
  table(s, [
    ["指标（以社会最优判断）", "PC", "PP"],
    ["投票转化率", "100%", "17%–24%"],
    ["漏协调率（该开没开）", "46%–48%", "88%–89%"],
    ["误协调率（不该开却开）", "40%–57%", "1%–3%"],
    ["平均积压问题数", "0.67–0.79", "2.28–2.55"],
    ["团队协调率", "16%–19%", "6%–7%"],
  ], { x: 0.6, y: 1.8, w: 6.4, colW: [2.9, 1.75, 1.75], rowH: 0.48, fontSize: 14 });
  T(s, "2×2 配对对比（每轮福利）", { x: 7.5, y: 1.8, w: 5.2, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  const eff = [
    ["规则主效应 PC−PP", "+0.223", "[0.190, 0.256]", C.accent1],
    ["信息主效应 公开−私有", "+0.041", "[0.004, 0.088]", C.accent1],
    ["PC 内 公开−私有", "+0.065", "[0.030, 0.105]", C.accent1],
    ["PP 内 公开−私有", "+0.018", "不显著", C.accent3],
  ];
  eff.forEach((e, i) => {
    const y = 2.3 + i * 0.78;
    card(s, 7.5, y, 5.2, 0.66);
    T(s, e[0], { x: 7.7, y, w: 2.5, h: 0.66, fontSize: 14, valign: "middle" });
    T(s, e[1], { x: 10.1, y, w: 1.1, h: 0.66, fontSize: 20, bold: true, color: e[3], valign: "middle", align: "right" });
    T(s, e[2], { x: 11.3, y, w: 1.3, h: 0.66, fontSize: 12, color: C.accent3, valign: "middle" });
  });
  T(s, "PC 内公开信息使误协调率下降 16.8 个百分点，漏协调率无显著变化。", { x: 7.5, y: 5.5, w: 5.2, h: 0.8, fontSize: 14, color: C.text1 });
}

// 10 fixed-vote decomposition
{
  const s = content("Task 1 · 固定投票重算", "计票门槛解释了 PC 与 PP 开会率差距的大部分",
    "保持日志里每一张票不变，只把计票门槛换成另一种规则。若只看门槛，PC 应比 PP 多开 33 到 45 个百分点的会；PP 成员更积极地投 C，抵消了大约三分之二，实际差距只剩 12 到 16 个百分点。这只是即时重算，换规则后状态路径本来会不同。");
  s.addChart(pres.charts.BAR, [
    { name: "计票门槛部分", labels: ["私有信息", "公开信息"], values: [44.8, 33.0] },
    { name: "投票行为部分", labels: ["私有信息", "公开信息"], values: [-28.3, -21.4] },
    { name: "实际总差距", labels: ["私有信息", "公开信息"], values: [16.4, 11.6] },
  ], Object.assign(axisFont(), {
    x: 0.6, y: 1.7, w: 6.8, h: 5.0, barDir: "col", barGrouping: "clustered", barGapWidthPct: 70,
    chartColors: [HEX.accent1, HEX.accent2, HEX.dk2],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "+0.0;-0.0",
    valAxisMinVal: -40, valAxisMaxVal: 50, valAxisMajorUnit: 10,
    showTitle: true, title: "PC 与 PP 在可开会轮次的开会率之差（百分点）",
    showLegend: true, legendPos: "b",
  }));
  card(s, 7.8, 1.85, 4.9, 2.2);
  T(s, "同一批票改按 K=1 计票", { x: 8.1, y: 2.0, w: 4.4, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  T(s, [{ text: "73.2%", options: { fontSize: 36, bold: true, color: C.text2 } }, { text: "  vs 实际 6.6%", options: { fontSize: 18, color: C.accent3 } }],
    { x: 8.1, y: 2.4, w: 4.4, h: 0.8, valign: "middle" });
  T(s, "PP-private 可开会轮次的开会率", { x: 8.1, y: 3.3, w: 4.4, h: 0.4, fontSize: 13 });
  bullets(s, [
    "PP 的问题不在成员不想开会，而在全票门槛拦住了大多数提议",
    "分解区间来自 4,000 次种子自助法",
    "只解释即时效应：换规则后状态路径会不同",
  ], { x: 7.8, y: 4.35, w: 4.9, h: 2.3, fontSize: 14 });
}

// 11 state->action
{
  const s = content("Task 1 · 状态 → 行动", "PC 下成员能忍 1 个问题；公开信息改变了谁来提议开会",
    "左图按自身问题数看投 C 率：PC 下有 1 个问题时只有 20% 到 29% 叫停，到 2 个才大多叫停，接近社会最优门槛，而理性均衡是一有问题就叫停。公开信息下，成员会看别人有没有问题再决定。PP 下失败后会更坚持投 C。");
  img(s, FIG("task1", "fig1_votes_and_coordination.png"), 0.75, 1.6, 11.8, 3.4375, "按自身问题数的投 C 率、投 C 率与团队开会收益的关系、个体与团队协调率");
  const ins = [
    ["PC 先忍再叫停", "1 个问题时 20%–29% 投 C，2 个问题时 74%–97%，接近社会最优门槛"],
    ["公开信息改变提议者", "PP-public：只有自己有问题时 6% 投 C；≥2 人有问题时升到 59%"],
    ["PP 失败后更坚持", "连续投 C 未成功每多一次，下一次投 C 的对数几率 +0.34"],
  ];
  ins.forEach((t, i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 5.2, 3.85, 1.5);
    T(s, t[0], { x: x + 0.25, y: 5.3, w: 3.4, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
    T(s, t[1], { x: x + 0.25, y: 5.68, w: 3.4, h: 0.95, fontSize: 13 });
  });
}

// 12 strategy profiles + rationale
{
  const s = content("Task 1 · 策略剖面与理由", "PP 下多数成员「有问题就投」；理由文本与行动高度一致",
    "以成员乘局为单位把策略分成五类。PP-private 下 82% 是自身修复型；PP-public 出现了 24% 的集体或无成本投票型，理由里会说投 C 不耽误工作。理由文本能很好地预测行动，但目前只是单人编写的关键词词典，还没有双人一致性检验。");
  const labels = ["PC-private", "PC-public", "PP-private", "PP-public"];
  s.addChart(pres.charts.BAR, [
    { name: "自身修复型", labels, values: [13, 3, 82, 30] },
    { name: "容忍型", labels, values: [28, 39, 1, 26] },
    { name: "生产优先", labels, values: [48, 46, 3, 9] },
    { name: "集体 / 无成本投票", labels, values: [0, 0, 4, 24] },
    { name: "未遇到自身问题", labels, values: [11, 12, 11, 11] },
  ], Object.assign(axisFont(), {
    x: 0.6, y: 1.7, w: 6.9, h: 5.0, barDir: "col", barGrouping: "stacked", barGapWidthPct: 55,
    chartColors: [HEX.accent2, HEX.accent1, "9DB8CF", HEX.accent4, "D5DBE1"],
    showValue: true, dataLabelPosition: "ctr", dataLabelFormatCode: '[<5]"";0', dataLabelColor: "FFFFFF",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25,
    showTitle: true, title: "策略类型占比（成员 × 局，%）",
    showLegend: true, legendPos: "b",
  }));
  T(s, "理由核查（文本通道）", { x: 7.9, y: 1.8, w: 4.8, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  const stats = [["0.96", "只用文本主题预测行动的 AUC（只用状态：0.92）"], ["93–97%", "可判断隐含行动的理由中与实际行动一致的比例"], ["10–18%", "PP 投 C 的理由中「投 C 不耽误工作」的比例（只在 PP 出现）"]];
  stats.forEach((st, i) => {
    const y = 2.3 + i * 1.12;
    card(s, 7.9, y, 4.8, 0.98);
    T(s, st[0], { x: 8.05, y, w: 1.55, h: 0.98, fontSize: 22, bold: true, color: C.accent1, valign: "middle", align: "center" });
    T(s, st[1], { x: 9.7, y, w: 2.85, h: 0.98, fontSize: 13, valign: "middle" });
  });
  T(s, "局限：单人编写的关键词词典，尚未做双人编码一致性检验。", { x: 7.9, y: 5.75, w: 4.8, h: 0.8, fontSize: 13, color: C.accent3 });
}

// 13 section task2
divider("03", "Task 2：投票结构模型", "估计成员对团队福利的权重 α 与理性程度 λ，并检验模型能否复现团队结果");

// 14 model + main estimate
{
  const s = content("Task 2 · 模型与主估计", "成员把队友产出按自身产出的约 71% 计入效用",
    "效用是自身产出和团队福利的加权，权重 α。投票是 logit，收益差包含延续价值。λ 是两项系数之和，α 是团队项系数占比。主设定用 BEHinfo 延续价值，也就是用 LLM 团队自己的实际行为来算未来，私有条件对他人问题取期望；合并四个条件，加条件截距和 τ=1 虚拟变量。");
  card(s, 0.6, 1.8, 6.6, 3.3);
  T(s, "模型", { x: 0.9, y: 1.95, w: 6, h: 0.35, fontSize: 14, bold: true, color: C.accent1 });
  const sub = (t) => ({ text: t, options: { subscript: true } });
  const r = (t, o) => ({ text: t, options: o || {} });
  T(s, [r("U"), sub("i"), r("(a) = (1 − α)·π"), sub("i"), r("(a) + α·W(a)", { breakLine: true }),
         r("Pr(C) = σ(β"), sub("0"), r(" + β"), sub("π"), r("·Δπ"), sub("i"), r(" + β"), sub("W"), r("·ΔW)", { breakLine: true }),
         r("λ = β"), sub("π"), r(" + β"), sub("W"), r("，  α = β"), sub("W"), r(" / λ")],
    { x: 0.9, y: 2.35, w: 6.1, h: 1.4, fontSize: 18, color: C.text2, lineSpacingMultiple: 1.25 });
  T(s, "Δπ、ΔW 均含延续价值；α = 0 对应自利（EQ），α = 1 对应团队最优（FB）", { x: 0.9, y: 3.95, w: 6.1, h: 0.9, fontSize: 14 });
  bullets(s, [
    "主设定：BEHinfo 延续价值（用 LLM 团队自身行为、两步 CCP）",
    "合并四个条件 + 条件截距 + τ=1 虚拟变量；按局聚类标准误与种子自助法",
  ], { x: 0.6, y: 5.35, w: 6.6, h: 1.4, fontSize: 14 });
  const big = [["α", "0.709", "[0.681, 0.741]", "队友产出相对自身产出的权重"], ["λ", "1.414", "[1.357, 1.503]", "对效用差的敏感度（理性程度）"]];
  big.forEach((b, i) => {
    const y = 1.8 + i * 2.0;
    card(s, 7.6, y, 5.1, 1.8);
    T(s, b[0] + " = " + b[1], { x: 7.9, y: y + 0.15, w: 4.6, h: 0.85, fontSize: 40, bold: true, color: C.text2, valign: "middle" });
    T(s, "95% 区间 " + b[2], { x: 7.9, y: y + 1.0, w: 4.6, h: 0.3, fontSize: 13, color: C.accent3 });
    T(s, b[3], { x: 7.9, y: y + 1.33, w: 4.6, h: 0.35, fontSize: 14 });
  });
  T(s, "τ=1 系数 −2.32（SE 0.23）：吸收规则误读的影响", { x: 7.6, y: 5.95, w: 5.1, h: 0.6, fontSize: 14, color: C.accent2 });
}

// 15 by cell & reference
{
  const s = content("Task 2 · 分条件与分口径", "α 始终在 0 与 1 之间；公开信息下更高，PC 下 λ 更高",
    "四种延续价值口径下 α 介于 0.4 到 0.7，始终显著大于 0、小于 1。公开信息下 α 更高，PC 下 λ 远高于 PP。PC-private 单独估计不可识别，因为两个收益差高度相关，所以主设定合并四个条件。剔除 τ=1 和误读样本后结论不变。");
  img(s, FIG("task2", "fig1_alpha_lambda_by_reference.png"), 0.6, 1.65, 8.0, 2.647, "四种口径下分条件与合并估计的 alpha 和 lambda");
  table(s, [
    ["合并估计", "FB", "EQ", "BEH", "BEHinfo（主）"],
    ["α", "0.40", "0.53", "0.50", { text: "0.71", options: { bold: true, color: HEX.accent2 } }],
    ["λ", "2.5", "0.6", "1.1", { text: "1.4", options: { bold: true, color: HEX.accent2 } }],
  ], { x: 0.6, y: 4.95, w: 8.0, colW: [1.6, 1.4, 1.4, 1.4, 2.2], rowH: 0.4, fontSize: 13 });
  bullets(s, [
    { text: "公开 vs 私有：α 0.78 vs 0.54" },
    { text: "PC vs PP：λ 3.9 vs 1.2" },
    { text: "PC-private 单独不可识别（Δπ 与 ΔW 相关 0.90）→ 合并四个条件估计" },
    { text: "剔除 τ=1 与误读样本后结论不变；约束估计 α=0.65、λ=1.18" },
  ], { x: 9.0, y: 1.8, w: 3.7, h: 4.8, fontSize: 15 });
}

// 16 validation
{
  const s = content("Task 2 · 模型验证", "两参数模型解释了可预测部分的约 76%，真诚投票优于关键票",
    "按种子 5 折留出。只有两个参数的结构模型，log loss 从只有截距的 0.460 降到 0.323，灵活简约式是 0.278，相当于解释了可预测部分的约 76%。关键票模型在大多数条件下更差，只有 PP-public 更好，和 Task 1 看别人再投的现象一致。同轮四张票只有很弱的相关。");
  s.addChart(pres.charts.BAR, [{ name: "log loss", labels: ["只有条件截距", "结构模型 · EQ", "结构模型 · BEH", "结构模型 · BEHinfo", "结构模型 · FB", "灵活简约式 CCP"], values: [0.460, 0.363, 0.347, 0.323, 0.320, 0.278] }],
    Object.assign(axisFont(), {
      x: 0.6, y: 1.7, w: 6.8, h: 5.0, barDir: "bar", barGapWidthPct: 50,
      chartColors: [HEX.accent3, HEX.accent1, HEX.accent1, HEX.accent2, HEX.accent1, HEX.dk2],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
      valAxisMinVal: 0.2, valAxisMaxVal: 0.5, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0",
      catAxisOrientation: "maxMin",
      showTitle: true, title: "按种子 5 折留出的 log loss（越低越好）",
      showLegend: false,
    }));
  const cards = [
    ["真诚投票 vs 关键票", "合并样本对数似然 −9,612 vs −10,522，真诚投票明显更好；唯一例外是 PP-public（−3,857 vs −3,775）"],
    ["同轮投票相关很弱", "共同冲击权重 w ≤ 0.13；加入相关后回放福利变化 ≤ 0.016"],
    ["AUC", "BEHinfo 0.900，FB 0.899，简约式 0.927"],
  ];
  cards.forEach((c, i) => {
    const y = 1.85 + i * 1.6;
    card(s, 7.8, y, 4.9, 1.4);
    T(s, c[0], { x: 8.05, y: y + 0.12, w: 4.4, h: 0.35, fontSize: 15, bold: true, color: C.accent1 });
    T(s, c[1], { x: 8.05, y: y + 0.5, w: 4.45, h: 0.85, fontSize: 13 });
  });
}

// 17 replay + latent classes
{
  const s = content("Task 2 · 动态回放与异质性", "估计参数放回模拟器，复现了四个条件的团队结果",
    "把主设定参数放进量化响应不动点模拟器，在各自规则下求解。福利和开会率的排序和大小基本复现。PC-private 偏差最大，因为模型没有包含用 τ 推断他人问题的机制。潜类别分析选 3 类，α 都在 0.61 到 0.78，没有自利型，异质性主要在 λ。");
  table(s, [
    ["条件", "每轮福利", "开会率", "个体协调率"],
    ["PC-private", "2.985 / 3.078", "20.3% / 18.5%", "7.7% / 7.1%"],
    ["PC-public", "3.112 / 3.143", "17.1% / 15.7%", "6.7% / 7.0%"],
    ["PP-private", "2.850 / 2.878", "5.8% / 6.1%", "40.7% / 38.9%"],
    ["PP-public", "2.951 / 2.896", "6.8% / 6.7%", "34.6% / 30.8%"],
  ], { x: 0.6, y: 1.85, w: 7.4, colW: [1.5, 1.95, 1.95, 2.0], rowH: 0.5, fontSize: 13 });
  T(s, "每格为「模型 / 观测」。PC-private 偏差最大：模型没有包含「用 τ 推断他人问题」的机制。", { x: 0.6, y: 4.55, w: 7.4, h: 0.5, fontSize: 14, color: C.accent3 });
  T(s, "潜类别混合（按 BIC 选 3 类）", { x: 8.4, y: 1.8, w: 4.3, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  const cls = [["36%", "α 0.73", "λ 1.65"], ["40%", "α 0.62", "λ 3.80"], ["25%", "α 0.78", "λ 0.84"]];
  cls.forEach((c, i) => {
    const y = 2.3 + i * 0.95;
    card(s, 8.4, y, 4.3, 0.8);
    T(s, c[0], { x: 8.55, y, w: 1.1, h: 0.8, fontSize: 22, bold: true, color: C.accent1, valign: "middle" });
    T(s, c[1], { x: 9.8, y, w: 1.4, h: 0.8, fontSize: 16, valign: "middle" });
    T(s, c[2], { x: 11.2, y, w: 1.4, h: 0.8, fontSize: 16, valign: "middle" });
  });
  T(s, "α 分布很窄、没有自利型 → 异质性主要在 λ；可作为「LLM 压缩行为异质性」的证据，需与真人实验对照。", { x: 8.4, y: 5.25, w: 4.3, h: 1.4, fontSize: 13 });
}

// 18 section task3
divider("04", "Task 3：调度机制优化", "以结构模型为成员，比较静态规则、能看到 issue 的自适应编排和只按时间切换的规则");

// 19 simulator
{
  const s = content("Task 3 · 模拟器", "编排者只选规则，不替成员投票",
    "上层编排者选择机制 u，包括计票门槛 K、最短与强制开会间隔、信息披露和奖励塑造。底层成员按 Task 2 的模型在当前机制下求量化响应不动点，再用精确 DP 计算团队结果。K=2、3 的截距无法从数据识别，用 PC 与 PP 的截距插值，并另做两种情景。");
  const bx = [
    { x: 0.6, h: "编排者", lines: ["选择 u = (K, m, M, I, θ)", "K：计票门槛 1–4", "m / M：最短 / 强制开会间隔", "I：私有或公开信息", "θ：奖励塑造权重"] },
    { x: 4.85, h: "成员（Task 2 模型）", lines: ["logit 量化响应不动点", "参数 α = 0.709，λ = 1.414", "截距 b₀(K, I) + τ=1 项", "私有信息下对他人问题取期望"] },
    { x: 9.1, h: "团队结果", lines: ["精确 DP 计算平稳指标", "每轮福利与相对 FB 效率", "开会率、误 / 漏协调率", "1,000 局独立测试集复核"] },
  ];
  bx.forEach((b, i) => {
    card(s, b.x, 1.8, 3.6, 2.85);
    T(s, b.h, { x: b.x + 0.25, y: 1.95, w: 3.1, h: 0.4, fontSize: 17, bold: true, color: C.text2 });
    bullets(s, b.lines, { x: b.x + 0.25, y: 2.45, w: 3.15, h: 2.1, fontSize: 13 });
    if (i < 2) arrow(s, b.x + 3.68, 3.05, 0.5);
  });
  T(s, "求解与比较", { x: 0.6, y: 4.9, w: 6, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  bullets(s, [
    "静态网格 351 个机制；自适应：精确策略迭代、成员预期一致版本、Q-learning（300 万轮）、线性 ADP",
    "看不到 issue 时：按 τ 切换门槛的 264 种规则；测试集 1,000 局（种子 77777）",
  ], { x: 0.6, y: 5.35, w: 7.6, h: 1.4, fontSize: 14 });
  card(s, 8.6, 4.95, 4.1, 1.7, "FBEFEA", "assumption-card");
  T(s, "关键假设", { x: 8.85, y: 5.08, w: 3.6, h: 0.35, fontSize: 14, bold: true, color: C.accent2 });
  T(s, "K=2/3 的截距在 PC 与 PP 之间线性插值；另做「像 PC」「像 PP」两种情景", { x: 8.85, y: 5.45, w: 3.65, h: 1.1, fontSize: 13 });
}

// 20 static mechanisms
{
  const s = content("Task 3 · 静态机制", "最优静态规则：4 人中 2 票即开会 + 公开信息（97.6%）",
    "K=2 既挡住了 PC 下一人有一两个问题就叫停的误协调，又不像 PP 那样难以凑齐票数。每个 K 下公开信息都更好。模拟器自检：最优固定间隔是每 7 轮开一次会，效率 95.4%，与项目的理性基线一致。");
  const hl = (t) => ({ text: t, options: { bold: true, color: HEX.accent2 } });
  table(s, [
    ["机制", "相对 FB", "开会率", "误协调", "漏协调"],
    [hl("K=2-of-4，公开"), hl("97.6%"), "11.0%", "8%", "68%"],
    ["PC-Cmin（m=4），公开", "97.4%", "14.3%", "33%", "58%"],
    ["HS（一人决定），公开", "97.2%", "12.2%", "21%", "67%"],
    ["PC，公开", "96.8%", "17.1%", "46%", "42%"],
    ["K=2-of-4，私有", "96.2%", "11.3%", "19%", "73%"],
    ["PP-Cmax（每 7 轮强制），公开", "95.5%", "13.5%", "35%", "70%"],
    ["固定间隔 FI（T=7）", "95.4%", "13.4%", "35%", "71%"],
    ["PC，私有", "92.9%", "20.3%", "60%", "52%"],
    ["PP，公开", "91.8%", "6.8%", "0%", "87%"],
    ["PP，私有", "88.7%", "5.8%", "1%", "90%"],
  ], { x: 0.6, y: 1.75, w: 7.2, colW: [3.0, 1.05, 1.05, 1.05, 1.05], rowH: 0.42, fontSize: 13 });
  const ins20 = [
    ["为什么是 K=2", "既挡住 PC 下一人有一两个问题就叫停的过早会议，又不像 PP 那样难以凑齐票数"],
    ["信息披露", "每个 K 下公开信息都更好；对公开的投票规则，加时间约束几乎没有额外收益"],
    ["模拟器自检", "最优固定间隔为每 7 轮开一次会（95.4%），与项目的理性基线完全一致"],
  ];
  ins20.forEach((t, i) => {
    const y = 1.8 + i * 1.62;
    card(s, 8.2, y, 4.5, 1.45);
    T(s, t[0], { x: 8.45, y: y + 0.12, w: 4.0, h: 0.35, fontSize: 15, bold: true, color: C.accent1 });
    T(s, t[1], { x: 8.45, y: y + 0.5, w: 4.05, h: 0.9, fontSize: 13 });
  });
}

// 21 adaptive
{
  const s = content("Task 3 · 自适应编排", "能看到 issue 的编排者几乎追平社会最优（99.4%）",
    "编排者每轮在 8 个投票规则中选择。精确策略迭代的策略结构很清楚：全队没问题或只有一人有一两个问题时选 K=4，相当于压住会议；两人及以上有问题或总问题数达到 3 时选 K=1 放行。这正是社会最优门槛的投票实现。看不到 issue 时，按时间切换只比静态规则多 0.011。");
  img(s, FIG("task3", "fig2_adaptive_policy_structure.png"), 0.6, 1.7, 7.6, 2.778, "自适应策略在各状态下选择的 K 及按 τ 的平均 K");
  card(s, 0.6, 4.75, 7.6, 1.95);
  T(s, "策略结构", { x: 0.85, y: 4.88, w: 7, h: 0.35, fontSize: 15, bold: true, color: C.accent1 });
  bullets(s, [
    "全队无问题，或只有 1 人有 1–2 个问题 → K=4，压住会议",
    "≥2 人有问题，或总问题数 ≥3 → K=1，立即放行",
    "相当于社会最优开会门槛的投票实现",
  ], { x: 0.85, y: 5.28, w: 7.2, h: 1.4, fontSize: 14 });
  table(s, [
    ["求解器 / 规则", "相对 FB"],
    [{ text: "精确策略迭代", options: { bold: true } }, { text: "99.4%", options: { bold: true, color: HEX.accent2 } }],
    ["成员预期一致版本", "99.4%"],
    ["线性 ADP", "99.4%"],
    ["表格 Q-learning（300 万轮）", "98.3%"],
    ["按时间切换（看不到 issue）", "97.9%"],
    ["最优静态 K=2，公开", "97.6%"],
  ], { x: 8.6, y: 1.75, w: 4.1, colW: [2.9, 1.2], rowH: 0.45, fontSize: 13 });
  T(s, "Q-learning 的压缩状态丢掉了「谁有问题」；能看到 issue 时信息披露只是锦上添花（只用私有 99.0%）。", { x: 8.6, y: 5.1, w: 4.1, h: 1.5, fontSize: 13, color: C.accent3 });
}

// 22 test set
{
  const s = content("Task 3 · 独立测试集", "收益来自减少过早会议，并在真正需要时及时开会",
    "1,000 局新路径上，所有策略共用同一批冲击。与 PC-public 相比，自适应策略几乎消除了误协调，开会率从 17% 降到 12.6%。与最优静态规则相比，收益主要来自真正需要时及时开会，漏协调率从 69% 降到 39%。");
  const labels = ["自适应 · 精确 DP", "自适应 · 线性 ADP", "自适应 · Q-learning", "时间切换 K2→K1", "最优静态 K=2 公开", "PC 公开", "最优 FI（T=7）", "PC 私有", "PP 公开", "PP 私有"];
  const vals = [99.4, 99.4, 98.4, 98.0, 97.6, 97.0, 95.5, 92.9, 92.0, 88.8];
  s.addChart(pres.charts.BAR, [{ name: "效率", labels, values: vals }], Object.assign(axisFont(), {
    x: 0.6, y: 1.7, w: 7.4, h: 5.0, barDir: "bar", barGapWidthPct: 45,
    chartColors: [HEX.accent2, HEX.accent2, HEX.accent2, HEX.accent1, HEX.accent1, HEX.accent3, HEX.accent3, HEX.accent3, HEX.accent3, HEX.accent3],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 85, valAxisMaxVal: 100, valAxisMajorUnit: 5, catAxisOrientation: "maxMin", catAxisLabelFontSize: 11,
    showTitle: true, title: "1,000 局测试集：相对社会最优的效率（%）",
    showLegend: false,
  }));
  const cmp = [
    ["对比 PC-public", [["误协调率", "46%", "≈0%"], ["开会率", "17.0%", "12.6%"]]],
    ["对比最优静态 K=2", [["漏协调率", "69%", "39%"], ["平均积压", "1.26", "0.97"]]],
  ];
  cmp.forEach((c, i) => {
    const y = 1.85 + i * 2.3;
    card(s, 8.4, y, 4.3, 2.1);
    T(s, c[0], { x: 8.65, y: y + 0.12, w: 3.8, h: 0.35, fontSize: 15, bold: true, color: C.accent1 });
    c[1].forEach((m, j) => {
      const yy = y + 0.6 + j * 0.75;
      T(s, m[0], { x: 8.65, y: yy, w: 1.4, h: 0.6, fontSize: 14, valign: "middle" });
      T(s, [{ text: m[1], options: { color: HEX.accent3 } }, { text: "  →  ", options: { color: HEX.accent3 } }, { text: m[2], options: { bold: true, color: HEX.accent2 } }],
        { x: 10.05, y: yy, w: 2.5, h: 0.6, fontSize: 20, valign: "middle" });
    });
  });
  T(s, "社会最优每轮 3.215；自适应 3.197 [3.189, 3.204]", { x: 8.4, y: 6.4, w: 4.3, h: 0.3, fontSize: 12, color: C.accent3 });
}

// 23 robustness
{
  const s = content("Task 3 · 稳健性与成本", "自适应收益在各情景下都成立；静态最优只对 K=2 截距敏感",
    "所有情景下自适应编排都比同情景的最优静态规则每轮多 0.035 到 0.092。唯一会改变最优静态规则的是 K=2、3 的截距：如果 K=2 时成员像 PP 一样倾向投 C 不足，最优静态规则就变成 PC-public。运营成本和奖励塑造都是假设情景。");
  const red = (t) => ({ text: t, options: { bold: true, color: HEX.accent2 } });
  table(s, [
    ["情景", "最优静态", "自适应收益"],
    ["主设定", "K2-公开", "+0.057"],
    ["α 取区间下 / 上界", "K2-公开", "+0.058 / +0.056"],
    ["λ 取区间下 / 上界", "K2-公开", "+0.059 / +0.054"],
    ["K2、K3 截距像 PC", "K2-公开", "+0.046"],
    [red("K2、K3 截距像 PP"), red("PC-公开"), "+0.081"],
    ["去掉 τ=1 误读", "K2-公开", "+0.057"],
    ["α=0（完全自利）/ α=1", "K2-私有 / K2-公开", "+0.092 / +0.046"],
    ["潜类别团队（14 种组成）", "K2 或 PC，公开", "+0.035–0.073"],
    ["同轮投票相关（w=0.05）", "K2-公开", "+0.055"],
  ], { x: 0.6, y: 1.75, w: 7.6, colW: [3.0, 2.3, 2.3], rowH: 0.46, fontSize: 13 });
  T(s, "运营成本与奖励塑造（假设情景）", { x: 8.6, y: 1.8, w: 4.1, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  bullets(s, [
    "披露成本每轮 0.05 时：只在约 5% 的轮次公开信息，最优静态规则变为私有 K=2",
    "每次会议额外成本 0–1：开会率几乎不变（12.3%–12.7%）",
    "18 种成本组合下，自适应每轮多 0.04–0.10",
    "奖励塑造 θ：影响在 ±0.01 以内（α 已较高）",
  ], { x: 8.6, y: 2.3, w: 4.1, h: 4.4, fontSize: 14 });
}

// 24 section conclusion
divider("05", "结论与下一步", "三个任务的综合结论、证据边界、需要讨论的问题与下一步计划");

// 25 synthesis
{
  const s = content("综合结论", "问题主要不在个人判断，而在把意见聚合成团队决定的门槛",
    "把三个任务连起来：成员的个人判断大体合理，主要损失来自聚合门槛；这种判断可以用两个稳定参数刻画并复现团队结果；在这个成员模型下，选对门槛和信息披露能拿到大部分收益，再按 issue 状态切换门槛几乎补齐剩下的差距。");
  const steps = [
    ["1", "Task 1", "个人判断大体合理", "介于自利与团队最优之间；PC 能忍 1 个问题。主要损失来自 PP 的全票门槛：同样的票按 K=1 计，开会率从 6.6% 变成 73%。"],
    ["2", "Task 2", "判断可由稳定参数刻画", "α≈0.71、λ≈1.41；两参数模型解释可预测部分的约 76%，回放复现四个条件的团队结果。"],
    ["3", "Task 3", "门槛与可观测性是关键", "2 票即开会 + 公开信息达到 97.6%；能看到 issue 时按状态切换门槛达到 99.4%，按时间切换几乎无益。"],
  ];
  steps.forEach((st, i) => {
    const x = 0.6 + i * 4.15;
    card(s, x, 1.9, 3.85, 3.45);
    dot(s, x + 0.3, 2.15, st[0], i === 2 ? C.accent2 : C.accent1);
    T(s, st[1], { x: x + 0.85, y: 2.15, w: 2.6, h: 0.42, fontSize: 15, bold: true, color: C.accent3, valign: "middle" });
    T(s, st[2], { x: x + 0.3, y: 2.85, w: 3.3, h: 0.8, fontSize: 19, bold: true, color: C.text2 });
    T(s, st[3], { x: x + 0.3, y: 3.75, w: 3.3, h: 1.5, fontSize: 14 });
  });
  card(s, 0.6, 5.65, 12.15, 1.0, "FBEFEA", "takeaway-card");
  T(s, "含义", { x: 0.9, y: 5.65, w: 1.0, h: 1.0, fontSize: 15, bold: true, color: C.accent2, valign: "middle" });
  T(s, "机制设计的重点是选对聚合门槛，并让编排者能观测 issue 状态；这一结论尚需 K=2-public 的真实批次检验。", { x: 1.9, y: 5.65, w: 10.6, h: 1.0, fontSize: 15, valign: "middle" });
}

// 26 boundary + discussion
{
  const s = content("证据边界与讨论", "结论仍受的约束，以及希望和老师讨论的三个问题",
    "左边是证据边界：真实数据只有一个模型、一种提示词，Task 3 的比较都是模拟。右边是希望讨论的三个问题，分别对应下一批实验的设计、τ=1 误读的处理方式，以及结构模型的扩展方向。");
  T(s, "证据边界", { x: 0.6, y: 1.8, w: 5.8, h: 0.4, fontSize: 17, bold: true, color: C.text2 });
  bullets(s, [
    "真实数据：一个模型、一种提示词、一个推理档；只观察到 PC 和 PP",
    "τ=1 被系统性误读，只能在估计中控制",
    "K=2/3 截距、逐期平稳响应、成本和奖励塑造都是假设",
    "模型未包含用 τ 推断他人问题、有限记忆、风险敏感度",
    "理由编码为单人词典；所有结论不外推到真人组织",
  ], { x: 0.6, y: 2.3, w: 5.9, h: 4.3, fontSize: 15 });
  const qs = [
    "下一批是否优先跑 K=2-public，检验事先登记的预测？",
    "τ=1 误读：改写提示词后重跑 PC/PP，还是在现有数据上控制即可？",
    "结构模型是否加入信念与有限记忆，还是保持两参数以便外推？",
  ];
  qs.forEach((q, i) => {
    const y = 1.85 + i * 1.6;
    card(s, 7.0, y, 5.7, 1.4);
    dot(s, 7.25, y + 0.49, String(i + 1), C.accent2);
    T(s, q, { x: 7.9, y, w: 4.6, h: 1.4, fontSize: 15, valign: "middle" });
  });
}

// 27 next steps
{
  const s = content("下一步计划", "先修提示词，再用新批次检验 Task 3 的预测",
    "下一步五件事。第二件最关键：在 K=2-public 下跑一批真实 LLM 实验，用事先登记的数值检验模拟器预测，这直接检验 Task 3 最关键的截距假设。");
  const steps = [
    ["改写 τ=1 规则措辞", "消除「会后那一轮」与「已工作 1 轮」的歧义"],
    ["跑 K=2-public 批次", "事先登记预测：福利≈3.14、开会率≈11%、个体协调率≈12.7%、投票转化率≈55%"],
    ["理由双人编码", "计算 κ，替代单人关键词词典"],
    ["换提示词复核", "用 en_v2 检验主效应方向是否稳定"],
    ["扩展结构模型", "加入信念参数与有限记忆"],
  ];
  steps.forEach((st, i) => {
    const y = 1.8 + i * 0.98;
    dot(s, 0.6, y + 0.2, String(i + 1), i === 1 ? C.accent2 : C.accent1);
    card(s, 1.25, y, 11.45, 0.82, i === 1 ? "FBEFEA" : null);
    T(s, st[0], { x: 1.5, y, w: 3.4, h: 0.82, fontSize: 16, bold: true, color: C.text2, valign: "middle" });
    T(s, st[1], { x: 4.9, y, w: 7.6, h: 0.82, fontSize: 14, valign: "middle" });
  });
}

// 28 appendix
pres.addSection({ title: "附录" });
section = "附录";
{
  const s = content("附录", "复现材料：四个脚本、固定随机种子、约 30 分钟",
    "所有代码和结果都在 claude_analysis 目录下，已提交到仓库。详细的方法参数见 METHODS.md，分阶段的完整报告见 TASK1 到 TASK3 的报告文档。");
  table(s, [
    ["步骤", "命令（仓库根目录）", "随机种子", "用时"],
    ["Task 1", "uv run python claude_analysis/task1_behavior.py", "20261207", "约 1 分钟"],
    ["Task 2", "uv run python claude_analysis/task2_structural.py", "7", "约 5–8 分钟"],
    ["Task 3", "uv run python claude_analysis/task3_scheduling.py", "11；测试集 77777", "约 20 分钟"],
    ["补充分析", "uv run python claude_analysis/supplements.py", "31", "约 2 分钟"],
  ], { x: 0.6, y: 1.85, w: 12.1, colW: [1.4, 6.3, 2.4, 2.0], rowH: 0.5, fontSize: 13, leftCols: [0, 1] });
  T(s, "文档", { x: 0.6, y: 4.6, w: 5, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
  bullets(s, [
    "FULL_REPORT.md：总汇报；TASK1–3_REPORT.md：分阶段文档",
    "METHODS.md：推导、全部参数、过程日志与分析决策",
    "REPORT.md：结果精简版；README.md：运行命令",
  ], { x: 0.6, y: 5.05, w: 12, h: 1.6, fontSize: 14 });
}

// ---------------------------------------------------------------- write
(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  // East Asian theme fonts: pptxgenjs leaves them empty
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  const part = "ppt/theme/theme1.xml";
  let xml = await zip.file(part).async("string");
  xml = xml.replace(/<a:ea typeface=""\/>/g, `<a:ea typeface="${FONT}"/>`);
  zip.file(part, xml);
  for (const name of Object.keys(zip.files)) if (zip.files[name].dir) delete zip.files[name];
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("written", OUT);
})();
