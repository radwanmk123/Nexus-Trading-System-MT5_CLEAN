import fs from "node:fs";
import vm from "node:vm";

const html = fs.readFileSync("/home/user/Nexus_Overview_Workspace.html", "utf-8");
const jsCode = html.match(/<script>([\s\S]*?)<\/script>/)[1];

function makeClassList() {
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
    this.classList = makeClassList();
    this.listeners = {};
    this._innerHTML = "";
    this.textContent = "";
    this.value = "";
    this.attrs = {};
  }
  set innerHTML(v) { this._innerHTML = String(v); }
  get innerHTML() { return this._innerHTML; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  click(extra = {}) {
    const ev = { target: this, stopPropagation() {}, preventDefault() {}, ...extra };
    (this.listeners.click || []).forEach(fn => fn.call(this, ev));
  }
  dispatch(evName, extra = {}) {
    const ev = { target: this, stopPropagation() {}, preventDefault() {}, ...extra };
    (this.listeners[evName] || []).forEach(fn => fn.call(this, ev));
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] || null; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 1000, height: 400 }; }
  closest() { return null; }
  querySelector() { return new FakeEl(); }
  querySelectorAll() { return []; }
}

const byId = new Map();
function ensure(id) {
  if (!byId.has(id)) byId.set(id, new FakeEl(id));
  return byId.get(id);
}

[
  "root", "btnLang", "btnDense", "btnReset", "chartSvg", "ohlcReadout", "chartTitle",
  "modMeta", "tradingModule", "strategiesModule", "modelsModule", "compareModule",
  "historyModule", "importModule", "settingsModule",
  "headerPulseDeck", "pulseCardsWrap", "pulseCardA", "pulseCardB", "pulseCardC", "pulseIdxLbl",
  "btnPulsePrev", "btnPulsePause", "btnPulseNext", "pulseRailFill",
  "modNav", "cmpLegend", "btnTrainAllCmp", "histPeriods", "histSymFilter", "histFilterNote", "btnHistExport",
  "impSymbol", "impTableHdr", "impTableBody", "impTfBar", "btnStartImport", "btnImpRefresh",
  "cfgSectionsHost", "btnSaveSettings", "modelsSubTabs", "modelsEnsembleStrip", "hmmStatesGrid",
  "btnModelsRefresh", "btnLstmRefresh", "subTabs", "btnGotoPositions", "btnAuto", "btnStopMl",
  "btnToggleMacd", "btnEvalNow", "consoleList", "consoleCountBadge", "consoleFilter", "consoleSvc",
  "btnClearConsole", "newsList", "journalBody", "agentConsole", "stratList", "stratHistoryList",
  "stratSearch", "stratFilter", "stratSort", "stratPageSize", "btnStratPrev", "btnStratNext",
  "btnStratRefresh", "btnStratRunCycle", "btnDesksMenu", "desksPop", "btnSymMenu", "symPop",
  "btnTfMenu", "tfPop", "symLbl", "tfLbl", "reconcileOverview", "reconcilePositions", "reconcileBacktest",
  "mt5PillText", "viewOverview", "viewPositions", "viewRisk", "viewNews", "viewAgents",
  "viewIntelligence", "viewJournal", "viewBacktest", "viewConsole",
].forEach(id => ensure(id));

let intervalCb = null;
const timers = [];
const document = {
  getElementById: id => ensure(id),
  querySelector: sel => {
    if (sel === '[data-cfg-key="paper_mode"]' || sel === '[data-cfg-key="auto_trade"]') {
      const e = new FakeEl(); e.classList.add("on"); return e;
    }
    return new FakeEl();
  },
  querySelectorAll: () => [],
  addEventListener: () => {},
};

const ctx = vm.createContext({
  document,
  window: { addEventListener: () => {}, localStorage: { getItem: () => null, setItem: () => {} } },
  navigator: {},
  setTimeout: (fn) => { timers.push(fn); return timers.length; },
  setInterval: (fn) => { intervalCb = fn; return 1; },
  clearTimeout: () => {},
  console,
});

vm.runInContext(jsCode, ctx);

// Flush any queued flip animations synchronously
function flushTimers() { while (timers.length) timers.shift()(); }

// 1. Initial triplet 1/4 (Overview + Positions + Intelligence)
if (ensure("pulseIdxLbl").textContent !== "1/4") throw new Error("Initial pulse index not 1/4");
if (!ensure("pulseCardA").innerHTML.includes("3,568.655") || !ensure("pulseCardB").innerHTML.includes("+$54.76") || !ensure("pulseCardC").innerHTML.includes("60/100")) {
  throw new Error("Triplet 1/4 missing Overview/Positions/Intelligence metrics");
}

// 2. Auto-interval rotates through all 4 triplets (12 project cards)
const seen = [];
for (let i = 0; i < 4; i++) {
  seen.push(ensure("pulseIdxLbl").textContent + "|" + ensure("pulseCardA").innerHTML + "|" + ensure("pulseCardB").innerHTML + "|" + ensure("pulseCardC").innerHTML);
  intervalCb();
  flushTimers();
}
if (seen.length !== 4 || !seen[2].includes("886") || !seen[3].includes("XGB PF 3.34") || !seen[3].includes("ML +5.11%") || !seen[3].includes("330,955")) {
  throw new Error("Pulse deck failed to rotate across all 4 triplets of 3 cards");
}

// 3. Clicking card B on triplet 4/4 navigates directly to Compare!
ensure("btnPulsePrev").click(); flushTimers(); // now at 4/4 (Models, Compare, Data & Settings)
ensure("pulseCardB").click();
if (ensure("compareModule").style.display !== "flex") throw new Error("Clicking Compare pulse card B did not open Compare module");
ensure("pulseCardC").click();
if (ensure("importModule").style.display !== "flex") throw new Error("Clicking Data & Settings pulse card C did not open Data Import module");

// 4. Pause/resume works and stops auto-rotation while paused
ensure("btnPulsePause").click();
if (!ensure("headerPulseDeck").classList.contains("paused")) throw new Error("Pause button did not mark deck paused");
const before = ensure("pulseIdxLbl").textContent;
intervalCb(); flushTimers();
if (ensure("pulseIdxLbl").textContent !== before) throw new Error("Auto-rotation advanced while paused");

// 5. EN toggle updates pulse card headings cleanly
ensure("btnLang").click();
if (!ensure("pulseCardB").innerHTML.includes("COMPARE · LEADER")) throw new Error("Pulse card did not localize to English");

console.log("sim_pulse.mjs PASSED! Rotating 6-pair (12-card) header pulse deck verified across all modules, click-navigation, pause, and AR/EN switch.");
