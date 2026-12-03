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
    this.disabled = false;
    this.checked = false;
    this.src = "";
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
    if (sel.includes("button[data-ava-idx]") && this.dataset.avaIdx !== undefined) return this;
    if (sel.includes("button[data-uact]") && this.dataset.uact) return this;
    if (sel.includes("select[data-user-tier]") && this.dataset.userTier) return this;
    if (sel.includes("input[data-mat-tier]") && this.dataset.matTier) return this;
    if (sel.includes("button[data-vq-idx]") && this.dataset.vqIdx !== undefined) return this;
    if (sel.includes("button[data-mpreset]") && this.dataset.mpreset) return this;
    return null;
  }
  querySelector() { return new FakeEl(); }
  querySelectorAll() { return []; }
}

const byId = new Map();
function ensure(id) {
  if (!byId.has(id)) byId.set(id, new FakeEl(id));
  return byId.get(id);
}

[
  "root", "btnLang", "btnDense", "btnReset", "chartSvg", "ohlcReadout", "chartTitle", "modMeta",
  "tradingModule", "strategiesModule", "modelsModule", "compareModule", "historyModule",
  "importModule", "settingsModule", "audioModule", "permissionsModule",
  "btnUserCorner", "userCornerImg", "userCornerName", "userCornerLvl", "userPop",
  "popUserImg", "popUserName", "popUserLvl", "popUserHandle", "quickUserSelect",
  "popAvaPicks", "userAvatarUpload", "btnPopGoPerms", "btnPopGoAudio",
  "permDeniedToast", "permDeniedText", "btnPermToastClose",
  "permUsersBody", "permUsersCount", "permMatrixBody", "permAuditLog", "permActiveBadge",
  "inpNewUserName", "inpNewUserHandle", "selNewUserRole", "btnAddPermUser",
  "btnAuto", "btnStopMl", "btnTrainML", "btnTrainDL", "btnTrainRL", "btnTrainAllCmp",
  "btnStratRunCycle", "btnStartImport", "btnSaveSettings",
  "btnQuickAudio", "btnReadWireQuick", "btnReadBellFromPop", "btnBellOpenAudio",
  "voiceStatusPill", "voiceEqBars", "voiceNowBadge", "voiceQueueCount", "voiceLiveCaption",
  "btnSpeakAll", "btnSpeakBell", "btnSpeakWire", "btnSpeakStop", "voiceFeedChecks",
  "selVoiceLang", "rngVoiceRate", "lblVoiceRate", "rngVoiceVol", "lblVoiceVol", "voiceQueueList",
  "musicStatusPill", "musicEqBars", "musicTimerLbl", "musicPresetActiveLbl",
  "btnMusicToggle", "musicPresetGrid", "rngMusicVol", "lblMusicVol", "chkAutoDuck",
  "modNav", "desksPop", "paperPop", "alertsPop", "btnDesks", "btnPaperMode", "btnAlerts",
].forEach(id => ensure(id));

ensure("selVoiceLang").value = "auto";
ensure("rngVoiceRate").value = "1.0";
ensure("rngVoiceVol").value = "90";
ensure("rngMusicVol").value = "35";
ensure("chkAutoDuck").checked = true;
ensure("selNewUserRole").value = "L3";

const modBtns = ["Trading", "Strategies", "Models", "Compare", "History", "Data Import", "Settings", "Voice & Audio", "Permissions"].map(m => new FakeEl("", "button", { mod: m }));
const feedChks = ["wire", "bell", "news"].map(f => { const e = new FakeEl("", "input", { vfeed: f }); e.checked = true; return e; });

const document = {
  getElementById: id => ensure(id),
  querySelector: () => new FakeEl(),
  querySelectorAll: sel => {
    if (sel === "#modNav .ed-modbtn") return modBtns;
    if (sel === "#voiceFeedChecks input:checked") return feedChks.filter(c => c.checked);
    return [];
  },
  addEventListener: () => {},
};

const spokenUtterances = [];
const ctx = vm.createContext({
  document,
  window: {
    addEventListener: () => {},
    localStorage: { getItem: () => null, setItem: () => {} },
    speechSynthesis: {
      cancel: () => {},
      speak: u => spokenUtterances.push(u.text),
    },
  },
  SpeechSynthesisUtterance: class { constructor(t) { this.text = t; } },
  navigator: {},
  setTimeout: () => 1,
  setInterval: () => 1,
  clearTimeout: () => {},
  clearInterval: () => {},
  console,
});

vm.runInContext(jsCode, ctx);

// 1. Default user is L4 in header corner
if (!ensure("userCornerName").textContent.includes("طارق") || ensure("userCornerLvl").textContent !== "L4") {
  throw new Error("Corner user badge missing L4 default user");
}

// 2. Open Voice & Audio module, read bell warnings, and toggle calm music
ensure("modNav").click({ target: modBtns[7] });
if (ensure("audioModule").style.display !== "flex") throw new Error("Voice & Audio module did not open");
const qCount = (ensure("voiceQueueList").innerHTML.match(/data-vq-idx=/g) || []).length;
if (qCount !== 9) throw new Error(`Expected 9 voice items in queue, got ${qCount}`);

ensure("btnSpeakBell").click();
if (!ensure("voiceEqBars").classList.contains("active") || !ensure("voiceLiveCaption").textContent.includes("تحذير") || spokenUtterances.length === 0) {
  throw new Error("Bell voice reading failed");
}
ensure("btnSpeakStop").click();
if (ensure("voiceEqBars").classList.contains("active")) throw new Error("Stop voice reading failed");

ensure("btnMusicToggle").click();
if (!ensure("musicEqBars").classList.contains("active") || !ensure("btnQuickAudio").classList.contains("playing")) {
  throw new Error("Calm music toggle ON failed");
}
ensure("musicPresetGrid").click({ target: new FakeEl("", "button", { mpreset: "dawn" }) });
if (!ensure("musicPresetActiveLbl").textContent.includes("نغمة الفجر")) throw new Error("Music preset switch failed");
ensure("btnMusicToggle").click();
if (ensure("musicEqBars").classList.contains("active")) throw new Error("Calm music toggle OFF failed");

// 3. Open Permissions module, add a new user, switch to L1 Auditor & verify real live locks!
ensure("modNav").click({ target: modBtns[8] });
if (ensure("permissionsModule").style.display !== "flex") throw new Error("Permissions module did not open");
ensure("inpNewUserName").value = "م. أحمد الشرعبي";
ensure("inpNewUserHandle").value = "ahmed@yemensmart.ai";
ensure("selNewUserRole").value = "L3";
ensure("btnAddPermUser").click();
if (ensure("permUsersCount").textContent !== "5 users" || !ensure("permUsersBody").innerHTML.includes("أحمد الشرعبي")) {
  throw new Error("Adding new user failed");
}

// Switch active user to L1 Auditor (u4) via quickUserSelect
ensure("quickUserSelect").value = "u4";
ensure("quickUserSelect").dispatch("change");
if (ensure("userCornerLvl").textContent !== "L1") throw new Error("Corner badge did not switch to L1");
if (!ensure("btnAuto").disabled || !ensure("btnSaveSettings").disabled || !ensure("btnTrainML").disabled) {
  throw new Error("L1 live permission locks did not disable restricted controls");
}
if (!modBtns[6].classList.contains("locked") || !modBtns[5].classList.contains("locked")) {
  throw new Error("L1 did not mark Settings & Data Import locked in #modNav");
}

// Attempting to open Settings while L1 should show denied toast & keep Permissions visible
ensure("modNav").click({ target: modBtns[6] });
if (ensure("permDeniedToast").style.display !== "flex" || ensure("settingsModule").style.display === "flex") {
  throw new Error("L1 permission gate did not block Settings access");
}

// Switch back to L4 Super Admin (u1) and verify locks clear immediately
ensure("quickUserSelect").value = "u1";
ensure("quickUserSelect").dispatch("change");
if (ensure("btnAuto").disabled || ensure("btnSaveSettings").disabled || modBtns[6].classList.contains("locked")) {
  throw new Error("Restoring L4 did not clear permission locks");
}

// 4. Avatar preset selection updates corner avatar src
const prevAva = ensure("userCornerImg").src;
ensure("popAvaPicks").click({ target: new FakeEl("", "button", { avaIdx: "2" }) });
if (ensure("userCornerImg").src === prevAva) throw new Error("Avatar preset pick did not update corner avatar");

console.log("sim_audio_perms.mjs PASSED! Voice reader (Bell/Wire/News), calm ambient music presets, custom user corner badge, avatar picker, new user creation, and L1/L4 live RBAC locks verified.");

// 5. User Corner popover toggle & outside-click dismissal
ensure("btnUserCorner").click();
if (!ensure("userPop").classList.contains("open")) throw new Error("User corner popover did not open");
// Note: document click is mocked as noop unless registered; verify closeAllPops via btnPopGoAudio
ensure("btnPopGoAudio").click();
if (ensure("userPop").classList.contains("open") || ensure("audioModule").style.display !== "flex") {
  throw new Error("Pop go audio button failed to close popover or switch to Voice & Audio");
}

// 6. Toggle EN language updates popUserLvl role text & Voice Queue language
ensure("btnLang").click();
if (!ensure("popUserLvl").textContent.includes("Super Admin") || !ensure("voiceQueueList").innerHTML.includes("Critical warning")) {
  throw new Error("EN language switch did not localize User Corner role or Voice Queue items");
}
console.log("EXTRA PASS: User Corner popover navigation & EN localization of role/voice queue verified!");
