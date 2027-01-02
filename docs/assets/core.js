/* Shared by every page: small helpers, the light/dark switch, the dataset loader and the chip picker. */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const svgEl = (tag, attrs = {}) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
const day = t => String(t).slice(0, 10);
const size = b => b < 1e6 ? `${Math.max(1, Math.round(b / 1e3))} KB` : `${(b / 1e6).toFixed(1)} MB`;
const empty = v => v === "" || v === undefined || (typeof v === "number" && isNaN(v));
const cssVar = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/* ---------- light / dark ---------- */
(function () {
  const root = document.documentElement, btn = $("#theme");
  const label = () => { if (!btn) return; const dark = root.dataset.theme === "dark"; btn.textContent = dark ? "Light" : "Dark"; btn.setAttribute("aria-label", `Switch to ${dark ? "light" : "dark"} mode`); };
  if (btn) btn.onclick = () => {
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (e) { /* private mode: the choice lasts for this page only */ }
    label(); document.dispatchEvent(new Event("themechange"));
  };
  label();
  // on a phone, the last tab opens a sheet with the rest of the pages
  const menu = $("#menu"), more = $("#more");
  if (menu && more) {
    const set = open => { more.hidden = !open; menu.setAttribute("aria-expanded", open); menu.classList.toggle("on", open); };
    menu.onclick = e => { e.stopPropagation(); set(more.hidden); };
    more.onclick = () => set(false);                                   // a tap on a page, or anywhere outside the sheet, closes it
    document.addEventListener("keydown", e => { if (e.key === "Escape") set(false); });
  }
  // the app can be installed: the button appears only when this browser offers it
  const install = $("#install"); let offer = null;
  window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); offer = e; if (install) install.hidden = false; });
  window.addEventListener("appinstalled", () => { offer = null; if (install) install.hidden = true; });
  if (install) install.onclick = async () => { if (!offer) return; offer.prompt(); await offer.userChoice.catch(() => null); offer = null; install.hidden = true; };
  // the helper that lets the installed app open offline runs only on the public site, never on a developer's machine or in tests
  if ("serviceWorker" in navigator && /(^|\.)(sahillab\.com|github\.io)$/.test(location.hostname)) window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => null));
})();
const SITE = "https://sahillab.com/open-data-company/";
const DATA_AI_URL = "https://open-data-ai.netlify.app/api/data-ai";      // the assistant's service (ai/ in the repo). Empty string turns AI answers off.

/* Voice input for a text box. btn: the microphone button; note: where problems are explained; onFinal(text) runs when the visitor stops speaking. */
function voiceInput(btn, input, note, onFinal) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition, hint = input.placeholder;
  const tell = t => { if (note) { note.textContent = t || ""; note.hidden = !t; } };
  if (!SR) { btn.classList.add("off"); btn.title = "Voice input is not available in this browser"; btn.onclick = () => tell("Voice input works in Chrome, Edge and Safari. This browser does not offer it, so please type your question."); return; }
  let rec = null, live = false, heard = "";
  const WHY = { "not-allowed": "The microphone is blocked for this site. Allow it from the icon in the address bar, then click the microphone again.", "service-not-allowed": "The browser is not allowed to use voice recognition. Check its privacy settings.",
    "no-speech": "I did not hear anything. Click the microphone and speak.", "audio-capture": "No microphone was found on this device.", network: "Voice recognition needs an internet connection and did not get one." };
  const idle = () => { live = false; btn.classList.remove("live"); btn.setAttribute("aria-pressed", "false"); btn.title = "Ask by voice"; input.placeholder = hint; };
  btn.onclick = () => {
    if (live) { rec.stop(); return; }
    tell(""); heard = ""; rec = new SR(); rec.lang = navigator.language || "en-US"; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
    rec.onstart = () => { live = true; btn.classList.add("live"); btn.setAttribute("aria-pressed", "true"); btn.title = "Listening. Click to stop."; input.value = ""; input.placeholder = "Listening. Speak your question."; };
    rec.onresult = e => { let t = ""; for (let i = 0; i < e.results.length; i++) t += e.results[i][0].transcript; input.value = heard = t.trim(); };
    rec.onerror = e => { if (e.error !== "aborted") tell(WHY[e.error] || "Voice input stopped unexpectedly. Please try again or type your question."); };
    rec.onend = () => { idle(); if (heard) onFinal(heard); };
    try { rec.start(); } catch (e) { idle(); tell("Voice input could not start. Please try again."); }
  };
  idle();
}
const plural = (n, w) => `${n.toLocaleString("en-US")} ${w}${n === 1 ? "" : "s"}`;
/* one entry of the change log as a sentence */
function changeLine(c) {
  if (c.new_dataset) return `new dataset with ${plural(c.rows, "row")}`;
  if (c.note) return c.note;
  const bits = [];
  if (c.added) bits.push(`${plural(c.added, "row")} added`);
  if (c.removed) bits.push(`${plural(c.removed, "row")} dropped`);
  if (c.revised_cells) bits.push(`${plural(c.revised_cells, "value")} revised`);
  if (c.cols_added && c.cols_added.length) bits.push(`${plural(c.cols_added.length, "variable")} added`);
  if (c.cols_removed && c.cols_removed.length) bits.push(`${plural(c.cols_removed.length, "variable")} removed`);
  return bits.join(", ") || "rebuilt, same values";
}
const getJSON = u => fetch(u).then(r => { if (!r.ok) throw new Error(`${u}: ${r.status}`); return r.json(); });
/* numbers as a person would write them */
const fmtN = (v, d = 3) => { if (v === null || v === undefined || !isFinite(v)) return "–"; const a = Math.abs(v); return a >= 1e12 ? `${+(v / 1e12).toPrecision(3)} trillion` : a >= 1e9 ? `${+(v / 1e9).toPrecision(3)} billion` : a >= 1e6 ? `${+(v / 1e6).toPrecision(3)} million` : a >= 10000 ? Math.round(v).toLocaleString("en-US") : a >= 100 ? String(+v.toFixed(1)).replace(/\B(?=(\d{3})+(?!\d))/g, ",") : String(+v.toPrecision(d)); };
const timeAgo = ms => { const m = Math.max(0, Math.round((Date.now() - ms) / 60000)); return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`; };
/* next run of a daily "minute hour * * *" schedule, in UTC */
const nextRun = (cron, from = Date.now()) => { const [mi, h] = String(cron || "23 5 * * *").split(" ").map(Number), d = new Date(from); const t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), h, mi); return t > from ? t : t + 864e5; };

/* ---------- datasets ---------- */
function splitLine(line) {
  if (line.indexOf('"') < 0) return line.split(",");
  const out = []; let cur = "", q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (q) { if (ch === '"') { if (line[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += ch; }
    else if (ch === '"') q = true; else if (ch === ",") { out.push(cur); cur = ""; } else cur += ch;
  }
  out.push(cur); return out;
}
const dataCache = {};
/* Loads one dataset's CSV into typed columns: { n, c: { column: values }, type: { column: "num" | "str" } } */
function load(ds) {
  return dataCache[ds.id] || (dataCache[ds.id] = (async () => {
    const text = await (await fetch(ds.file)).text();
    const lines = text.split("\n"); if (!lines[lines.length - 1].trim()) lines.pop();
    const head = splitLine(lines[0].replace(/\r$/, "")), n = lines.length - 1;
    const type = {}; ds.columns.forEach(c => type[c.name] = c.type);
    ds.keys.forEach(k => type[k] = k === ds.time.col && ds.time.type === "year" ? "num" : "str");
    if (ds.entity) type[ds.entity.label_col] = "str";
    const want = head.map(h => type[h]), c = {};
    head.forEach((h, j) => { if (want[j]) c[h] = want[j] === "num" ? new Float64Array(n) : new Array(n); });
    for (let i = 0; i < n; i++) {
      const f = splitLine(lines[i + 1].replace(/\r$/, ""));
      for (let j = 0; j < head.length; j++) {
        if (want[j] === "num") c[head[j]][i] = f[j] === "" || f[j] === undefined ? NaN : +f[j];
        else if (want[j]) c[head[j]][i] = f[j] ?? "";
      }
    }
    return { n, c, type };
  })());
}

/* ---------- chip picker: a search box with a tick list; picks show as removable chips ----------
   o: { items: [{ value, label, sub, tip }], set, add, none, allText, clearText, max, onChange } */
const livePickers = new Map();
function picker(root, o) {
  livePickers.get(root.id)?.abort();
  const ac = new AbortController(), on = { signal: ac.signal }; livePickers.set(root.id, ac);
  root.innerHTML = `<div class="chips"></div><div class="combo"><input type="search" role="combobox" aria-expanded="false" aria-autocomplete="list" autocomplete="off" placeholder="${esc(o.add)}" aria-label="${esc(o.add)}"><div class="menu" role="listbox" hidden></div></div>
    <div class="pacts">${o.allText ? `<button type="button" class="link" data-a="all">${esc(o.allText)}</button>` : ""}${o.clearText ? `<button type="button" class="link" data-a="none">${esc(o.clearText)}</button>` : ""}</div>`;
  const chips = $(".chips", root), input = $("input", root), menu = $(".menu", root), by = new Map(o.items.map(i => [i.value, i]));
  o.items.forEach(i => i.q = (i.label + " " + i.value + " " + (i.sub || "")).toLowerCase());
  let act = -1, list = [], showAll = false;
  const matches = () => { const q = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean); return o.items.filter(i => q.every(w => i.q.includes(w))); };
  function drawChips() {
    const sel = [...o.set].filter(v => by.has(v));
    if (!sel.length) { chips.innerHTML = `<span class="chip ghost">${esc(o.none)}</span>`; return; }
    const lim = showAll ? sel.length : 10;
    chips.innerHTML = sel.slice(0, lim).map(v => `<span class="chip">${esc(by.get(v).label)}<button type="button" data-v="${esc(v)}" aria-label="Remove ${esc(by.get(v).label)}">×</button></span>`).join("") +
      (sel.length > lim ? `<button type="button" class="chip more" data-more="1">and ${sel.length - lim} more</button>` : "");
  }
  function drawMenu() {
    const top = menu.scrollTop; list = matches().slice(0, 400);
    menu.innerHTML = list.map((i, k) => `<div class="opt${k === act ? " act" : ""}" role="option" aria-selected="${o.set.has(i.value)}" data-v="${esc(i.value)}" title="${esc(i.tip || "")}"><span class="box"></span><span>${esc(i.label)}${i.sub ? ` <small>${esc(i.sub)}</small>` : ""}</span></div>`).join("") ||
      `<div class="opt none">Nothing matches. Try a shorter word.</div>`;
    menu.scrollTop = top;
  }
  const open = () => { if (menu.hidden) { menu.hidden = false; input.setAttribute("aria-expanded", "true"); act = -1; drawMenu(); } };
  const close = () => { menu.hidden = true; input.setAttribute("aria-expanded", "false"); };
  const toggle = v => {
    if (o.set.has(v)) o.set.delete(v);
    else { if (o.max === 1) o.set.clear(); else if (o.max && o.set.size >= o.max) return; o.set.add(v); }
    drawChips(); drawMenu(); o.onChange();
    if (o.max === 1 && o.set.has(v)) { input.value = ""; close(); input.blur(); }
  };
  input.addEventListener("focus", open, on);
  input.addEventListener("input", () => { act = -1; open(); menu.scrollTop = 0; drawMenu(); }, on);
  input.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { open(); act = Math.max(0, Math.min(list.length - 1, act + (e.key === "ArrowDown" ? 1 : -1))); drawMenu(); $(".opt.act", menu)?.scrollIntoView({ block: "nearest" }); e.preventDefault(); }
    else if (e.key === "Enter") { const it = list[act < 0 ? 0 : act]; if (it && !menu.hidden) { toggle(it.value); if (input.value) { input.value = ""; act = -1; if (!menu.hidden) drawMenu(); } } e.preventDefault(); }
    else if (e.key === "Escape") { close(); input.blur(); }
    else if (e.key === "Backspace" && !input.value && o.set.size) { const last = [...o.set].filter(v => by.has(v)).pop(); if (last !== undefined) toggle(last); }
  }, on);
  menu.addEventListener("mousedown", e => e.preventDefault(), on);       // keep focus in the box while ticking
  menu.addEventListener("click", e => { const op = e.target.closest(".opt[data-v]"); if (op) toggle(op.dataset.v); }, on);
  root.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.v !== undefined) { o.set.delete(b.dataset.v); }
    else if (b.dataset.more) { showAll = true; drawChips(); return; }
    else if (b.dataset.a === "all") matches().forEach(i => o.set.add(i.value));
    else if (b.dataset.a === "none") { o.set.clear(); showAll = false; }
    else return;
    drawChips(); if (!menu.hidden) drawMenu(); o.onChange();
  }, on);
  document.addEventListener("mousedown", e => { if (!root.contains(e.target)) close(); }, on);
  input.addEventListener("blur", () => setTimeout(() => { if (!root.contains(document.activeElement)) close(); }, 0), on);
  drawChips();
  return { redraw: () => { drawChips(); if (!menu.hidden) drawMenu(); } };
}

/* ---------- search everything: one box for pages, datasets, variables and questions ----------
   Opened from the Search button in the side bar (the top bar on a phone), or with "/" or Ctrl/Cmd + K from any page.
   It reads data/datasets.json once, when first opened, and searches it in the browser. */
(function () {
  const btn = $("#find"); if (!btn) return;
  const PAGES = [["Data AI", "Ask anything about the data, by typing or voice", "ask.html", "ask ai chat question"], ["Datasets", "Every dataset, with search, topics and downloads", "datasets.html", "list catalog download"],
    ["Explorer", "Pick variables, places and years; download the table", "explore.html", "filter shape merge download"], ["Countries", "One page for every country, with its figures and place in the world", "countries.html", "country nation profile"], ["Researcher mode", "Test a hypothesis with the right method", "research.html", "test hypothesis regression"],
    ["Data AI Studio", "Chat with your own table or PDF (a sister site)", "https://studio.sahillab.com/", "upload file pdf csv excel analyse chat your data"], ["Updates", "When each dataset last changed, and what changed", "updates.html", "fresh changed log"],
    ["Daily brief", "What the data agent noticed today", "brief.html", "news brief today"], ["Guide", "How to use each part of the site", "guide.html", "help how"], ["Sources", "Every open source tracked", "catalog.html", "catalog sources"]];
  let M = null, P = [], dlg = null, input, list, items = [], act = 0;
  const norm = s => String(s).toLowerCase();
  async function data() { if (M) return M; const [m, p] = await Promise.all([getJSON("data/datasets.json").catch(() => ({})), getJSON("data/country-pages.json").catch(() => ({}))]); P = Object.entries(p); M = m.datasets || []; return M; }
  function build() {
    dlg = el("div", "palette"); dlg.hidden = true; dlg.setAttribute("role", "dialog"); dlg.setAttribute("aria-modal", "true"); dlg.setAttribute("aria-label", "Search the site");
    const box = el("div", "pal-in"), bar = el("div", "pal-bar"); input = el("input"); input.type = "search"; input.placeholder = "Search datasets, variables and pages, or ask a question"; input.setAttribute("aria-label", "Search"); input.autocomplete = "off";
    input.setAttribute("role", "combobox"); input.setAttribute("aria-controls", "pal-list"); input.setAttribute("aria-expanded", "true");
    const close = el("button", "pal-x", "Esc"); close.type = "button"; close.onclick = hide; bar.append(input, close);
    list = el("ul", "pal-list"); list.id = "pal-list"; list.setAttribute("role", "listbox");
    box.append(bar, list, el("p", "pal-foot", "↑ ↓ to move, Enter to open, Esc to close")); dlg.append(box); document.body.append(dlg);
    dlg.addEventListener("mousedown", e => { if (e.target === dlg) hide(); });
    input.addEventListener("input", draw);
    input.addEventListener("keydown", e => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); act = (act + (e.key === "ArrowDown" ? 1 : -1) + items.length) % Math.max(1, items.length); mark(); }
      else if (e.key === "Enter") { e.preventDefault(); const it = items[act]; if (it) location.href = it.href; }
      else if (e.key === "Escape") hide();
    });
  }
  function score(words, text) { let s = 0; for (const w of words) { const i = text.indexOf(w); if (i < 0) return 0; s += i === 0 || text[i - 1] === " " ? 3 : 1; } return s; }
  function draw() {
    const raw = input.value.trim(), words = norm(raw).split(/\s+/).filter(Boolean), out = [];
    if (raw) out.push({ kind: "Ask", title: `Ask Data AI: “${raw}”`, sub: "Get the answer with its year and source", href: "ask.html?q=" + encodeURIComponent(raw), c: 1 });
    const pages = PAGES.map(([t, s, h, k]) => ({ kind: "Page", title: t, sub: s, href: h, sc: words.length ? score(words, norm(t + " " + s + " " + k)) : 1 })).filter(x => x.sc);
    const ds = (M || []).map(d => ({ kind: d.region === "US" ? "Dataset, US" : "Dataset", title: d.title, sub: `${d.domain}, ${d.columns.length} variables, ${String(d.time.min).slice(0, 4)}–${String(d.time.max).slice(0, 4)}`, href: `explore.html#d=${encodeURIComponent(d.id)}`, sc: words.length ? score(words, norm(d.title + " " + d.description + " " + d.domain + " " + d.source)) * 2 + (score(words, norm(d.title)) ? 3 : 0) : 0 })).filter(x => x.sc).sort((a, b) => b.sc - a.sc || a.title.length - b.title.length);
    const vars = []; if (words.length) for (const d of M || []) for (const c of d.columns) { const sc = score(words, norm(c.title + " " + c.name + " " + (c.unit || ""))); if (sc) vars.push({ kind: "Variable", title: c.title, sub: d.title + (c.unit ? `, ${c.unit}` : ""), href: `explore.html#d=${encodeURIComponent(d.id)}&v=${encodeURIComponent(c.name)}`, sc: sc + (norm(c.title).startsWith(words[0]) ? 2 : 0) }); }
    vars.sort((a, b) => b.sc - a.sc);
    const lands = words.length ? P.map(([code, [n, s, wb]]) => ({ kind: "Country", title: n, sub: "Key figures, charts and place in the world", href: `country/${s}.html`, sc: score(words, norm(`${n} ${wb} ${code}`)) + (norm(n).startsWith(words[0]) ? 3 : 0) })).filter(x => x.sc && x.sc >= 3).sort((a, b) => b.sc - a.sc || a.title.length - b.title.length).slice(0, 3) : [];
    if (!words.length) out.push(...pages.slice(0, 6));
    else { out.push(...lands, ...ds.slice(0, 5), ...vars.slice(0, 6), ...pages.slice(0, 3)); if (ds.length > 5 || vars.length > 6) out.push({ kind: "More", title: `See every match on the Datasets page`, sub: `${ds.length} datasets, ${vars.length} variables`, href: "datasets.html?q=" + encodeURIComponent(raw) }); }
    items = out; act = raw && out.length > 1 && /^(Dataset|Country)/.test(out[1].kind) ? 1 : 0;
    list.replaceChildren(...out.map((it, i) => { const li = el("li"), a = el("a"); a.href = it.href; a.id = "pal-" + i; a.setAttribute("role", "option"); a.dataset.k = it.kind.split(",")[0].toLowerCase();
      a.append(el("span", "pal-k", it.kind), el("b", "", it.title), el("small", "", it.sub)); li.append(a); a.onmousemove = () => { if (act !== i) { act = i; mark(); } }; return li; }));
    if (words.length && out.length === 1) list.append(el("li", "pal-none", "No dataset or variable matches. Ask Data AI above, or try another word."));
    mark();
  }
  function mark() { $$("a", list).forEach((a, i) => a.classList.toggle("act", i === act)); const a = $("#pal-" + act); if (a) { input.setAttribute("aria-activedescendant", a.id); a.scrollIntoView({ block: "nearest" }); } }
  async function show() { if (!dlg) build(); dlg.hidden = false; document.documentElement.classList.add("pal-open"); input.value = ""; draw(); input.focus(); await data(); if (!dlg.hidden) draw(); }
  function hide() { if (!dlg) return; dlg.hidden = true; document.documentElement.classList.remove("pal-open"); btn.focus({ preventScroll: true }); }
  btn.onclick = show;
  document.addEventListener("keydown", e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) { e.preventDefault(); dlg && !dlg.hidden ? hide() : show(); }
    else if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); show(); }
  });
})();

/* ---------- Ask Data AI, from any page ----------
   A button in the corner of every page (not Data AI itself) opens a small composer. The question opens Data AI with it,
   where the answer, its chart and the saved chat live. On a dataset or a variable the suggestions are about that data. */
(function () {
  const here = (location.pathname.split("/").pop() || "index.html");
  if (here === "ask.html" || !document.querySelector("header.top")) return;   // those pages are the chat already
  const ask = q => "ask.html?q=" + encodeURIComponent(q);
  const btn = el("button", "aidock-btn"); btn.type = "button"; btn.setAttribute("aria-expanded", "false"); btn.setAttribute("aria-controls", "aidock");
  btn.append(el("span", "ai-mark", "AI"), el("span", "lbl", "Ask Data AI")); btn.setAttribute("aria-label", "Ask Data AI");
  let box = null, ta, sugg, ctx;
  const PAGE = {
    "index.html": ["Which countries emit the most CO2 per person?", "How has world life expectancy changed since 1960?", "Top 10 countries by solar power"],
    "datasets.html": ["Which dataset has data on air pollution?", "What data is there about India?", "Which datasets changed this week?"],
    "explore.html": ["Which country has the highest GDP per person?", "Chart world population since 1950"],
    "research.html": ["Is GDP per person related to life expectancy?", "Did CO2 per person fall in Europe since 2000?"],
    "updates.html": ["What changed in the data this week?", "How fresh is the earthquake data?"],
    "brief.html": ["Explain today's biggest change in the data", "What is new in energy data?"],
  };
  async function context() {                                         // what this page is showing, for better suggestions
    const h = new URLSearchParams(location.hash.slice(1)), id = h.get("d") || (here === "datasets.html" && location.hash.length > 1 ? decodeURIComponent(location.hash.slice(1)) : "");
    if (!id) return null;
    try { const M = (await getJSON("data/datasets.json")).datasets || [], d = M.find(x => x.id === id); if (!d) return null;
      const v = h.get("v"), plain = d.columns.filter(x => !/^(population|gdp)$/i.test(x.name)), c = (v && d.columns.find(x => x.name === v)) || plain[0] || d.columns[0], what = c ? c.title : d.title, where = d.region === "US" ? "which state" : "which country";
      return { label: d.title, prompts: [`What does "${d.title}" show?`, c ? `${where[0].toUpperCase() + where.slice(1)} has the highest ${what.charAt(0).toLowerCase() + what.slice(1)}?` : null, c ? `How has ${what.charAt(0).toLowerCase() + what.slice(1)} changed over time?` : null].filter(Boolean) }; }
    catch (e) { return null; }
  }
  function build() {
    box = el("div", "aidock"); box.id = "aidock"; box.hidden = true; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Ask Data AI");
    const head = el("div", "aidock-head"), x = el("button", "", "×"); x.type = "button"; x.setAttribute("aria-label", "Close"); x.onclick = hide;
    head.append(el("span", "ai-mark", "AI"), el("b", "", "Ask Data AI"), x);
    ctx = el("p", "ctx", "Answers with the number, its year, its source and a chart.");
    const f = el("form"); ta = el("textarea"); ta.rows = 1; ta.maxLength = 1100; ta.placeholder = "Ask anything about the data"; ta.setAttribute("aria-label", "Your question");
    const mic = el("button", "mic"); mic.type = "button"; mic.setAttribute("aria-label", "Ask by voice"); mic.setAttribute("aria-pressed", "false");
    mic.innerHTML = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M8.5 21h7" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
    const go = el("button", "btn solid", "Ask"); go.type = "submit"; f.append(ta, mic, go);
    const note = el("p", "voice-note"); note.hidden = true; note.setAttribute("role", "alert");
    sugg = el("div", "sugg"); const foot = el("p", "foot"); foot.append("Opens in ", Object.assign(el("a", "", "Data AI"), { href: "ask.html" }), ", where your chats are kept on this device.");
    box.append(head, ctx, f, note, sugg, foot); document.body.append(box);
    f.onsubmit = e => { e.preventDefault(); const q = ta.value.trim(); if (q) location.href = ask(q); };
    ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); f.requestSubmit(); } else if (e.key === "Escape") hide(); });
    ta.addEventListener("input", () => { ta.style.height = "auto"; ta.style.height = Math.min(140, ta.scrollHeight + 2) + "px"; });
    if (typeof voiceInput === "function") voiceInput(mic, ta, note, t => { location.href = ask(t); });
    document.addEventListener("mousedown", e => { if (!box.hidden && !box.contains(e.target) && !btn.contains(e.target)) hide(); });
  }
  function fill(list) { sugg.replaceChildren(...list.slice(0, 3).map(q => { const a = el("a", "", q); a.href = ask(q); return a; })); }
  async function show() {
    if (!box) build(); box.hidden = false; btn.setAttribute("aria-expanded", "true"); ta.focus();
    fill(PAGE[here] || PAGE["index.html"]);
    const c = await context(); if (c && !box.hidden) { ctx.textContent = `About ${c.label}, or anything else.`; fill(c.prompts); }
  }
  function hide() { if (!box || box.hidden) return; box.hidden = true; btn.setAttribute("aria-expanded", "false"); btn.focus({ preventScroll: true }); }
  btn.onclick = () => (box && !box.hidden ? hide() : show());
  document.body.append(btn);
  const hero = here === "index.html" && $("#askform");                 // on the home page the big box already asks: show the button once it scrolls away
  if (hero && "IntersectionObserver" in window) { btn.hidden = true; new IntersectionObserver(([e]) => { btn.hidden = e.isIntersecting; if (e.isIntersecting) hide(); }).observe(hero); }
})();

/* ---------- how things move (its own file, the same on every Sahil Lab site) ---------- */
(function () { const s = document.createElement("script"); s.src = "assets/lab-motion.js?v=1"; s.defer = true; document.head.append(s); })();
