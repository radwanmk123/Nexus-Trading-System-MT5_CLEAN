import fs from "node:fs";
import vm from "node:vm";

const html = fs.readFileSync("/home/user/Nexus_Overview_Workspace.html", "utf-8");
const jsCode = html.match(/<script>([\s\S]*?)<\/script>/)[1];

// Verify CSS single-line modbar fix & no wrapping
if (!html.includes(".ed-modbar-in{\n  display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:nowrap;")) {
  throw new Error("modbar-in flex-wrap:nowrap missing");
}
if (!html.includes("flex:none;white-space:nowrap;max-width:265px")) {
  throw new Error("ed-modmeta single-line nowrap rule missing");
}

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
  constructor(id = "", tag = "div", attrs = {}, parent = null) {
    this.id = id;
    this.tagName = tag.toUpperCase();
    this.attrs = { ...attrs };
    this.dataset = {};
    for (const [k, v] of Object.entries(this.attrs)) {
      if (k.startsWith("data-")) {
        const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
        this.dataset[camel] = v;
      }
    }
    this.parentNode = parent;
    this.children = [];
    this.style = {};
    this.classList = makeClassList();
    if (this.attrs.class) this.attrs.class.split(/\s+/).filter(Boolean).forEach(c => this.classList.add(c));
    this.listeners = {};
    this._innerHTML = "";
    this.textContent = "";
    this.value = "";
    this.checked = "checked" in this.attrs;
    this.disabled = false;
    this.files = [];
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
  getAttribute(k) { return this.attrs[k] ?? null; }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  scrollIntoView() {}
  getBoundingClientRect() { return { left: 0, top: 0, width: 1000, height: 400 }; }
  closest(sel) {
    const parts = sel.split(",").map(s => s.trim());
    let cur = this;
    while (cur) {
      for (const p of parts) {
        if (p === "[id]" && cur.id) return cur;
        if (p.startsWith(".") && cur.classList && cur.classList.contains(p.slice(1).split(" ")[0])) return cur;
        if (p.includes("[data-")) {
          const m = p.match(/\[data-([a-z-]+)\]/);
          if (m) {
            const camel = m[1].replace(/-([a-z])/g, (_, c) => c.toUpperCase());
            if (cur.dataset && camel in cur.dataset) return cur;
          }
        }
        if (/^[a-z0-9]+$/i.test(p) && cur.tagName === p.toUpperCase()) return cur;
      }
      cur = cur.parentNode;
    }
    return null;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  querySelectorAll() { return []; }
}

const byId = new Map();
function ensure(id, tag = "div", attrs = {}) {
  if (!byId.has(id)) byId.set(id, new FakeEl(id, tag, attrs));
  return byId.get(id);
}

[
  "root", "selTheme", "btnLang", "btnDense", "btnReset", "chartSvg", "ohlcReadout", "chartTitle", "modMeta",
  "controlCenterModule", "tradingModule", "strategiesModule", "modelsModule", "compareModule",
  "historyModule", "importModule", "settingsModule", "audioModule", "permissionsModule",
  "modNav", "subTabs", "btnAuto", "btnKill", "btnEvalNow", "btnEvalConsole", "btnClearAcon",
  "aconCatTabs", "aconWell", "aconStatus", "headerPulseDeck", "pulseCardsWrap",
  "pulseCardA", "pulseCardB", "pulseCardC", "pulseIdxLbl", "pulseRailFill",
  "btnPulsePrev", "btnPulseNext", "btnPulsePause", "btnPulseConfig", "pulseConfigPop", "pulseConfigBody",
  "btnDashClosePop", "btnDashReset", "btnCcDashReset", "btnCcOpenDashCfg", "btnCcGoTrading",
  "ccKpiPrice", "ccKpiSymMeta", "ccKpiStrat", "ccKpiStratSub", "ccUserBadge", "ccScreensDir",
  "ccDashConfigMount", "ccDashSummaryTag", "ccPulseManager",
  "selVoiceGender", "selVoiceProfile", "selVoiceEngine", "selVoiceLang", "rngVoicePitch", "lblVoicePitch",
  "rngVoiceRate", "lblVoiceRate", "rngVoiceVol", "lblVoiceVol", "btnSpeakAll", "btnSpeakBell",
  "btnSpeakWire", "btnTestHumanVoice", "btnSpeakStop", "voiceCustomFile", "voiceCustomFileName",
  "btnPlayCustomVoice", "voiceFeedChecks", "voiceQueueList", "voiceQueueCount", "voiceEqBars",
  "voiceStatusPill", "voiceNowBadge", "voiceLiveCaption",
  "musicPresetGrid", "musicLocalFile", "musicLocalList", "musicLocalCount", "btnMusicToggle",
  "rngMusicVol", "lblMusicVol", "chkAutoDuck", "musicEqBars", "musicStatusPill", "musicTimerLbl",
  "musicPresetActiveLbl", "btnQuickAudio", "btnReadWireQuick", "btnReadBellFromPop", "btnBellOpenAudio",
  "userCornerImg", "userCornerName", "userCornerLvl", "btnUserCorner", "userPop", "quickUserSelect",
  "popUserImg", "popUserName", "popUserLvl", "popUserHandle", "popAvaPicks", "userAvatarUpload",
  "btnPopGoPerms", "btnPopGoAudio", "permDeniedToast", "permDeniedText", "btnPermToastClose",
  "btnAddPermUser", "inpNewUserName", "inpNewUserHandle", "selNewUserRole", "permUsersBody", "permMatrixBody",
  "desksPop", "paperPop", "alertsPop", "btnDesks", "btnPaperMode", "btnAlerts", "edSmartTip",
  "btnSaveSettings", "btnCfgCollapseAll", "cfgCatTabs", "cfgSectionsHost",
  "impSymbol", "impTableHdr", "impTableBody", "impTfBar", "btnStartImport", "btnImpRefresh",
  "stratList", "stratHistoryList", "stratSearch", "stratPairFilter", "stratPageSize", "btnStratPrev", "btnStratNext",
  "btnStratRefresh", "btnStratRunCycle", "sfAllBtn", "sfActBtn", "sfBtBtn", "sfInvBtn", "sfRejBtn",
  "stratRunsBadge", "stKpiTotal", "stKpiActive", "stKpiInv", "stKpiBestPf", "stKpiRuns",
  "stratRangeInfo", "stratPageInfo", "consoleList", "newsList", "journalList", "btStage"
].forEach(id => ensure(id));

ensure("selVoiceGender").value = "diverse";
ensure("selVoiceProfile").value = "auto";
ensure("selVoiceEngine").value = "neural";
ensure("selVoiceLang").value = "auto";
ensure("rngVoicePitch").value = "1.00";
ensure("rngVoiceRate").value = "0.95";
ensure("rngVoiceVol").value = "90";
ensure("rngMusicVol").value = "35";
ensure("chkAutoDuck").checked = true;
ensure("impSymbol").value = "XAUUSD";
ensure("selTheme").value = "editorial";

const modBtns = ["Control Center", "Trading", "Strategies", "Models", "Compare", "History", "Data Import", "Settings", "Voice & Audio", "Permissions"]
  .map(m => new FakeEl("", "button", { "data-mod": m, class: "ed-modbtn" }));
const acatBtns = ["All", "Analysis", "Debate", "Decision", "Management"]
  .map(c => new FakeEl("", "button", { "data-acat": c }));
const feedChks = ["wire", "bell", "news"].map(f => {
  const el = new FakeEl("", "input", { "data-vfeed": f, checked: "checked" });
  el.checked = true;
  return el;
});

const docListeners = {};
const spoken = [];

const ctx = vm.createContext({
  document: {
    getElementById: id => ensure(id),
    querySelector: sel => {
      if (sel === ".ed-modmeta") return ensure("modMeta");
      return null;
    },
    querySelectorAll: sel => {
      if (sel === "#modNav .ed-modbtn") return modBtns;
      if (sel === "#aconCatTabs button[data-acat]") return acatBtns;
      if (sel === "#voiceFeedChecks input:checked") return feedChks;
      return [];
    },
    createElement: tag => new FakeEl("", tag),
    addEventListener: (ev, fn) => (docListeners[ev] ||= []).push(fn),
  },
  window: {
    innerWidth: 1400,
    innerHeight: 900,
    addEventListener: () => {},
    speechSynthesis: {
      getVoices: () => [
        { name: "Microsoft Salma Online (Natural) - Arabic (Egypt)", lang: "ar-EG" },
        { name: "Microsoft Hamed Online (Natural) - Arabic (Saudi Arabia)", lang: "ar-SA" },
        { name: "Microsoft Aria Online (Natural) - English (US)", lang: "en-US" }
      ],
      speak: u => spoken.push(u),
      cancel: () => {},
    },
    AudioContext: function() {
      return {
        state: "running",
        currentTime: 0,
        destination: {},
        createGain: () => ({ gain: { value: 0, setValueAtTime(){}, linearRampToValueAtTime(){}, exponentialRampToValueAtTime(){}, setTargetAtTime(){} }, connect(){} }),
        createOscillator: () => ({ type:"", frequency:{ value:0, setValueAtTime(){}, linearRampToValueAtTime(){} }, connect(){}, start(){}, stop(){} }),
        createBiquadFilter: () => ({ type:"", frequency:{ value:0 }, Q:{ value:0 }, connect(){} }),
      };
    }
  },
  SpeechSynthesisUtterance: function(txt) { this.text = txt; this.lang = ""; this.pitch = 1; this.rate = 1; this.volume = 1; this.voice = null; },
  FileReader: function() {
    this.readAsDataURL = (f) => { if (this.onload) this.onload({ target: { result: "data:audio/mp3;base64,SUQz" } }); };
  },
  Audio: function(src) { this.src = src; this.volume = 1; this.loop = false; this.play = () => Promise.resolve(); this.pause = () => {}; },
  navigator: {},
  setTimeout: () => 1,
  clearTimeout: () => {},
  setInterval: () => 1,
  clearInterval: () => {},
  console
});

vm.runInContext(jsCode, ctx);

// 1. Test Control Center Module
ensure("modNav").click({ target: modBtns[0] });
if (ensure("controlCenterModule").style.display !== "flex") throw new Error("Control Center did not open");
if (!ensure("ccScreensDir").innerHTML.includes("الاستراتيجيات") || !ensure("ccScreensDir").innerHTML.includes("XGB PF 3.34")) {
  throw new Error("Control Center directory missing live metrics");
}
if (!ensure("ccDashConfigMount").innerHTML.includes("data-dash-cnt=\"3\"")) {
  throw new Error("Control Center Dash Configurator missing card count controls");
}

// 2. Test Header 3-Card Dash Configurator (2 cards, toggle off card, reorder, reset)
ensure("btnPulseConfig").click();
if (!ensure("pulseConfigPop").classList.contains("open")) throw new Error("Header Pulse Config popover failed to open");
const cnt2 = new FakeEl("", "button", { "data-dash-cnt": "2" });
ensure("pulseConfigBody").click({ target: cnt2 });
if (ensure("pulseIdxLbl").textContent !== "1/6") throw new Error("Expected 1/6 slides when perSlide=2, got " + ensure("pulseIdxLbl").textContent);
if (ensure("pulseCardC").style.display !== "none") throw new Error("pulseCardC should be hidden when perSlide=2");
ensure("btnDashReset").click();
if (ensure("pulseIdxLbl").textContent !== "1/4" || ensure("pulseCardC").style.display !== "flex") {
  throw new Error("Dash Reset failed to restore 3 cards (1/4)");
}

// 3. Test Agent Console Arabic Category Tabs
ensure("btnEvalConsole").click();
if (acatBtns[0].textContent !== "الكل (11)" || acatBtns[1].textContent !== "التحليل (5)" || acatBtns[2].textContent !== "المناظرة (2)" || acatBtns[3].textContent !== "القرار (3)" || acatBtns[4].textContent !== "الإدارة (1)") {
  throw new Error("Console Arabic category tab counts mismatch: " + acatBtns.map(b => b.textContent).join(" | "));
}

// 4. Test Natural Human Voice (Male vs Female Natural Neural Selection) + PC Audio File Picker
ensure("selVoiceGender").value = "male";
ensure("btnTestHumanVoice").click();
const uMale = spoken[spoken.length - 1];
if (!uMale || !uMale.voice || !uMale.voice.name.includes("Hamed") || !uMale.text.includes("الذهب مقابل الدولار")) {
  throw new Error("Male Natural Arabic voice selection or text humanizer failed");
}
ensure("selVoiceGender").value = "female";
ensure("btnTestHumanVoice").click();
const uFem = spoken[spoken.length - 1];
if (!uFem || !uFem.voice || !uFem.voice.name.includes("Salma")) {
  throw new Error("Female Natural Arabic voice selection failed");
}

ensure("voiceCustomFile").files = [{ name: "custom_bell_alert.mp3" }];
ensure("voiceCustomFile").dispatch("change");
if (ensure("voiceCustomFileName").textContent !== "custom_bell_alert.mp3" || ensure("btnPlayCustomVoice").disabled !== false) {
  throw new Error("PC custom alert audio file upload failed");
}

ensure("musicLocalFile").files = [{ name: "calm_quran_or_lofi.mp3" }];
ensure("musicLocalFile").dispatch("change");
if (ensure("musicLocalCount").textContent !== "1" || !ensure("musicLocalList").innerHTML.includes("calm_quran_or_lofi.mp3")) {
  throw new Error("PC local music track upload failed");
}

// 5. Test Global Smart Hover Tooltip (#edSmartTip) Show & Hide
(docListeners.mouseover || []).forEach(fn => fn({ target: ensure("btnSaveSettings"), clientX: 250, clientY: 180 }));
if (!ensure("edSmartTip").classList.contains("vis") || !ensure("edSmartTip").innerHTML.includes("حفظ الإعدادات")) {
  throw new Error("Smart Hover Tooltip failed to show Arabic description for btnSaveSettings");
}
(docListeners.mouseout || []).forEach(fn => fn({ relatedTarget: null }));
if (ensure("edSmartTip").classList.contains("vis")) {
  throw new Error("Smart Hover Tooltip failed to hide on mouseout");
}

// 6. Test 4-Theme Switcher (#selTheme)
ensure("selTheme").value = "midnight";
ensure("selTheme").dispatch("change");
if (!ensure("root").classList.contains("theme-midnight")) throw new Error("Midnight theme failed to apply");
ensure("selTheme").value = "emerald";
ensure("selTheme").dispatch("change");
if (!ensure("root").classList.contains("theme-emerald") || ensure("root").classList.contains("theme-midnight")) throw new Error("Emerald theme switch failed");
ensure("selTheme").value = "editorial";
ensure("selTheme").dispatch("change");
if (ensure("root").classList.contains("theme-emerald")) throw new Error("Reset to editorial theme failed");

console.log("sim_control_voice_tips.mjs PASSED! Control Center + 3-Card Dash Configurator + Arabic Console Tabs + Male/Female Natural Voices + PC Audio Upload + Smart Hover Tooltip verified.");
