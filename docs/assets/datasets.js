/* Datasets page: search, topic, place and sort, all as you type. The page itself is plain HTML written by scripts/build_site.py,
   so everything is readable without this script; it only hides, orders and annotates the cards. */
(function () {
  const q = $("#vq"), grid = $("#dgrid"), cards = $$(".dsx"), count = $("#vcount"), none = $("#dnone"), sortSel = $("#dsort");
  const order0 = cards.slice(), st = { t: "", r: "", sort: "" }, FIRST = 18; let all = false;
  const more = el("p", "dmore"), moreBtn = el("button", "btn"); moreBtn.type = "button"; more.append(moreBtn); grid.after(more); moreBtn.onclick = () => { all = true; run(false); };
  const fmt = n => n.toLocaleString("en-US");
  cards.forEach(c => { c._vars = $$(".vars tbody tr", c).map(tr => ({ q: tr.dataset.q, v: tr.dataset.v, title: $("a", tr).textContent })); });
  function run(push) {
    const words = q.value.trim().toLowerCase().split(/\s+/).filter(Boolean); let shown = 0, vhits = 0;
    cards.forEach(c => {
      const okFilter = (!st.t || c.dataset.t === st.t) && (!st.r || c.dataset.r === st.r);
      const inCard = words.every(w => c.dataset.q.includes(w)), vars = words.length ? c._vars.filter(x => words.every(w => x.q.includes(w))) : [];
      const ok = okFilter && (!words.length || inCard || vars.length);
      c.hidden = !ok; if (ok) shown++;
      const hits = $(".hits", c); hits.replaceChildren();
      if (ok && vars.length) {
        vhits += vars.length; hits.append(el("span", "", `${vars.length === 1 ? "1 variable matches" : fmt(vars.length) + " variables match"}: `));
        vars.slice(0, 4).forEach(x => { const a = el("a", "", x.title); a.href = `explore.html#d=${c.id}&v=${encodeURIComponent(x.v)}`; hits.append(a); });
        if (vars.length > 4) hits.append(el("span", "", ` and ${vars.length - 4} more`));
      }
      hits.hidden = !hits.childNodes.length;
    });
    const by = { az: (a, b) => $("h2", a).textContent.localeCompare($("h2", b).textContent), new: (a, b) => b.dataset.built.localeCompare(a.dataset.built), vars: (a, b) => b.dataset.n - a.dataset.n, rows: (a, b) => b.dataset.rows - a.dataset.rows }[st.sort];
    grid.append(...(by ? cards.slice().sort(by) : order0));
    const plain = !words.length && !st.t && !st.r, showAll = all || !plain; let n = 0;
    [...grid.children].forEach(c => { if (!c.hidden) c.classList.toggle("later", !showAll && ++n > FIRST); });
    more.hidden = showAll || shown <= FIRST; moreBtn.textContent = `Show all ${shown} datasets`;
    count.textContent = `${!showAll && shown > FIRST ? `Showing ${FIRST} of` : shown === cards.length ? "Showing all" : "Showing " + shown + " of"} ${cards.length} datasets${words.length && vhits ? `, ${fmt(vhits)} matching variables` : ""}.`;
    none.hidden = shown > 0; $("#dask").href = "ask.html" + (words.length ? "?q=" + encodeURIComponent(q.value.trim()) : "");
    if (push) { const u = new URLSearchParams(); if (q.value.trim()) u.set("q", q.value.trim()); if (st.t) u.set("topic", st.t); if (st.r) u.set("where", st.r); if (st.sort) u.set("sort", st.sort); history.replaceState(null, "", "datasets.html" + (u.toString() ? "?" + u : "") + location.hash); }
  }
  const press = (box, attr, val) => $$("button", box).forEach(b => b.setAttribute("aria-pressed", b.dataset[attr] === val));
  q.addEventListener("input", () => run(true));
  $("#dtopics").onclick = e => { const b = e.target.closest("button"); if (!b) return; st.t = st.t === b.dataset.t ? "" : b.dataset.t; press($("#dtopics"), "t", st.t); run(true); };
  $("#dregion").onclick = e => { const b = e.target.closest("button"); if (!b) return; st.r = b.dataset.r; press($("#dregion"), "r", st.r); run(true); };
  sortSel.onchange = () => { st.sort = sortSel.value; run(true); };
  const u = new URLSearchParams(location.search);
  if (u.get("q")) q.value = u.get("q");
  if (u.get("topic")) { st.t = u.get("topic"); press($("#dtopics"), "t", st.t); }
  if (u.get("where")) { st.r = u.get("where"); press($("#dregion"), "r", st.r); }
  if (u.get("sort")) { st.sort = u.get("sort"); sortSel.value = st.sort; }
  run(false);
  /* a link straight to one dataset (datasets.html#id) opens its details and brings it into view */
  const go = () => { const c = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1))); if (c && c.classList.contains("dsx")) { c.hidden = false; c.classList.remove("later"); $("details.more", c).open = true; c.scrollIntoView({ block: "start" }); c.classList.add("flash"); setTimeout(() => c.classList.remove("flash"), 1600); } };
  addEventListener("hashchange", go); go();
})();
