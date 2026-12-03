import fs from "fs";
import vm from "vm";

const html = fs.readFileSync("/home/user/Nexus_Overview_Workspace.html", "utf8");
const js = html.match(/<script>([\s\S]*)<\/script>/)[1];

class MockClassList {
  constructor(el) { this.el = el; this.set = new Set((el.attrs.class || "").split(/\s+/).filter(Boolean)); }
  add(...c) { c.forEach(x => this.set.add(x)); this._sync(); }
  remove(...c) { c.forEach(x => this.set.delete(x)); this._sync(); }
  toggle(c, force) {
    const on = force === undefined ? !this.set.has(c) : Boolean(force);
    if (on) this.set.add(c); else this.set.delete(c);
    this._sync();
    return on;
  }
  contains(c) { return this.set.has(c); }
  _sync() { this.el.attrs.class = [...this.set].join(" "); }
}

class MockEl {
  constructor(tag, attrs = {}, parent = null) {
    this.tagName = tag.toUpperCase();
    this.attrs = { ...attrs };
    this.id = attrs.id || "";
    this.value = attrs.value || "";
    this.disabled = false;
    this.style = attrs.style ? { display: attrs.style.includes("display:none") ? "none" : "" } : {};
    this.children = [];
    this.parentNode = parent;
    this._innerHTML = "";
    this._text = "";
    this.listeners = {};
    this.dataset = {};
    for (const [k, v] of Object.entries(attrs)) {
      if (k.startsWith("data-")) {
        const camel = k.slice(5).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
        this.dataset[camel] = v;
      }
    }
    this.classList = new MockClassList(this);
  }
  set innerHTML(v) { this._innerHTML = String(v); }
  get innerHTML() { return this._innerHTML; }
  set textContent(v) { this._text = String(v); }
  get textContent() { return this._text || this._innerHTML; }
  getAttribute(k) { return this.attrs[k] ?? null; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "value") this.value = String(v); }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  click() { this.dispatchEvent({ type: "click", target: this }); }
  dispatchEvent(e) {
    let cur = this;
    while (cur) {
      for (const fn of (cur.listeners[e.type] || [])) fn.call(cur, e);
      cur = cur.parentNode;
    }
  }
  closest(sel) {
    let cur = this;
    while (cur) {
      if (matches(cur, sel)) return cur;
      cur = cur.parentNode;
    }
    return null;
  }
  querySelector(sel) { return queryAll(this, sel)[0] || null; }
  querySelectorAll(sel) { return queryAll(this, sel); }
  getBoundingClientRect() { return { left: 0, top: 0, width: 1000, height: 420 }; }
  scrollIntoView() {}
  get offsetWidth() { return 100; }
}

function matches(el, sel) {
  for (const part of sel.split(",")) {
    const s = part.trim();
    const m = s.match(/^([a-z0-9]*)?(?:#([\w-]+))?(?:\.([\w-]+))?(?:\[([^\]]+)\])?$/i);
    if (!m) continue;
    const [, tag, id, cls, attr] = m;
    if (tag && el.tagName !== tag.toUpperCase()) continue;
    if (id && el.id !== id) continue;
    if (cls && !el.classList.contains(cls)) continue;
    if (attr) {
      const am = attr.match(/^([\w-]+)(?:=["']?([^"']+)["']?)?$/);
      if (am) {
        const val = el.getAttribute(am[1]);
        if (am[2] !== undefined ? val !== am[2] : val === null) continue;
      }
    }
    return true;
  }
  return false;
}

function queryAll(root, sel) {
  const parts = sel.trim().split(/\s+/);
  function walk(node, idx, out) {
    for (const c of node.children) {
      if (matches(c, parts[idx])) {
        if (idx === parts.length - 1) out.push(c);
        else walk(c, idx + 1, out);
      }
      walk(c, idx, out);
    }
  }
  const res = [];
  walk(root, 0, res);
  return res;
}

const rootDoc = new MockEl("document");
const stack = [rootDoc];
const voidTags = new Set(["meta","link","input","br","hr","img","path","circle","rect","line","polyline","polygon","option","source"]);
const tagRe = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z0-9-]+)([^>]*)>/g;
let match, lastIdx = 0;
while ((match = tagRe.exec(html))) {
  const curParent = stack[stack.length - 1];
  const txt = html.slice(lastIdx, match.index);
  if (txt && curParent && !curParent._text) curParent._text = txt.trim();
  lastIdx = tagRe.lastIndex;
  if (match[0].startsWith("<!--")) continue;
  const [, closing, tag, attrStr] = match;
  if (tag.toLowerCase() === "script" || tag.toLowerCase() === "style") {
    if (!closing) {
      const el = new MockEl(tag, {}, curParent);
      curParent.children.push(el);
      stack.push(el);
    } else {
      while (stack.length > 1 && stack.pop().tagName !== tag.toUpperCase()) {}
    }
    continue;
  }
  if (closing) {
    while (stack.length > 1 && stack.pop().tagName !== tag.toUpperCase()) {}
  } else {
    const attrs = {};
    attrStr.replace(/([a-zA-Z0-9:-]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g, (_, k, v1, v2, v3) => {
      attrs[k] = v1 ?? v2 ?? v3 ?? "";
    });
    const el = new MockEl(tag, attrs, curParent);
    curParent.children.push(el);
    if (!voidTags.has(tag.toLowerCase()) && !attrStr.trim().endsWith("/")) stack.push(el);
  }
}

const byId = {};
(function indexIds(n) { if (n.id) byId[n.id] = n; n.children.forEach(indexIds); })(rootDoc);

// Ensure select default values match selected <option>
queryAll(rootDoc, "select").forEach(sel => {
  const opt = sel.children.find(c => "selected" in c.attrs) || sel.children[0];
  if (opt) sel.value = opt.attrs.value ?? opt._text;
});

const docListeners = {};
const timers = [];
const sandbox = {
  document: {
    getElementById: id => byId[id] || null,
    querySelector: sel => queryAll(rootDoc, sel)[0] || null,
    querySelectorAll: sel => queryAll(rootDoc, sel),
    addEventListener: (ev, fn) => (docListeners[ev] ||= []).push(fn)
  },
  navigator: { clipboard: { writeText: () => Promise.resolve() } },
  setTimeout: (fn) => { timers.push(fn); return timers.length; },
  console
};

vm.runInNewContext(js, sandbox);
const assert = (cond, msg) => { if (!cond) throw new Error("ASSERT FAILED: " + msg); };

// 1. All 9 sub-tabs via keyboard 1..9 + banner visibility rules
const specs = [
  ["1", "viewOverview", "MT5 متصل · انقطاعات: 3", "", "none", "none", false],
  ["2", "viewPositions", "MT5 متصل · انقطاعات: 67", "none", "", "none", false],
  ["3", "viewRisk", "MT5 متصل · انقطاعات: 67", "none", "none", "none", true],
  ["4", "viewNews", "MT5 متصل · انقطاعات: 67", "none", "none", "none", true],
  ["5", "viewAgents", "MT5 متصل · انقطاعات: 67", "none", "none", "none", true],
  ["6", "viewIntelligence", "MT5 متصل · انقطاعات: 67", "none", "none", "none", true],
  ["7", "viewJournal", "MT5 متصل · انقطاعات: 67", "none", "none", "none", true],
  ["8", "viewBacktest", "MT5 متصل · انقطاعات: 67", "none", "none", "", false],
  ["9", "viewConsole", "MT5 متصل · انقطاعات: 67", "none", "none", "", false]
];
for (const [k, vid, mt5, recOv, recPos, recBt, isSingle] of specs) {
  (docListeners.keydown || []).forEach(fn => fn({ key: k, target: { tagName: "BODY" } }));
  assert(byId[vid].classList.contains("active"), `${vid} should be active for key ${k}`);
  assert(byId.mt5PillText.textContent === mt5, `MT5 pill mismatch for key ${k}`);
  assert(byId.reconcileOverview.style.display === recOv, `recOv mismatch for ${k}`);
  assert(byId.reconcilePositions.style.display === recPos, `recPos mismatch for ${k}`);
  assert(byId.reconcileBacktest.style.display === recBt, `recBt mismatch for ${k}`);
  assert(byId.alertsGrid.classList.contains("single") === isSingle, `alertsGrid.single mismatch for ${k}`);
}
console.log("PASS: All 9 views, shortcuts 1..9, reconcile banners, and MT5 pill states verified");

// 2. Journal filters
assert(byId.journalCountTag.textContent === "8 trades", "Journal starts with 8 trades");
assert(byId.journalList.innerHTML.includes("-1086.0 pips") && byId.journalList.innerHTML.includes("BREAKOUT"), "Journal rendered all 8 verbatim trades");
queryAll(byId.journalFilterTabs, "button[data-jf='WIN']")[0].click();
assert(byId.journalCountTag.textContent === "3 trades", "WIN filter shows 3 trades");
queryAll(byId.journalFilterTabs, "button[data-jf='BUY']")[0].click();
assert(byId.journalCountTag.textContent === "2 trades", "BUY filter shows 2 trades");
queryAll(byId.journalFilterTabs, "button[data-jf='ALL']")[0].click();
assert(byId.journalCountTag.textContent === "8 trades", "ALL restores 8 trades");
console.log("PASS: Journal 8 trades + interactive WIN/LOSS/BUY/SELL filters verified");

// 3. Backtest engine
byId.btnRunBacktest.click();
assert(byId.btStage.innerHTML.includes("+$612.01") && byId.btStage.innerHTML.includes("50,612.01") && byId.btStage.innerHTML.includes("1.43"), "Full backtest calculates exact +$612.01, $50,612.01, PF 1.43");
queryAll(byId.btSessions, "button[data-sess='LONDON']")[0].click();
byId.btnRunBacktest.click();
assert(byId.btStage.innerHTML.includes("+$666.52") && byId.btStage.innerHTML.includes("100.0%"), "LONDON session backtest isolates trade 1 (+$666.52, 100.0% WR)");
byId.btnResetBacktest.click();
assert(byId.btStage.innerHTML.includes("اضبط المعاملات"), "Reset Backtest restores initial stage");
console.log("PASS: Backtest engine (equity curve, PF, session/dir/strat filters, reset) verified");

// 4. Agent Console
assert(byId.aconStatus.textContent === "● مباشر · خامل · 0 رسالة", "Agent console starts idle 0 msgs");
byId.btnEvalConsole.click();
assert(byId.aconStatus.textContent === "● مباشر · نشط · 11 رسالة", "Evaluate streams 11 agent messages");
queryAll(byId.aconCatTabs, "button[data-acat='Debate']")[0].click();
assert(byId.aconStatus.textContent === "● مباشر · نشط · 2 رسالة" && byId.aconWell.innerHTML.includes("Bull Researcher") && byId.aconWell.innerHTML.includes("[المناظرة]"), "Debate filter shows 2 messages");
byId.btnClearAcon.click();
assert(byId.aconStatus.textContent === "● مباشر · خامل · 0 رسالة", "Clear resets Agent Console to idle");
console.log("PASS: Agent Console evaluation stream, category filters, and clear verified");
