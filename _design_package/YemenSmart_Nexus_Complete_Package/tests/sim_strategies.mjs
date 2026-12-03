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
  click() { this.dispatchEvent({ type: "click", target: this, stopPropagation() {} }); }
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

// 1. Module switching: Trading -> Strategies -> Placeholder -> Desks jump back to Trading
assert(byId.strategiesModule.style.display === "none", "Strategies hidden initially");
const btnStratMod = queryAll(byId.modNav, "button[data-mod='Strategies']")[0];
btnStratMod.click();
assert(byId.strategiesModule.style.display === "flex", "Strategies visible after modNav click");
assert(byId.tradingModule.style.display === "none", "Trading hidden when Strategies active");
assert(btnStratMod.classList.contains("active"), "Strategies button active");

// 2. Verify KPIs, filter counts, #1 expanded default, Research History 15 runs
assert(byId.stKpiTotal.textContent === "886", "TOTAL STRATEGIES == 886");
assert(byId.stKpiActive.textContent === "0", "ACTIVE == 0");
assert(byId.stKpiInv.textContent === "830", "INVESTIGATING == 830");
assert(byId.stKpiBestPf.textContent === "1.66", "BEST P.FACTOR == 1.66");
assert(byId.stKpiRuns.textContent === "15", "RESEARCH RUNS == 15");

assert(byId.sfAllBtn.textContent === "الكل (886)", "الكل (886)");
assert(byId.sfInvBtn.textContent === "قيد الفحص (830)", "قيد الفحص (830)");
assert(byId.sfRejBtn.textContent === "المرفوضة (55)", "المرفوضة (55)");
assert(byId.stratRangeInfo.textContent === "عرض 1–50 من 886", "Initial page 1-50 of 886");
assert(byId.stratList.innerHTML.includes("PAUSED") && byId.stratList.innerHTML.includes("RSI(14) &gt; 50") === false && byId.stratList.innerHTML.includes("RSI(14) > 50"), "#1 PAUSED expanded by default with exact entry logic");
assert(byId.stratList.innerHTML.includes("win_rate 0.44 < 0.52") && byId.stratList.innerHTML.includes("net_pnl 0.0% < 5.0%"), "#1 exact promotion reasons");
assert(byId.stratHistoryList.innerHTML.includes("2026/11/26 11:57:31 م") && byId.stratHistoryList.innerHTML.includes("86469ms"), "Research History rendered 15 runs");

// 3. Filter Rejected (55) and verify ALL 55 rejected IDs are present when page size = 1000
byId.stratPageSize.value = "1000";
byId.stratPageSize.dispatchEvent({ type: "change", target: byId.stratPageSize });
assert(byId.stratRangeInfo.textContent === "عرض 1–886 من 886", "Show all 886 renders all 886 strategies");
assert(byId.stratList.innerHTML.includes("#886") && byId.stratList.innerHTML.includes("RSI Divergence with ATR Confirmation"), "Last row #886 rendered");

byId.sfRejBtn.click();
assert(byId.stratRangeInfo.textContent === "عرض 1–55 من 55", "Rejected filter shows exact 55 strategies");
assert(byId.stratList.innerHTML.includes("#370") && byId.stratList.innerHTML.includes("#185") && !byId.stratList.innerHTML.includes("INVESTIGATING"), "Rejected filter isolates all 55 rejected rows");

// 4. Filter Investigating (830)
byId.sfInvBtn.click();
assert(byId.stratRangeInfo.textContent === "عرض 1–830 من 830", "Investigating filter shows exact 830 strategies");

// 5. Reset to All, test Search + Pair filter + Sort
byId.sfAllBtn.click();
byId.stratPairFilter.value = "EURUSD";
byId.stratPairFilter.dispatchEvent({ type: "change", target: byId.stratPairFilter });
assert(byId.stratList.innerHTML.includes("S/R Bounce + Volume Confluence") && !byId.stratRangeInfo.textContent.endsWith("من 886"), "Pair filter EURUSD subsets correctly");
byId.stratPairFilter.value = "ALL";
byId.stratPairFilter.dispatchEvent({ type: "change", target: byId.stratPairFilter });

byId.stratSearch.value = "#522";
byId.stratSearch.dispatchEvent({ type: "input", target: byId.stratSearch });
assert(byId.stratRangeInfo.textContent === "عرض 1–1 من 1" && byId.stratList.innerHTML.includes("Triple EMA Stack + AI Filter"), "Search #522 finds exact Triple EMA Stack + AI Filter");
byId.stratSearch.value = "";
byId.stratSearch.dispatchEvent({ type: "input", target: byId.stratSearch });

// Sort by Trades ↓
const btnTradesSort = queryAll(byId.stratSortTabs, "button[data-ssort='trades']")[0];
btnTradesSort.click();
assert(btnTradesSort.textContent === "Trades ↓", "Sort button updates to Trades ↓");

// 6. Expand/collapse card & toggle pause action on #1
const row2 = new MockEl("div", { "data-toggle-sid": "2" }, byId.stratList);
byId.stratList.dispatchEvent({ type: "click", target: row2 });
assert(byId.stratList.innerHTML.includes("Strategy #2 · REJECTED"), "Clicking row #2 expands Strategy #2 drawer");

const toggleBtn1 = new MockEl("button", { "data-sact": "toggle", "data-sid": "1" }, byId.stratList);
byId.stratList.dispatchEvent({ type: "click", target: toggleBtn1, stopPropagation(){} });
assert(byId.stKpiInv.textContent === "831", "Toggling PAUSED #1 moves it to INVESTIGATING (831)");
byId.stratList.dispatchEvent({ type: "click", target: toggleBtn1, stopPropagation(){} });
assert(byId.stKpiInv.textContent === "830", "Toggling #1 again restores PAUSED (830 investigating)");

// 7. Run Research Cycle & Refresh
byId.btnStratRunCycle.click();
assert(byId.stKpiRuns.textContent === "16", "Run Research Cycle increments runs 15 -> 16");
assert(byId.stratRunsBadge.textContent === "16 دورات", "Runs badge updates to 16 runs");
assert(byId.stratHistoryList.innerHTML.includes("12:03:05 ص"), "New cycle appears at top of Research History");

// 8. Language toggle EN <-> AR while in Strategies + Desks jump back to Trading
byId.btnLang.click();
assert(byId.root.dir === "ltr" && byId.root.lang === "en", "EN toggle sets LTR");
byId.btnLang.click();
assert(byId.root.dir === "rtl" && byId.root.lang === "ar", "AR toggle restores RTL");

const deskJournal = queryAll(byId.desksPop, "button[data-tab='Journal']")[0];
deskJournal.click();
assert(byId.tradingModule.style.display === "block" && byId.strategiesModule.style.display === "none", "Clicking Desk from Strategies switches back to Trading");
assert(byId.viewJournal.classList.contains("active"), "Desk jump activates Journal view");

// 9. Placeholder module & shortcut 0 -> Strategies
queryAll(byId.modNav, "button[data-mod='Models']")[0].click();
assert(byId.modelsModule.style.display === "flex" && !byId.placeholderModule, "Models module opens and placeholderModule is removed");
assert(queryAll(byId.modNav, "button[data-mod='Roadmap']").length === 0, "Unsent Roadmap button removed");
assert(queryAll(byId.modNav, "button[data-mod='Capabilities']").length === 0, "Unsent Capabilities button removed");
(docListeners.keydown || []).forEach(fn => fn({ key: "0", target: { tagName: "BODY" } }));
assert(byId.strategiesModule.style.display === "flex", "Shortcut 0 returns to Strategies");

console.log("PASS: Full Strategies module simulation (886 rows, 55 rejected, 830 investigating, #1 paused, search/sort/filter/expand/cycle/history/i18n/module-switching) verified!");

// 10. Pagination Next/Prev, Retest action, Research History row accordion
byId.stratPageSize.value = "50";
byId.stratPageSize.dispatchEvent({ type: "change", target: byId.stratPageSize });
assert(byId.stratPageInfo.textContent === "1 / 18", "Page info 1 / 18 at 50 per page");
byId.btnStratNext.click();
assert(byId.stratPageInfo.textContent === "2 / 18" && byId.stratRangeInfo.textContent === "عرض 51–100 من 886", "Next page advances to 51–100");
byId.btnStratPrev.click();
assert(byId.stratPageInfo.textContent === "1 / 18", "Prev page returns to 1 / 18");

const retestBtn1 = new MockEl("button", { "data-sact": "retest", "data-sid": "1" }, byId.stratList);
byId.stratList.dispatchEvent({ type: "click", target: retestBtn1, stopPropagation(){} });
assert(byId.stratCycleNotice.style.display === "inline-flex" && byId.stratCycleNotice.textContent.includes("Re-tested #1"), "Retest button triggers notice");

const rhRow0 = new MockEl("div", { class: "ed-rh-row", "data-ridx": "0" }, byId.stratHistoryList);
byId.stratHistoryList.dispatchEvent({ type: "click", target: rhRow0 });
assert(byId.stratHistoryList.innerHTML.includes('ed-rh-row open'), "Clicking Research History row expands audit log");
console.log("PASS: Pagination, retest notice, and Research History accordion verified!");
