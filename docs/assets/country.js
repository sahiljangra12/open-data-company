/* The country pages and the page that lists them. The figures are already in the page; this adds the search box on the list,
   and on a country's page the full list of every variable we hold, its download and the share button. */
(function () {
  const cq = $("#cq");
  if (cq) {
    const all = $$(".cl-g a"), plain = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const find = () => { const w = plain(cq.value.trim()); let n = 0;
      for (const a of all) { a.hidden = !!w && !w.split(/\s+/).every(x => plain(a.dataset.q).includes(x)); n += !a.hidden; }
      $$(".cl").forEach(s => { s.hidden = !$$("a", s).some(a => !a.hidden); });
      $("#cn").textContent = w ? `${n} of ${all.length} countries and territories` : `${all.length} countries and territories`; $("#c0").hidden = n > 0; };
    cq.addEventListener("input", find); cq.addEventListener("keydown", e => { if (e.key === "Enter") { const a = all.find(x => !x.hidden); if (a && cq.value.trim()) location.href = a.href; } });
    if (cq.value) find();
    return;
  }
  const root = $(".cp"); if (!root) return;
  const { code, name, slug } = root.dataset, more = $("#cp-more"), box = $("#cp-list"), get = $("#cp-get"), share = $("#cp-share");
  let rows = null;
  async function load() {                                            // the newest value of every variable for this country, from the small files the lookups use
    if (rows) return rows;
    const D = (await getJSON("data/datasets.json")).datasets.filter(d => d.entity && d.entity.col === "code" && d.keys.join() === "code,year" && !/projections/.test(d.id));
    const got = await Promise.all(D.map(d => getJSON(`data/latest/${d.id}.json`).then(j => {
      const i = [code, ...(code === "XKX" ? ["OWID_KOS"] : [])].map(c => j.codes.indexOf(c)).find(k => k >= 0);
      return i === undefined ? [] : d.columns.flatMap(c => { const v = j.vars[c.name]; return v && v.v[i] !== null && v.v[i] !== undefined && v.v[i] !== "" ? [{ d, c, y: v.y[i], v: v.v[i] }] : []; });
    }).catch(() => { throw new Error(d.title); })));
    return (rows = got.flat());
  }
  const csv = s => /[",\n]/.test(String(s)) ? `"${String(s).replace(/"/g, '""')}"` : String(s);
  const busy = async (b, word, job) => { const t = b.textContent; b.disabled = true; b.textContent = word; try { await job(); b.textContent = t; } catch (e) { b.textContent = "Could not load. Try again"; setTimeout(() => { b.textContent = t; }, 4000); } b.disabled = false; };
  get.onclick = () => busy(get, "Preparing…", async () => {
    const out = [["country", "code", "topic", "dataset", "variable", "column", "value", "unit", "year", "source", "licence", "file"]];
    for (const r of await load()) out.push([name, code, r.d.domain, r.d.title, r.c.title, r.c.name, r.v, r.c.unit || "", r.y, r.d.source, r.d.licence, SITE + r.d.file]);
    const a = el("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + out.map(r => r.map(csv).join(",")).join("\n") + "\n"], { type: "text/csv" })); a.download = `${slug}-every-figure.csv`; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  });
  more.onclick = () => busy(more, "Loading…", async () => {
    const all = await load(), find = el("input"), note = el("p", "count"), wrap = el("div", "tablewrap"), tab = el("table"), head = el("thead"), body = el("tbody");
    find.type = "search"; find.placeholder = `Search ${all.length} figures`; find.setAttribute("aria-label", `Search every figure for ${name}`); note.setAttribute("aria-live", "polite");
    head.innerHTML = "<tr><th>Variable</th><th class=\"num\">Value</th><th>Unit</th><th class=\"num\">Year</th><th>Dataset</th></tr>";
    for (const r of all) { const tr = el("tr"), th = el("th"), a = el("a", "", r.c.title), src = el("td", "", r.d.title); th.scope = "row"; a.href = `explore.html#d=${r.d.id}&v=${r.c.name}&e=${code}`; th.append(a);
      const n = typeof r.v === "number" ? r.v : Number(r.v), shown = Number.isFinite(n) ? n.toLocaleString("en-US", { maximumFractionDigits: Math.abs(n) >= 100 ? 0 : Math.abs(n) >= 1 ? 2 : 4 }) : r.v;
      tr.append(th, el("td", "num", shown), el("td", "", r.c.unit || ""), el("td", "num", r.y), src); tr.dataset.q = `${r.c.title} ${r.c.name} ${r.d.title} ${r.d.domain}`.toLowerCase(); body.append(tr); }
    const draw = () => { const w = find.value.trim().toLowerCase().split(/\s+/).filter(Boolean); let n = 0; for (const tr of body.rows) { tr.hidden = !w.every(x => tr.dataset.q.includes(x)); n += !tr.hidden; } note.textContent = `${n} of ${all.length} figures`; };
    find.addEventListener("input", draw); tab.append(head, body); wrap.append(tab); box.replaceChildren(find, note, wrap); box.hidden = false; more.hidden = true; draw(); find.focus({ preventScroll: true });
  });
  share.onclick = async () => { const url = $('link[rel="canonical"]').href;
    if (navigator.share) { try { await navigator.share({ title: document.title, url }); } catch (e) { /* closed without sharing */ } return; }
    try { await navigator.clipboard.writeText(url); share.textContent = "Link copied"; } catch (e) { share.textContent = url; } setTimeout(() => { share.textContent = "Share"; }, 2500); };
})();
