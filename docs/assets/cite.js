/* The Explorer's "Cite and code" tab: Python, R and Stata code that rebuilds the table on screen from a fixed, dated copy of the
   data, a citation, BibTeX, and one ZIP with the table, its codebook and all of these. Needs core.js and explore.js.
   The fixed copy is the commit that last changed the file in the site's public repository, so the address never changes what it returns. */
const CITE = (() => {
  const REPO = "sahiljangra12/open-data-company", LANGS = { py: "Python", r: "R", do: "Stata", cite: "Citation", bib: "BibTeX" };
  const seen = new Map(); let lang = "py", turn = 0;
  const today = () => new Date().toISOString().slice(0, 10), long = d => new Date(d + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  async function version(ds) {                                        // {url, date, sha}; without an answer from GitHub, the live address, which does change
    if (seen.has(ds.id)) return seen.get(ds.id);
    let out = { url: SITE + ds.file, date: ds.built, sha: "" };
    try {
      const r = await fetch(`https://api.github.com/repos/${REPO}/commits?path=docs/${ds.file}&per_page=1`); if (!r.ok) throw new Error(r.status);
      const c = (await r.json())[0]; out = { url: `https://raw.githubusercontent.com/${REPO}/${c.sha}/docs/${ds.file}`, date: c.commit.committer.date.slice(0, 10), sha: c.sha };
      seen.set(ds.id, out);
    } catch (e) { /* the note under the code says which kind of address it is */ }
    return out;
  }
  const parts = () => {                                                // the choices on screen, in one shape for the three languages
    const ds = S.ds, m = S.merge && S.merge.data ? S.merge : null, yr = ds.time.type === "year", T = ds.time.col;
    const keys = R.cols.filter(c => c.key).map(c => c.name), base = R.cols.filter(c => !c.key && c.src === "b"), extra = R.cols.filter(c => c.src === "m");
    const rules = S.filters.map(f => { const i = f.ref.indexOf(":"), src = f.ref.slice(0, i), col = f.ref.slice(i + 1), type = (src === "b" ? S.data : m && m.data)?.type[col];
      if (!type || (src === "m" && !m)) return null; if (f.op !== "filled" && (f.val === "" || (type === "num" && isNaN(parseFloat(f.val))))) return null;
      return { src, col, type, op: f.op === "≠" ? "!=" : f.op === "=" ? "==" : f.op, val: type === "num" ? String(parseFloat(f.val)) : f.val }; }).filter(Boolean);
    const taken = new Set([...ds.keys, ...(ds.entity ? [ds.entity.label_col] : []), ...ds.columns.map(c => c.name)]);
    const other = rules.filter(r => r.src === "m").map(r => r.col).concat(extra.map(c => c.col)), names = new Map();   // every column needed from the second file, and its name once joined
    for (const c of new Set(other)) names.set(c, (extra.find(x => x.col === c) || {}).name && !taken.has((extra.find(x => x.col === c)).name) ? extra.find(x => x.col === c).name : `${c}_2`);
    return { ds, m, yr, T, keys, base, extra, rules, names, final: c => names.get(c.col) || c.name, ents: ds.entity ? [...S.ents] : [], E: ds.entity && ds.entity.col, from: S.from, to: S.to, drop: S.dropEmpty };
  };
  const q = s => '"' + String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"';
  const head = (p, v, w, mark) => [`${mark} ${p.ds.title}`, `${mark} Source: ${p.ds.source}. Licence: ${p.ds.licence}`, `${mark} ${v.sha ? `Fixed copy of ${long(v.date)}; this address always returns the same file` : "Live address: the file changes when the source does"}`,
    ...(w ? [`${mark} Joined with: ${p.m.ds.title}. Source: ${p.m.ds.source}. Licence: ${p.m.ds.licence}`] : [])];

  function python(p, v, w) {
    const list = a => "[" + a.map(q).join(", ") + "]", o = [...head(p, v, w, "#"), "import pandas as pd", "", `df = pd.read_csv(${q(v.url)}, keep_default_na=False, na_values=[""], low_memory=False)`];
    if (p.ents.length) o.push(`df = df[df[${q(p.E)}].${p.ents.some(e => typeof e === "number") ? "astype(str)." : ""}isin(${list(p.ents)})]`);
    const t = p.yr ? `df[${q(p.T)}]` : `df[${q(p.T)}].str[:10]`, lit = x => p.yr ? x : q(x);
    if (p.from !== "") o.push(`df = df[${t} >= ${lit(p.from)}]`); if (p.to !== "") o.push(`df = df[${t} <= ${lit(p.to)}]`);
    if (w) { const ren = [...p.names].filter(([a, b]) => a !== b);
      o.push("", `other = pd.read_csv(${q(w.url)}, keep_default_na=False, na_values=[""], low_memory=False)`, `other = other[${list([...p.ds.keys, ...p.names.keys()])}]` + (ren.length ? `.rename(columns={${ren.map(([a, b]) => `${q(a)}: ${q(b)}`).join(", ")}})` : ""), `df = df.merge(other, on=${list(p.ds.keys)}, how=${q(p.m.how)})`); }
    for (const r of p.rules) { const c = `df[${q(r.src === "m" ? p.names.get(r.col) : r.col)}]`; o.push(r.op === "filled" ? `df = df[${c}.notna()]` : `df = df[${c}.notna() & (${c} ${r.op} ${r.type === "num" ? r.val : q(r.val)})]`); }
    const vars = [...p.base.map(c => c.name), ...p.extra.map(p.final)];
    o.push(`df = df[${list([...p.keys, ...vars])}]`); if (p.drop && vars.length) o.push(`df = df.dropna(subset=${list(vars)}, how="all")`);
    return [...o, "df = df.reset_index(drop=True)", "", `print(df.shape)   # ${R.n} rows, ${R.cols.length} columns when this code was written`, "print(df.describe())"].join("\n");
  }
  function rlang(p, v, w) {
    const list = a => "c(" + a.map(q).join(", ") + ")", o = [...head(p, v, w, "#"), `df <- read.csv(${q(v.url)}, na.strings = "", check.names = FALSE, encoding = "UTF-8")`];
    if (p.ents.length) o.push(`df <- df[df[[${q(p.E)}]] %in% ${list(p.ents)}, ]`);
    const t = p.yr ? `df[[${q(p.T)}]]` : `substr(df[[${q(p.T)}]], 1, 10)`, lit = x => p.yr ? x : q(x);
    if (p.from !== "") o.push(`df <- df[${t} >= ${lit(p.from)}, ]`); if (p.to !== "") o.push(`df <- df[${t} <= ${lit(p.to)}, ]`);
    if (w) o.push("", `other <- read.csv(${q(w.url)}, na.strings = "", check.names = FALSE, encoding = "UTF-8")`, `other <- other[, ${list([...p.ds.keys, ...p.names.keys()])}]`, `names(other) <- ${list([...p.ds.keys, ...p.names.values()])}`, `df <- merge(df, other, by = ${list(p.ds.keys)}, all.x = ${p.m.how === "left" ? "TRUE" : "FALSE"})`);
    for (const r of p.rules) { const c = `df[[${q(r.src === "m" ? p.names.get(r.col) : r.col)}]]`; o.push(r.op === "filled" ? `df <- df[!is.na(${c}), ]` : `df <- df[which(${c} ${r.op} ${r.type === "num" ? r.val : q(r.val)}), ]`); }
    const vars = [...p.base.map(c => c.name), ...p.extra.map(p.final)];
    o.push(`df <- df[, ${list([...p.keys, ...vars])}${p.keys.length + vars.length === 1 ? ", drop = FALSE" : ""}]`); if (p.drop && vars.length) o.push(`df <- df[rowSums(!is.na(df[, ${list(vars)}, drop = FALSE])) > 0, ]`);
    return [...o, "rownames(df) <- NULL", "", `dim(df)   # ${R.n} rows, ${R.cols.length} columns when this code was written`, "summary(df)"].join("\n");
  }
  function stata(p, v, w) {                                            // columns are taken by position and given short names, because Stata allows 32 letters
    const used = new Set(), short = new Map(), s32 = n => { let s = n.replace(/[^A-Za-z0-9_]/g, "_").replace(/^(\d)/, "_$1").slice(0, 32), k = 2; while (used.has(s.toLowerCase())) { const t = "_" + k++; s = s.slice(0, 32 - t.length) + t; } used.add(s.toLowerCase()); return s; };
    const sq = s => "`\"" + String(s).replace(/`/g, "'") + "\"'", lab = c => { const t = `${c.title}${c.unit ? ` (${c.unit})` : ""}`; return t.length > 80 ? t.slice(0, 77) + "..." : t; };
    const read = (url, cols, order, nameOf) => { const at = [...cols].map(c => [`v${order.indexOf(c) + 1}`, nameOf(c)]); return [`import delimited using ${q(url)}, varnames(nonames) rowrange(2) bindquote(strict) encoding("utf-8") clear`, `keep ${at.map(a => a[0]).join(" ")}`, ...at.map(([a, b]) => `rename ${a} ${b}`)]; };
    const order = d => Object.keys(d.c), o = head(p, v, w, "*"), of = c => short.get(c), need = [...new Set([...p.keys, ...p.base.map(c => c.name), ...p.rules.filter(r => r.src === "b").map(r => r.col)])];
    need.forEach(c => short.set(c, s32(c))); const more = new Map(); if (w) for (const c of p.names.keys()) more.set(c, s32(p.names.get(c)));
    const test = r => { const c = r.src === "m" ? more.get(r.col) : of(r.col); return r.op === "filled" ? `keep if !missing(${c})` : `keep if ${c} ${r.op} ${r.type === "num" ? r.val : sq(r.val)} & !missing(${c})`; };
    if (w) o.push("", "* the second dataset", ...read(w.url, new Set([...p.ds.keys, ...p.names.keys()]), order(p.m.data), c => p.ds.keys.includes(c) ? of(c) : more.get(c)), "tempfile other", "save `other'", "", "* the main dataset");
    o.push(...read(v.url, new Set(need), order(S.data), of));
    if (p.ents.length) { const bits = []; for (let i = 0; i < p.ents.length; i += 9) bits.push(`inlist(${of(p.E)}, ${p.ents.slice(i, i + 9).map(e => S.data.type[p.E] === "num" ? e : q(e)).join(", ")})`); o.push(`keep if ${bits.join(" | ")}`); }
    const t = p.yr ? of(p.T) : `substr(${of(p.T)}, 1, 10)`, lit = x => p.yr ? x : q(x);
    if (p.from !== "") o.push(`keep if ${t} >= ${lit(p.from)}`); if (p.to !== "") o.push(`keep if ${t} <= ${lit(p.to)}`);
    if (w) o.push(`merge 1:1 ${p.ds.keys.map(of).join(" ")} using \`other', keep(${p.m.how === "left" ? "master match" : "match"}) nogenerate`);
    p.rules.forEach(r => o.push(test(r)));
    const mv = p.extra.map(c => more.get(c.col)), vars = [...p.base.map(c => of(c.name)), ...mv];
    o.push(`keep ${[...p.keys.map(of), ...vars].join(" ")}`, `order ${[...p.keys.map(of), ...vars].join(" ")}`);
    if (p.drop && vars.length) o.push(`egen _n_filled = rownonmiss(${vars.join(" ")}), strok`, "keep if _n_filled > 0", "drop _n_filled");
    [...p.base.map(c => [of(c.name), c]), ...p.extra.map(c => [more.get(c.col), c])].forEach(([n, c]) => o.push(`label variable ${n} ${sq(lab(c))}`));
    if (p.yr && p.ds.entity && p.E !== p.T && S.data.type[p.E] === "str") o.push("", `encode ${of(p.E)}, generate(place_id)`, `xtset place_id ${of(p.T)}`);
    return [...o, "", `count   // ${R.n} rows when this code was written`, "summarize"].join("\n");
  }
  const page = ds => `${SITE}explore.html#d=${ds.id}`;
  function cite(p, v, w) {
    const one = (d, x) => `${d.source} (${x.date.slice(0, 4)}). ${d.title} [Data set]. Processed by Open Data Company, Sahil Lab. Version of ${long(x.date)}${x.sha ? ` (${x.sha.slice(0, 10)})` : ""}. Licence: ${d.licence}. Retrieved ${long(today())}, from ${x.sha ? x.url : page(d)}`;
    const vars = R.cols.filter(c => !c.key).map(c => `- ${c.title}${c.unit ? `, ${c.unit}` : ""} [${c.name}]${c.description ? `. ${c.description}` : ""}`);
    return [one(p.ds, v), ...(w ? ["", one(p.m.ds, w)] : []), "", "Variables used, with their original sources", ...(vars.length ? vars : ["- none picked"]), "", "Cite the original source as well as this site. Where a line above names a source for a variable, that is the one to cite."].join("\n");
  }
  function bib(p, v, w) {
    const x = s => String(s).replace(/([&%#_$])/g, "\\$1"), one = (d, y) => `@misc{odc_${d.id.replace(/-/g, "_")}_${y.date.replace(/-/g, "")},\n  author       = {{${x(d.source)}}},\n  title        = {{${x(d.title)}}},\n  year         = {${y.date.slice(0, 4)}},\n  howpublished = {Data set, processed by Open Data Company, Sahil Lab},\n  version      = {${y.date}${y.sha ? ", " + y.sha.slice(0, 10) : ""}},\n  url          = {${y.sha ? y.url : page(d)}},\n  urldate      = {${today()}},\n  note         = {Licence: ${x(d.licence)}}\n}`;
    return [one(p.ds, v), ...(w ? [one(p.m.ds, w)] : [])].join("\n\n");
  }
  const WRITE = { py: python, r: rlang, do: stata, cite, bib };
  const both = async p => Promise.all([version(p.ds), p.m ? version(p.m.ds) : null]);

  async function draw() {
    if (!R || !S || $("#pane-cite").hidden) return;
    const mine = ++turn, p = parts(), box = $("#cite-text"), note = $("#cite-note");
    if (!seen.has(p.ds.id)) note.textContent = "Finding the fixed copy.";
    const [v, w] = await both(p); if (mine !== turn) return;
    box.textContent = WRITE[lang](p, v, w); box.dataset.lang = lang;
    note.textContent = v.sha && (!w || w.sha) ? `Rebuilds the table you see (${R.n.toLocaleString()} rows) from the copy of ${long(v.date)}. The same address will return the same numbers later, after the daily refresh has moved on.`
      : "The fixed copy could not be reached just now, so this uses the live address, which changes when the source does. Open this tab again in a while, or keep the file you download.";
  }

  /* ----- one ZIP, written here: stored files, no compression ----- */
  const CRC = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  function zip(files) {
    const enc = new TextEncoder(), out = [], dir = []; let at = 0; const now = new Date(), tm = now.getHours() << 11 | now.getMinutes() << 5 | now.getSeconds() >> 1, dt = now.getFullYear() - 1980 << 9 | now.getMonth() + 1 << 5 | now.getDate();
    for (const [name, body] of files) {
      const n = enc.encode(name), b = enc.encode(body); let crc = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) crc = CRC[(crc ^ b[i]) & 255] ^ (crc >>> 8); crc = (crc ^ 0xFFFFFFFF) >>> 0;
      const h = new DataView(new ArrayBuffer(30)), c = new DataView(new ArrayBuffer(46));
      h.setUint32(0, 0x04034b50, true); c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true);
      [[h, 4], [c, 6]].forEach(([d, o]) => { d.setUint16(o, 20, true); d.setUint16(o + 2, 0x0800, true); d.setUint16(o + 6, tm, true); d.setUint16(o + 8, dt, true); d.setUint32(o + 10, crc, true); d.setUint32(o + 14, b.length, true); d.setUint32(o + 18, b.length, true); d.setUint16(o + 22, n.length, true); });
      c.setUint32(42, at, true); out.push(h.buffer, n, b); dir.push(c.buffer, n); at += 30 + n.length + b.length;
    }
    const size = dir.reduce((s, x) => s + x.byteLength, 0), e = new DataView(new ArrayBuffer(22)); e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
    return new Blob([...out, ...dir, e.buffer], { type: "application/zip" });
  }
  async function pack() {
    const p = parts(), [v, w] = await both(p), c = s => /[",\n]/.test(String(s)) ? `"${String(s).replace(/"/g, '""')}"` : String(s ?? "");
    const book = [["column", "meaning", "unit", "definition and source", "dataset", "licence"], ...R.cols.map(k => { const d = k.src === "m" ? p.m.ds : p.ds; return [k.name, k.title, k.unit || "", k.description || (k.key ? "Identifies the row" : ""), d.title, d.licence]; })];
    const say = [`${p.ds.title}`, "", `${R.n} rows and ${R.cols.length} columns, taken on ${long(today())} from Open Data Company (${SITE}).`, `The same choices, on screen: ${location.href}`, "", "data.csv         the table", "codebook.csv     what each column means, its unit, definition, source and licence", "citation.txt     how to cite it", "references.bib   the same for LaTeX and reference managers", "load.py, load.R, load.do   code that rebuilds data.csv" + (v.sha ? " from a fixed copy of the source file" : ""), "", "An empty cell means the source has no figure. Check the licence of each source before you publish; for a paper, deposit data.csv with your replication files."];
    return zip([["README.txt", say.join("\n") + "\n"], ["data.csv", tableText("csv").join("")], ["codebook.csv", book.map(r => r.map(c).join(",")).join("\n") + "\n"], ["citation.txt", cite(p, v, w) + "\n"], ["references.bib", bib(p, v, w) + "\n"], ["load.py", python(p, v, w) + "\n"], ["load.R", rlang(p, v, w) + "\n"], ["load.do", stata(p, v, w) + "\n"]]);
  }
  function init() {
    const seg = $("#cite-lang"); seg.innerHTML = Object.entries(LANGS).map(([k, t]) => `<button type="button" data-l="${k}" aria-pressed="${k === lang}">${t}</button>`).join("");
    seg.onclick = e => { const b = e.target.closest("button"); if (!b) return; lang = b.dataset.l; $$("button", seg).forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); };
    $("#cite-copy").onclick = async e => { const b = e.currentTarget; try { await navigator.clipboard.writeText($("#cite-text").textContent); b.textContent = "Copied"; } catch (x) { const r = document.createRange(); r.selectNodeContents($("#cite-text")); getSelection().removeAllRanges(); getSelection().addRange(r); b.textContent = "Selected: press Ctrl+C"; } setTimeout(() => { b.textContent = "Copy"; }, 2200); };
    $("#cite-pack").onclick = async e => { const b = e.currentTarget, t = b.textContent; b.disabled = true; b.textContent = "Preparing…"; try { const a = el("a"); a.href = URL.createObjectURL(await pack()); a.download = `${S.ds.id}_${today()}_research-pack.zip`; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); } finally { b.disabled = !R.n; b.textContent = t; } };
  }
  return { init, draw };
})();
