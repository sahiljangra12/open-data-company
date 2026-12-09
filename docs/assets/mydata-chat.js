/* Chat with your file: the "Ask your file" window on the Your data page.

   A visitor opens a table (anything readers.js reads) or a document (PDF, Word .docx, text, Markdown, HTML) and asks about
   it in plain words, typed or spoken. The file never leaves the browser. Three brains can answer:

   - Built-in (always on, free, nothing sent): reads simple questions straight from the file. For a table: counts, totals,
     averages, highest and lowest, figures by group, top rows, correlations, trends and charts. For a document: the passages
     that best match the question, with their page numbers.
   - Hosted AI: the Claude model behind the Data AI service (ai/, mode "file"). The page sends a short brief of the file (its
     columns and their profile, or the document's outline) and the model asks for tools. The browser runs every tool on the
     file and sends back only what the tool returned: a grouped figure, a few rows, a test result, or the matching passages.
   - This device: the small open model of the chat app (brain-local.js, WebLLM on WebGPU). Nothing leaves the device.

   Needs core.js, stats.js, charts.js, readers.js and mydata.js (T, typeColumn, profile, sig, shown, groupKey, dateText). */
const AI = { local: null, memory: [], stop: null };                       // brain-local.js expects this object
const FileChat = (() => {
  const DOC_EXT = /\.(pdf|docx|md|markdown|html?|rtf|txt|text)$/i;
  const isDocument = f => !!f && DOC_EXT.test(f.name || "") && !/\.(txt|text)$/i.test(f.name || "");    // .txt is tried as a table first
  const S = { kind: null, doc: null, memory: [], busy: false, brain: "auto", can: null, turns: 0 };
  try { const b = localStorage.getItem("filechat-brain"); if (["auto", "builtin", "local"].includes(b)) S.brain = b; } catch (e) { /* storage blocked: keep the default */ }

  /* ================= reading documents ================= */
  const pause = () => new Promise(r => setTimeout(r, 0));
  async function readDocument(file, onStep) {
    const name = file.name || "document", ext = (name.match(/\.([a-z0-9]+)$/i) || [, ""])[1].toLowerCase();
    let pages = [], label = "page", format = "";
    if (ext === "pdf") {
      format = "PDF";
      const pdfjs = await import("../vendor/pdf.min.mjs");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL("vendor/pdf.worker.min.mjs", document.baseURI).href;
      const task = pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()), isEvalSupported: false }), pdf = await task.promise;
      for (let p = 1; p <= pdf.numPages; p++) {
        if (p % 10 === 1 && onStep) { onStep(`Reading page ${p} of ${pdf.numPages}.`); await pause(); }
        const page = await pdf.getPage(p), tc = await page.getTextContent(); let out = "", lastY = null;
        for (const it of tc.items) { if (!("str" in it)) continue; const y = it.transform ? it.transform[5] : null; if (lastY !== null && y !== null && Math.abs(y - lastY) > 2 && !out.endsWith("\n")) out += "\n"; else if (out && !/[\s-]$/.test(out) && it.str && !/^\s/.test(it.str)) out += " "; out += it.str; if (it.hasEOL) out += "\n"; lastY = y; }
        pages.push(out.replace(/[ \t]+/g, " ").replace(/ ?\n ?/g, "\n").trim()); page.cleanup();
      }
      try { await task.destroy(); } catch (e) { /* the worker is dropped either way */ }
      const chars = pages.reduce((a, t) => a + t.length, 0);
      if (pages.length && chars < Math.max(20, pages.length * 12)) throw new Error("This PDF holds pictures of pages rather than text (a scan), so there is no text to read. Run it through a text-recognition (OCR) tool first, then open the result here.");
    } else if (ext === "docx") {
      format = "Word document"; label = "part";
      if (typeof XLSX === "undefined") await new Promise((ok, no) => { const s = document.createElement("script"); s.src = "vendor/xlsx.full.min.js"; s.onload = ok; s.onerror = () => no(new Error("The Word reader could not be loaded. Check the connection and try again.")); document.head.append(s); });
      const zip = XLSX.CFB.read(new Uint8Array(await file.arrayBuffer()), { type: "array" }), at = zip.FullPaths.findIndex(n => /(^|\/)word\/document\.xml$/i.test(n)), entry = at >= 0 ? zip.FileIndex[at] : null;
      if (!entry) throw new Error("That Word file has no text part. Save it again from Word as .docx and try once more.");
      const xml = new DOMParser().parseFromString(new TextDecoder().decode(entry.content), "application/xml"), W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
      const paras = []; const walk = node => { for (const ch of node.children) { if (ch.localName === "p" && ch.namespaceURI === W) paras.push([...ch.getElementsByTagNameNS(W, "t")].map(t => t.textContent).join("")); else if (ch.localName === "tr" && ch.namespaceURI === W) paras.push([...ch.getElementsByTagNameNS(W, "tc")].map(c => [...c.getElementsByTagNameNS(W, "t")].map(t => t.textContent).join("")).join(" | ")); else walk(ch); } };
      walk(xml.documentElement); pages = split(paras.filter(p => p.trim()).join("\n"));
    } else {
      let text = await file.text();
      if (/^html?$/.test(ext)) { format = "Web page"; const d = new DOMParser().parseFromString(text, "text/html"); d.querySelectorAll("script,style,noscript,svg").forEach(n => n.remove()); d.querySelectorAll("p,div,li,h1,h2,h3,h4,h5,h6,tr,br,section,article").forEach(n => n.append("\n")); text = d.body ? d.body.textContent : ""; }
      else if (ext === "rtf") { format = "Rich text"; text = text.replace(/\\par[d]?/g, "\n").replace(/\{\\\*[^{}]*\}|\\[a-z]+-?\d* ?|[{}]/g, ""); }
      else format = /^(md|markdown)$/.test(ext) ? "Markdown" : "Text";
      label = "part"; pages = split(text.replace(/\r/g, "").replace(/\n{3,}/g, "\n\n").trim());
    }
    pages = pages.map(t => t.trim());
    const all = pages.join("\n"); if (!all.trim()) throw new Error("No text was found in that file.");
    const chunks = []; pages.forEach((t, i) => { let buf = ""; const flush = () => { if (buf.trim()) chunks.push({ page: i + 1, text: buf.trim() }); buf = ""; }; t.split(/\n(?=\s*\n)|\n(?=[A-Z0-9•\-–*#])/).forEach(par => { if (buf.length + par.length > 900 && buf.length > 200) flush(); buf += (buf ? "\n" : "") + par; while (buf.length > 1400) { const cut = buf.lastIndexOf(". ", 1100); const at = cut > 300 ? cut + 1 : 1100; chunks.push({ page: i + 1, text: buf.slice(0, at).trim() }); buf = buf.slice(at); } }); flush(); });
    const doc = { name, format, label, bytes: file.size || 0, pages, chunks, words: (all.match(/\S+/g) || []).length };
    index(doc); return doc;
  }
  function split(text) { const out = []; let at = 0; while (at < text.length) { let end = Math.min(text.length, at + 3000); if (end < text.length) { const nl = text.lastIndexOf("\n", end); if (nl > at + 1500) end = nl; } out.push(text.slice(at, end)); at = end; } return out.length ? out : [""]; }

  /* a small search engine: BM25 over the chunks, with plain stemming */
  const STOP = new Set("a an and are as at be by for from has have how i in is it its of on or that the this to was were what when where which who why will with does do did can could should would about into than then there their these those they them we you your our not no yes but if so also may any all each more most other some such only own same very just over under between per".split(" "));
  const stem = w => w.length > 4 ? w.replace(/(ies)$/, "y").replace(/(ing|ed|es|s)$/, "") : w;
  const words = t => (String(t).toLowerCase().normalize("NFKD").match(/[\p{L}\p{N}]+/gu) || []).filter(w => !STOP.has(w) && (w.length > 1 || /\d/.test(w))).map(stem);
  function index(doc) { const df = new Map(); let total = 0; doc.chunks.forEach(c => { c.w = words(c.text); total += c.w.length; c.tf = new Map(); c.w.forEach(w => c.tf.set(w, (c.tf.get(w) || 0) + 1)); c.tf.forEach((_, w) => df.set(w, (df.get(w) || 0) + 1)); }); doc.df = df; doc.avg = total / Math.max(1, doc.chunks.length); }
  function search(doc, query, n = 5) {
    const q = [...new Set(words(query))], N = doc.chunks.length; if (!q.length) return [];
    const phrase = String(query).toLowerCase().trim();
    const scored = doc.chunks.map((c, i) => { let s = 0; for (const w of q) { const f = c.tf.get(w); if (!f) continue; const idf = Math.log(1 + (N - doc.df.get(w) + 0.5) / (doc.df.get(w) + 0.5)); s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * c.w.length / doc.avg)); } if (phrase.length > 6 && c.text.toLowerCase().includes(phrase)) s *= 1.6; return { i, s }; }).filter(x => x.s > 0).sort((a, b) => b.s - a.s);
    return scored.slice(0, n).map(x => ({ page: doc.chunks[x.i].page, score: +x.s.toFixed(2), text: doc.chunks[x.i].text }));
  }

  /* ================= the table: what the tools can do ================= */
  const norm = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "");
  function col(name) { if (!name || !T) return null; return T.cols.find(c => c.name === name) || T.cols.find(c => c.name.toLowerCase() === String(name).toLowerCase()) || T.cols.find(c => norm(c.name) === norm(name)) || null; }
  const need = (name, what) => { const c = col(name); if (!c) throw new Error(`There is no column called "${name}". The columns are: ${T.cols.map(c => c.name).join(", ")}.`); if (what && !what.includes(c.kind)) throw new Error(`"${c.name}" holds ${c.kind === "num" ? "numbers" : c.kind === "date" ? "dates" : "text"}, which does not suit this.`); return c; };
  const val = (c, i) => (c.kind === "num" || c.kind === "date" ? (isNaN(c.v[i]) ? null : c.v[i]) : c.v[i]);
  const out = (c, i) => { const v = shown(c, i); return v === "" ? null : typeof v === "number" ? +(+v).toPrecision(8) : v; };
  function rowsWhere(where) {
    const conds = (Array.isArray(where) ? where : []).map(w => ({ c: need(w.column), op: w.op || "=", v: w.value }));
    const idx = []; for (let i = 0; i < T.n; i++) { let ok = true; for (const k of conds) if (!test(k, i)) { ok = false; break; } if (ok) idx.push(i); }
    return idx;
  }
  function test({ c, op, v }, i) {
    const x = val(c, i); if (x === null) return op === "!=" ;
    if (op === "in") return [].concat(v).some(y => test({ c, op: "=", v: y }, i));
    if (c.kind === "num" || c.kind === "date") {
      const y = c.kind === "date" ? (typeof v === "number" && v < 3000 ? Date.UTC(v, 0, 1) : Date.parse(String(v).length === 4 ? v + "-01-01" : v)) : Number(v);
      if (op === "contains") return String(shown(c, i)).includes(String(v));
      if (isNaN(y)) return false;
      return op === "=" ? (c.kind === "date" && String(v).length === 4 ? new Date(x).getUTCFullYear() === +v : x === y) : op === "!=" ? x !== y : op === ">" ? x > y : op === ">=" ? x >= y : op === "<" ? x < y : op === "<=" ? x <= y : false;
    }
    const a = String(x).toLowerCase(), b = String(v).toLowerCase();
    return op === "=" ? a === b : op === "!=" ? a !== b : op === "contains" ? a.includes(b) : op === ">" ? a > b : op === ">=" ? a >= b : op === "<" ? a < b : op === "<=" ? a <= b : false;
  }
  function statOf(stat, xs) {
    if (stat === "count") return xs.length; if (!xs.length) return null;
    if (stat === "distinct") return new Set(xs).size;
    const s = Float64Array.from(xs).sort();
    return stat === "sum" ? Stats.sum(s) : stat === "mean" ? Stats.mean(s) : stat === "median" ? Stats.median(s) : stat === "min" ? s[0] : stat === "max" ? s[s.length - 1] : stat === "sd" ? (s.length > 1 ? Stats.sd(s) : 0) : null;
  }
  const bucketOf = (ms, b) => { const s = new Date(ms).toISOString(); return b === "year" ? s.slice(0, 4) : b === "month" ? s.slice(0, 7) : s.slice(0, 10); };
  const round = v => (v === null || v === undefined || !isFinite(v) ? v : +(+v).toPrecision(6));
  function groupRows(idx, gname, bucket) {
    const g = need(gname), m = new Map(), isTime = g.kind === "date" || (g.kind === "num" && g.p.yearLike);
    for (const i of idx) { let k = g.kind === "date" ? (isNaN(g.v[i]) ? null : bucketOf(g.v[i], bucket || (g.p.max - g.p.min > 3 * 365 * 864e5 ? "year" : g.p.max - g.p.min > 90 * 864e5 ? "month" : "day"))) : groupKey(g, i); if (k === null) continue; let a = m.get(k); if (!a) m.set(k, a = []); a.push(i); }
    return { g, m, isTime };
  }
  function aggregate(a) {
    const stat = a.stat || "count", idx = rowsWhere(a.where), m = a.measure ? need(a.measure, stat === "distinct" || stat === "count" ? null : ["num", "date"]) : null;
    if (!m && stat !== "count") throw new Error(`"${stat}" needs a measure column.`);
    const vals = list => (m ? list.map(i => val(m, i)).filter(v => v !== null) : list);
    if (!a.group_by) return { stat, measure: m ? m.name : null, rows_matched: idx.length, value: round(statOf(stat, vals(idx))), ...(m && m.kind === "date" && ["min", "max", "median"].includes(stat) ? { as_date: dateText(statOf(stat, vals(idx))) } : {}) };
    const { g, m: groups, isTime } = groupRows(idx, a.group_by, a.time_bucket);
    let list = [...groups].map(([k, rows]) => ({ group: k, value: round(statOf(stat, vals(rows))), rows: rows.length })).filter(x => x.value !== null);
    if (isTime) list.sort((x, y) => (x.group < y.group ? -1 : 1)); else list.sort((x, y) => (a.order === "bottom" ? x.value - y.value : y.value - x.value));
    const n = Math.max(1, Math.min(isTime ? 60 : 40, a.n || (isTime ? 60 : 15))), total = list.length;
    if (isTime && total > n) { const step = total / n; list = Array.from({ length: n }, (_, i) => list[Math.floor(i * step)]).concat(list[total - 1]); } else list = list.slice(0, n);
    return { stat, measure: m ? m.name : null, group_by: g.name, rows_matched: idx.length, groups_total: total, groups: list };
  }
  function getRows(a) {
    let idx = rowsWhere(a.where); const matched = idx.length;
    if (a.sort_by) { const c = need(a.sort_by), dir = a.order === "bottom" ? 1 : -1; idx = idx.filter(i => val(c, i) !== null).sort((x, y) => { const p = val(c, x), q = val(c, y); return (p < q ? -1 : p > q ? 1 : 0) * dir; }); }
    const cs = a.columns && a.columns.length ? a.columns.map(n => need(n)) : T.cols.slice(0, 12), n = Math.max(1, Math.min(25, a.n || 10));
    return { rows_matched: matched, columns: cs.map(c => c.name), rows: idx.slice(0, n).map(i => Object.fromEntries([["row", i + 1], ...cs.map(c => [c.name, out(c, i)])])), ...(T.cols.length > cs.length && !(a.columns && a.columns.length) ? { note: `First 12 of ${T.cols.length} columns; name the columns wanted to see others.` } : {}) };
  }
  function colProfile(c) {
    const p = c.p, o = { name: c.name, type: { num: "number", date: "date", cat: "category", text: "text" }[c.kind], filled: c.n - c.missing, empty: c.missing };
    if (c.label) o.label = c.label;
    if (!p.n) return o;
    if (c.kind === "num") Object.assign(o, { min: round(p.min), q1: round(p.q1), median: round(p.median), mean: round(p.mean), q3: round(p.q3), max: round(p.max), sd: round(p.sd), distinct: p.unique, ...(p.yearLike ? { looks_like: "year" } : p.idLike ? { looks_like: "identifier" } : {}) });
    else if (c.kind === "date") Object.assign(o, { from: dateText(p.min), to: dateText(p.max), distinct: p.unique });
    else Object.assign(o, { distinct: p.unique, most_common: p.top.slice(0, 8).map(([k, n]) => [k.length > 60 ? k.slice(0, 59) + "…" : k, n]) });
    return o;
  }
  function pairs(a, b) { const xs = [], ys = [], rows = []; for (let i = 0; i < T.n; i++) { const x = val(a, i), y = val(b, i); if (x !== null && y !== null && isFinite(x) && isFinite(y)) { xs.push(x); ys.push(y); rows.push(i); } } return { xs, ys, rows }; }
  const pfix = p => (p < 0.0001 ? "< 0.0001" : +p.toPrecision(3));
  function runTest(a) {
    const t = a.test;
    if (t === "relationship") {
      const y = need(a.y, ["num"]), x = need(a.x, ["num"]), { xs, ys } = pairs(x, y); if (xs.length < 5) throw new Error("Fewer than five rows have both values.");
      const pr = Stats.pearson(xs, ys), sp = Stats.spearman(xs, ys), fit = Stats.ols(ys, [xs]);
      return { test: "Pearson and Spearman correlation, straight-line fit", rows_used: xs.length, pearson_r: round(pr.r), pearson_p: pfix(pr.p), r_95_range: [round(pr.lo), round(pr.hi)], spearman_rho: round(sp.rho), spearman_p: pfix(sp.p), slope: round(fit.coef[1].b), slope_meaning: `${y.name} changes by this much for each 1 more of ${x.name}`, intercept: round(fit.coef[0].b), r_squared: round(fit.r2) };
    }
    if (t === "compare_groups") {
      const y = need(a.y, ["num"]), { g, m } = groupRows([...Array(T.n).keys()], a.x), groups = [...m].map(([k, rows]) => ({ name: k, values: rows.map(i => val(y, i)).filter(v => v !== null) })).filter(x => x.values.length >= 2).sort((p, q) => Stats.median(Float64Array.from(q.values).sort()) - Stats.median(Float64Array.from(p.values).sort()));
      if (groups.length < 2) throw new Error(`"${g.name}" needs at least two groups with two or more values.`); if (groups.length > 30) throw new Error(`"${g.name}" has ${groups.length} groups, too many to compare at once.`);
      const summary = groups.slice(0, 12).map(x => ({ group: x.name, rows: x.values.length, mean: round(Stats.mean(x.values)), median: round(Stats.median(Float64Array.from(x.values).sort())) }));
      if (groups.length === 2) { const w = Stats.welch(groups[0].values, groups[1].values), mw = Stats.mannWhitney(groups[0].values, groups[1].values); return { test: "Welch t-test and Mann-Whitney U", groups: summary, difference_in_means: round(w.diff), diff_95_range: [round(w.lo), round(w.hi)], welch_p: pfix(w.p), cohens_d: round(w.cohenD), mann_whitney_p: pfix(mw.p), note: "Use the Mann-Whitney result when a group is small (under 30) or lopsided." }; }
      const an = Stats.anova(groups.map(x => x.values)), kw = Stats.kruskal(groups.map(x => x.values));
      return { test: "One-way ANOVA and Kruskal-Wallis", groups: summary, groups_total: groups.length, anova_F: round(an.F), anova_p: pfix(an.p), eta_squared: round(an.eta2), kruskal_H: round(kw.H), kruskal_p: pfix(kw.p) };
    }
    if (t === "trend") {
      const y = need(a.y, ["num"]), x = need(a.x, ["num", "date"]), { xs, ys } = pairs(x, y); if (xs.length < 5) throw new Error("Fewer than five rows have both values.");
      const ord = xs.map((v, i) => i).sort((p, q) => xs[p] - xs[q]), tx = ord.map(i => (x.kind === "date" ? xs[i] / (365.25 * 864e5) : xs[i])), ty = ord.map(i => ys[i]);
      const mk = Stats.mannKendall(ty), sen = Stats.senSlope(tx, ty);
      return { test: "Mann-Kendall trend test and Theil-Sen slope", rows_used: ty.length, direction: mk.p < 0.05 ? (mk.tau > 0 ? "rising" : "falling") : "no clear trend", kendall_tau: round(mk.tau), p: pfix(mk.p), slope_per: x.kind === "date" ? "year" : `1 of ${x.name}`, slope: round(sen.slope), slope_95_range: [round(sen.lo), round(sen.hi)], first: round(ty[0]), last: round(ty[ty.length - 1]) };
    }
    if (t === "crosstab") {
      const r = need(a.y), c = need(a.x), rk = new Map(), ck = new Map();
      for (let i = 0; i < T.n; i++) { const p = groupKey(r, i), q = groupKey(c, i); if (p === null || q === null) continue; rk.set(p, (rk.get(p) || 0) + 1); ck.set(q, (ck.get(q) || 0) + 1); }
      if (rk.size < 2 || ck.size < 2 || rk.size > 25 || ck.size > 25) throw new Error("Both columns need between 2 and 25 groups.");
      const R = [...rk.keys()], C = [...ck.keys()], tab = R.map(() => C.map(() => 0)); for (let i = 0; i < T.n; i++) { const p = groupKey(r, i), q = groupKey(c, i); if (p === null || q === null) continue; tab[R.indexOf(p)][C.indexOf(q)]++; }
      const chi = Stats.chiSquare(tab);
      return { test: "Chi-square test of independence", rows_used: chi.n, chi2: round(chi.chi2), df: chi.df, p: pfix(chi.p), cramers_v: round(chi.cramersV), small_expected_share: round(chi.smallShare), table_rows: R.slice(0, 8), table_columns: C.slice(0, 8), counts: tab.slice(0, 8).map(r => r.slice(0, 8)) };
    }
    if (t === "regression") {
      const y = need(a.y, ["num"]), xs = [].concat(a.xs || a.x || []).map(n => need(n, ["num"])); if (!xs.length) throw new Error("Name at least one x column.");
      const rows = []; for (let i = 0; i < T.n; i++) if (val(y, i) !== null && xs.every(c => val(c, i) !== null)) rows.push(i);
      if (rows.length < xs.length + 5) throw new Error("Too few complete rows for that model.");
      const fit = Stats.ols(rows.map(i => y.v[i]), xs.map(c => rows.map(i => c.v[i])));
      return { test: "Ordinary least squares", rows_used: rows.length, r_squared: round(fit.r2), adj_r_squared: round(fit.adjR2), coefficients: fit.coef.map((k, j) => ({ name: j ? xs[j - 1].name : "(intercept)", b: round(k.b), se: round(k.se), p: pfix(k.p), ci95: [round(k.lo), round(k.hi)] })) };
    }
    throw new Error("Unknown test.");
  }

  /* ================= charts drawn in the chat ================= */
  function figure(box, title, cap) { const v = el("figure", "viz"); v.append(el("h4", "", title)); const host = el("div", "fig"); v.append(host); if (cap) v.append(el("p", "cap", cap)); box.append(v); return host; }
  function showChart(a, box) {
    const kind = a.kind, where = rowsWhere(a.where), name = { mean: "Average", sum: "Total", median: "Middle value", count: "Rows", min: "Lowest", max: "Highest" };
    if (kind === "histogram") { const y = need(a.y, ["num"]), vs = where.map(i => val(y, i)).filter(v => v !== null); Charts.hist(figure(box, `Spread of ${y.name}`, `${plural(vs.length, "value")}. Each bar counts the rows in that range.`), { values: vs, label: `Spread of ${y.name}` }); const s = Float64Array.from(vs).sort(); return { drawn: "histogram", column: y.name, values: vs.length, min: round(s[0]), median: round(Stats.median(s)), max: round(s[s.length - 1]) }; }
    if (kind === "scatter") { const y = need(a.y, ["num"]), x = need(a.x, ["num"]), keep = new Set(where), P = pairs(x, y), lab = T.cols.find(c => c.kind === "text" || (c.kind === "cat" && c.p.unique > 10)); const pts = P.rows.map((i, k) => ({ x: P.xs[k], y: P.ys[k], label: lab ? String(lab.v[i]) : `Row ${i + 1}` })).filter((_, k) => keep.has(P.rows[k])); const fit = pts.length > 2 ? Stats.ols(pts.map(p => p.y), [pts.map(p => p.x)]) : null;
      Charts.scatter(figure(box, `${y.name} against ${x.name}`, `Each dot is a row (${plural(pts.length, "row")}).${fit ? " The line is the straight-line fit." : ""}`), { pts, xLabel: x.name, yLabel: y.name, ...(fit ? { fit: { a: fit.coef[0].b, b: fit.coef[1].b } } : {}), label: `${y.name} against ${x.name}` });
      return { drawn: "scatter", rows: pts.length, ...(fit ? { r: round(Stats.pearson(pts.map(p => p.x), pts.map(p => p.y)).r), slope: round(fit.coef[1].b) } : {}) }; }
    if (kind === "line") {
      const x = need(a.x || (T.cols.find(c => c.kind === "date" || (c.kind === "num" && c.p.yearLike)) || {}).name, ["num", "date"]), stat = a.stat || (a.y ? "mean" : "count"), r = aggregate({ stat, measure: a.y, group_by: x.name, where: a.where, n: 400 });
      Charts.line(figure(box, `${name[stat] || stat} of ${a.y ? col(a.y).name : "rows"} by ${x.name}`, r.groups_total > r.groups.length ? `Every ${Math.round(r.groups_total / r.groups.length)}th period shown.` : ""), { series: [{ name: a.y ? col(a.y).name : "Rows", pts: r.groups.map(gp => [x.kind === "date" ? Date.parse(gp.group.length === 4 ? gp.group + "-01-01" : gp.group.length === 7 ? gp.group + "-01" : gp.group) : +gp.group, gp.value]) }], x: x.kind === "date" ? "date" : "year", label: "Line chart" });
      const g = r.groups; return { drawn: "line", periods: r.groups_total, first: g[0], last: g[g.length - 1], highest: g.reduce((p, q) => (q.value > p.value ? q : p), g[0]), lowest: g.reduce((p, q) => (q.value < p.value ? q : p), g[0]) };
    }
    const stat = a.stat || (a.y ? "sum" : "count"), gb = a.group_by || a.x || (T.cols.find(c => c.kind === "cat") || {}).name, r = aggregate({ stat, measure: a.y, group_by: gb, where: a.where, n: Math.min(25, a.n || 15), order: a.order });
    Charts.bars(figure(box, `${name[stat] || stat} of ${a.y ? col(a.y).name : "rows"} by ${col(gb).name}`, r.groups_total > r.groups.length ? `The ${r.groups.length} highest of ${r.groups_total} groups.` : ""), { rows: r.groups.map(gp => ({ label: String(gp.group), value: gp.value, sub: plural(gp.rows, "row") })) });
    return { drawn: "bar", groups_total: r.groups_total, groups: r.groups.slice(0, 10) };
  }

  /* ================= the tools, as the AI sees them ================= */
  const TOOLS = {
    describe_columns: a => ({ rows: T.n, columns: (a.columns && a.columns.length ? a.columns.map(n => need(n)) : T.cols).map(colProfile) }),
    aggregate, get_rows: getRows, run_test: runTest,
    show_chart: (a, used) => { const r = showChart(a, used.box); used.charts = (used.charts || 0) + 1; return r; },
    search_document: a => { const hits = search(S.doc, a.query || "", Math.max(1, Math.min(8, a.n || 5))); return hits.length ? { query: a.query, passages: hits.map(h => ({ [S.doc.label]: h.page, text: h.text })) } : { query: a.query, passages: [], note: "Nothing matched. Try other words, or read_pages." }; },
    read_pages: a => { const d = S.doc, from = Math.max(1, Math.min(d.pages.length, a.from | 0 || 1)), to = Math.max(from, Math.min(d.pages.length, a.to | 0 || from)); let text = "", last = from - 1; for (let p = from; p <= to; p++) { const piece = `[${d.label} ${p}]\n${d.pages[p - 1]}\n`; if (text && text.length + piece.length > 5200) break; text += piece; last = p; } if (text.length > 5200) text = text.slice(0, 5200) + " …"; return { [d.label + "s"]: `${from}-${last}`, of: d.pages.length, text }; },
  };
  const SAYS = { describe_columns: () => "Reading the column profiles", aggregate: a => `Working out the ${a.stat || "count"}${a.measure ? " of " + a.measure : ""}${a.group_by ? " by " + a.group_by : ""}`, get_rows: a => `Reading rows${a.sort_by ? " sorted by " + a.sort_by : ""}`,
    run_test: a => `Running a ${String(a.test || "").replace("_", " ")} test`, show_chart: a => `Drawing a ${a.kind} chart`, search_document: a => `Searching the document for "${a.query || ""}"`, read_pages: a => `Reading ${S.doc ? S.doc.label : "page"}s ${a.from}${a.to && a.to !== a.from ? "–" + a.to : ""}` };
  async function runTool(name, args, used) {
    if (!TOOLS[name] || (S.kind === "table") !== !["search_document", "read_pages"].includes(name)) return { error: `That tool is not for this ${S.kind}.` };
    try { const r = await TOOLS[name](args || {}, used); used.reads.push({ name, args, r }); return r; } catch (e) { return { error: e && e.message ? e.message : "That could not be worked out." }; }
  }

  /* ================= the brief the AI gets ================= */
  function brief() {
    if (S.kind === "document") {
      const d = S.doc, all = d.pages.join("\n\n"), head = `${d.format}, ${plural(d.pages.length, d.label)}, ${d.words.toLocaleString("en-US")} words.`;
      if (all.length <= 7000) return `${head}\nThe whole text is below, so no tool is needed; cite ${d.label} numbers.\n\n` + d.pages.map((t, i) => `[${d.label} ${i + 1}]\n${t}`).join("\n\n");
      const outline = d.pages.map((t, i) => `${d.label} ${i + 1}: ${t.split("\n").find(l => l.trim().length > 3) || ""}`.slice(0, 110)).join("\n");
      return (`${head}\nThe opening:\n${d.pages[0].slice(0, 2200)}\n\nFirst line of each ${d.label}:\n${outline}`).slice(0, 8800);
    }
    const lines = [`Table: ${T.n.toLocaleString("en-US")} rows, ${T.cols.length} columns${T.format ? ", " + T.format : ""}${T.sheet ? ", sheet " + T.sheet : ""}.`, "Columns (name: type; profile):"];
    for (const c of T.cols) { const o = colProfile(c), extra = c.kind === "num" ? `min ${o.min}, median ${o.median}, mean ${o.mean}, max ${o.max}${o.looks_like ? ", looks like " + o.looks_like : ""}` : c.kind === "date" ? `${o.from} to ${o.to}` : o.most_common ? `${o.distinct} distinct; e.g. ${o.most_common.slice(0, 4).map(x => x[0]).join("; ")}` : "empty"; lines.push(`- ${c.name}${c.label ? ` (${c.label.slice(0, 60)})` : ""}: ${o.type}, ${o.empty} empty; ${extra}`); }
    lines.push("First rows:"); for (let i = 0; i < Math.min(4, T.n); i++) lines.push(T.cols.slice(0, 14).map(c => `${c.name}=${String(shown(c, i)).slice(0, 30)}`).join(", "));
    let s = lines.join("\n"); if (s.length > 8800) s = s.slice(0, 8700) + "\n(more columns: use describe_columns)"; return s;
  }

  /* ================= the built-in brain: no AI, nothing sent ================= */
  const WANT = [["mean", /\b(average|mean|typical)\b/], ["median", /\b(median|middle value)\b/], ["sum", /\b(total|sum|overall amount|altogether)\b/], ["max", /\b(max(imum)?|highest|largest|biggest|most|top|best|greatest|peak)\b/], ["min", /\b(min(imum)?|lowest|smallest|least|fewest|worst|bottom)\b/], ["sd", /\b(spread|standard deviation|variability|sd)\b/], ["distinct", /\b(distinct|unique|different values)\b/]];
  function mentioned(q) {                                                  // columns named in the question, best first
    const ql = " " + q.toLowerCase().replace(/[^a-z0-9]+/g, " ") + " ", qn = norm(q), qw = new Set(words(q));
    return T.cols.map(c => { const n = norm(c.name), parts = c.name.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase().split(/[^a-z0-9]+/).filter(w => w.length > 1); let s = 0;
      if (n.length > 2 && qn.includes(n)) s += 10 + n.length; if (ql.includes(" " + parts.join(" ") + " ")) s += 8;
      const hit = parts.filter(w => qw.has(stem(w))).length; if (parts.length && hit) s += 4 * hit / parts.length + hit; if (c.label && words(c.label).filter(w => qw.has(w)).length >= 2) s += 3; return { c, s, at: qn.indexOf(n) }; })
      .filter(x => x.s >= 3).sort((a, b) => b.s - a.s).map(x => x.c);
  }
  const labelCol = not => T.cols.filter(c => c !== not && (c.kind === "text" || c.kind === "cat") && c.p.n).sort((a, b) => (b.kind === "text") - (a.kind === "text") || b.p.unique - a.p.unique)[0];
  function builtinTable(q, box) {
    const l = q.toLowerCase(), M = mentioned(q), num = M.filter(c => c.kind === "num" && !c.p.yearLike), grp = M.filter(c => c.kind === "cat" || (c.kind === "num" && c.p.unique <= 12) || c.kind === "date" || (c.kind === "num" && c.p.yearLike));
    const stat = (WANT.find(([, re]) => re.test(l)) || [])[0], topN = (/\btop\s+(\d+)|\b(\d+)\s+(highest|largest|biggest|lowest|smallest)/.exec(l) || []).slice(1).find(Boolean), wantChart = /\b(chart|plot|graph|draw|visual|show me|histogram|distribution)\b/.test(l), by = /\b(by|per|for each|across|each|in each|grouped)\b/.test(l);
    const say = [];
    if (/\b(missing|empty|blank|null|nan)\b/.test(l)) { const holes = T.cols.filter(c => c.missing).sort((a, b) => b.missing - a.missing); return { text: holes.length ? `${plural(holes.length, "column")} have empty cells. The most: ` + holes.slice(0, 8).map(c => `**${c.name}** ${c.missing.toLocaleString("en-US")} (${Math.round(c.missing / c.n * 100)}%)`).join(", ") + "." : "No column has empty cells." }; }
    if (/\b(how many|number of|count)\b.*\b(rows|records|entries|observations|lines)\b|^rows\??$/.test(l) && !grp.length) return { text: `The table has **${T.n.toLocaleString("en-US")}** rows and **${T.cols.length}** columns.` };
    if (/\b(columns|variables|fields|what('?s| is) in (it|this|the (file|table|data))|what does (it|this|the data) (contain|have))\b/.test(l) && !M.length) return { text: `The ${T.cols.length} columns are: ` + T.cols.map(c => `**${c.name}** (${({ num: "number", date: "date", cat: "category", text: "text" })[c.kind]})`).join(", ") + "." };
    if (/\b(summar|overview|describe|tell me about|what is this|key (facts|figures))/.test(l) && !num.length) { const N = T.cols.filter(c => c.kind === "num" && c.p.n && !c.p.idLike && !c.p.yearLike).slice(0, 6); return { text: `**${T.n.toLocaleString("en-US")} rows, ${T.cols.length} columns.** ` + (N.length ? "Number columns at a glance:\n" + N.map(c => `- **${c.name}**: ${sig(c.p.min)} to ${sig(c.p.max)}, middle value ${sig(c.p.median)}, average ${sig(c.p.mean)}`).join("\n") : "") + (T.cols.some(c => c.kind === "cat") ? "\n- Categories: " + T.cols.filter(c => c.kind === "cat").slice(0, 4).map(c => `${c.name} (${c.p.unique} groups, most common ${c.p.top[0][0]})`).join("; ") : "") }; }
    if (/\b(correlat|relationship|related|associat|connect|vs\.?|versus|against|affect|depend)/.test(l) && num.length >= 2) { const [y, x] = num, r = runTest({ test: "relationship", y: y.name, x: x.name }); showChart({ kind: "scatter", y: y.name, x: x.name }, box); return { text: `**${y.name}** and **${x.name}** have a correlation of **${sig(r.pearson_r)}** (${Math.abs(r.pearson_r) < 0.1 ? "almost none" : Math.abs(r.pearson_r) < 0.3 ? "weak" : Math.abs(r.pearson_r) < 0.5 ? "moderate" : "strong"}, ${r.pearson_r >= 0 ? "they rise together" : "one falls as the other rises"}), p ${typeof r.pearson_p === "string" ? r.pearson_p : "= " + r.pearson_p}, over ${plural(r.rows_used, "row")}. The rank correlation is ${sig(r.spearman_rho)}. A correlation does not show that one causes the other.` }; }
    const timeCol = grp.find(c => c.kind === "date" || c.p.yearLike) || (/\b(trend|over time|per year|by year|monthly|yearly|history|change)\b/.test(l) ? T.cols.find(c => c.kind === "date" || (c.kind === "num" && c.p.yearLike)) : null);
    if (timeCol && num.length && /\b(trend|over time|change|rise|fall|grow|increas|decreas|by year|per year|history|line)\b/.test(l)) { const y = num[0], st = stat === "sum" ? "sum" : "mean", c = showChart({ kind: "line", y: y.name, x: timeCol.name, stat: st }, box), tr = (() => { try { return runTest({ test: "trend", y: y.name, x: timeCol.name }); } catch (e) { return null; } })(); return { text: `${st === "sum" ? "The total" : "The average"} of **${y.name}** went from **${sig(c.first.value)}** (${c.first.group}) to **${sig(c.last.value)}** (${c.last.group}); the highest was ${sig(c.highest.value)} in ${c.highest.group}.` + (tr ? ` Across all rows the trend is **${tr.direction}** (Mann-Kendall p ${typeof tr.p === "string" ? tr.p : "= " + tr.p}).` : "") }; }
    const g = grp.find(c => c !== num[0] && !(c.kind === "date" || c.p.yearLike));
    if (topN && num.length && !by) { const y = num[0], lab = labelCol(y), r = getRows({ sort_by: y.name, order: stat === "min" ? "bottom" : "top", n: +topN, columns: [lab, y].filter(Boolean).map(c => c.name) }); return { text: `The ${r.rows.length} ${stat === "min" ? "lowest" : "highest"} rows by **${y.name}**:\n` + r.rows.map((x, i) => `- ${lab ? x[lab.name] : "Row " + x.row}: **${sig(x[y.name])}**`).join("\n") }; }
    if (g && (by || stat || wantChart)) { const y = num[0], st = stat && stat !== "distinct" ? (y ? stat : "count") : y ? "mean" : "count", useSt = ["max", "min"].includes(st) && !y ? "count" : st, c = showChart({ kind: "bar", group_by: g.name, y: y && y.name, stat: useSt === "sd" ? "mean" : useSt, n: +topN || 15, order: stat === "min" && !y ? "bottom" : "top" }, box), top = c.groups[0];
      return { text: `${useSt === "count" ? "Rows" : (useSt === "mean" ? "Average " : useSt === "sum" ? "Total " : useSt === "median" ? "Middle value of " : useSt === "max" ? "Highest " : "Lowest ") + y.name} by **${g.name}**: ${c.groups.slice(0, 5).map(x => `${x.group} **${sig(x.value)}**`).join(", ")}${c.groups_total > 5 ? `, and ${c.groups_total - 5} more` : ""}. ${top ? `${top.group} is ${["min"].includes(useSt) ? "lowest" : "highest"}.` : ""}` }; }
    if (num.length && (stat || wantChart)) {
      const y = num[0]; if (wantChart && !stat) { const c = showChart({ kind: "histogram", y: y.name }, box); return { text: `**${y.name}** runs from ${sig(c.min)} to ${sig(c.max)}; the middle value is **${sig(c.median)}** across ${plural(c.values, "row")}.` }; }
      if (["max", "min"].includes(stat)) { const lab = labelCol(y), r = getRows({ sort_by: y.name, order: stat === "min" ? "bottom" : "top", n: 3, columns: [lab, y].filter(Boolean).map(c => c.name) }), f = r.rows[0]; return { text: `The ${stat === "max" ? "highest" : "lowest"} **${y.name}** is **${sig(f[y.name])}**${lab ? `, in ${f[lab.name]}` : ` (row ${f.row})`}. Next: ${r.rows.slice(1).map(x => `${lab ? x[lab.name] + " " : ""}${sig(x[y.name])}`).join(", ")}.` }; }
      const r = aggregate({ stat, measure: y.name }); return { text: `The ${({ mean: "average", median: "middle value", sum: "total", sd: "standard deviation", distinct: "number of different values" })[stat]} of **${y.name}** is **${sig(r.value)}**, over ${plural(r.rows_matched, "row")} (empty cells left out).` };
    }
    if (M.length && wantChart) { const c = M[0]; if (c.kind === "num") { const h = showChart({ kind: "histogram", y: c.name }, box); return { text: `**${c.name}**: middle value **${sig(h.median)}**, from ${sig(h.min)} to ${sig(h.max)}.` }; } if (c.kind === "cat") { const b = showChart({ kind: "bar", group_by: c.name, stat: "count" }, box); return { text: `**${c.name}** has ${b.groups_total} groups; the most common is ${b.groups[0].group} (${b.groups[0].value.toLocaleString("en-US")} rows).` }; } }
    if (M.length) { const c = M[0], o = colProfile(c); return { text: c.kind === "num" ? `**${c.name}**: ${o.filled.toLocaleString("en-US")} values from **${sig(o.min)}** to **${sig(o.max)}**, middle value **${sig(o.median)}**, average **${sig(o.mean)}**.` : c.kind === "date" ? `**${c.name}** runs from ${o.from} to ${o.to}.` : `**${c.name}** has ${o.distinct} different values. Most common: ${(o.most_common || []).slice(0, 5).map(([k, n]) => `${k} (${n})`).join(", ")}.` }; }
    return null;
  }
  function builtinDoc(q) {
    const d = S.doc, l = q.toLowerCase();
    if (/\b(summar\w*|overview|what is (this|it) about|tl;?dr|main points|key points|gist)\b/.test(l)) {
      const counts = new Map(); d.chunks.forEach(c => c.w.forEach(w => { if (w.length > 3 && !/^\d+$/.test(w)) counts.set(w, (counts.get(w) || 0) + 1); }));
      const top = [...counts].sort((a, b) => b[1] - a[1]).slice(0, 10).map(x => x[0]);
      return { text: `**${d.name}**: ${d.format}, ${plural(d.pages.length, d.label)}, ${d.words.toLocaleString("en-US")} words. Words it uses most: ${top.join(", ")}.\n\nIt opens: "${d.pages[0].replace(/\s+/g, " ").slice(0, 320)}…"\n\nA written summary needs the AI; without it, ask about a topic and I will show the passages that match.`, passages: [] };
    }
    const hits = search(d, q, 3);
    if (!hits.length) return { text: "No passage in the document matches those words. Try other words, the exact term the document uses, or a shorter question.", passages: [] };
    return { text: `The ${hits.length === 1 ? "passage" : plural(hits.length, "passage")} that best match${hits.length === 1 ? "es" : ""} your question:`, passages: hits, terms: words(q) };
  }

  /* ================= the hosted AI ================= */
  async function serviceCan() {
    if (typeof DATA_AI_URL !== "string" || !DATA_AI_URL) return false;
    return S.can || (S.can = (async () => { try { const c = new AbortController(), t = setTimeout(() => c.abort(), 5000), r = await fetch(DATA_AI_URL, { signal: c.signal }), j = await r.json(); clearTimeout(t); return !!(j && j.ok && j.ai && j.file_chat); } catch (e) { return false; } })());
  }
  async function readLines(r, onText) {
    const reader = r.body.getReader(), dec = new TextDecoder(); let buf = "", last = null;
    for (;;) { const { value, done } = await reader.read(); if (value) buf += dec.decode(value, { stream: true }); let i; while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line) continue; const o = JSON.parse(line); if (o.t === "text") onText(o.d || ""); else last = o; } if (last || done) break; }
    return last;
  }
  const NEXT = /(?:^|\n)[ \t]*>>[ \t]*([^\n]+)\s*$/;
  const stopped = () => Object.assign(new Error("Stopped"), { reason: "stopped" });
  async function hostedTurn(question, used, say, live) {
    const file = { name: S.kind === "document" ? S.doc.name : T.name, kind: S.kind, brief: S.brief || (S.brief = brief()) };
    const messages = [...S.memory, { role: "user", content: question.slice(0, 1150) }], stop = AI.stop = new AbortController();
    for (let round = 0; round < 5; round++) {
      if (stop.signal.aborted) throw stopped();
      let body = JSON.stringify({ mode: "file", file, messages, stream: true });
      for (let i = 0; body.length > 52000 && i < messages.length - 1; i++) { const m = messages[i]; if (m.role === "user" && Array.isArray(m.content)) { m.content = m.content.map(b => ({ ...b, content: '{"note":"left out to save space"}' })); body = JSON.stringify({ mode: "file", file, messages, stream: true }); } }
      const c = new AbortController(), t = setTimeout(() => c.abort(), 60000), end = () => c.abort(); stop.signal.addEventListener("abort", end);
      let r, j, shown = "";
      try { r = await fetch(DATA_AI_URL, { method: "POST", headers: { "content-type": "application/json" }, body, signal: c.signal }); j = r.ok && (r.headers.get("content-type") || "").includes("ndjson") ? await readLines(r, p => { shown += p; live(shown); }) : await r.json(); }
      catch (e) { if (stop.signal.aborted) throw stopped(); throw Object.assign(new Error("unreachable"), { reason: "error" }); } finally { clearTimeout(t); stop.signal.removeEventListener("abort", end); }
      if (!r.ok || !j || !j.ok) throw Object.assign(new Error((j && j.message) || "The AI service did not answer"), { reason: (j && j.reason) || "error" });
      messages.push({ role: "assistant", content: j.content }); if (j.usage) used.usd += j.usage.usd || 0;
      const calls = j.content.filter(b => b.type === "tool_use");
      if (j.stop_reason !== "tool_use" || !calls.length) {
        let text = j.content.filter(b => b.type === "text").map(b => b.text).join("\n\n").trim(); if (!text) throw Object.assign(new Error("Empty answer"), { reason: "error" });
        const nm = NEXT.exec(text), next = nm ? nm[1].split("|").map(x => x.trim().replace(/^["“]|["”]$/g, "")).filter(x => x.length > 4 && x.length < 100).slice(0, 3) : []; if (nm) text = text.slice(0, nm.index).trim() || text;
        if (j.stop_reason === "max_tokens") text += " …";
        S.memory = [...S.memory, { role: "user", content: question.slice(0, 1150) }, { role: "assistant", content: text }].slice(-6);
        return { text, next };
      }
      live(""); say(calls.map(k => (SAYS[k.name] || (() => "Reading the file"))(k.input || {})).join(". ") + ".");
      const results = []; for (const k of calls) results.push({ type: "tool_result", tool_use_id: k.id, content: JSON.stringify(await runTool(k.name, k.input, used)).slice(0, 5800) });
      messages.push({ role: "user", content: results });
    }
    throw Object.assign(new Error("Too many steps"), { reason: "error" });
  }

  /* ================= the on-device model (brain-local.js) ================= */
  const LOCAL_SYSTEM = kind => `You are Data AI, answering questions about the visitor's own ${kind} "${kind === "table" ? T.name : S.doc.name}". You run on their device.

To read the file, reply with one line and nothing else:
CALL {"tool":"NAME","args":{...}}
You then get a line starting with RESULT. Tools:
${kind === "table" ? `- aggregate {"stat":"mean","measure":"column","group_by":"column"} : stat is count, sum, mean, median, min, max. group_by is optional
- get_rows {"sort_by":"column","order":"top","n":5,"columns":["a","b"]} : rows, highest first. order "bottom" for lowest
- run_test {"test":"relationship","y":"column","x":"column"} : test is relationship, compare_groups (x = group column) or trend (x = date or year column)
- show_chart {"kind":"bar","group_by":"column","y":"column","stat":"mean"} : kind is bar, line (x = date or year column), scatter (y and x) or histogram (y)` : `- search_document {"query":"key words"} : passages that match, with ${S.doc.label} numbers
- read_pages {"from":1,"to":2} : the text of some ${S.doc.label}s`}

Rules:
- Read the file with a tool before giving any figure or quotation. Copy figures exactly from RESULT.
- Column names must be written exactly as listed below.
- When you have what you need, answer in under 100 words, plain text, the direct answer first. Put ** around key numbers.

${(S.brief || (S.brief = brief())).slice(0, 2600)}`;
  async function localTurn(question, used, say, live) {
    const L = AI.local; if (!L || !L.ready()) throw Object.assign(new Error("not loaded"), { reason: "noload" });
    const stop = AI.stop = new AbortController(), eng = L.S.engine; stop.signal.addEventListener("abort", () => { try { eng.interruptGenerate(); } catch (e) { /* nothing running */ } });
    const messages = [{ role: "system", content: LOCAL_SYSTEM(S.kind) }, ...S.memory.slice(-4).map(m => ({ role: m.role, content: String(m.content) })), { role: "user", content: question }], reads = [];
    const gen = async () => { let out = "", streaming = false; const st = await eng.chat.completions.create({ messages, stream: true, temperature: 0, max_tokens: 420 }); for await (const ch of st) { if (stop.signal.aborted) break; const p = (ch.choices && ch.choices[0] && ch.choices[0].delta && ch.choices[0].delta.content) || ""; if (p) { out += p; if (!streaming && !/^\s*(CALL|`|\{)/.test(out) && out.trim().length > 6) streaming = true; if (streaming) live(out); } } if (stop.signal.aborted) throw stopped(); return out.replace(/<think>[\s\S]*?<\/think>/g, "").trim(); };
    let fixes = 2, calls = 0;
    say("Thinking on this device.");
    for (let step = 0; step < 8; step++) {
      const outText = await gen(), call = L.parseCall(outText);
      if (call) { live(""); if (++calls > 4) { messages.push({ role: "assistant", content: outText.slice(0, 300) }, { role: "user", content: "No more CALL lines. Answer now from the RESULT lines." }); continue; }
        say((SAYS[call.tool] || (() => "Reading the file"))(call.args) + "."); const res = await runTool(call.tool, call.args, used), js = JSON.stringify(res); if (!res.error) reads.push(js);
        messages.push({ role: "assistant", content: "CALL " + JSON.stringify(call) }, { role: "user", content: `RESULT ${js.slice(0, 1800)}\nIf this is enough, write the answer now. Otherwise send one more CALL line.` }); continue; }
      const text = outText.replace(/^```\w*|```$/g, "").trim(); if (!text) break;
      const loose = reads.length ? L.ungrounded(text, question + " " + reads.join(" ") + " " + (S.brief || "")) : (L.numbers(text).some(([x, d]) => !(d === 0 && (x <= 12 || (x >= 1800 && x <= 2100)))) ? ["?"] : []);
      if (!loose.length) { S.memory = [...S.memory, { role: "user", content: question }, { role: "assistant", content: text }].slice(-6); return { text, next: [] }; }
      if (fixes-- <= 0) throw Object.assign(new Error("Figures not matched"), { reason: "check" });
      live(""); say("Checking the figures against the file."); messages.push({ role: "assistant", content: text }, { role: "user", content: reads.length ? `These figures match nothing in the RESULT lines: ${loose.join(", ")}. Write the answer again, copying figures from RESULT.` : "You gave figures without reading the file. Reply with one CALL line now." });
    }
    throw Object.assign(new Error("No answer"), { reason: "check" });
  }

  /* ================= the chat window ================= */
  const thread = () => $("#fc-thread");
  function mdLite(text) {
    const outF = document.createDocumentFragment(), inline = (node, s) => { String(s).split(/(\*\*[^*]+\*\*)/g).forEach(part => { if (/^\*\*[^*]+\*\*$/.test(part)) node.append(el("strong", "", part.slice(2, -2))); else if (part) node.append(document.createTextNode(part)); }); return node; };
    String(text).replace(/\r/g, "").split(/\n{2,}/).forEach(block => { let list = null, table = null;
      block.split("\n").filter(x => x.trim()).forEach(line => { const b = /^\s*(?:[-*•]|\d+[.)])\s+(.*)$/.exec(line), row = /^\s*\|(.+)\|\s*$/.exec(line), h = /^\s*#{1,6}\s+(.*)$/.exec(line);
        if (row) { list = null; if (/^[\s:|-]+$/.test(row[1])) return; if (!table) { const w = el("div", "anstable"), t = el("table"); t.append(el("thead"), el("tbody")); w.append(t); outF.append(w); table = t; } const first = !table.tHead.rows.length, tr = el("tr"); row[1].split("|").forEach(c => inline(tr.appendChild(el(first ? "th" : "td")), c.trim())); (first ? table.tHead : table.tBodies[0]).append(tr); return; }
        table = null; if (b) { if (!list) { list = el(/^\s*\d/.test(line) ? "ol" : "ul"); outF.append(list); } list.append(inline(el("li"), b[1])); } else { list = null; outF.append(inline(el("p", h ? "lead-line" : ""), h ? h[1] : line)); } }); });
    return outF;
  }
  function bubble(role) { const m = el("div", `msg ${role}`), col = el("div", "col"), b = el("div", "bubble"); if (role === "ai") m.append(Object.assign(el("span", "avatar", "AI"), { ariaHidden: "true" })); col.append(b); m.append(col); thread().append(m); return { m, col, b }; }
  function scrollDown() { const t = thread(); t.scrollTop = t.scrollHeight; }
  function passageList(hits, terms) {
    const ul = el("ul", "passages"); hits.forEach(h => { const li = el("li"), q = el("blockquote"), txt = h.text.length > 700 ? h.text.slice(0, 700) + "…" : h.text, re = terms && terms.length ? new RegExp(`\\b(${terms.filter(w => w.length > 2).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\w*`, "gi") : null;
      if (re) { let at = 0; for (const m of txt.matchAll(re)) { q.append(document.createTextNode(txt.slice(at, m.index)), el("mark", "", m[0])); at = m.index + m[0].length; } q.append(document.createTextNode(txt.slice(at))); } else q.textContent = txt;
      li.append(el("span", "up", `${S.doc.label} ${h.page}`), q); ul.append(li); });
    return ul;
  }
  function evidence(col, used) {
    if (!used.reads.length) return;
    const d = el("details", "evidence"), list = el("ul", "caveats"); d.append(el("summary", "", `What was read from your file (${plural(used.reads.length, "step")})`));
    used.reads.forEach(x => { const li = el("li"); li.append(el("b", "", (SAYS[x.name] || (() => x.name))(x.args || {}) + ". ")); const pre = el("code", "", JSON.stringify(x.r).slice(0, 600) + (JSON.stringify(x.r).length > 600 ? " …" : "")); li.append(pre); list.append(li); });
    d.append(list); col.querySelector(".bubble").append(d);
  }
  function chips(b, list) { if (!list || !list.length) return; const q = el("div", "quick"); list.forEach(t => { const x = el("button", "", t); x.type = "button"; x.onclick = () => ask(t); q.append(x); }); b.append(q); }
  function suggestions() {
    if (S.kind === "document") return ["Summarise this document", "What are the main findings?", "What does it say about the methods?", "List the key numbers it reports"];
    const N = T.cols.filter(c => c.kind === "num" && c.p.n && !c.p.idLike && !c.p.yearLike), G = T.cols.filter(c => c.kind === "cat" && c.p.unique >= 2 && c.p.unique <= 40), D = T.cols.find(c => c.kind === "date" || (c.kind === "num" && c.p.yearLike)), out = ["Summarise this data"];
    if (N[0] && G[0]) out.push(`Average ${N[0].name} by ${G[0].name}`); if (N[0]) out.push(`Top 5 rows by ${N[0].name}`);
    if (N[0] && D) out.push(`How has ${N[0].name} changed over ${D.name}?`); else if (N.length >= 2) out.push(`Is ${N[0].name} related to ${N[1].name}?`);
    out.push("Which columns have missing values?"); return out.slice(0, 5);
  }
  const typing = () => { const p = el("p", "thinking"), d = el("span", "dots"); d.append(el("i"), el("i"), el("i")); p.append(d, el("span", "shimmer", "Reading your file")); return p; };

  function reset() { S.kind = null; S.doc = null; S.memory = []; S.brief = null; thread().replaceChildren(); $("#drop").classList.remove("small"); $("#fc-file").textContent = "No file yet"; $("#fc-meta").textContent = ""; delete $("#fc-chip").dataset.kind; $("#fc-q").placeholder = "Attach a file, then ask anything about it"; $("#filechat").classList.remove("has-file"); }
  async function ask(question) {
    question = String(question || "").trim(); if (!question || S.busy) return;
    if (!S.kind) {                                                      // no file yet: say how, and offer the world's data instead
      $("#fc-q").value = ""; const me = bubble("user"); me.b.append(el("p", "you", question));
      const ai = bubble("ai"); ai.b.append(mdLite("Attach a file first (the paperclip, or drop it anywhere on this page) and I will answer from it. No file to hand? Try one of the samples above."));
      const a = el("a", "btn", "Ask Data AI about the world's open data instead"); a.href = "ask.html?q=" + encodeURIComponent(question); ai.b.append(a); scrollDown(); return;
    }
    S.busy = true; const go = $("#fc-go"), state = v => { go.dataset.state = v; go.setAttribute("aria-label", v === "stop" ? "Stop" : "Send"); }; state("stop"); $("#fc-q").value = ""; S.turns++;
    const me = bubble("user"); me.b.append(el("p", "you", question)); scrollDown();
    const ai = bubble("ai"), wait = typing(), viz = el("div", "vizzes"), text = el("div", "aitext"); ai.b.classList.add("roomy"); ai.b.append(wait, viz, text); scrollDown();
    const used = { reads: [], usd: 0, box: viz }, say = s => { wait.lastChild.textContent = s; }, live = s => { text.replaceChildren(mdLite(s)); if (s) wait.hidden = true; scrollDown(); };
    let res = null, how = "", note = "";
    try {
      const brain = S.brain === "builtin" ? "builtin" : S.brain === "local" ? (AI.local && AI.local.ready() ? "local" : "builtin") : (await serviceCan()) ? "hosted" : AI.local && AI.local.ready() ? "local" : "builtin";
      if (brain === "hosted") { try { res = await hostedTurn(question, used, say, live); how = "hosted"; } catch (e) { if (e.reason === "stopped") throw e; if (e.reason === "budget" || e.reason === "off") S.can = Promise.resolve(false); note = e.reason === "budget" ? "The AI's allowance for today is used up, so this was read straight from your file." : "The AI could not answer just now, so this was read straight from your file."; viz.replaceChildren(); used.reads = []; text.replaceChildren(); if (AI.local && AI.local.ready()) { try { res = await localTurn(question, used, say, live); how = "local"; note = ""; } catch (x) { if (x.reason === "stopped") throw x; } } }
      } else if (brain === "local") { try { res = await localTurn(question, used, say, live); how = "local"; } catch (e) { if (e.reason === "stopped") throw e; note = "The on-device model could not give an answer it could check against the file, so this was read straight from it."; viz.replaceChildren(); used.reads = []; text.replaceChildren(); } }
      if (!res) {
        if (S.brain === "local" && !(AI.local && AI.local.ready())) note = "The on-device model is not turned on yet, so this was read straight from your file.";
        const b = S.kind === "table" ? builtinTable(question, viz) : builtinDoc(question);
        how = "builtin";
        if (b) { res = { text: b.text, next: [] }; if (b.passages && b.passages.length) res.after = passageList(b.passages, b.terms); }
        else res = { text: `I could not match that to the columns without the AI. Name a column and what you want, for example: ${suggestions().slice(1, 3).map(s => `"${s}"`).join(" or ")}.`, next: suggestions().slice(1, 4) };
      }
      wait.remove(); text.replaceChildren(mdLite(res.text)); if (res.after) text.append(res.after);
      if (note) ai.b.prepend(el("p", "ainote", note));
      ai.b.append(el("p", "ainote", how === "hosted" ? "Written by an AI model from what it read in your file (listed below). Check the figures that matter." : how === "local" ? "Written by the small model on this device, with every figure checked against your file. Nothing left this device." : "Read straight from your file, with no AI. Nothing left this device."));
      evidence(ai.col, used); chips(ai.b, res.next && res.next.length ? res.next : S.turns < 2 ? suggestions().slice(1, 4) : []);
    } catch (e) {
      wait.remove();
      if (e.reason === "stopped") { if (!text.textContent) text.replaceChildren(el("p", "hint", "Stopped.")); else text.append(el("p", "hint", "Stopped.")); }
      else { console.warn(e); text.replaceChildren(el("p", "note blocked", e && e.message && /\.$/.test(e.message) ? e.message : "Something went wrong reading that. Try asking another way.")); }
    } finally { S.busy = false; state("send"); AI.stop = null; scrollDown(); }
  }

  function badge() {
    const b = $("#fc-state"); if (!b) return;
    const set = (t, on) => { b.textContent = t; b.classList.toggle("on", !!on); };
    if (S.brain === "builtin") return set("Built-in answers only. Nothing leaves your browser.", true);
    if (S.brain === "local") return set(AI.local && AI.local.ready() ? "The on-device model answers. Nothing leaves your device." : "Turn on the on-device model below. Until then, built-in answers.", AI.local && AI.local.ready());
    set("Checking the AI service.");
    serviceCan().then(on => set(on ? "AI answers are on. Only the parts it reads leave your browser." : AI.local && AI.local.ready() ? "The hosted AI is resting; the on-device model answers." : "The AI is resting. Answers are read straight from your file.", on));
  }
  function deviceBox() {
    const box = $("#fc-device"), L = AI.local; box.hidden = S.brain !== "local"; if (box.hidden || !L) return;
    const sel = $("#fc-model"), note = $("#fc-device-note"), goB = $("#fc-device-go"), bar = $("#fc-bar");
    if (!sel.options.length) L.MODELS.forEach(m => sel.append(new Option(`${m.name} (${m.size})`, m.id)));
    if (!L.supported()) { note.textContent = "This browser has no WebGPU, which the on-device model needs. Chrome and Edge on a computer have it; so does Safari 26."; goB.hidden = true; return; }
    if (L.ready()) { note.textContent = `${(L.MODELS.find(m => m.id === L.S.model) || {}).name || "The model"} is on. Questions stay on this device.`; goB.hidden = true; return; }
    note.textContent = "A small open model is downloaded once from Hugging Face and kept in this browser. Free, private, slower than the hosted AI."; goB.hidden = false;
    goB.onclick = async () => { goB.disabled = true; bar.hidden = false; const ok = await L.load(sel.value, r => { bar.firstChild.style.width = Math.round((r.progress || 0) * 100) + "%"; note.textContent = r.text || "Downloading."; }); bar.hidden = true; goB.disabled = false; if (!ok) note.textContent = L.S.error === "space" ? "Not enough storage space in this browser for the model." : L.S.error === "memory" ? "The graphics chip ran out of memory. Try the smaller model." : "The model could not be loaded. Try again, or use the hosted AI."; deviceBox(); badge(); };
  }

  /* ================= opening ================= */
  function start(kind) {
    S.kind = kind; S.memory = []; S.brief = null; S.turns = 0; AI.memory = [];
    const sec = $("#filechat"); sec.hidden = false; sec.classList.add("has-file"); thread().replaceChildren(); $("#drop").classList.add("small");
    const name = kind === "document" ? S.doc.name : T.name, w = bubble("ai");
    w.b.append(el("p", "", kind === "document" ? `I have read **${name}** (${plural(S.doc.pages.length, S.doc.label)}, ${S.doc.words.toLocaleString("en-US")} words). Ask me anything about it: a summary, what it says on a topic, the numbers it reports.` : `I have read **${name}**: ${T.n.toLocaleString("en-US")} rows and ${T.cols.length} columns. Ask me anything about it, in plain words or with the microphone: totals and averages, comparisons, the top rows, whether two things are related, or a chart.`));
    w.b.firstChild.replaceWith(mdLite(w.b.firstChild.textContent)); chips(w.b, suggestions());
    $("#fc-meta").textContent = kind === "document" ? `${S.doc.format} · ${plural(S.doc.pages.length, S.doc.label)} · ${S.doc.words.toLocaleString("en-US")} words` : `${T.n.toLocaleString("en-US")} rows · ${plural(T.cols.length, "column")}`;
    $("#fc-chip").dataset.kind = kind;
    $("#fc-icon").innerHTML = `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="${kind === "document" ? "M7.5 3.5H14l4 4V19a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 6 19V5a1.5 1.5 0 0 1 1.5-1.5zM14 3.5V8h4M9 12h6M9 15.5h6" : "M4.5 5.5h15v13h-15zM4.5 10h15M4.5 14.5h15M10 5.5v13"}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
    $("#fc-file").textContent = name; $("#fc-q").placeholder = `Ask anything about ${name.length > 40 ? "your " + (kind === "document" ? "document" : "table") : name}`; badge(); deviceBox();
  }
  async function openDocument(file) {
    const st = (t, bad) => { const s = $("#status"); s.hidden = !t; s.textContent = t || ""; s.classList.toggle("blocked", !!bad); };
    st(`Reading ${file.name}.`);
    try {
      const doc = await readDocument(file, st); S.doc = doc; st("");
      $("#work").hidden = true; $("#drop").classList.add("small");
      const dw = $("#docwork"); dw.hidden = false;
      $("#docbar").replaceChildren(el("strong", "", doc.name), el("span", "", [doc.format, doc.bytes ? size(doc.bytes) : "", plural(doc.pages.length, doc.label), doc.words.toLocaleString("en-US") + " words"].filter(Boolean).join(", ")));
      const pick = $("#docpage"); pick.replaceChildren(); doc.pages.forEach((_, i) => pick.append(new Option(`${doc.label[0].toUpperCase() + doc.label.slice(1)} ${i + 1}`, i)));
      const showPage = () => { $("#doctext").textContent = doc.pages[+pick.value] || "(no text on this page)"; }; pick.onchange = showPage; showPage();
      start("document"); $("#filechat").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    } catch (e) { console.warn("document not read", e && e.message, e && e.stack); reset(); $("#docwork").hidden = true; st(e && e.message && /\.$/.test(e.message) ? e.message : "That document could not be read. If it is a PDF, it may be protected with a password; save an unprotected copy and try again.", true); }
  }
  function onTable() { $("#docwork").hidden = true; S.doc = null; start("table"); }

  (function wire() {
    const form = $("#fc-form"), q = $("#fc-q"); if (!form) return;
    form.onsubmit = e => { e.preventDefault(); if (S.busy) { if (AI.stop) AI.stop.abort(); return; } ask(q.value); };
    q.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
    q.addEventListener("input", () => { q.style.height = "auto"; q.style.height = Math.min(168, q.scrollHeight + 4) + "px"; });
    if (typeof voiceInput === "function") voiceInput($("#fc-mic"), q, $("#fc-voice"), t => ask(t));
    const sel = $("#fc-brain"); sel.value = S.brain; sel.onchange = () => { S.brain = sel.value; try { localStorage.setItem("filechat-brain", S.brain); } catch (e) { /* not kept */ } badge(); deviceBox(); };
    $("#fc-clear").onclick = () => { if (S.kind) start(S.kind); };
    $("#fc-attach").onclick = () => $("#file").click();
    badge();
  })();

  return { isDocument, openDocument, onTable, reset, search, readDocument, builtinTable, TOOLS, brief, S, ask };
})();
