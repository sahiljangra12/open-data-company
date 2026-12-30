/* Sahil Lab shared bar: one thin header and footer, the same on every Sahil Lab project site.
   Add to a project site with:
   <script src="https://sahiljangra12.github.io/assets/lab/lab-bar.js" defer></script>
   The header scrolls away with the page; a site's own fixed header slides up to take its place. */
(function () {
  if (window.top !== window.self) return;                      // not inside embeds
  if (!document.querySelector("script[src*='/lab/visits.js']")) { var vc = document.createElement("script"); vc.src = "https://sahiljangra12.github.io/assets/lab/visits.js"; document.head.appendChild(vc); }  // visit counting
  if (document.getElementById("sl-bar")) return;
  var HOME = "https://sahiljangra12.github.io";
  var LOGO = HOME + "/__l5e/assets-v1/df5f9724-793f-4e03-97f3-1cb83b47769d/sahil-lab-logo.png";
  var H = 30;
  var css =
    "#sl-bar,#sl-foot{all:initial;box-sizing:border-box;display:flex;align-items:center;width:100%;font:500 12.5px/1 -apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,sans-serif;color:#e9ebf0;background:#0b0c10;letter-spacing:.01em}" +
    "#sl-bar *,#sl-foot *{box-sizing:border-box;font:inherit;color:inherit;letter-spacing:inherit}" +
    "#sl-bar{grid-column:1/-1;flex:0 0 100%;order:-9999;position:relative;z-index:2147483000;height:" + H + "px;padding:0 max(14px,env(safe-area-inset-left));gap:14px;border-bottom:1px solid rgba(255,255,255,.08)}" +
    "#sl-bar a,#sl-foot a{text-decoration:none;display:inline-flex;align-items:center;min-height:" + H + "px;opacity:.82;transition:opacity .2s}" +
    "#sl-bar a:hover,#sl-foot a:hover,#sl-bar a:focus-visible,#sl-foot a:focus-visible{opacity:1;outline:none;text-decoration:underline;text-underline-offset:3px}" +
    "#sl-bar .sl-home{opacity:1;gap:9px;font-weight:600}" +
    "#sl-bar .sl-logo{display:block;width:56px;height:28px;background:linear-gradient(170deg,#ffffff,#d9dce2 48%,#ffffff 56%,#e4e6ea);-webkit-mask:url(" + LOGO + ") center/contain no-repeat;mask:url(" + LOGO + ") center/contain no-repeat}" +
    "#sl-bar .sl-sep{width:1px;height:14px;background:rgba(255,255,255,.22)}" +
    "#sl-bar .sl-tag{opacity:.6}" +
    "#sl-bar nav{margin-left:auto;display:flex;gap:16px}" +
    "#sl-foot{grid-column:1/-1;flex:0 0 100%;order:9999;justify-content:center;flex-wrap:wrap;gap:6px 16px;padding:14px max(14px,env(safe-area-inset-left)) max(14px,env(safe-area-inset-bottom));border-top:1px solid rgba(255,255,255,.08);text-align:center}" +
    "#sl-foot .sl-made{opacity:.7;margin-right:4px}" +
    "@media(max-width:600px){#sl-bar .sl-tag,#sl-bar .sl-sep,#sl-bar .sl-opt{display:none}#sl-bar{gap:10px}#sl-bar nav{gap:14px}#sl-bar a,#sl-foot a{min-height:" + H + "px}}" +
    "@media print{#sl-bar,#sl-foot{display:none}}";
  function el(tag, attrs, html) { var e = document.createElement(tag); for (var k in attrs) e.setAttribute(k, attrs[k]); if (html) e.innerHTML = html; return e; }
  function mount() {
    if (document.getElementById("sl-bar")) return;
    var st = el("style", { id: "sl-bar-css" }); st.textContent = css; document.head.appendChild(st);
    var bar = el("div", { id: "sl-bar", role: "navigation", "aria-label": "Sahil Lab" },
      '<a class="sl-home" href="' + HOME + '/"><span class="sl-logo" role="img" aria-label="Sahil Lab"></span></a>' +
      '<span class="sl-sep" aria-hidden="true"></span><span class="sl-tag">A Sahil Lab project</span>' +
      '<nav><a href="' + HOME + '/research/">All projects</a><a class="sl-opt" href="' + HOME + '/about/">About</a><a class="sl-opt" href="' + HOME + '/contact/">Contact</a></nav>');
    document.body.insertBefore(bar, document.body.firstChild);
    var foot = el("div", { id: "sl-foot", role: "contentinfo", "aria-label": "Sahil Lab" },
      '<span class="sl-made">A Sahil Lab project · Johns Hopkins University</span>' +
      '<a href="' + HOME + '/">Sahil Lab</a><a href="' + HOME + '/research/">All projects</a><a href="' + HOME + '/about/">About</a><a href="' + HOME + '/contact/">Contact</a>');
    document.body.appendChild(foot);
    // A site's own fixed header at the very top starts below the bar, then slides up as the bar scrolls away.
    var fixed = [], busy = 0;
    function scan() {
      busy = 0; lastOff = -1;
      var keep = fixed; fixed = [];
      var all = document.body.getElementsByTagName("*"), n = Math.min(all.length, 4000);
      for (var i = 0; i < n; i++) {
        var e = all[i];
        if (e === bar || e === foot || bar.contains(e) || foot.contains(e)) continue;
        var cs = getComputedStyle(e);
        if (cs.position !== "fixed" || cs.display === "none" || cs.visibility === "hidden") continue;
        var known = null; for (var k = 0; k < keep.length; k++) if (keep[k].n === e) known = keep[k];
        var base = known ? known.base : parseFloat(cs.top);
        if (!known && (isNaN(base) || base > 1)) continue;          // only things pinned to the very top
        var r = e.getBoundingClientRect();
        if (!known && (r.width < 60 || r.height === 0)) continue;
        fixed.push({ n: e, base: known ? known.base : base });
        if (e.parentElement && e.parentElement.closest && e.parentElement.closest("[style*='position: fixed'],[style*='position:fixed']")) continue;
      }
      // keep only outermost fixed elements (a fixed child moves with its fixed parent)
      fixed = fixed.filter(function (f) { return !fixed.some(function (g) { return g !== f && g.n.contains(f.n); }); });
      place();
    }
    function later() { if (!busy) busy = setTimeout(scan, 300); }
    try { new MutationObserver(later).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "style"] }); } catch (e) {}
    var raf = 0;
    var lastOff = -1;
    function place() { raf = 0; var off = Math.max(0, H - (scrollY || 0)); if (off === lastOff && !place.force) return; lastOff = off; fixed.forEach(function (f) { if (f.n.style.getPropertyValue("top") !== (f.base + off) + "px") f.n.style.setProperty("top", (f.base + off) + "px", "important"); }); }
    addEventListener("scroll", function () { if (!raf) raf = requestAnimationFrame(place); }, { passive: true });
    function fit(x) { x.style.marginLeft = ""; x.style.width = ""; var r = x.getBoundingClientRect(), l = r.left, w = document.documentElement.clientWidth;
      if (l > 0.5 || r.right < w - 0.5) { x.style.setProperty("margin-left", (-l) + "px", "important"); x.style.setProperty("width", w + "px", "important"); } }
    function fitAll() { fit(bar); fit(foot); }
    addEventListener("resize", function () { fitAll(); scan(); });
    fitAll(); setTimeout(fitAll, 600);
    scan(); setTimeout(scan, 600); setTimeout(scan, 2000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount); else mount();
})();
