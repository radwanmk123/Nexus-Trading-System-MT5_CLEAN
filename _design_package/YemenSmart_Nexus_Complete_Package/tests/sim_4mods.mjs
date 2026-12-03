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
  closest(sel) {
    if (sel.includes("button[data-mod]") && this.dataset.mod) return this;
    if (sel.includes("button[data-series]") && this.dataset.series) return this;
    if (sel.includes("button[data-hper]") && this.dataset.hper) return this;
    if (sel.includes("button[data-itf]") && this.dataset.itf) return this;
    if (sel.includes("button[data-cfgcat]") && this.dataset.cfgcat) return this;
    if (sel.includes(".ed-cfg-head") && this.classList.contains("ed-cfg-head")) return this;
    if (sel.includes("button.ed-cfg-toggle") && this.classList.contains("ed-cfg-toggle")) return this;
    if (sel.includes("input[data-cfg-key]") && this.dataset.cfgKey) return this;
    return null;
  }
  querySelector() { return new FakeEl(); }
  querySelectorAll() { return []; }
}

const byId = new Map();
function ensure(id, tag = "div", dataset = {}) {
  if (!byId.has(id)) byId.set(id, new FakeEl(id, tag, dataset));
  return byId.get(id);
}

[
  "root", "btnLang", "btnDense", "btnReset", "chartSvg", "ohlcReadout", "chartTitle",
  "modMeta", "tradingModule", "strategiesModule", "modelsModule", "compareModule",
  "historyModule", "importModule", "settingsModule", "placeholderModule",
  "modNav", "cmpLegend", "cmpLineML", "cmpLineDL", "cmpLineRL", "btnTrainAllCmp",
  "histPeriods", "histSymFilter", "histFilterNote", "btnHistExport",
  "impSymbol", "impTableHdr", "impTableBody", "impTfBar", "btnStartImport", "btnImpRefresh", "impSyncPill",
  "cfgSectionsHost", "btnSaveSettings", "cfgSavedPill", "tmQualMin", "tmConvMin",
  "modelsSubTabs", "modelsEnsembleStrip", "hmmStatesGrid", "btnModelsRefresh", "btnLstmRefresh",
  "subTabs", "btnGotoPositions", "btnAuto", "btnStopMl", "btnToggleMacd", "btnEvalNow",
  "consoleList", "consoleCountBadge", "consoleFilter", "consoleSvc", "btnClearConsole",
  "newsList", "journalBody", "agentConsole", "stratList", "stratHistoryList",
  "stratSearch", "stratFilter", "stratSort", "stratPageSize", "btnStratPrev", "btnStratNext",
  "btnStratRefresh", "btnStratRunCycle", "btnDesksMenu", "desksPop",
  "btnSymMenu", "symPop", "btnTfMenu", "tfPop", "symLbl", "tfLbl",
  "btnPhToTrading", "btnPhToStrategies", "btnPhToModels", "btnPhToCompare", "btnPhToHistory", "btnPhToImport", "btnPhToSettings",
].forEach(id => ensure(id));

ensure("impSymbol").value = "XAUUSD";
const modBtns = ["Trading", "Strategies", "Models", "Compare", "History", "Data Import", "Settings", "Roadmap"].map(m => new FakeEl("", "button", { mod: m }));
const itfBtns = ["M5", "M15", "H1", "H4", "D1"].map(tf => { const b = new FakeEl("", "button", { itf: tf }); b.classList.add("on"); return b; });
const hperBtns = ["24H", "1W", "1M", "3M", "All"].map(p => new FakeEl("", "button", { hper: p }));

const document = {
  getElementById: id => ensure(id),
  querySelector: () => new FakeEl(),
  querySelectorAll: sel => {
    if (sel === "#modNav .ed-modbtn") return modBtns;
    if (sel === "#impTfBar .ed-imp-tf.on") return itfBtns.filter(b => b.classList.contains("on"));
    if (sel === "#histPeriods button") return hperBtns;
    return [];
  },
  addEventListener: () => {},
};

const ctx = vm.createContext({
  document,
  window: { addEventListener: () => {}, localStorage: { getItem: () => null, setItem: () => {} } },
  navigator: {},
  setTimeout: () => {},
  clearTimeout: () => {},
  console,
});

vm.runInContext(jsCode, ctx);

// 1. Compare module
ensure("modNav").click({ target: modBtns[3] });
if (ensure("compareModule").style.display !== "flex") throw new Error("compareModule did not open");
const legML = new FakeEl("", "button", { series: "cmpLineML" });
ensure("cmpLegend").click({ target: legML });
if (ensure("cmpLineML").style.display !== "none") throw new Error("Compare legend series toggle failed");
ensure("btnTrainAllCmp").click();
if (!ensure("btnTrainAllCmp").textContent.includes("Paper")) throw new Error("Train All Models toggle failed");

// 2. History module
ensure("modNav").click({ target: modBtns[4] });
if (ensure("historyModule").style.display !== "flex") throw new Error("historyModule did not open");
ensure("histPeriods").click({ target: hperBtns[2] }); // 1M
ensure("histSymFilter").value = "XAUUSD";
ensure("histSymFilter").dispatch("input");
if (!ensure("histFilterNote").textContent.includes("1M · XAUUSD")) throw new Error("History filter update failed");

// 3. Data Import module
ensure("modNav").click({ target: modBtns[5] });
if (ensure("importModule").style.display !== "flex") throw new Error("importModule did not open");
const rows = (ensure("impTableBody").innerHTML.match(/<tr>/g) || []).length;
if (rows !== 8) throw new Error(`Expected 8 Data Import rows, got ${rows}`);
ensure("btnStartImport").click();
if (!ensure("impSyncPill").innerHTML.includes("M5, M15, H1, H4, D1")) throw new Error("Data Import sync simulation failed");

// 4. Settings module
ensure("modNav").click({ target: modBtns[6] });
if (ensure("settingsModule").style.display !== "flex") throw new Error("settingsModule did not open");
const secCount = (ensure("cfgSectionsHost").innerHTML.match(/class="ed-cfg-sec"/g) || []).length;
if (secCount !== 11) throw new Error(`Expected 11 Settings sections, got ${secCount}`);
const qInp = new FakeEl("", "input", { cfgKey: "quality_override" });
qInp.value = "72";
ensure("cfgSectionsHost").dispatch("input", { target: qInp });
if (ensure("tmQualMin").textContent !== "72/100") throw new Error("TradeMemory live override update failed");
ensure("btnSaveSettings").click();
if (!ensure("cfgSavedPill").innerHTML.includes("11 أقسام")) throw new Error("Settings save failed");
// Test category filter tabs + collapse-all + English re-render in Settings
const coreCatBtn = new FakeEl("", "button", { cfgcat: "CORE" });
ensure("cfgCatTabs").click({ target: coreCatBtn });
const hiddenSecs = (ensure("cfgSectionsHost").innerHTML.match(/hidden-cat/g) || []).length;
if (hiddenSecs !== 8) throw new Error("Expected 8 hidden sections when CORE (3) filtered, got " + hiddenSecs);
const allCatBtn = new FakeEl("", "button", { cfgcat: "ALL" });
ensure("cfgCatTabs").click({ target: allCatBtn });
ensure("btnCfgCollapseAll").click();
const collapsedSecs = (ensure("cfgSectionsHost").innerHTML.match(/ed-cfg-sec collapsed/g) || []).length;
if (collapsedSecs !== 11) throw new Error("Expected 11 collapsed sections after Collapse All, got " + collapsedSecs);
ensure("btnCfgCollapseAll").click();

console.log("sim_4mods.mjs PASSED! Compare, History, Data Import (8 rows), and Settings (11 sections + live TradeMemory overrides) verified.");
