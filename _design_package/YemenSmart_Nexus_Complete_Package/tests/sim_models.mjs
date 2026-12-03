import fs from "node:fs";
import vm from "node:vm";

const html = fs.readFileSync("/home/user/Nexus_Overview_Workspace.html", "utf-8");
const scriptMatch = html.match(/<script>([\s\S]*?)<\/script>/);
if (!scriptMatch) throw new Error("No <script> found");
const jsCode = scriptMatch[1];

function makeClassList(el) {
  const s = new Set();
  return {
    add: (...a) => a.forEach(x => s.add(x)),
    remove: (...a) => a.forEach(x => s.delete(x)),
    toggle: (x, force) => {
      if (force === undefined) { if (s.has(x)) { s.delete(x); return false; } s.add(x); return true; }
      if (force) { s.add(x); return true; } s.delete(x); return false;
    },
    contains: x => s.has(x),
  };
}

class FakeEl {
  constructor(id = "", tag = "div", dataset = {}) {
    this.id = id;
    this.tagName = tag.toUpperCase();
    this.dataset = { ...dataset };
    this.style = {};
    this.classList = makeClassList(this);
    this.listeners = {};
    this._innerHTML = "";
    this.textContent = "";
    this.value = "";
    this.attrs = {};
    this.children = [];
    this.parent = null;
  }
  set innerHTML(v) { this._innerHTML = String(v); }
  get innerHTML() { return this._innerHTML; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  click(extra = {}) {
    const ev = { target: this, stopPropagation() {}, preventDefault() {}, ...extra };
    (this.listeners.click || []).forEach(fn => fn.call(this, ev));
  }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "aria-pressed") this._ariaPressed = String(v); }
  getAttribute(k) { return this.attrs[k] || null; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 1000, height: 400 }; }
  closest(sel) {
    if (sel.includes("button[data-mod]") && this.dataset.mod) return this;
    if (sel.includes("button[data-mtab]") && this.dataset.mtab) return this;
    if (sel.includes("button[data-jump-model]") && this.dataset.jumpModel) return this;
    if (sel.includes(".ed-hmm-card") && this.dataset.hmmState) return this;
    return null;
  }
  querySelector(sel) {
    if (sel === ".hmm-pct") return (this._hmmPct ||= new FakeEl());
    if (sel === ".ed-hmm-bar > i") return (this._hmmBar ||= new FakeEl());
    return new FakeEl();
  }
  querySelectorAll() { return []; }
}

const byId = new Map();
function ensure(id, tag = "div", dataset = {}) {
  if (!byId.has(id)) byId.set(id, new FakeEl(id, tag, dataset));
  return byId.get(id);
}

// Pre-register key elements
[
  "btnLang", "btnDense", "btnReset", "chartSvg", "ohlcReadout", "chartTitle",
  "modNav", "modelsSubTabs", "modelsEnsembleStrip",
  "modSecML", "modSecDL", "modSecRL", "modSecHMM", "modSecLSTM", "modSecSentiment",
  "mlSignalsBody", "dlSignalsBody", "btnTrainML", "mlTrainBadge",
  "btnTrainDL", "dlTrainBadge", "btnTrainRL", "rlTrainBadge",
  "hmmStatesGrid", "hmmStatusBadge", "hmmConfPct", "ensHmmVal", "ensHmmSub",
  "btnModelsRefresh", "btnLstmRefresh", "btnPhToTrading", "btnPhToStrategies", "btnPhToModels",
  "subTabs", "btnGotoPositions", "btnAuto", "btnStopMl", "btnToggleMacd", "btnEvalNow",
  "consoleList", "consoleCountBadge", "consoleFilter", "consoleSvc", "btnClearConsole",
  "newsList", "journalBody", "agentConsole", "stratList", "stratHistoryList",
  "stratSearch", "stratFilter", "stratSort", "stratPageSize", "btnStratPrev", "btnStratNext",
  "btnStratRefresh", "btnStratRunCycle", "btnDesksMenu", "desksPop",
  "btnSymMenu", "symPop", "btnTfMenu", "tfPop", "symLbl", "tfLbl",
].forEach(id => ensure(id));

// Track dynamic tab/card buttons
const modBtns = ["Trading", "Strategies", "Models", "Risk", "Agents"].map(m => new FakeEl("", "button", { mod: m }));
const mtabBtns = ["ALL", "ML", "DL", "RL", "HMM", "LSTM", "SENTIMENT"].map(t => new FakeEl("", "button", { mtab: t }));
const jumpBtns = ["ML", "DL", "RL", "HMM", "LSTM", "SENTIMENT"].map(t => new FakeEl("", "button", { jumpModel: t }));
const hmmCards = ["TRENDING UP", "TRENDING DOWN", "RANGING", "HIGH VOLATILITY"].map(s => {
  const el = new FakeEl("", "div", { hmmState: s });
  el.classList.add("ed-hmm-card");
  return el;
});

const document = {
  documentElement: new FakeEl("html", "html"),
  getElementById: id => ensure(id),
  querySelector: sel => new FakeEl(),
  querySelectorAll: sel => {
    if (sel === "#modNav .ed-modbtn") return modBtns;
    if (sel === "#modelsSubTabs .ed-mod-subtab") return mtabBtns;
    if (sel === "#hmmStatesGrid .ed-hmm-card") return hmmCards;
    return [];
  },
  addEventListener: () => {},
};
document.documentElement.lang = "ar";
document.documentElement.dir = "rtl";

const ctx = vm.createContext({
  document,
  window: { addEventListener: () => {}, localStorage: { getItem: () => null, setItem: () => {} } },
  navigator: {},
  setTimeout: (fn) => {},
  clearTimeout: () => {},
  console,
});

vm.runInContext(jsCode, ctx);

// 1. Switch module to Models
const modNav = ensure("modNav");
modNav.click({ target: modBtns[2] }); // Models
if (ensure("modelsModule").style.display !== "flex") throw new Error("modelsModule did not become flex");
if (ensure("tradingModule").style.display !== "none") throw new Error("tradingModule not hidden");

// 2. Verify all 20 ML & 20 DL signals populated
const mlRows = (ensure("mlSignalsBody").innerHTML.match(/<tr>/g) || []).length;
const dlRows = (ensure("dlSignalsBody").innerHTML.match(/<tr>/g) || []).length;
if (mlRows !== 20) throw new Error(`Expected 20 ML signals, got ${mlRows}`);
if (dlRows !== 20) throw new Error(`Expected 20 DL signals, got ${dlRows}`);

// 3. Default ALL tab shows ensemble strip + all 6 model panels
ensure("modelsSubTabs").click({ target: mtabBtns[0] });
if (ensure("modelsEnsembleStrip").style.display !== "grid") throw new Error("Ensemble strip not visible in ALL mode");
["modSecML", "modSecDL", "modSecRL", "modSecHMM", "modSecLSTM", "modSecSentiment"].forEach(id => {
  if (ensure(id).style.display !== "flex") throw new Error(`${id} not visible in ALL mode`);
});

// 4. Switch to individual HMM tab & test interactive state preview + reset
ensure("modelsSubTabs").click({ target: mtabBtns[4] }); // HMM
if (ensure("modelsEnsembleStrip").style.display !== "none") throw new Error("Ensemble strip should hide in single-tab mode");
if (ensure("modSecHMM").style.display !== "flex" || ensure("modSecML").style.display !== "none") {
  throw new Error("HMM single-tab filtering failed");
}
ensure("hmmStatesGrid").click({ target: hmmCards[0] }); // TRENDING UP
if (!ensure("hmmStatusBadge").innerHTML.includes("TRENDING UP") || ensure("hmmConfPct").textContent !== "62%") {
  throw new Error("HMM click preview failed");
}
ensure("hmmStatesGrid").click({ target: hmmCards[0] }); // toggle off back to UNKNOWN
if (!ensure("hmmStatusBadge").innerHTML.includes("UNKNOWN") || ensure("hmmConfPct").textContent !== "0%") {
  throw new Error("HMM reset failed");
}

// 5. Switch back to ALL and test Train button + jump card
ensure("modelsSubTabs").click({ target: mtabBtns[0] });
ensure("btnTrainML").click();
if (!ensure("mlTrainBadge").innerHTML.includes("17.7s")) throw new Error("btnTrainML toggle failed");
ensure("modelsEnsembleStrip").click({ target: jumpBtns[5] }); // Sentiment
if (ensure("modSecSentiment").style.display !== "flex" || ensure("modSecLSTM").style.display !== "none") {
  throw new Error("Ensemble jump card failed");
}

// 6. Toggle language AR <-> EN
ensure("btnLang").click();
if (ensure("root").lang !== "en" || ensure("root").dir !== "ltr") {
  throw new Error("Language switch failed");
}

console.log("sim_models.mjs PASSED! Models switch, 20+20 signals, ALL unified view, 6 sub-tabs, Train, HMM preview, jump strip, and EN/AR toggle verified.");
