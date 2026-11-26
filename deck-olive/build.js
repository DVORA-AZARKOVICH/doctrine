const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require("C:/Users/dvori/.claude/skills/synced/dc549f51-8d73-4cbd-b5fd-d3f388a68f22_c806c34f-5705-4fd7-ab6d-8b94a7546e2c/pptx/scripts/apply_theme.js");

const IMG = path.join(__dirname, "img");
const OUT = process.argv[2] || path.join(__dirname, "Doctrine-RAG-Defense.pptx");

// ---------- palette ----------
const BG = "ECEEEB", CARD = "F7F8F5", LINE = "CDD2C7", LINE2 = "DDE1D8", INK = "1F241B", INK2 = "4A5242",
  MUTED = "5E6656", FOOT = "7A8270", DEEP = "343D27", OLIVE = "4F5B3A", BROWN = "7A5A3A", KHAKI = "8F7B49",
  BRASS = "A67C2E", SANDD = "B9A98A", SAND = "D6CBAE", TINT_O = "DDE2D2", TINT_B = "E8DDD0", TINT_G = "E4E7DF",
  PALE = "B8B29A", LIGHT = "F2F3EE", WHITE = "FFFFFF", MID = "6B7A52", GRAY = "8F9A7E";
const HEAD = "Bahnschrift SemiBold SemiConden", BODY = "Calibri", MONO = "Consolas";
const THEME = { name: "Doctrine Olive", headFontFace: HEAD, bodyFontFace: BODY,
  colors: { dk1: INK, lt1: BG, dk2: DEEP, lt2: CARD, accent1: OLIVE, accent2: BROWN, accent3: KHAKI, accent4: BRASS, accent5: SANDD, accent6: SAND, hlink: OLIVE, folHlink: BROWN } };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };
pres.author = "Dvora Rosenfeld"; pres.title = "Hierarchical Agentic Graph RAG for Military Doctrine";
const W = 13.333, L = 0.667, R = 12.667, CW = 12.0;

// ---------- layouts ----------
const footer = [
  { text: { text: "Doctrine RAG · Dvora Rosenfeld · MSc defense 2026", options: { x: L, y: 7.08, w: 6, h: 0.25, fontFace: MONO, fontSize: 7.5, color: FOOT, margin: 0, charSpacing: 1 } } },
];
pres.defineSlideMaster({ title: "CONTENT", background: { path: path.join(IMG, "bg-grid.png") }, objects: footer,
  slideNumber: { x: 11.9, y: 7.08, w: 0.77, h: 0.25, fontFace: MONO, fontSize: 7.5, color: FOOT, align: "right", margin: 0 } });
pres.defineSlideMaster({ title: "COVER", background: { path: path.join(IMG, "bg-grid.png") }, objects: [] });
pres.defineSlideMaster({ title: "DARK", background: { color: DEEP }, objects: [] });

// ---------- helpers ----------
function T(s, text, x, y, w, h, o = {}) {
  s.addText(text, Object.assign({ x, y, w, h, fontFace: BODY, fontSize: 12, color: INK, margin: 0, isTextBox: true, valign: "top", align: "left", paraSpaceAfter: 0 }, o));
}
function M(s, text, x, y, w, h, o = {}) { T(s, text, x, y, w, h, Object.assign({ fontFace: MONO, fontSize: 9, color: MUTED, charSpacing: 1.5 }, o)); }
function H(s, text, x, y, w, h, o = {}) { T(s, text, x, y, w, h, Object.assign({ fontFace: HEAD, fontSize: 22, color: INK }, o)); }
function rect(s, x, y, w, h, o = {}) {
  const sh = o.radius ? pres.ShapeType.roundRect : pres.ShapeType.rect;
  const opt = { x, y, w, h, fill: { color: o.fill || CARD }, line: o.line ? { color: o.line, width: o.lw || 0.75, dashType: o.dash || "solid" } : { type: "none" } };
  if (o.radius) opt.rectRadius = o.radius;
  if (o.fill === "none") opt.fill = { type: "none" };
  s.addShape(sh, opt);
}
function card(s, x, y, w, h, o = {}) { rect(s, x, y, w, h, Object.assign({ fill: CARD, line: LINE, radius: 0.04 }, o)); }
function hline(s, x, y, w, color = LINE2, lw = 0.75) { s.addShape(pres.ShapeType.line, { x, y, w, h: 0, line: { color, width: lw } }); }
function vline(s, x, y, h, color = LINE2, lw = 0.75) { s.addShape(pres.ShapeType.line, { x, y, w: 0, h, line: { color, width: lw } }); }
function arrowR(s, x, y, w, color = FOOT) { s.addShape(pres.ShapeType.line, { x, y, w, h: 0, line: { color, width: 1, endArrowType: "triangle" } }); }
function arrowD(s, x, y, h, color = FOOT) { s.addShape(pres.ShapeType.line, { x, y, w: 0, h, line: { color, width: 1, endArrowType: "triangle" } }); }
function arrowU(s, x, y, h, color = FOOT) { s.addShape(pres.ShapeType.line, { x, y, w: 0, h, line: { color, width: 1, beginArrowType: "triangle" } }); }
const ECH = { bn: { t: "II", c: OLIVE, sp: 3 }, co: { t: "I", c: BROWN, sp: 0 }, pl: { t: "•••", c: KHAKI, sp: 1.5 }, bde: { t: "X", c: GRAY, sp: 0 } };
function badge(s, x, y, k, w = 0.48, h = 0.31, o = {}) {
  const e = ECH[k];
  if (o.outline) { rect(s, x, y, w, h, { fill: "none", line: o.outline, lw: 1.25 }); T(s, e.t, x, y, w, h, { fontFace: MONO, fontSize: o.fs || 11, color: o.color || LIGHT, align: "center", valign: "middle", charSpacing: e.sp }); }
  else { rect(s, x, y, w, h, { fill: e.c }); T(s, e.t, x, y, w, h, { fontFace: MONO, fontSize: o.fs || 10, color: CARD, align: "center", valign: "middle", charSpacing: e.sp }); }
}
function header(s, num, section, note, title) {
  M(s, `${num} · ${section}`.toUpperCase(), L, 0.5, 6, 0.25);
  if (note) M(s, note.toUpperCase(), 6.5, 0.5, 6.167, 0.25, { align: "right" });
  H(s, title, L, 0.78, CW, 0.65, { fontSize: 32 });
}
function kicker(s, text, x, y, w, o = {}) { M(s, text.toUpperCase(), x, y, w, 0.25, o); }
function tag(s, text, x, y) { const w = 0.12 + text.length * 0.07; rect(s, x - w, y - 0.09, w, 0.18, { fill: BRASS }); T(s, text, x - w, y - 0.09, w, 0.18, { fontFace: MONO, fontSize: 6.5, color: WHITE, align: "center", valign: "middle", charSpacing: 1 }); }
function dot(s, x, y, color, d = 0.1) { s.addShape(pres.ShapeType.ellipse, { x, y, w: d, h: d, fill: { color }, line: { type: "none" } }); }
function content(num, sec, note, title, notes) {
  const s = pres.addSlide({ masterName: "CONTENT" }); header(s, num, sec, note, title); if (notes) s.addNotes(notes); return s;
}
// flow box: returns width used
function box(s, text, x, y, w, k = "plain", o = {}) {
  const st = { plain: [WHITE, SANDD, INK], store: [OLIVE, OLIVE, LIGHT], graph: [BROWN, BROWN, LIGHT], head: [KHAKI, KHAKI, CARD], agent: [DEEP, DEEP, LIGHT], ans: [TINT_B, SANDD, INK], q: [WHITE, BROWN, BROWN] }[k];
  const h = o.h || 0.58;
  rect(s, x, y, w, h, { fill: st[0], line: o.newTag ? BRASS : st[1], lw: o.newTag ? 1.25 : 0.75, dash: k === "q" ? "dash" : "solid", radius: 0.03 });
  T(s, text, x + 0.08, y, w - 0.16, h, { fontSize: o.fs || 11, color: st[2], align: "center", valign: "middle", fontFace: o.mono ? MONO : BODY, bold: ["store", "graph", "head", "agent", "ans"].includes(k) });
  if (o.newTag) tag(s, o.newTag, x + w - 0.08, y);
}
function band(s, y, label, items, o = {}) {
  const h = 1.12; card(s, L, y, CW, h);
  M(s, label.toUpperCase(), L + 0.25, y + 0.42, 1.2, 0.25, { fontSize: 8.5 });
  const by = y + 0.27; let x = L + 1.45;
  const left = items.filter(i => !i.right), right = items.filter(i => i.right);
  left.forEach((it, i) => { box(s, it.t, x, by, it.w, it.k, it); x += it.w; if (i < left.length - 1) { arrowR(s, x + 0.05, by + 0.29, 0.3); x += 0.4; } });
  let rw = right.reduce((a, it) => a + it.w, 0) + Math.max(0, right.length - 1) * 0.4;
  let rx = R - 0.75 - rw; right.forEach((it, i) => { box(s, it.t, rx, by, it.w, it.k, it); rx += it.w; if (i < right.length - 1) { arrowR(s, rx + 0.05, by + 0.29, 0.3); rx += 0.4; } });
  if (o.down) arrowD(s, R - 0.4, by + 0.05, 0.5);
}
function caption(s, text, metric, y = 5.55) {
  T(s, text, L, y, 8.4, 0.4, { fontFace: HEAD, fontSize: 15, color: INK });
  if (metric) M(s, metric, 9.0, y + 0.05, 3.667, 0.3, { align: "right", fontSize: 10.5, color: OLIVE, bold: true });
}
function stepList(s, items, x, y, w, o = {}) {
  s.addText(items.map((t, i) => ({ text: t, options: { bullet: { code: "2013" }, breakLine: i < items.length - 1, indentLevel: 0 } })),
    { x, y, w, h: o.h || items.length * 0.36, fontFace: BODY, fontSize: o.fs || 11, color: INK, margin: 0, isTextBox: true, valign: "top", paraSpaceAfter: o.gap || 4 });
}

// ======================= SLIDES =======================
// 01 Title
{
  const s = pres.addSlide({ masterName: "COVER" });
  rect(s, 8.958, 0, 4.375, 7.5, { fill: DEEP });
  s.addImage({ path: path.join(IMG, "tank-line.png"), x: 3.85, y: 5.0, w: 4.75, h: 1.83, transparency: 82 });
  kicker(s, "MSc final project · Computer Science", 0.75, 0.75, 6);
  H(s, "Hierarchical Agentic Graph RAG for Military Doctrine", 0.75, 2.05, 7.4, 1.9, { fontSize: 48 });
  T(s, "Source-grounded answers across echelons, branches and languages", 0.75, 4.05, 6.6, 0.8, { fontSize: 17, color: INK2 });
  T(s, "Dvora Rosenfeld", 0.75, 6.3, 5, 0.35, { fontSize: 15, bold: true });
  M(s, "Advisor: Avigail Shtekel  ·  November 2026", 0.75, 6.68, 6, 0.25, { fontSize: 9.5, charSpacing: 0.5 });
  kicker(s, "Echelon", 9.55, 0.75, 3, { color: PALE });
  [["bn", "Battalion", "ATP 3-90.5", 2.15], ["co", "Company", "ATP 3-90.1", 3.4], ["pl", "Platoon", "ATP 3-20.15", 4.65]].forEach(([k, n, m, y]) => {
    badge(s, 9.55, y, k, 0.75, 0.5, { outline: SAND, fs: 16 });
    T(s, n, 10.5, y - 0.02, 2.5, 0.32, { fontSize: 17, color: LIGHT, bold: true });
    M(s, m, 10.5, y + 0.3, 2.5, 0.22, { fontSize: 8.5, color: PALE });
  });
  vline(s, 9.925, 2.7, 0.65, MUTED); vline(s, 9.925, 3.95, 0.65, MUTED);
  T(s, "Same doctrine, three echelons. Same drill name, three different drills.", 9.55, 6.2, 3.3, 0.8, { fontSize: 11.5, color: SAND, italic: true });
  s.addNotes("Introduce yourself and the topic. 30 minutes, questions at the end. One sentence on why doctrine: long, highly structured texts where the same operation appears at several echelons.");
}
// 02 Motivation
{
  const s = content("02", "Motivation", "A real need at work", "Why I built this",
    "This project started from a need at work: I had to learn how platoons, companies and battalions operate according to combat doctrine. The answers are spread across hundreds of pages, in a separate manual for each echelon, and the same operation appears at every level with small but important differences. I wanted a tool that returns, quickly, the exact and correct answer for the specific echelon I am asking about, with the page it comes from, so I can check it.");
  rect(s, L, 1.7, 4.6, 5.1, { fill: DEEP, radius: 0.04 });
  kicker(s, "The task", L + 0.4, 2.1, 3, { color: PALE });
  H(s, "Learn how each unit fights, by doctrine: platoon, company and battalion.", L + 0.4, 2.55, 3.8, 1.5, { fontSize: 20, color: LIGHT });
  [["bn", "Battalion manual, 674 chunks", 4.9], ["co", "Company manual, 423 chunks", 5.4], ["pl", "Platoon manual, 367 chunks", 5.9]].forEach(([k, t, y]) => {
    badge(s, L + 0.4, y, k, 0.46, 0.3, { outline: GRAY, fs: 9.5 }); T(s, t, L + 1.0, y, 3.2, 0.3, { fontSize: 11.5, color: SAND, valign: "middle" });
  });
  [["Fast", "seconds, not hours of reading", OLIVE, 1.7], ["Precise", "the exact passage and the page it comes from", BROWN, 3.42], ["Right echelon", "for this unit, not its neighbor", KHAKI, 5.14]].forEach(([t, d, c, y]) => {
    card(s, 5.75, y, 6.917, 1.55); rect(s, 6.1, y + 0.55, 0.42, 0.42, { fill: c });
    T(s, t, 6.8, y + 0.4, 5.5, 0.4, { fontSize: 17, bold: true }); T(s, d, 6.8, y + 0.82, 5.5, 0.35, { fontSize: 12, color: INK2 });
  });
}
// 03 Problem
{
  const s = content("03", "The problem", "One name, several drills", "Same name, different drill",
    "Same drill name, completely different content. In the company manual (ATP 3-90.1, ch. 7, Coordinate Air and Missile Defense, p. 168) React to Air Attack is the fighting team's drill: when the team observes fixed-wing aircraft, helicopters or UAVs, it alerts with a contact report, deploys or halts with at least 100 m between vehicles, and prepares to engage on the commander's order; if in the direct path of the aircraft it moves to active air defense with a volume of fire. In the battalion manual (ATP 3-90.5, ch. 2, p. 66) React to an air attack is one of the command-post battle drills: the CP reacts, and the manual says these drills are defined in the unit's TACSOP and rehearsed. The platoon manual lists it as a platoon battle drill too (ATP 3-20.15, p. 47), and the company text says its air defense is executed through each platoon's drill. A flat RAG sees the same name and returns whichever passage scores higher; the system has to return the one for the echelon asked about.");
  T(s, "“React to air attack” appears at several echelons, and means something different at each", L, 1.5, CW, 0.35, { fontSize: 13.5, color: INK2 });
  const cols = [[L, "co", "Company team", "ATP 3-90.1 · p. 168", BROWN, ["the whole fighting team", "aircraft, helicopters or UAVs spotted", "contact report · disperse 100 m · engage on order"]],
    [6.867, "bn", "Battalion", "ATP 3-90.5 · p. 66", OLIVE, ["the command post", "an air attack on the CP", "set by the unit’s TACSOP"]]];
  cols.forEach(([x, k, n, cite, c, rows]) => {
    card(s, x, 2.05, 5.8, 3.55); badge(s, x + 0.3, 2.35, k); T(s, n, x + 0.9, 2.3, 3, 0.4, { fontSize: 18, bold: true });
    M(s, cite, x + 3.2, 2.4, 2.3, 0.25, { align: "right", fontSize: 8.5, charSpacing: 0 });
    ["Who reacts", "Trigger", "Steps"].forEach((lab, i) => { const y = 2.95 + i * 0.85; hline(s, x + 0.3, y, 5.2); M(s, lab.toUpperCase(), x + 0.3, y + 0.22, 1.2, 0.25, { color: c, fontSize: 8.5 }); T(s, rows[i], x + 1.5, y + 0.18, 4.0, 0.6, { fontSize: 12 }); });
  });
  s.addText([{ text: "A flat RAG returns the best match. ", options: { color: DEEP } }, { text: "A commander needs the right echelon.", options: { color: BROWN } }], { x: L, y: 5.95, w: CW, h: 0.5, fontFace: HEAD, fontSize: 20, margin: 0, isTextBox: true });
}
// 04 Problem in detail
{
  const s = content("04", "The problem, in detail", "React to air attack", "How each echelon reacts to an air attack",
    "One drill name, three different responses. Battalion (ATP 3-90.5, p. 66): React to an air attack is a command-post battle drill; the CP reacts and the steps are set in the unit's TACSOP. Company team (ATP 3-90.1, pp. 168-169): passive air defense when the team spots fixed-wing aircraft, helicopters or UAVs: alert with a contact report, disperse or halt with at least 100 m between vehicles, prepare to engage on order. If the commander decides the team is in the direct path, active air defense: initiate fires with volume ('wall of steel', tracer bursts to mark the aim point), move fast at 45 degrees away from the flight path keeping 100 m intervals, get to cover and freeze for at least 60 seconds, and the commander or XO sends a SPOTREP to the task force commander. Platoon (ATP 3-20.15, pp. 163-164): passive measures first (concealment, camouflage, cover track marks); the PL receives the weapon control status (free / tight / hold) from the company commander; machine guns fire volume at an aim point on the PL's command; main gun aims at center of mass. The two arrows between lanes are links the manuals state: the company's SPOTREP goes up to the task force (battalion) commander, and the company commander initiates the react-to-air-attack drills of the team's platoons.");
  const y = 1.7, h = 5.15;
  function lane(x, w, k, name, steps, cite, hl) {
    card(s, x, y, w, h, hl ? { line: SANDD, fill: "FBFBF8" } : {}); badge(s, x + 0.25, y + 0.25, k, 0.44, 0.29); T(s, name, x + 0.82, y + 0.22, w - 1, 0.35, { fontSize: 16, bold: true }); hline(s, x + 0.25, y + 0.7, w - 0.5);
    let yy = y + 0.85;
    steps.forEach(st => { if (st.startsWith("#")) { M(s, st.slice(1).toUpperCase(), x + 0.25, yy + 0.04, w - 0.5, 0.22, { color: BROWN, fontSize: 7.5 }); yy += 0.3; } else { hline(s, x + 0.25, yy + 0.16, 0.1, GRAY, 1); T(s, st, x + 0.45, yy, w - 0.7, 0.34, { fontSize: 11 }); yy += 0.36; } });
    hline(s, x + 0.25, y + h - 0.55, w - 0.5); M(s, cite, x + 0.25, y + h - 0.42, w - 0.5, 0.25, { fontSize: 8, charSpacing: 0 });
  }
  lane(L, 3.25, "bn", "Battalion", ["Air attack on the CP", "Command post reacts", "Steps set in unit TACSOP", "Receives the company’s SPOTREP"], "ATP 3-90.5 · p. 66");
  arrowR(s, 4.05, 2.55, 0.8, BROWN); s.addShape(pres.ShapeType.line, { x: 4.05, y: 2.55, w: 0.8, h: 0, line: { color: BROWN, width: 1, beginArrowType: "triangle" } });
  M(s, "SPOTREP\nto task force", 3.95, 2.65, 1.0, 0.45, { fontSize: 7, align: "center", charSpacing: 0 });
  arrowR(s, 4.05, 3.6, 0.8, BROWN); M(s, "cdr starts each\nplatoon’s drill", 3.95, 3.7, 1.0, 0.45, { fontSize: 7, align: "center", charSpacing: 0 });
  lane(4.95, 4.1, "co", "Company", ["#Passive air defense", "Aircraft, helicopters or UAVs spotted", "Alert: contact report", "Disperse, 100 m between vehicles", "Prepare to engage on order", "#Active air defense", "In the attack path? Commander decides", "Volume fire: “wall of steel”", "Scatter 45°, then freeze 60 s", "SPOTREP to task force"], "ATP 3-90.1 · pp. 168–169", true);
  lane(9.3, 3.367, "pl", "Platoon", ["Conceal and camouflage first", "Weapon status from company cdr", "Machine guns: volume fire on PL’s command", "Main gun: aim center of mass"], "ATP 3-20.15 · pp. 163–164");
}
// 05 Requirements
{
  const s = content("05", "Requirements", "Four requirements, one engineering rule", "What the system has to do",
    "The four requirements that drove the design. The fifth rule was proven in practice: we started with one manual and ended with seven.");
  [["01", "Cite to the page", "manual › chapter › section › page", OLIVE, true], ["02", "Keep echelons apart", "battalion, company and platoon never mixed", BROWN], ["03", "Drill ≠ procedure", "battle drills vs tactical procedures", KHAKI], ["04", "Hebrew and English", "ask in Hebrew, cite English sources", OLIVE]].forEach(([n, t, d, c, mono], i) => {
    const x = L + i * 3.05, y = 1.75, w = 2.85, h = 3.55; card(s, x, y, w, h);
    H(s, n, x + 0.3, y + 0.25, 1.5, 0.7, { fontSize: 40, color: SANDD }); rect(s, x + 0.3, y + 1.15, 0.34, 0.34, { fill: c });
    T(s, t, x + 0.3, y + 1.7, w - 0.6, 0.7, { fontSize: 17, bold: true }); T(s, d, x + 0.3, y + h - 0.95, w - 0.6, 0.7, { fontSize: mono ? 9.5 : 11.5, color: INK2, fontFace: mono ? MONO : BODY, valign: "bottom" });
  });
  rect(s, L, 5.6, CW, 0.8, { fill: DEEP, radius: 0.04 }); kicker(s, "Plus one rule", L + 0.3, 5.88, 1.5, { color: PALE });
  s.addText([{ text: "Adding a manual is a config change, not a code change. ", options: { color: LIGHT } }, { text: "Proven in practice: one manual became seven.", options: { color: SAND } }], { x: 2.3, y: 5.6, w: 10.2, h: 0.8, fontFace: BODY, fontSize: 13.5, margin: 0, isTextBox: true, valign: "middle" });
}
// 06 Corpus
{
  const s = content("06", "Data", "Seven US Army manuals", "The corpus at a glance",
    "We started with one manual (tank platoon), added company, then battalion, then a whole second branch, aviation, to test generalization. The three echelons are battalion, company and platoon. Aviation adds one brigade-level manual (FM 3-04.111), but the system does not treat brigade as a full echelon: it is not in the echelon order used for top-down search, and the word is not used for scoping because 'brigade combat team' is common in armor questions.");
  [["7", "doctrine manuals", "ATP · FM", OLIVE, 0, 0], ["2", "branches", "armor · aviation", BROWN, 1, 0], ["3,118", "chunks", "500 tokens · 50 overlap", DEEP, 0, 1], ["3", "echelons", "II  ·  I  ·  •••", KHAKI, 1, 1]].forEach(([n, l, sub, c, cx, cy]) => {
    const x = L + cx * 3.75, y = 1.7 + cy * 2.6, w = 3.55, h = 2.4; card(s, x, y, w, h);
    H(s, n, x + 0.3, y + 0.2, w - 0.6, 1.1, { fontSize: 60, color: c }); T(s, l, x + 0.3, y + 1.55, w - 0.6, 0.35, { fontSize: 15, bold: true }); M(s, sub, x + 0.3, y + 1.92, w - 0.6, 0.25, { fontSize: 8.5, charSpacing: 0.5 });
  });
  rect(s, 8.45, 1.7, 4.217, 5.0, { fill: DEEP, radius: 0.04 }); kicker(s, "How it grew", 8.85, 2.05, 3, { color: PALE });
  [["1 manual", "tank platoon · July 2026", 2.5, true], ["+ company, + battalion", "the echelon problem appears", 3.45], ["+ aviation branch", "four manuals, to test generalization", 4.4]].forEach(([t, d, y, fill]) => {
    s.addShape(pres.ShapeType.ellipse, { x: 8.85, y: y + 0.07, w: 0.15, h: 0.15, fill: fill ? { color: SAND } : { type: "none" }, line: { color: SAND, width: 1.5 } });
    T(s, t, 9.2, y, 3.3, 0.3, { fontSize: 13.5, color: LIGHT, bold: true }); T(s, d, 9.2, y + 0.3, 3.3, 0.3, { fontSize: 10.5, color: PALE });
  });
  vline(s, 8.925, 2.75, 0.65, MUTED); vline(s, 8.925, 3.7, 0.65, MUTED);
  hline(s, 8.85, 5.55, 3.4, MUTED); T(s, "Brigade (FM 3-04.111) is searchable but not an echelon level: “brigade combat team” is too common in armor questions.", 8.85, 5.7, 3.45, 0.9, { fontSize: 10.5, color: SAND });
}
// 07 Manuals
{
  const s = content("07", "Data", "One manual per echelon, except in aviation", "Seven manuals, two branches",
    "Armor is the core: one manual per echelon (battalion 674 chunks, company 423, platoon 367). Aviation was added to test a second branch; there one manual does not equal one echelon, so the manifest has an echelons_covered field. Aviation chunks: FM 3-04 200, FM 3-04.111 473, FM 3-04.126 537, FM 3-04.113 444. In aviation there is no separate company or platoon manual: FM 3-04.126 (attack reconnaissance helicopters) and FM 3-04.113 (utility and cargo helicopters) are battalion manuals that also cover their companies and platoons, FM 3-04.111 covers the aviation brigade, and FM 3-04 is branch-wide. Brigade is searchable but not integrated as an echelon level in the system.");
  const y0 = 1.75, hh = 0.58, rh = 0.92;
  [["bde", "Brigade", GRAY], ["bn", "Battalion", INK], ["co", "Company", INK], ["pl", "Platoon", INK]].forEach(([k, n, c], i) => { const y = y0 + hh + i * rh; hline(s, L, y, 2.1); badge(s, L, y + 0.3, k, 0.46, 0.3); T(s, n, L + 0.62, y + 0.28, 1.5, 0.35, { fontSize: 14, bold: true, color: c }); });
  hline(s, L, y0 + hh + 4 * rh, 2.1);
  function col(x, w, title, kick, hc, cells) {
    card(s, x, y0, w, hh + 4 * rh); rect(s, x, y0, w, hh, { fill: hc }); H(s, title, x + 0.25, y0, 2, hh, { fontSize: 16, color: LIGHT, valign: "middle" }); M(s, kick.toUpperCase(), x + 1.5, y0, w - 1.75, hh, { align: "right", valign: "middle", color: hc === DEEP ? PALE : TINT_B, fontSize: 8 });
    cells.forEach(([m, d, muted], i) => { const y = y0 + hh + i * rh; if (i) hline(s, x, y, w); if (m) M(s, m, x + 0.25, y + 0.22, w - 0.5, 0.3, { fontSize: 12.5, color: muted ? MUTED : INK, charSpacing: 0 }); T(s, d, x + 0.25, y + (m ? 0.52 : 0.33), w - 0.5, 0.3, { fontSize: 10, color: MUTED, italic: !m }); });
  }
  col(2.95, 4.7, "Armor", "core branch · 1,464 chunks", DEEP, [["", "not covered"], ["ATP 3-90.5", "Combined arms battalion · 674 chunks"], ["ATP 3-90.1", "Armor and mechanized infantry company team · 423 chunks"], ["ATP 3-20.15", "Tank platoon · 367 chunks"]]);
  col(7.9, 4.767, "Aviation", "second branch · 1,654 chunks", BROWN, [["FM 3-04.111", "Aviation brigades · 473 chunks"], ["FM 3-04.126 · FM 3-04.113", "Attack reconnaissance · utility and cargo battalions"], ["same two manuals", "cover their companies", true], ["same two manuals", "cover their platoons", true]]);
  M(s, "ALL ECHELONS", L, 6.3, 1.4, 0.25, { color: BROWN, fontSize: 8.5 }); T(s, "FM 3-04 Army Aviation, branch-wide, 200 chunks. The manifest records which echelons each manual covers.", 2.1, 6.27, 10.5, 0.3, { fontSize: 11.5, color: INK2 });
}
// 08 Approach
{
  const s = content("08", "Approach", "Read bottom-up", "Five RAG techniques in one system",
    "The system layers five RAG techniques on top of the manuals. Read bottom-up: Hierarchical RAG is the foundation, then Contextual RAG, Graph RAG, Semantic routing, and the Agentic layer on top, which receives the question and decides how to use the layers below. The next slide explains each one.");
  const layers = [["Agentic RAG", DEEP, LIGHT, 2.0], ["Semantic routing", OLIVE, LIGHT, 1.5], ["Graph RAG", MID, CARD, 1.0], ["Contextual RAG", KHAKI, CARD, 0.5], ["Hierarchical RAG", SANDD, INK, 0]];
  M(s, "QUESTION", 2.75, 1.75, 1.2, 0.25, { color: BROWN, fontSize: 9.5 }); arrowD(s, 4.0, 1.72, 0.4, BROWN);
  layers.forEach(([t, bg, fg, off], i) => { const y = 2.25 + i * 0.74, x = L + off, w = 6.6 - off; rect(s, x, y, w, 0.64, { fill: bg, radius: 0.03 }); H(s, t, x + 0.28, y, 4, 0.64, { fontSize: 18, color: fg, valign: "middle" }); M(s, String(5 - i).padStart(2, "0"), x + w - 0.8, y, 0.55, 0.64, { color: fg, valign: "middle", align: "right", fontSize: 9 }); });
  rect(s, L, 6.0, 6.6, 0.48, { fill: "none", line: GRAY, dash: "dash", radius: 0.03 }); M(s, "7 DOCTRINE MANUALS · 3,118 CHUNKS", L, 6.0, 6.6, 0.48, { align: "center", valign: "middle" });
  T(s, "Hierarchical RAG is the foundation. Each layer above it adds one capability, and the agent on top decides how to use the layers below.", 8.0, 2.2, 4.667, 1.2, { fontSize: 15 });
  ["chunks keep their place in the manual", "each chunk is embedded with a context sentence", "a Neo4j graph adds related chunks", "the question is matched to sections by meaning", "a Claude agent picks the tool and the filters"].forEach((t, i) => { const y = 3.65 + i * 0.42; M(s, String(i + 1).padStart(2, "0"), 8.0, y + 0.02, 0.4, 0.3, { color: KHAKI, fontSize: 10 }); T(s, t, 8.45, y, 4.2, 0.35, { fontSize: 11.5, color: INK2 }); });
}
// 09 Layers
{
  const s = content("09", "Approach", "Left to right: from the foundation to the layer that answers", "What each layer adds",
    "Hierarchical RAG: chunks are cut along the manual's table of contents and each keeps its breadcrumb, used for citation, filtering and keeping echelons apart. Contextual RAG (Anthropic's contextual retrieval): at indexing time Claude writes a short context for every chunk, embedded together with the chunk text; the raw text is kept for verbatim citation. Measured on the first manual: recall@5 0.56 → 0.63. Graph RAG: a Neo4j graph of the hierarchy, cross-references, drills, per-manual entities and shared concepts, plus verified echelon links; it adds related chunks after the vector search, with guardrails. Semantic routing: one vector per section (its path plus first sentence) so a paraphrased question reaches the right section; the layer with the significant gain (+0.048 recall@5, p = 0.016). Agentic RAG: a Claude agent, from the very first stage, with tools added along the way (eight today). For each question it picks the tool and filters: search one echelon, search each echelon separately for a comparison, search top-down from the battalion, pull a whole section, list the drills, or decline when nothing relevant is in the corpus.");
  const items = [["Hierarchical RAG", "Every chunk keeps its place: manual › chapter › section › page", "citation · filtering", SANDD], ["Contextual RAG", "Each chunk is embedded with a sentence on what it is and where it sits", "recall@5 0.56 → 0.63", KHAKI], ["Graph RAG", "Adds related chunks: same section, shared concepts, echelon links", "Neo4j · guardrails", MID], ["Semantic routing", "Matches the question to the right section by meaning, not shared words", "+0.048 recall@5 · p = 0.016", OLIVE], ["Agentic RAG", "Chooses the tool and filters: by echelon, a whole section, or decline", "8 tools · Claude", DEEP]];
  items.forEach(([t, d, st, c], i) => {
    const x = L + i * 2.43, y = 1.75, w = 2.3, h = 4.4, dark = i === 4; card(s, x, y, w, h, dark ? { fill: DEEP, line: DEEP } : {}); rect(s, x, y, w, 0.09, { fill: dark ? INK : c });
    H(s, t, x + 0.22, y + 0.4, w - 0.44, 0.5, { fontSize: 18, color: dark ? LIGHT : INK }); T(s, d, x + 0.22, y + 1.0, w - 0.44, 1.6, { fontSize: 11.5, color: dark ? SAND : INK2 });
    hline(s, x + 0.22, y + h - 0.6, w - 0.44, dark ? MUTED : LINE2); M(s, st, x + 0.22, y + h - 0.45, w - 0.44, 0.3, { fontSize: 8, color: dark ? PALE : MUTED, charSpacing: 0 });
  });
}
// 10-13 stages
const bw = (t) => Math.max(1.25, 0.3 + t.length * 0.082);
{
  const s = content("10", "How the system grew · 1 / 4", "July 2026 · first manual only", "Stage 1: Hierarchical RAG",
    "Stage 1, July 2026, first manual only. The PDF's table of contents becomes a tree; every chunk keeps its breadcrumb. Chunks are embedded as plain text into ChromaDB. The Claude agent is there from day one: it receives the question and calls vector search.");
  band(s, 1.75, "Indexing", [{ t: "PDF manuals", w: 1.6 }, { t: "Chunks + breadcrumbs", w: 2.2 }, { t: "Embed text", w: 1.5 }], { down: true });
  band(s, 3.0, "Stores", [{ t: "Chunk vectors (text only) · ChromaDB", w: 3.6, k: "store", right: true }], { down: true });
  band(s, 4.25, "Answering", [{ t: "Question", w: 1.4, k: "q" }, { t: "Claude agent", w: 1.7, k: "agent" }, { t: "Vector search", w: 1.7 }, { t: "Answer + page citation", w: 2.4, k: "ans" }]);
  caption(s, "Chunks keep their breadcrumb. Search is vectors only.", "the agent is there from day one");
}
{
  const s = content("11", "How the system grew · 2 / 4", "July 2026 · still the first manual", "Stage 1.5: Contextual RAG",
    "Stage 1.5, still July 2026, still the first manual. New step: Claude writes a one-to-two sentence context for every chunk (the chapter is sent as a cached prefix). Context + text are embedded together, so the same chunk index is rebuilt, not a new one. The raw text is still what gets cited. Measured on 10 questions: recall@5 0.56 → 0.63, hit@1 0.80 → 0.90.");
  band(s, 1.75, "Indexing", [{ t: "PDF manuals", w: 1.4 }, { t: "Chunks + breadcrumbs", w: 2.0 }, { t: "Context sentence per chunk (Claude)", w: 3.1, newTag: "NEW" }, { t: "Embed context + text", w: 2.0, newTag: "NEW" }], { down: true });
  band(s, 3.0, "Stores", [{ t: "Chunk vectors (context + text) · ChromaDB", w: 4.0, k: "store", right: true, newTag: "REBUILT" }], { down: true });
  band(s, 4.25, "Answering", [{ t: "Question", w: 1.4, k: "q" }, { t: "Claude agent", w: 1.7, k: "agent" }, { t: "Vector search", w: 1.7 }, { t: "Answer + page citation", w: 2.4, k: "ans" }]);
  caption(s, "Claude writes a context sentence for every chunk; the chunk index is rebuilt with it.", "recall@5  0.56 → 0.63");
}
{
  const s = content("12", "How the system grew · 3 / 4", "July to November · the company manual joins", "Stage 2: Graph RAG",
    "Stage 2, July to November. The company manual joined, and with it the echelon problem. New: a Neo4j graph (hierarchy, cross-references, drills, entities, concepts) and graph expansion inside every search. The heading route here is lexical: it picks sections whose titles share words with the question. It worked on dev (+0.13) but not on paraphrased heldout questions (+0.01).");
  band(s, 1.75, "Indexing", [{ t: "PDF manuals", w: 1.4 }, { t: "Chunks + breadcrumbs", w: 2.0 }, { t: "Context sentence per chunk", w: 2.4 }, { t: "Embed context + text", w: 2.0 }], { down: true });
  band(s, 3.0, "Stores", [{ t: "Neo4j graph · hierarchy, cross-refs, drills, entities", w: 4.6, k: "graph", newTag: "NEW" }, { t: "Chunk vectors (context + text) · ChromaDB", w: 4.0, k: "store", right: true }], { down: true });
  band(s, 4.25, "Answering", [{ t: "Question", w: 1.3, k: "q" }, { t: "Claude agent", w: 1.6, k: "agent" }, { t: "Vector search + graph (route by title words)", w: 4.0, newTag: "NEW" }, { t: "Answer + page citation", w: 2.3, k: "ans" }]);
  caption(s, "A Neo4j graph adds related chunks; sections are picked by words in their titles.", "dev +0.13  ·  heldout +0.01");
}
{
  const s = content("13", "How the system grew · 4 / 4", "November 2026 · seven manuals", "Stage 2.5: Semantic routing",
    "Stage 2.5, November. New: the heading index, a second vector index with one vector per section (its path plus its first sentence), built from the graph. The question is matched to sections by meaning, not shared words, and the graph then adds chunks from the matched section. Over all 251 questions: +0.048 recall@5 vs vectors only (p = 0.016). Honest note: this route was measured in the evaluation; the system's default setting is still the lexical route.");
  band(s, 1.75, "Indexing", [{ t: "PDF manuals", w: 1.4 }, { t: "Chunks + breadcrumbs", w: 2.0 }, { t: "Context sentence per chunk", w: 2.4 }, { t: "Embed context + text", w: 2.0 }], { down: true });
  band(s, 3.0, "Stores", [{ t: "Neo4j graph", w: 1.5, k: "graph" }, { t: "Heading index · 1 vector per section (780)", w: 3.6, k: "head", newTag: "NEW" }, { t: "Chunk vectors (3,118) · ChromaDB", w: 3.1, k: "store", right: true }], { down: true });
  band(s, 4.25, "Answering", [{ t: "Question", w: 1.3, k: "q" }, { t: "Claude agent", w: 1.6, k: "agent" }, { t: "Vector search + graph (route by meaning)", w: 3.8, newTag: "NEW" }, { t: "Answer + page citation", w: 2.3, k: "ans" }]);
  caption(s, "A second index, one vector per section, so sections are matched by meaning.", "+0.048 recall@5  ·  p = 0.016");
}
// 14 Architecture
{
  const s = content("14", "Architecture", "Three tiers, joined on chunk_id", "System architecture",
    "Top tier, indexing, runs once per manual: parse the PDF and its table of contents into a tree, cut chunks that keep their breadcrumb, have Claude write a context sentence for every chunk, and embed context + text into ChromaDB. In parallel the graph is built in Neo4j (hierarchy, cross-references, drills, per-manual entities and concepts, echelon links), and from the graph a heading index: one vector per section. Middle tier: three stores, joined on a stable chunk_id. Bottom tier, per question: the Claude agent picks tools, the tools read the stores, and the answer comes back with a page citation. If Neo4j is down, search falls back to vectors only. The next slide shows which model runs at each step.");
  function tier(y, h, lab, note, fill) { card(s, L, y, CW, h, fill ? { fill } : {}); M(s, lab.toUpperCase(), L + 0.25, y + 0.15, 4, 0.22, { fontSize: 8 }); M(s, note.toUpperCase(), 6.5, y + 0.15, 5.9, 0.22, { fontSize: 8, align: "right" }); }
  tier(1.6, 1.95, "Indexing", "offline · once per manual");
  const r1 = ["PDF manuals + manifest", "TOC tree, chunks, breadcrumbs", "Context sentence per chunk", "Embed context + text"]; const bw1 = 2.55;
  r1.forEach((t, i) => { const x = L + 0.25 + i * (bw1 + 0.38); box(s, t, x, 2.0, bw1, "plain", { h: 0.52, fs: 10.5 }); if (i < 3) arrowR(s, x + bw1 + 0.05, 2.26, 0.28); });
  box(s, "Graph build", 4.6, 2.75, 1.6, "plain", { h: 0.5, fs: 10.5 }); arrowR(s, 6.25, 3.0, 0.3); box(s, "Heading index", 6.6, 2.75, 1.7, "plain", { h: 0.5, fs: 10.5 });
  tier(3.7, 1.35, "Stores", "joined on chunk_id · Neo4j down → vectors only", TINT_G);
  [["Neo4j", "knowledge graph", BROWN], ["ChromaDB", "780 heading vectors", KHAKI], ["ChromaDB", "3,118 chunk vectors", OLIVE]].forEach(([t, d, c], i) => { const x = L + 0.25 + i * 3.9, w = 3.7; rect(s, x, 4.1, w, 0.72, { fill: c, radius: 0.03 }); T(s, t, x, 4.14, w, 0.35, { fontSize: 13, bold: true, color: LIGHT, align: "center" }); M(s, d, x, 4.47, w, 0.3, { fontSize: 8.5, color: LIGHT, align: "center", charSpacing: 0.5 }); });
  tier(5.2, 1.4, "Answering", "online · per question");
  box(s, "Question (Hebrew / English)", L + 0.25, 5.62, 2.5, "q", { h: 0.55, fs: 10.5 }); arrowR(s, 3.47, 5.9, 0.28);
  box(s, "Claude agent", 3.8, 5.62, 2.0, "agent", { h: 0.55, fs: 11 }); arrowR(s, 5.85, 5.9, 0.28);
  box(s, "tools: search · browse · section · graph", 6.18, 5.62, 3.55, "plain", { h: 0.55, fs: 9.5, mono: true }); arrowR(s, 9.78, 5.9, 0.28);
  box(s, "Answer + page citation", 10.1, 5.62, 2.3, "ans", { h: 0.55, fs: 10.5 });
}
// 15 Models
{
  const s = content("15", "Architecture", "Two model families, and code where no model is needed", "Models behind each step",
    "Two model families. OpenAI text-embedding-3-large makes every vector: the chunk vectors (context + text), the heading vectors for semantic routing (section path + first sentence), and the question vector at search time. Claude Opus 4.8 does all generation and judgment: the per-chunk context sentence (with the chapter as a cached prefix, prompt caching), the battle-drill index and the entity/relation extraction (structured outputs, adaptive thinking), verification of the echelon links, the agent itself (tool runner, adaptive thinking, high effort), and the LLM judge. Everything structural is deterministic code with no model: PDF parsing and the TOC tree, chunking (500 tokens, 50 overlap), content-type tags by rules, the graph hierarchy and cross-references, and the guardrails. Caveat: the API credit ran out, so battalion and aviation contexts, entities and link checks were produced by Claude Code subagents using the exact same prompts and schemas; the final judge run also used Claude Code. A pre-registered pilot measured a −0.031 recall@5 gap for Claude Code contexts (p = 0.058).");
  const cols = [["OpenAI · embeddings", "text-embedding-3-large", TINT_G, OLIVE, INK, ["Every chunk: context + text", "Every section heading: path + first sentence", "Every question, at search time"], OLIVE],
    ["Anthropic · generation and judgment", "Claude Opus 4.8", DEEP, PALE, LIGHT, ["Context sentence per chunk (cached chapter prefix)", "Battle-drill extraction", "Entities and relations per chapter", "Echelon-link verification", "The agent: picks tools, answers", "The judge: scores answers"], BROWN],
    ["No model", "Deterministic code", TINT_B, BROWN, INK, ["PDF parsing, TOC tree, chunking", "Content-type tags (rules)", "Graph hierarchy, cross-references", "Guardrails and re-ranking"], KHAKI]];
  cols.forEach(([k, n, hf, kc, nc, items, dc], i) => {
    const x = L + i * 4.07, y = 1.7, w = 3.87, h = 4.2; card(s, x, y, w, h, i === 1 ? { line: DEEP } : {}); rect(s, x, y, w, 0.95, { fill: hf });
    M(s, k.toUpperCase(), x + 0.25, y + 0.2, w - 0.5, 0.25, { color: kc, fontSize: 8 }); H(s, n, x + 0.25, y + 0.45, w - 0.5, 0.45, { fontSize: 18, color: nc });
    items.forEach((t, j) => { const yy = y + 1.1 + j * 0.5; if (j) hline(s, x, yy, w); dot(s, x + 0.25, yy + 0.17, dc, 0.09); T(s, t, x + 0.45, yy + 0.08, w - 0.7, 0.4, { fontSize: 11.5 }); });
  });
  rect(s, L, 6.1, CW, 0.6, { fill: "none", line: BRASS, dash: "dash", radius: 0.04 }); M(s, "CAVEAT", L + 0.25, 6.28, 0.9, 0.25, { color: BRASS, fontSize: 8.5 });
  T(s, "Battalion and aviation preprocessing ran as Claude Code subagents with the same prompts and schemas. Gap measured in a pre-registered pilot (Appendix B).", 1.75, 6.1, 10.7, 0.6, { fontSize: 11, color: INK2, valign: "middle" });
}
// 16 Breadcrumb
{
  const s = content("16", "Hierarchical chunking", "The drill “React to air attack” in two manuals", "Every chunk knows where it lives",
    "The breadcrumb is the core idea. The same drill name sits in completely different places: in the company manual under Augmenting Combat Power › Protection › Coordinate Air and Missile Defense (p. 168), in the platoon manual under Offense › Execute/Assess › Battle Drills (p. 47). Because every chunk carries its full path, retrieval and citation can tell them apart and the answer says exactly where it came from.");
  [[L, "co", "ATP 3-90.1", "company team", BROWN, ["Ch. 7 · Augmenting Combat Power", "Sec. III · Protection", "Coordinate Air and Missile Defense", "p. 168"]], [6.867, "pl", "ATP 3-20.15", "tank platoon", KHAKI, ["Ch. 3 · Offense", "Sec. V · Execute / Assess", "Battle Drills", "p. 47"]]].forEach(([x, k, m, d, c, crumbs]) => {
    card(s, x, 1.7, 5.8, 4.15); badge(s, x + 0.3, 1.98, k); T(s, m, x + 0.9, 1.93, 2.0, 0.4, { fontSize: 17, bold: true }); T(s, d, x + 2.6, 2.0, 2.5, 0.35, { fontSize: 12, color: MUTED }); hline(s, x + 0.3, 2.45, 5.2);
    ["Chapter", "Section", "Subsection", "Page"].forEach((lv, i) => { const y = 2.7 + i * 0.78; M(s, lv.toUpperCase(), x + 0.3, y + 0.15, 1.0, 0.25, { fontSize: 7.5, color: FOOT }); const last = i === 3; rect(s, x + 1.4, y, 4.1, 0.48, { fill: last ? c : WHITE, line: last ? c : LINE, radius: 0.03 }); T(s, crumbs[i], x + 1.55, y, 3.9, 0.48, { fontSize: 12.5, color: last ? CARD : INK, valign: "middle", fontFace: last ? MONO : BODY, bold: last }); if (!last) vline(s, x + 2.0, y + 0.48, 0.3, SANDD); });
  });
  H(s, "Same name, different place, different answer.", L, 6.1, CW, 0.5, { fontSize: 20, color: DEEP });
}
// 17 Tree
{
  const s = content("17", "Hierarchical chunking", "Deterministic code, pinned by pytest", "How the tree is built",
    "Two manuals had no usable bookmarks: the company manual had 15 flat ones and the battalion manual had none. We rebuilt the tree from the printed Contents and page labels. A page where several subsections start is split at the in-text headings. Content-type tagging checks the heading first, then the text, so ACTIONS ON CONTACT is never tagged a drill. All of this is pinned by pytest regression tests.");
  const cards = [["1", "3-level TOC tree", "From PDF bookmarks, or rebuilt from the printed Contents and page labels when bookmarks are missing or flat."], ["2", "Subsection splits", "A page where several subsections start is split at the in-text headings, so a chunk never straddles two topics."], ["3", "Content-type tags", "Heading first, then the text, so “Actions on contact” is never tagged a drill by mistake."]];
  cards.forEach(([n, t, d], i) => { const x = L + i * 4.07, y = 1.75, w = 3.87, h = 4.25; card(s, x, y, w, h); H(s, n, x + 0.3, y + 0.25, 1, 0.6, { fontSize: 36, color: SANDD }); H(s, t, x + 0.3, y + 0.95, w - 0.6, 0.45, { fontSize: 20 }); T(s, d, x + 0.3, y + 1.5, w - 0.6, 1.3, { fontSize: 12, color: INK2 }); });
  const x1 = L + 0.3; ["Chapter 3 · Offense", "Sec. V · Execute / Assess", "Battle Drills"].forEach((t, i) => { const w = 0.3 + t.length * 0.075; rect(s, x1 + i * 0.2, 4.85 + i * 0.36, w, 0.3, { fill: WHITE, line: LINE }); M(s, t, x1 + i * 0.2 + 0.08, 4.85 + i * 0.36, w, 0.3, { fontSize: 8.5, color: INK, valign: "middle", charSpacing: 0 }); });
  const x2 = L + 4.07 + 0.3; rect(s, x2, 4.9, 3.27, 0.12, { fill: SAND }); rect(s, x2, 5.1, 1.25, 0.12, { fill: KHAKI }); rect(s, x2 + 1.33, 5.1, 1.94, 0.12, { fill: BROWN }); rect(s, x2, 5.3, 0.6, 0.12, { fill: BROWN }); rect(s, x2 + 0.68, 5.3, 2.59, 0.12, { fill: OLIVE }); M(s, "one page, three subsections, three chunks", x2, 5.5, 3.3, 0.25, { fontSize: 8, charSpacing: 0 });
  const x3 = L + 8.14 + 0.3; [["battle drill", OLIVE, LIGHT], ["procedure", BROWN, LIGHT], ["general", WHITE, INK]].forEach(([t, f, c], i) => { const w = 0.3 + t.length * 0.085; const xx = x3 + i * 1.12; rect(s, xx, 5.1, w, 0.32, { fill: f, line: f === WHITE ? LINE : f }); M(s, t, xx, 5.1, w, 0.32, { fontSize: 8.5, color: c, align: "center", valign: "middle", charSpacing: 0 }); });
  M(s, "IN PRACTICE", L, 6.3, 1.3, 0.25, { color: BROWN, fontSize: 8.5 }); T(s, "The company manual had 15 flat bookmarks and the battalion manual none. Both trees were rebuilt from the printed Contents.", 2.0, 6.27, 10.6, 0.3, { fontSize: 11.5, color: INK2 });
}
// 18 Contextual
{
  const s = content("18", "Contextual RAG", "Anthropic’s contextual retrieval", "Context before embedding",
    "Anthropic's technique: Claude writes a short per-chunk context that is embedded together with the text; the raw text is stored separately for verbatim citation. The chapter is sent as a cached prefix, so it is cheap. Stage 1 numbers (one manual, 10 questions, k=5): recall@5 0.56 → 0.63 (+12%), MRR 0.85 → 0.90, hit@1 0.80 → 0.90. Indicative only; the serious evaluation comes later.");
  card(s, L, 1.75, 7.4, 1.4, { line: BRASS, lw: 1.25 }); M(s, "CONTEXT · WRITTEN BY CLAUDE", L + 0.3, 1.95, 4, 0.25, { color: BRASS }); M(s, "embedded", 5.5, 1.95, 2.3, 0.25, { align: "right", charSpacing: 0 });
  T(s, "From ATP 3-20.15, Chapter 3 Offense: the five steps of actions on contact for a tank platoon.", L + 0.3, 2.3, 6.8, 0.7, { fontSize: 13.5 });
  arrowD(s, 4.367, 3.22, 0.3);
  card(s, L, 3.6, 7.4, 2.55); M(s, "ORIGINAL TEXT · KEPT FOR CITATION", L + 0.3, 3.8, 4.5, 0.25); M(s, "embedded + cited verbatim", 5.0, 3.8, 2.8, 0.25, { align: "right", charSpacing: 0 });
  s.addText([{ text: "Actions on contact are a series of combat actions, often conducted simultaneously, taken on contact with the enemy… ", options: { color: INK2 } }, { text: "Step 1: Deploy and report. ", options: { color: INK } }, { text: "Step 2: Evaluate and develop the situation…", options: { color: INK2 } }], { x: L + 0.3, y: 4.15, w: 6.8, h: 1.3, fontFace: BODY, fontSize: 12.5, margin: 0, isTextBox: true, valign: "top" });
  M(s, "ATP 3-20.15 · Ch. 3 · Sec. II · p. 3-12", L + 0.3, 5.75, 5, 0.25, { fontSize: 8.5, charSpacing: 0 });
  rect(s, 8.4, 1.75, 4.267, 2.05, { fill: DEEP, radius: 0.04 }); kicker(s, "recall@5", 8.7, 1.98, 3, { color: PALE });
  s.addText([{ text: "0.56", options: { fontSize: 32, color: PALE } }, { text: "  →  ", options: { fontSize: 20, color: SAND } }, { text: "0.63", options: { fontSize: 48, color: LIGHT } }], { x: 8.7, y: 2.3, w: 3.7, h: 0.95, fontFace: HEAD, margin: 0, isTextBox: true, valign: "middle" });
  T(s, "+12 %, first manual, 10 questions", 8.7, 3.35, 3.7, 0.3, { fontSize: 10, color: SAND });
  card(s, 8.4, 3.95, 4.267, 2.2); kicker(s, "hit@1", 8.7, 4.18, 3);
  s.addText([{ text: "0.80", options: { fontSize: 32, color: GRAY } }, { text: "  →  ", options: { fontSize: 20, color: FOOT } }, { text: "0.90", options: { fontSize: 48, color: OLIVE } }], { x: 8.7, y: 4.5, w: 3.7, h: 0.95, fontFace: HEAD, margin: 0, isTextBox: true, valign: "middle" });
  T(s, "indicative; the full evaluation comes later", 8.7, 5.6, 3.7, 0.3, { fontSize: 10, color: MUTED });
  T(s, "The chapter is sent as a cached prefix, so writing 3,118 contexts is cheap. The raw text is what gets cited.", L, 6.35, CW, 0.3, { fontSize: 11.5, color: INK2 });
}
// 19 Graph
{
  const s = content("19", "Knowledge graph", "Four layers: hierarchy, cross-references, drills, entities", "The graph in Neo4j",
    "Four layers: the hierarchy (deterministic), cross-references, battle drills, and entities extracted by Claude. Entities are per manual, so company and platoon 'actions on contact' are two separate nodes; the shared Concept is the explicit bridge between them. Entities also have RELATES_TO edges gated at confidence 0.7. Sections are keyed by (manual, chapter, title), so same-titled sections in different chapters stay separate.");
  const cx = L, cy = 1.6; card(s, cx, cy, 7.5, 4.9); const P = (px) => px / 96;
  function node(t, x, y, w, style) { const st = { hier: [WHITE, OLIVE, INK], chunk: [OLIVE, OLIVE, LIGHT], ent: [BROWN, BROWN, LIGHT], ent2: [TINT_B, BROWN, INK], con: [KHAKI, KHAKI, CARD], drill: [WHITE, OLIVE, INK] }[style]; s.addShape(pres.ShapeType.roundRect, { x: cx + P(x), y: cy + P(y), w: P(w), h: 0.46, rectRadius: 0.23, fill: { color: st[0] }, line: { color: st[1], width: 1.25, dashType: style === "drill" ? "dash" : "solid" } }); T(s, t, cx + P(x), cy + P(y), P(w), 0.46, { fontSize: 11.5, bold: true, color: st[2], align: "center", valign: "middle" }); }
  function el(t, x, y) { M(s, t, cx + P(x), cy + P(y), 2, 0.2, { fontSize: 7, color: MUTED, charSpacing: 0.5 }); }
  vline(s, cx + P(130), cy + P(26), P(390), GRAY, 1.25);
  ["Document", "Chapter", "Section", "Subsection"].forEach((t, i) => node(t, 60, 24 + i * 88, 140, "hier")); node("Chunk", 60, 376, 140, "chunk");
  ["HAS_CHAPTER", "HAS_SECTION", "HAS_SUBSECTION", "HAS_CHUNK"].forEach((t, i) => el(t, 210, 78 + i * 88));
  hline(s, cx + P(200), cy + P(398), P(150), GRAY, 1.25); el("MENTIONS", 230, 380); node("Entity", 350, 376, 130, "ent");
  hline(s, cx + P(480), cy + P(398), P(110), GRAY, 1.25); el("INSTANCE_OF", 486, 380); node("Concept", 590, 376, 116, "con");
  vline(s, cx + P(414), cy + P(290), P(86), GRAY, 1.25); el("RELATES_TO · ≥ 0.7", 424, 320); node("Entity", 350, 246, 130, "ent2");
  hline(s, cx + P(200), cy + P(134), P(150), GRAY, 1.25); el("DEFINED_IN · chunk", 216, 116); node("Drill", 350, 112, 130, "drill");
  hline(s, cx + P(480), cy + P(134), P(110), GRAY, 1.25); el("REFERENCES", 500, 116); node("Section", 590, 112, 116, "hier");
  M(s, "section key = (manual, chapter, title)", cx + P(60), cy + P(438), 4, 0.25, { fontSize: 8.5, charSpacing: 0 });
  const leg = [["Hierarchy", " · deterministic, from the TOC tree. Same-titled sections in different chapters stay separate.", WHITE, OLIVE], ["Cross-references and drills", " · a drill is defined in one chunk; references point at sections.", WHITE, OLIVE], ["Entity", " · one per manual, extracted by Claude. Company and platoon “actions on contact” are two nodes.", BROWN, BROWN], ["Concept", " · one across manuals: the explicit bridge between echelons.", KHAKI, KHAKI]];
  leg.forEach(([b, t, f, l], i) => { const y = 1.9 + i * 1.0; s.addShape(pres.ShapeType.ellipse, { x: 8.5, y: y + 0.05, w: 0.16, h: 0.16, fill: { color: f }, line: { color: l, width: 1.25 } }); s.addText([{ text: b, options: { bold: true, color: INK } }, { text: t, options: { color: INK2 } }], { x: 8.8, y, w: 3.85, h: 0.9, fontFace: BODY, fontSize: 11.5, margin: 0, isTextBox: true, valign: "top" }); });
  M(s, "3,118 chunks · 1,709 entities · 1,052 concepts", 8.5, 5.95, 4.2, 0.3, { fontSize: 9, charSpacing: 0 });
}
// 20 Echelon links
{
  const s = content("20", "Knowledge graph", "Stage 3 · DECOMPOSES_INTO", "Linking echelons",
    "Stage 3 built DECOMPOSES_INTO links between headings at adjacent echelons, e.g. battalion LINKUP → company PHASES OF LINKUP → platoon CONDUCT LINKUP. Candidates came from shared concepts and were verified by Claude; 23 passed at confidence ≥ 0.7, with ~0.91 precision on a hand check. The graph overall: 3,118 chunks, 1,709 per-manual entities, 1,052 concepts.");
  [["bn", "Battalion task", "LINKUP · ATP 3-90.5", 1.9], ["co", "Company task", "PHASES OF LINKUP · ATP 3-90.1", 3.45], ["pl", "Platoon task", "CONDUCT LINKUP · ATP 3-20.15", 5.0]].forEach(([k, t, m, y], i) => {
    rect(s, L, y, 5.8, 0.9, { fill: WHITE, line: LINE, radius: 0.04 }); badge(s, L + 0.25, y + 0.3, k); T(s, t, L + 0.95, y + 0.15, 4, 0.35, { fontSize: 15, bold: true }); M(s, m, L + 0.95, y + 0.5, 4.5, 0.25, { fontSize: 8.5, charSpacing: 0 });
    if (i < 2) { arrowD(s, L + 0.48, y + 0.95, 0.55, BROWN); M(s, i ? "DECOMPOSES_INTO · confidence ≥ 0.7" : "DECOMPOSES_INTO · verified by Claude", L + 0.75, y + 1.1, 5, 0.25, { fontSize: 8, color: BROWN, charSpacing: 1 }); }
  });
  [["3,118", "chunks in the graph", "HIERARCHY", DEEP, false], ["1,052", "shared concepts, the candidate source", "BRIDGE", KHAKI, false], ["23", "verified echelon links · ~0.91 precision on a hand check", "STAGE 3", LIGHT, true]].forEach(([n, d, k, c, dark], i) => {
    const x = 6.9, y = 1.75 + i * 1.65, w = 5.767, h = 1.5; card(s, x, y, w, h, dark ? { fill: DEEP, line: DEEP } : {}); H(s, n, x + 0.3, y + 0.2, 3, 0.7, { fontSize: 40, color: c }); T(s, d, x + 0.3, y + 0.95, 4.2, 0.4, { fontSize: 11.5, color: dark ? SAND : INK2 }); M(s, k, x + w - 1.6, y + 0.25, 1.3, 0.25, { align: "right", fontSize: 8, color: dark ? PALE : FOOT });
  });
}
// 21 Tools
{
  const s = content("21", "The agent", "“Agentic” means the model picks the strategy", "Eight tools the agent chooses from",
    "'Agentic' means the model picks the strategy. search_doctrine is vector search with graph expansion and filters (branch, echelon, source, content type). search_echelon_hierarchy runs the same query per echelon, top-down. trace_echelon follows the stage-3 links. Built on Anthropic's tool_runner with adaptive thinking.");
  const tools = [["search_doctrine", "vector search + graph expansion, with filters", OLIVE, true], ["search_echelon_hierarchy", "the same query, echelon by echelon", TINT_G], ["trace_echelon", "follow the links, battalion to platoon", TINT_G], ["browse_hierarchy", "walk the table of contents", TINT_G], ["get_section", "a whole section, verbatim", TINT_B], ["list_documents", "what is in the corpus", TINT_B], ["list_battle_drills", "the drill index, per manual", TINT_B], ["query_graph", "direct graph questions", TINT_B]];
  tools.forEach(([n, d, c, hl], i) => { const x = L + (i % 4) * 3.05, y = 1.75 + Math.floor(i / 4) * 2.3, w = 2.85, h = 2.1; card(s, x, y, w, h, hl ? { line: OLIVE, lw: 1.25 } : {}); rect(s, x + 0.25, y + 0.25, 0.38, 0.38, { fill: c, radius: 0.04 }); M(s, n, x + 0.25, y + 0.85, w - 0.5, 0.3, { fontSize: 11, color: INK, charSpacing: 0, bold: true }); T(s, d, x + 0.25, y + 1.2, w - 0.5, 0.8, { fontSize: 11, color: INK2 }); });
  M(s, "FILTERS", L, 6.45, 1.0, 0.25, { color: OLIVE, fontSize: 8.5 }); T(s, "branch · echelon · source · content type. Built on Anthropic’s tool runner with adaptive thinking.", 1.7, 6.42, 10.9, 0.3, { fontSize: 11.5, color: INK2 });
}
// 22 Rules
{
  const s = content("22", "The agent", "In the system prompt, and checked by the judge", "Three rules every answer follows",
    "These three rules are in the system prompt and the LLM judge checks them: echelon attribution for cross-echelon answers, refusal on out-of-corpus questions, and grounding of every citation.");
  [["1", "One echelon at a time", "Answer per echelon with its own citations, then “common” and “differences”.", "JUDGE · echelon attribution", true], ["2", "Decline when unsure", "If it is not in the corpus, say so. No answer from world knowledge.", "JUDGE · out-of-corpus refusal"], ["3", "Always cite", "manual › chapter › section › page, for every claim.", "JUDGE · grounding of each citation"]].forEach(([n, t, d, j, dark], i) => {
    const x = L + i * 4.07, y = 1.75, w = 3.87, h = 4.5; card(s, x, y, w, h, dark ? { fill: DEEP, line: DEEP } : {});
    H(s, n, x + 0.35, y + 0.3, 1, 0.8, { fontSize: 48, color: dark ? PALE : SANDD }); H(s, t, x + 0.35, y + 1.3, w - 0.7, 0.9, { fontSize: 24, color: dark ? LIGHT : INK }); T(s, d, x + 0.35, y + 2.25, w - 0.7, 1.3, { fontSize: 12.5, color: dark ? SAND : INK2 });
    hline(s, x + 0.35, y + h - 0.65, w - 0.7, dark ? MUTED : LINE2); M(s, j, x + 0.35, y + h - 0.5, w - 0.7, 0.3, { fontSize: 8.5, color: dark ? PALE : MUTED });
  });
}
// 23 Retrieval
{
  const s = content("23", "Retrieval", "The vector search is the anchor; the graph only adds", "Vectors first, graph second",
    "The vector search is the anchor; the graph only adds. Step 2 is the research focus: stage 2 matched query words against section titles (lexical); stage 2.5 embeds the section titles and opening sentences and matches semantically. Then graph expansion adds section siblings, entity matches and cross-references, and the re-rank applies the guardrails on the next slide.");
  [["1", "Vector search", "top-k from ChromaDB on context + text embeddings", "ANCHOR · never demoted"], ["2", "Heading routing", "match the question to sections: lexical in stage 2, semantic in stage 2.5", "RESEARCH FOCUS", "brass"], ["3", "Graph expansion", "section siblings, entity matches, cross-references", "NEO4J · adds, never replaces"], ["4", "Re-rank", "apply the guardrails, dedupe pages, return top-k", "GUARDRAILS · next slide", "dark"]].forEach(([n, t, d, tg, st], i) => {
    const w = 2.78, x = L + i * (w + 0.293), y = 1.75, h = 4.5, dark = st === "dark"; card(s, x, y, w, h, dark ? { fill: DEEP, line: DEEP } : st === "brass" ? { line: BRASS, lw: 1.25 } : {});
    H(s, n, x + 0.28, y + 0.25, 1, 0.7, { fontSize: 40, color: dark ? PALE : st === "brass" ? BRASS : SANDD }); H(s, t, x + 0.28, y + 1.1, w - 0.56, 0.5, { fontSize: 20, color: dark ? LIGHT : INK }); T(s, d, x + 0.28, y + 1.7, w - 0.56, 1.6, { fontSize: 11.5, color: dark ? SAND : INK2 });
    hline(s, x + 0.28, y + h - 0.62, w - 0.56, dark ? MUTED : LINE2); M(s, tg, x + 0.28, y + h - 0.48, w - 0.56, 0.3, { fontSize: 8, color: dark ? PALE : st === "brass" ? BRASS : MUTED, charSpacing: 1 });
    if (i < 3) T(s, "›", x + w + 0.05, y + 2.0, 0.2, 0.4, { fontSize: 18, color: FOOT, align: "center" });
  });
}
// 24 Guardrails
{
  const s = content("24", "Retrieval", "None of these were designed up front", "Guardrails learned from errors",
    "None of these were designed up front. They came from analysing the dev questions the graph hurt: the graph itself was adding pages from the other manual through shared headings like ACTIONS ON CONTACT, matching unit words ('company team' → ROLE OF THE COMPANY TEAM), and re-adding pages already shown. Echelon scoping works in Hebrew and English. If Neo4j is down, search falls back to vectors only.");
  [["Never demote a strong vector hit", "graph expansion was pushing good pages out of the top-5", OLIVE], ["One echelon named → only its manual", "shared headings like “Actions on contact” pulled in the other manual. Works in Hebrew and English.", OLIVE], ["Unit words are not keywords", "“company team” matched the section “Role of the company team”", BROWN], ["No duplicate pages", "expansion re-added pages already in the result set", BROWN]].forEach(([t, e, c], i) => {
    const x = L + (i % 2) * 6.1, y = 1.7 + Math.floor(i / 2) * 2.3, w = 5.9, h = 2.1; card(s, x, y, w, h); rect(s, x + 0.3, y + 0.35, 0.5, 0.5, { fill: TINT_G, radius: 0.04 }); rect(s, x + 0.45, y + 0.5, 0.2, 0.2, { fill: c });
    H(s, t, x + 1.05, y + 0.3, w - 1.3, 0.5, { fontSize: 19 }); M(s, "THE ERROR", x + 1.05, y + 0.9, 2, 0.22, { color: BRASS, fontSize: 7.5 }); T(s, e, x + 1.05, y + 1.15, w - 1.3, 0.85, { fontSize: 11.5, color: INK2 });
  });
  M(s, "FALLBACK", L, 6.35, 1.2, 0.25, { color: OLIVE, fontSize: 8.5 }); T(s, "If Neo4j is down, search falls back to vectors only. All four rules came from the dev questions the graph hurt.", 1.9, 6.32, 10.7, 0.3, { fontSize: 11.5, color: INK2 });
}
// 25 Evaluation
{
  const s = content("25", "Evaluation", "Protocol committed to git before the code", "How we measured",
    "Golden set: 251 questions (40 in Hebrew), five splits: dev (tuning), heldout, test, battalion, aviation. A hit counts only if the (manual, page) pair is gold; early on the metric matched page only and was inflated, so we fixed it and re-measured everything. Judge: 56 questions; it sees the chunks the agent actually retrieved. Significance: paired bootstrap CI and sign-flip permutation test. Rules: protocol committed to git before the code, tuned on dev only, test questions paraphrased without heading words.");
  [["251", "retrieval questions", "recall@5, a hit only if (manual, page) is gold · 40 in Hebrew", OLIVE], ["56", "judged answers", "faithfulness, grounding, echelon attribution · the judge sees the retrieved chunks", BROWN], ["95%", "confidence intervals", "paired bootstrap CI and sign-flip permutation test", KHAKI]].forEach(([n, t, d, c], i) => {
    const x = L, y = 1.7 + i * 1.7, w = 7.2, h = 1.55; card(s, x, y, w, h); H(s, n, x + 0.3, y + 0.25, 1.9, 1.0, { fontSize: 52, color: c }); T(s, t, x + 2.3, y + 0.35, 4.7, 0.4, { fontSize: 16, bold: true }); T(s, d, x + 2.3, y + 0.78, 4.7, 0.7, { fontSize: 11.5, color: INK2 });
  });
  rect(s, 8.15, 1.7, 4.517, 4.95, { fill: DEEP, radius: 0.04 }); kicker(s, "Five splits", 8.45, 1.95, 3, { color: PALE });
  [["dev", "· tuning only", "61"], ["heldout", "", "102"], ["test", "· seen once, never tuned on", "30"], ["battalion", "", "28"], ["aviation", "", "30"]].forEach(([a, b, n], i) => { const y = 2.35 + i * 0.5; if (i) hline(s, 8.45, y, 3.9, MUTED); s.addText([{ text: a + " ", options: { color: LIGHT } }, { text: b, options: { color: PALE } }], { x: 8.45, y: y + 0.08, w: 3.2, h: 0.35, fontFace: BODY, fontSize: 11.5, margin: 0, isTextBox: true }); M(s, n, 11.5, y + 0.1, 0.85, 0.3, { color: SAND, align: "right", fontSize: 10, charSpacing: 0 }); });
  hline(s, 8.45, 5.15, 3.9, MUTED); T(s, "Test questions are paraphrased without heading words. Early on the metric matched page only and was inflated; fixed, and everything re-measured.", 8.45, 5.3, 3.95, 1.2, { fontSize: 10.5, color: SAND });
}
// 26 Chart
{
  const s = content("26", "Results", "Seven manuals · k = 5 · 251 questions", "Retrieval: recall@5 by split",
    "Seven manuals, k=5. Question counts: dev 61, heldout 102, test 30, battalion 28, aviation 30, all 251. Dev is the tuning split: do not draw conclusions from it. Lexical routing wins only on dev, the split it was tuned on (+0.13 there, gone on heldout), which is why we moved to semantic routing. On aviation, vectors alone are best: the routing was tuned on armor.");
  card(s, L, 1.6, 8.4, 5.25);
  const labels = ["dev (61)", "heldout (102)", "test (30)", "battalion (28)", "aviation (30)", "all (251)"];
  s.addChart(pres.ChartType.bar, [
    { name: "Vector only", labels, values: [0.547, 0.68, 0.648, 0.523, 0.725, 0.632] },
    { name: "Graph, lexical routing", labels, values: [0.673, 0.632, 0.663, 0.516, 0.629, 0.632] },
    { name: "Graph, semantic routing", labels, values: [0.658, 0.688, 0.731, 0.667, 0.662, 0.68] }],
    { x: L + 0.2, y: 1.8, w: 8.0, h: 4.9, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60, chartColors: [SANDD, BROWN, OLIVE],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000", dataLabelFontSize: 7, dataLabelFontFace: "+mn-lt", dataLabelColor: INK,
      valAxisMinVal: 0, valAxisMaxVal: 0.8, valAxisMajorUnit: 0.2, valAxisLabelFormatCode: "0.0", valAxisLabelFontSize: 8, valAxisLabelFontFace: "+mn-lt", valAxisLabelColor: FOOT,
      catAxisLabelFontSize: 9, catAxisLabelFontFace: "+mn-lt", catAxisLabelColor: INK, valGridLine: { color: LINE2, size: 0.5 }, catGridLine: { style: "none" },
      valAxisLineShow: false, catAxisLineColor: LINE, showLegend: true, legendPos: "b", legendFontSize: 9, legendFontFace: "+mn-lt", legendColor: INK2, showTitle: false });
  H(s, "Semantic routing is best overall.", 9.3, 2.5, 3.37, 1.0, { fontSize: 22, color: DEEP });
  T(s, "Lexical routing wins only on dev, the split it was tuned on. On aviation, vectors alone are best: routing was tuned on armor.", 9.3, 3.6, 3.37, 1.6, { fontSize: 11.5, color: INK2 });
}
// 27 Significance
{
  const s = content("27", "Results", "Semantic routing vs vectors only · 95 % CI, permutation test", "Is the gain real?",
    "Semantic routing vs vectors only. 95% CIs: all [+0.011, +0.087]; battalion [+0.033, +0.274]; test [−0.018, +0.200]; heldout [−0.050, +0.066]; aviation [−0.178, +0.046]. Against the lexical graph the gain is also +0.048 (p = 0.001). No split got significantly worse. The primary pre-registered criterion was a test CI excluding 0; it was not met (n=30 is small). If asked 'does the graph help?': semantic routing over the hierarchy helps significantly; LLM-extracted entities do not help retrieval.");
  card(s, L, 1.65, CW, 4.35);
  const hd = (t) => ({ text: t, options: { fontFace: MONO, fontSize: 8, color: MUTED, bold: false, fill: { color: CARD }, border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: SANDD }, { type: "none" }], align: "left", valign: "middle", margin: [0, 0.15, 0, 0.15] } });
  const cell = (t, o = {}) => ({ text: t, options: Object.assign({ fontFace: BODY, fontSize: 13, color: INK, fill: { color: o.fill || CARD }, border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: LINE2 }, { type: "none" }], valign: "middle", margin: [0, 0.15, 0, 0.15] }, o) });
  const rows = [[hd("SPLIT"), hd("GAIN VS VECTORS"), hd("95 % CI"), hd("P"), hd("VERDICT")],
    [cell("all  (n = 251)", { bold: true, fill: WHITE }), cell("+0.048", { fontFace: MONO, color: OLIVE, bold: true, fill: WHITE }), cell("[+0.011, +0.087]", { fontFace: MONO, fill: WHITE, fontSize: 11 }), cell("0.016", { fontFace: MONO, fill: WHITE }), cell("● significant", { color: OLIVE, fill: WHITE })],
    [cell("battalion  (n = 28)"), cell("+0.144", { fontFace: MONO, color: OLIVE, bold: true }), cell("[+0.033, +0.274]", { fontFace: MONO, fontSize: 11 }), cell("0.035", { fontFace: MONO }), cell("● significant", { color: OLIVE })],
    [cell("test  (n = 30)"), cell("+0.083", { fontFace: MONO, color: BROWN }), cell("[−0.018, +0.200]", { fontFace: MONO, fontSize: 11 }), cell("0.20", { fontFace: MONO }), cell("● positive, not significant", { color: KHAKI })],
    [cell("heldout  (n = 102)"), cell("+0.008", { fontFace: MONO, color: MUTED }), cell("[−0.050, +0.066]", { fontFace: MONO, fontSize: 11 }), cell("0.80", { fontFace: MONO }), cell("○ no change", { color: MUTED })],
    [cell("aviation  (n = 30)"), cell("−0.063", { fontFace: MONO, color: MUTED }), cell("[−0.178, +0.046]", { fontFace: MONO, fontSize: 11 }), cell("0.30", { fontFace: MONO }), cell("○ not significant", { color: MUTED })]];
  s.addTable(rows, { x: L + 0.15, y: 1.85, w: CW - 0.3, colW: [3.0, 2.2, 2.6, 1.3, 2.6], rowH: [0.4, 0.62, 0.62, 0.62, 0.62, 0.62] });
  rect(s, L, 6.2, CW, 0.6, { fill: "none", line: BRASS, dash: "dash", radius: 0.04 }); M(s, "PRE-REGISTERED", L + 0.25, 6.38, 1.6, 0.25, { color: BRASS, fontSize: 8.5 });
  T(s, "Primary criterion was a test CI excluding zero. Not met (n = 30), and reported as such. No split got significantly worse.", 2.4, 6.2, 10.1, 0.6, { fontSize: 11.5, color: INK2, valign: "middle" });
}
// 28 Judge
{
  const s = content("28", "Results", "Claude Opus 4.8 as judge · sees only the retrieved chunks", "Answer quality: LLM-as-a-judge",
    "The judge (Claude Opus 4.8) sees the chunks the agent actually retrieved, not world knowledge. The first version had a ceiling (4.96) and could not separate configurations. We fixed it: a correct fact missing from the retrieved chunks now lowers faithfulness, and echelon attribution is checked (5/5 cross-echelon answers correct). Scores now spread 2–5, so 4.16 is not comparable to the old 4.96. Median answer 436 words; 50 in-corpus + 6 out-of-corpus questions.");
  [["4.16", " / 5", "faithfulness", "a correct fact missing from the retrieved chunks lowers the score", 0.83, true, LIGHT], ["5.0", " / 5", "completeness", "every retrieved relevant fact makes it into the answer", 1, false, OLIVE], ["56", " / 56", "grounded correctly", "every citation points at a chunk that says it", 1, false, BROWN], ["6", " / 6", "out-of-corpus declined", "and 5 / 5 cross-echelon answers attribute the right echelon", 1, false, KHAKI]].forEach(([n, den, l, d, pct, dark, c], i) => {
    const x = L + i * 3.05, y = 1.75, w = 2.85, h = 3.9; card(s, x, y, w, h, dark ? { fill: DEEP, line: DEEP } : {});
    s.addText([{ text: n, options: { fontSize: 44, color: c } }, { text: den, options: { fontSize: 18, color: dark ? PALE : GRAY } }], { x: x + 0.3, y: y + 0.3, w: w - 0.6, h: 0.9, fontFace: HEAD, margin: 0, isTextBox: true, valign: "middle" });
    T(s, l, x + 0.3, y + 1.8, w - 0.6, 0.35, { fontSize: 13, bold: true, color: dark ? LIGHT : INK }); T(s, d, x + 0.3, y + 2.15, w - 0.6, 0.95, { fontSize: 10.5, color: dark ? SAND : MUTED });
    rect(s, x + 0.3, y + h - 0.45, w - 0.6, 0.07, { fill: dark ? MUTED : TINT_G }); rect(s, x + 0.3, y + h - 0.45, (w - 0.6) * pct, 0.07, { fill: dark ? SAND : c });
  });
  M(s, "STRICT JUDGE", L, 6.1, 1.5, 0.25, { color: BRASS, fontSize: 8.5 }); T(s, "The first judge had a ceiling (4.96) and could not separate configurations. Scores now spread 2–5, so 4.16 is not comparable to the old 4.96. Median answer 436 words.", 2.2, 6.0, 10.45, 0.6, { fontSize: 11.5, color: INK2 });
}
// 29-30 Findings
function findings(num, note, items, notes) {
  const s = content(num, `Honest findings · ${num === "29" ? "1" : "2"} / 2`, note, "What did not go as planned", notes);
  items.forEach(([n, t, w, f], i) => { const y = 1.7 + i * 1.6, h = 1.45; card(s, L, y, CW, h); H(s, n, L + 0.3, y + 0.35, 0.7, 0.7, { fontSize: 36, color: SANDD }); H(s, t, L + 1.0, y + 0.25, 5.0, 0.45, { fontSize: 20 }); T(s, w, L + 1.0, y + 0.75, 5.0, 0.65, { fontSize: 11, color: INK2 }); vline(s, 6.95, y + 0.3, h - 0.6); M(s, "WHAT WE DID", 7.2, y + 0.3, 2, 0.22, { color: OLIVE, fontSize: 8 }); T(s, f, 7.2, y + 0.55, 5.2, 0.85, { fontSize: 11.5 }); });
}
findings("29", "Negative results and corrections are part of the contribution", [["1", "The metric was inflated", "Relevance matched page numbers only, so company p. 44 counted as a hit for platoon questions.", "Fixed with document-aware (manual, page) matching. Every baseline re-measured."], ["2", "A dev gain did not generalize", "Lexical routing gained +0.133 on dev (p = 0.0002) but +0.008 on heldout.", "Paraphrased questions rarely share words with headings. We moved to semantic routing."], ["3", "LLM entities did not help retrieval", "Full graph ≤ hierarchy-only on every split.", "Entities are kept for the cross-echelon Concept bridge, not for ranking."]],
  "Negative results and corrections are part of the contribution. 1) Relevance matched page numbers only, so a company p.44 counted as a hit for platoon questions; fixed with document-aware matching. 2) Lexical routing gained +0.133 on dev (p=0.0002) but +0.008 on heldout: paraphrased questions rarely share words with headings. 3) Full graph ≤ hierarchy on every split; entities are kept for the cross-echelon Concept bridge.");
findings("30", "Every deviation from protocol is documented and measured", [["4", "Echelon links: a null result", "23 links reach the top hits of only 4 of 22 cross-echelon questions. No retrieval effect (p = 0.63).", "Too sparse to route, useful to explain: trace_echelon uses them to walk top-down."], ["5", "A new branch hurt the old one", "Adding aviation cut armor recall by 0.046 (p < 0.001): ~15 % of top-5 slots became aviation pages.", "A branch filter is the remedy. The eval ran without it, so this is the worst case."], ["6", "API credit ran out", "Battalion and aviation preprocessing moved to Claude Code subagents with the same prompts.", "A pre-registered pilot measured a −0.031 recall@5 gap (p = 0.058). Documented in Appendix B."]],
  "4) 23 DECOMPOSES_INTO links (~0.91 precision) reach the top hits of only 4/22 cross questions: no retrieval effect (p=0.63), but trace_echelon uses them to explain top-down. 5) Adding aviation lowered armor recall by 0.046 (p<0.001) because ~15% of top-5 slots became aviation pages; the remedy is a branch filter (the eval ran without it, so this is the worst case). 6) Some preprocessing was done with Claude Code instead of the API; a pre-registered pilot measured a −0.031 recall@5 gap (p=0.058).");
// 31 Example
{
  const s = content("31", "Example", "The answer structure the agent follows", "A cross-echelon question",
    "This slide shows the answer structure. The agent searches each echelon separately (search_doctrine with echelon='company', then echelon='battalion', or search_echelon_hierarchy), so the two never mix. It answers per echelon with citations: company team, ATP 3-90.1 · Ch. 7 · Coordinate Air and Missile Defense, p. 168: passive air defense (contact report, disperse with 100 m between vehicles, prepare to engage) and active air defense (volume of fire). Battalion, ATP 3-90.5, p. 66: a command-post battle drill, defined in the unit TACSOP. Then what is common and what differs. The 5/5 figure is from the judge run on the cross-echelon questions. If time allows, show a question live in the web client.");
  rect(s, L, 1.55, CW, 0.72, { fill: DEEP, radius: 0.04 }); kicker(s, "Question", L + 0.3, 1.78, 1.2, { color: PALE });
  H(s, "“What does ‘react to air attack’ mean for a company team, and for a battalion?”", 2.0, 1.55, 10.5, 0.72, { fontSize: 16, color: LIGHT, valign: "middle" });
  [[L, "co", "Company team", ["Passive: contact report, disperse 100 m, prepare to engage", "Active: volume of fire on the commander’s order"], "ATP 3-90.1 · Ch. 7 · Coordinate Air and Missile Defense · p. 168"], [L + 4.3, "bn", "Battalion", ["A command-post battle drill", "Steps defined in the unit TACSOP, rehearsed"], "ATP 3-90.5 · Ch. 2 · p. 66"]].forEach(([x, k, n, items, cite]) => {
    const y = 2.45, w = 4.1, h = 3.0; card(s, x, y, w, h); badge(s, x + 0.25, y + 0.25, k); T(s, n, x + 0.85, y + 0.22, 3, 0.35, { fontSize: 16, bold: true }); hline(s, x + 0.25, y + 0.7, w - 0.5);
    stepList(s, items, x + 0.3, y + 0.85, w - 0.6, { fs: 11.5, gap: 6, h: 1.4 }); M(s, cite, x + 0.25, y + h - 0.45, w - 0.5, 0.35, { fontSize: 8, charSpacing: 0 });
  });
  card(s, L + 8.6, 2.45, 3.4, 1.42, { fill: TINT_G }); kicker(s, "Common", L + 8.85, 2.65, 2, { color: OLIVE }); T(s, "same drill name, same trigger family: an air threat", L + 8.85, 2.95, 2.95, 0.8, { fontSize: 11.5 });
  card(s, L + 8.6, 4.03, 3.4, 1.42, { fill: TINT_B }); kicker(s, "Differences", L + 8.85, 4.23, 2, { color: BROWN }); T(s, "who reacts, and what the steps are", L + 8.85, 4.53, 2.95, 0.8, { fontSize: 11.5 });
  M(s, "HOW", L, 5.85, 0.6, 0.25, { color: OLIVE, fontSize: 8.5 }); T(s, "The agent searches each echelon separately, so the two never mix. Echelon attribution correct in 5 of 5 cross-echelon answers.", 1.4, 5.82, 11.2, 0.3, { fontSize: 11.5, color: INK2 });
}
// 32 Contributions
{
  const s = content("32", "Summary", "Problem · solution · evaluation", "Contributions",
    "Close in three sentences: the problem is the same operation at several echelons; the solution is hierarchy + graph + agent; the evaluation is honest, with significance, including what did not work. Also: the corpus grew to 7 manuals with config changes only, and everything (code, 41 pytest tests, protocols, results) is in git and reproducible.");
  [["01", "Echelon-aware agentic RAG with page citations", "Hierarchy, graph and agent together: the right echelon’s answer, with the page it comes from.", true], ["02", "Semantic graph routing: +0.048 recall@5", "Over vectors only, p = 0.016, on 251 questions across seven manuals. The one layer with a significant gain."], ["03", "Honest evaluation", "Pre-registered protocol, five splits, bootstrap and permutation tests. Negative results reported as such."], ["04", "A strict LLM judge with an echelon check", "Unretrieved facts cost points; cross-echelon attribution is scored. Scores spread 2–5 instead of a ceiling."]].forEach(([n, t, d, dark], i) => {
    const x = L + (i % 2) * 6.1, y = 1.75 + Math.floor(i / 2) * 2.3, w = 5.9, h = 2.1; card(s, x, y, w, h, dark ? { fill: DEEP, line: DEEP } : {});
    M(s, n, x + 0.3, y + 0.3, 1, 0.25, { color: dark ? PALE : KHAKI, fontSize: 8.5 }); H(s, t, x + 0.3, y + 0.6, w - 0.6, 0.5, { fontSize: 20, color: dark ? LIGHT : INK }); T(s, d, x + 0.3, y + 1.2, w - 0.6, 0.85, { fontSize: 11.5, color: dark ? SAND : INK2 });
  });
  M(s, "ALSO", L, 6.4, 0.7, 0.25, { color: OLIVE, fontSize: 8.5 }); T(s, "Seven manuals with config changes only. Code, 41 pytest tests, protocols and results in git, reproducible.", 1.5, 6.37, 11.1, 0.3, { fontSize: 11.5, color: INK2 });
}
// 33 Next steps
{
  const s = content("33", "Summary", "Each step defined so it can be measured on new questions", "Next steps",
    "Each next step is defined so it can be measured on new questions: branch filter by default and re-measure aviation; stage-3 links followed in both directions or gated at 0.5, pre-registered; semantic routing tuned on aviation too; judge through the API with full thinking plus a conciseness score; swap ChromaDB for Qdrant at scale, keeping Neo4j.");
  [["Branch filter by default", "Then re-measure aviation and the armor regression it caused.", "MEASURE · armor recall back to pre-aviation", OLIVE], ["Denser echelon links", "Follow stage-3 links in both directions, or gate at 0.5. Pre-registered, tested on new questions.", "MEASURE · cross-echelon recall@5", OLIVE], ["Routing tuned for aviation", "Semantic routing parameters were tuned on armor; aviation needs its own dev split.", "MEASURE · aviation recall@5 vs vectors", BROWN], ["Scale: ChromaDB → Qdrant", "Swap the vector store at scale, keep Neo4j. Judge through the API with full thinking plus a conciseness score.", "MEASURE · latency at 10× corpus", BROWN]].forEach(([t, d, m, c], i) => {
    const x = L + (i % 2) * 6.1, y = 1.75 + Math.floor(i / 2) * 2.3, w = 5.9, h = 2.1; card(s, x, y, w, h); rect(s, x + 0.3, y + 0.3, 0.46, 0.46, { fill: TINT_G, radius: 0.04 }); rect(s, x + 0.43, y + 0.43, 0.2, 0.2, { fill: c });
    H(s, t, x + 1.0, y + 0.28, w - 1.3, 0.45, { fontSize: 19 }); T(s, d, x + 1.0, y + 0.8, w - 1.3, 0.8, { fontSize: 11.5, color: INK2 }); M(s, m, x + 1.0, y + h - 0.45, w - 1.3, 0.25, { color: BRASS, fontSize: 8 });
  });
}
// 34 Thanks
{
  const s = pres.addSlide({ masterName: "DARK" });
  s.addImage({ path: path.join(IMG, "helicopter-line.png"), x: 4.1, y: 1.0, w: 4.55, h: 1.91, transparency: 78 });
  kicker(s, "Hierarchical Agentic Graph RAG for Military Doctrine", 0.75, 0.75, 7, { color: PALE });
  H(s, "Thank you", 0.75, 2.5, 7, 1.3, { fontSize: 64, color: LIGHT }); H(s, "Questions?", 0.75, 3.85, 7, 0.6, { fontSize: 28, color: SAND });
  T(s, "Dvora Rosenfeld", 0.75, 6.3, 5, 0.35, { fontSize: 15, bold: true, color: LIGHT });
  M(s, "dvorilus@gmail.com  ·  backup slides follow: full results, methodology caveats, corpus history", 0.75, 6.68, 8, 0.25, { fontSize: 9.5, color: PALE, charSpacing: 0.5 });
  vline(s, 8.958, 0, 7.5, MUTED);
  [["bn", "Battalion", 2.55], ["co", "Company", 3.5], ["pl", "Platoon", 4.45]].forEach(([k, n, y]) => { badge(s, 9.55, y, k, 0.75, 0.5, { outline: SAND, fs: 16 }); T(s, n, 10.5, y + 0.08, 2.5, 0.35, { fontSize: 16, color: LIGHT }); });
  s.addNotes("Backup slides follow: full results table, methodology caveats, and how results changed as the corpus grew.");
}
// 35 Appendix A
{
  const s = content("35", "Appendix A", "7 manuals · 251 questions · best value per row shaded", "recall@5 for every configuration", "Backup table. Best value in each row highlighted.");
  const hd = (t, first) => ({ text: t, options: { fontFace: MONO, fontSize: 8, color: MUTED, fill: { color: CARD }, border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: SANDD }, { type: "none" }], align: first ? "left" : "right", valign: "middle", margin: [0, 0.12, 0, 0.12] } });
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontFace: o.first ? BODY : MONO, fontSize: 11.5, color: INK, fill: { color: o.best ? TINT_O : (o.fill || CARD) }, bold: !!o.best || !!o.bold, border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: LINE2 }, { type: "none" }], align: o.first ? "left" : "right", valign: "middle", margin: [0, 0.12, 0, 0.12] }, o.first ? {} : {}) });
  const data = [["dev (61)", [0.547, 0.673, 0.665, 0.658, 0.670, 0.652]], ["heldout (102)", [0.680, 0.632, 0.627, 0.688, 0.638, 0.690]], ["test (30)", [0.648, 0.663, 0.663, 0.731, 0.663, 0.731]], ["battalion (28)", [0.523, 0.516, 0.516, 0.667, 0.516, 0.667]], ["aviation (30)", [0.725, 0.629, 0.612, 0.662, 0.629, 0.662]], ["all (251)", [0.632, 0.632, 0.626, 0.680, 0.634, 0.680]]];
  const rows = [["Split", "vector", "hierarchy", "full", "semantic", "decompose", "sem + decomp"].map((t, i) => hd(t.toUpperCase(), i === 0))];
  data.forEach(([n, v], ri) => { const mx = Math.max(...v); const last = ri === 5; rows.push([c(n, { first: true, bold: last, fill: last ? WHITE : CARD }), ...v.map(x => c(x.toFixed(3), { best: x === mx, fill: last ? WHITE : CARD }))]); });
  card(s, L, 1.6, CW, 3.55); s.addTable(rows, { x: L + 0.15, y: 1.75, w: CW - 0.3, colW: [2.5, 1.5, 1.6, 1.4, 1.6, 1.7, 1.4], rowH: [0.38, 0.47, 0.47, 0.47, 0.47, 0.47, 0.47] });
  M(s, "CONFIGURATIONS", L, 5.4, 3, 0.22, { fontSize: 7.5 }); T(s, "hierarchy = graph with lexical routing · full = + LLM entities · semantic = semantic routing (augment, m = 1, τ = 0.50, tuned on dev) · decompose = + DECOMPOSES_INTO links. Evaluated without a branch filter (worst case); all six runs on identical stores.", L, 5.62, 6.4, 1.2, { fontSize: 10, color: INK2 });
  M(s, "TESTS", 7.4, 5.4, 3, 0.22, { fontSize: 7.5 }); T(s, "semantic − vector: +0.048, CI [+0.011, +0.087], p = 0.016 · semantic − hierarchy: +0.048, CI [+0.020, +0.076], p = 0.001 · decompose − hierarchy: +0.002 (p = 0.63) · sem + decomp − semantic: 0.000 (p = 1.0): stage 3 has no retrieval effect.", 7.4, 5.62, 5.267, 1.3, { fontSize: 10, color: INK2 });
}
// 36 Appendix B
{
  const s = content("36", "Appendix B", "For validity questions", "Methodology caveats", "For validity questions. The principle: every deviation from protocol is documented and measured.");
  card(s, L, 1.65, CW, 5.1);
  [["Who wrote contexts and entities", "Platoon and company: Claude Opus 4.8 via the API. Battalion and aviation: Claude Code subagents (Opus 5.5) with the same prompts and schemas, into the same checkpoints. Recorded in cache/PROVENANCE_*.json."], ["Pre-registered pilot on the gap", "Claude Code contexts: −0.031 recall@5 vs API contexts (p = 0.058), so battalion and aviation recall may be slightly understated."], ["Judge variant", "The final judge run used Claude Code subagents (Opus 4.8) with the same prompts; the original ran through the API with adaptive thinking. Not comparable to the old 4.96."], ["Historical numbers", "Results before 2026-11-06 (e.g. recall 0.691, hit@1 0.941) are inflated by page-only matching and are not quoted."], ["Sample size", "test n = 30, battalion n = 28, aviation n = 30: wide intervals. Test has been seen once and will not be tuned on."]].forEach(([t, d], i) => {
    const y = 1.9 + i * 0.98; if (i) hline(s, L + 0.3, y - 0.1, CW - 0.6); H(s, t, L + 0.3, y, 3.0, 0.8, { fontSize: 16 }); T(s, d, 4.0, y, 8.4, 0.85, { fontSize: 11.5, color: INK2 });
  });
}
// 37 Appendix C
{
  const s = content("37", "Appendix C", "Do not compare rows from different corpora", "How results changed as the corpus grew",
    "If asked why numbers differ from earlier documents: the corpus grew, the metric was fixed, and splits were added. Do not compare rows from different corpora.");
  const hd = (t, left) => ({ text: t, options: { fontFace: MONO, fontSize: 8, color: MUTED, fill: { color: CARD }, border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: SANDD }, { type: "none" }], align: left ? "left" : "right", valign: "middle", margin: [0, 0.12, 0, 0.12] } });
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontFace: o.body ? BODY : MONO, fontSize: 10.5, color: o.color || INK, fill: { color: o.fill || CARD }, bold: !!o.bold, border: [{ type: "none" }, { type: "none" }, { pt: o.nob ? 0 : 0.75, color: LINE2 }, { type: "none" }], align: o.body ? "left" : "right", valign: o.top ? "top" : "middle", margin: [0.05, 0.12, 0.05, 0.12] }, o.span ? { rowspan: o.span } : {}) });
  const rows = [["Corpus", "Split", "vector", "hierarchy", "semantic", "semantic − vector"].map((t, i) => hd(t.toUpperCase(), i < 2)),
    [c("2 manuals", { body: true, bold: true, span: 2, top: true, color: DEEP }), c("heldout", { body: true }), c("0.761"), c("0.770"), c("0.810", { color: OLIVE, bold: true }), c("+0.048 · p = 0.007")],
    [c("test", { body: true }), c("0.687"), c("0.691"), c("0.775", { color: OLIVE, bold: true }), c("+0.088 · p = 0.14")],
    [c("3 manuals", { body: true, bold: true, span: 2, top: true, color: DEEP }), c("heldout", { body: true }), c("0.721"), c("0.717"), c("0.775", { color: OLIVE, bold: true }), c("+0.054 · p = 0.016")],
    [c("test", { body: true }), c("0.676"), c("0.663"), c("0.737", { color: OLIVE, bold: true }), c("+0.060 · p = 0.35")],
    [c("7 manuals", { body: true, bold: true, span: 3, top: true, color: DEEP }), c("heldout", { body: true }), c("0.680"), c("0.632"), c("0.688", { color: OLIVE, bold: true }), c("+0.008 · p = 0.80")],
    [c("test", { body: true }), c("0.648"), c("0.663"), c("0.731", { color: OLIVE, bold: true }), c("+0.083 · p = 0.20")],
    [c("all (251)", { body: true, bold: true, fill: WHITE }), c("0.632", { fill: WHITE }), c("0.632", { fill: WHITE }), c("0.680", { color: OLIVE, bold: true, fill: WHITE }), c("+0.048 · p = 0.016", { bold: true, fill: WHITE })]];
  card(s, L, 1.6, 8.3, 4.5); s.addTable(rows, { x: L + 0.15, y: 1.75, w: 8.0, colW: [1.35, 1.05, 1.0, 1.2, 1.2, 2.2], rowH: [0.38, 0.47, 0.47, 0.47, 0.47, 0.47, 0.47, 0.47] });
  ["Every added manual lowers vector recall: more competing pages. On armor questions aviation costs −0.046 (p < 0.001).", "Semantic routing keeps its edge over lexical routing on every corpus (p ≤ 0.007 on heldout).", "The first stage-2 result, dev +0.133 (p = 0.0002) against heldout +0.008 (p = 0.49), is why we moved to semantic routing."].forEach((t, i) => { const y = 2.0 + i * 1.3; dot(s, 9.3, y + 0.08, KHAKI, 0.09); T(s, t, 9.55, y, 3.1, 1.2, { fontSize: 11, color: INK2 }); });
}

(async () => { await pres.writeFile({ fileName: OUT }); await applyTheme(OUT, THEME); console.log("wrote", OUT); })();
