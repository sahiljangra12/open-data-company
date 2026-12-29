/* Sahil Lab motion kit: small, quiet interface motion shared by the project sites.

   roll    a number that changes rolls to its new value, digit by digit
   morph   a button label turns into the next one: shared letters slide, new letters fade in
   swap    an icon blurs and shrinks into the one that replaces it
   burger  a menu icon turns into a cross while its menu is open
   open    a search box grows out of the icon that opened it
   stagger the items of a menu arrive one after another
   ring    a ring closes and becomes a tick when something is finished
   glow    the edge of the screen glows while the AI is working
   arc     something that was added flies to its place on a curve
   squash  the knob of a switch stretches as it travels

   It only watches what a page already does and moves it. It never changes a value or a label, and every element is
   left exactly as the page wrote it. With "reduce motion" on, it does nothing at all. */
(function () {
  "use strict";
  if (window.LabMotion) return;
  var calm = window.matchMedia ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: true };
  var able = !!(Element.prototype.animate && window.MutationObserver);
  var off = function () { return calm.matches || !able || document.hidden; };
  var OUT = "cubic-bezier(.22,1,.36,1)", BACK = "cubic-bezier(.34,1.36,.64,1)", D = document;
  var all = function (s, r) { return Array.prototype.slice.call((r || D).querySelectorAll(s)); };
  var seen = function (e) { var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; };
  var mk = function (t, css) { var e = D.createElement(t); e.setAttribute("aria-hidden", "true"); if (css) e.style.cssText = css; return e; };
  var guard = function (f) { return function () { try { return f.apply(this, arguments); } catch (e) { if (window.console) console.warn("lab-motion", e); } }; };

  /* a spec is "selector", or "stable parent >> selector" for things the page draws again from scratch */
  function watch(spec, opts, fn) {
    var cut = spec.split(">>"), rootSel = cut.length > 1 ? cut[0].trim() : null, sel = (cut[1] || cut[0]).trim(), bound = [];
    var bind = function (root, pick) {
      if (bound.indexOf(root) >= 0) return; bound.push(root);
      var run = fn(pick); run(true); new MutationObserver(guard(function () { run(false); })).observe(root, opts);
    };
    var find = guard(function () { all(rootSel || sel).forEach(function (r) { bind(r, rootSel ? function () { return all(sel, r); } : function () { return [r]; }); }); });
    find();
    if (D.readyState !== "complete") { D.addEventListener("DOMContentLoaded", find); addEventListener("load", find); }
    /* pages that draw themselves in the browser: look again, rarely, as they change */
    var t = 0; new MutationObserver(function () { if (!t) t = setTimeout(function () { t = 0; find(); }, 400); }).observe(D.documentElement, { childList: true, subtree: true });
  }
  var LIVE = function (e) { return !!e.closest('[aria-live]:not([aria-live=off]),[role=status],[role=log],[role=alert]'); };

  /* ---------- roll ---------- */
  var DIGIT = /\d/, node = function (el) {            // the first run of text with a digit in it, or a lone dash waiting for one
    for (var n = el.firstChild; n; n = n.nextSibling) {
      if (n.nodeType === 3 && (DIGIT.test(n.data) || /^\s*[–—-]\s*$/.test(n.data))) return n;
      if (n.nodeType === 1 && n.__lm) return n;
    }
    return null;
  };
  var num = function (s) { var v = parseFloat(String(s).replace(/−/g, "-").replace(/[^\d.\-]/g, "")); return isFinite(v) ? v : null; };
  function rollNow(el, n, from, to) {
    var up = (num(to) === null ? 0 : num(to)) >= (num(from) === null ? 0 : num(from)), dir = up ? 1 : -1;
    if (LIVE(el) || el.namespaceURI !== "http://www.w3.org/1999/xhtml") {      // a region that is read aloud: move the whole number, touch nothing inside
      el.animate([{ translate: "0 " + dir * 0.28 + "em", filter: "blur(2px)", opacity: .25 }, { translate: "0 0", filter: "blur(0)", opacity: 1 }], { duration: 320, easing: OUT }); return;
    }
    if (n.nodeType !== 3) return;
    var a = from.trim(), b = n.data, w = D.createElement("span"), k = 0; w.__lm = 1; w.style.whiteSpace = "pre";
    var tail = b.length - b.replace(/\s+$/, "").length;
    for (var i = 0; i < b.length; i++) {
      var c = b[i], o = a[a.length - (b.length - tail - i)];
      if (!DIGIT.test(c) || c === o) { w.appendChild(D.createTextNode(c)); continue; }
      var d = D.createElement("span"), inn = D.createElement("span"); d.style.cssText = "position:relative;display:inline-block"; inn.style.display = "inline-block"; inn.textContent = c; d.appendChild(inn);
      var t = { duration: 380, delay: Math.min(k, 5) * 28, easing: OUT, fill: "backwards" }; k++;
      inn.animate([{ transform: "translateY(" + dir * .55 + "em)", filter: "blur(3px)", opacity: 0 }, { transform: "none", filter: "blur(0)", opacity: 1 }], t);
      if (o && DIGIT.test(o)) {                         // the old digit leaves; it is drawn as an image of text, so the text itself stays right
        var g = mk("canvas", "position:absolute;pointer-events:none;"), ok = ghost(g, el, o); if (ok) { d.appendChild(g); g.animate([{ transform: "none", filter: "blur(0)", opacity: 1 }, { transform: "translateY(" + -dir * .55 + "em)", filter: "blur(3px)", opacity: 0 }], { duration: 220, delay: t.delay, easing: "ease-in", fill: "both" }); }
      }
      w.appendChild(d);
    }
    if (!k) return;
    n.parentNode.replaceChild(w, n); place(w);
    setTimeout(function () { if (w.parentNode) w.parentNode.replaceChild(n, w); }, 400 + Math.min(k, 5) * 28);
  }
  function ghost(cv, el, ch) {
    var s = getComputedStyle(el), px = parseFloat(s.fontSize), r = Math.min(3, devicePixelRatio || 1), c = cv.getContext("2d"); if (!c) return false;
    var W = Math.ceil(px * 1.1), H = Math.ceil(px * 1.5); cv.width = W * r; cv.height = H * r; cv.style.width = W + "px"; cv.style.height = H + "px"; cv.style.maxWidth = "none";
    c.scale(r, r); c.font = s.fontStyle + " " + s.fontWeight + " " + px + "px " + s.fontFamily; c.fillStyle = s.color; c.textBaseline = "alphabetic"; c.textAlign = "left"; c.fillText(ch, 0, px * 1.1); cv.__base = px * 1.1; return true;
  }
  function place(w) {                                   // sit each leaving digit on the line of the text it leaves
    all("canvas", w).forEach(function (g) { var p = g.parentNode, z = D.createElement("span"); z.style.cssText = "display:inline-block;width:0;height:0;vertical-align:baseline"; p.appendChild(z); var y = z.getBoundingClientRect().bottom - p.getBoundingClientRect().top; p.removeChild(z); g.style.left = "0"; g.style.top = (y - g.__base) + "px"; });
  }
  function roll(specs) {
    specs.forEach(function (spec) {
      watch(spec, { childList: true, characterData: true, subtree: true }, function (pick) {
        var was = [];
        return function (first) {
          var E = pick(), now = performance.now(), same = E.length === was.length;
          var next = E.map(function (el, i) {
            var n = node(el), text = n ? (n.nodeType === 3 ? n.data : n.textContent) : "", p = same ? was[i] : null;
            if (first || !p || p.text === text) return { text: text, at: p ? p.at : -1e9 };
            /* numbers that run (a counter, training, a fast drag) stay plain and readable; one step at a time rolls */
            if (now - p.at > 95 && n && n.nodeType === 3 && DIGIT.test(text) && text.length < 24 && !off() && seen(el)) guard(rollNow)(el, n, p.text, text);
            return { text: text, at: now };
          });
          was = next;
        };
      });
    });
  }

  /* ---------- morph ---------- */
  var ruler; function widths(el, text) {
    var s = getComputedStyle(el); ruler = ruler || D.createElement("canvas").getContext("2d"); ruler.font = s.fontStyle + " " + s.fontWeight + " " + s.fontSize + " " + s.fontFamily;
    var sp = parseFloat(s.letterSpacing) || 0, t = s.textTransform === "uppercase" ? text.toUpperCase() : text, out = [0];
    for (var i = 1; i <= t.length; i++) out.push(ruler.measureText(t.slice(0, i)).width + sp * i); return out;
  }
  var label = function (el) { var best = null; for (var n = el.firstChild; n; n = n.nextSibling) if (n.nodeType === 3 && n.data.trim() && (!best || n.data.length > best.data.length)) best = n; return best; };
  function morphNow(el, n, from, oldW) {
    var to = n.data.trim(), now = el.offsetWidth;
    if (oldW && Math.abs(now - oldW) > 1 && Math.abs(now - oldW) < 240 && getComputedStyle(el).display !== "inline") el.animate([{ width: oldW + "px" }, { width: now + "px" }], { duration: 300, easing: OUT });
    if (LIVE(el)) return;
    var A = widths(el, from), B = widths(el, to), mid = getComputedStyle(el).textAlign === "center" || /center/.test(getComputedStyle(el).justifyContent), shift = mid ? (B[to.length] - A[from.length]) / 2 : 0;
    var w = D.createElement("span"), j = 0; w.__lm = 1; w.style.cssText = "display:inline-block;white-space:pre";
    for (var i = 0; i < to.length; i++) {
      var c = D.createElement("span"), at = -1; c.style.cssText = "display:inline-block;white-space:pre"; c.textContent = to[i];
      if (to[i] !== " ") for (var q = j; q < Math.min(from.length, j + 4); q++) if (from[q].toLowerCase() === to[i].toLowerCase()) { at = q; break; }
      if (at >= 0) { j = at + 1; var dx = A[at] - B[i] + shift; if (Math.abs(dx) > .4) c.animate([{ transform: "translateX(" + dx + "px)" }, { transform: "none" }], { duration: 300, easing: OUT }); }
      else c.animate([{ opacity: 0, filter: "blur(2px)" }, { opacity: 1, filter: "blur(0)" }], { duration: 220, delay: 60, easing: "ease-out", fill: "backwards" });
      w.appendChild(c);
    }
    var keep = n.data; n.parentNode.replaceChild(w, n); el.__lmBusy = 1;
    setTimeout(function () { el.__lmBusy = 0; if (w.parentNode) w.parentNode.replaceChild(n, w); void keep; }, 320);
  }
  function morph(specs) {
    specs.forEach(function (spec) {
      watch(spec, { childList: true, characterData: true, subtree: true }, function (pick) {
        var was = [];
        return function (first) {
          var E = pick(), same = E.length === was.length, now = performance.now();
          was = E.map(function (el, i) {
            var p = same ? was[i] : null, n = label(el), inside = el.querySelector("span"), text = n ? n.data.trim() : inside && inside.__lm ? inside.textContent : "";
            if (el.__lmBusy && !n) return p;
            if (!first && p && p.text && text && p.text !== text && n && text.length < 40 && now - p.at > 150 && !off() && seen(el)) guard(morphNow)(el, n, p.text, p.vw === innerWidth ? p.w : 0);
            return { text: text, w: p && p.text === text && p.vw === innerWidth ? p.w : natural(el), vw: innerWidth, at: p && p.text === text ? p.at : now };
          });
        };
      });
    });
  }
  /* the width a button settles at, not the one it passes through */
  function natural(el) { var a = el.getAnimations ? el.getAnimations().filter(function (x) { return x.playState === "running" && !x.animationName && !x.transitionProperty; }) : []; if (!a.length) return el.offsetWidth; var t = a.map(function (x) { return x.currentTime; }); a.forEach(function (x) { x.currentTime = 1e6; }); var w = el.offsetWidth; a.forEach(function (x, i) { x.currentTime = t[i]; }); return w; }

  /* ---------- swap and burger ---------- */
  function trade(el, old) {                             // the old picture leaves on top while the new one comes in
    var kids = Array.prototype.filter.call(el.children, function (k) { return !k.__lmOld; }), r = el.getBoundingClientRect(), k = kids[0]; if (!k || !old) return;
    var b = k.getBoundingClientRect(), s = getComputedStyle(el); if (s.position === "static") { el.style.position = "relative"; setTimeout(function () { el.style.position = ""; }, 320); }
    var o = old.cloneNode(true); o.__lmOld = 1; o.setAttribute("aria-hidden", "true"); o.removeAttribute("id"); all("[id]", o).forEach(function (x) { x.removeAttribute("id"); });
    o.style.cssText = "position:absolute;margin:0;pointer-events:none;left:" + (b.left - r.left - el.clientLeft) + "px;top:" + (b.top - r.top - el.clientTop) + "px;width:" + b.width + "px;height:" + b.height + "px"; el.appendChild(o);
    o.animate([{ opacity: 1, scale: 1, filter: "blur(0)" }, { opacity: 0, scale: .4, filter: "blur(3px)" }], { duration: 200, easing: "ease-in", fill: "both" }).onfinish = function () { o.remove(); }; setTimeout(function () { o.remove(); }, 320);
    k.animate([{ opacity: 0, scale: .4, filter: "blur(3px)" }, { opacity: 1, scale: 1, filter: "blur(0)" }], { duration: 260, delay: 40, easing: OUT, fill: "backwards" });
  }
  function swap(specs) {
    specs.forEach(function (spec) {
      watch(spec, { childList: true, subtree: true }, function (pick) {
        var was = [];
        return function (first) {
          var E = pick(), same = E.length === was.length;
          was = E.map(function (el, i) {
            var k = Array.prototype.filter.call(el.children, function (x) { return !x.__lmOld; })[0], h = k ? k.outerHTML.replace(/ style="[^"]*"/g, "") : "", p = same ? was[i] : null;
            if (p && p.h === h) return p; if (!first && p && p.c && k && !off() && seen(el)) guard(trade)(el, p.c); return { h: h, c: k ? k.cloneNode(true) : null };
          });
        };
      });
    });
  }
  /* an icon that never changes, on a button that switches something: half a turn, through a blur */
  function turn(sels) { sels.forEach(function (sel) { D.addEventListener("click", guard(function (e) { var b = e.target.closest && e.target.closest(sel); if (!b || off()) return; requestAnimationFrame(function () { var k = b.querySelector("svg"); if (k) k.animate([{ rotate: "-180deg", filter: "blur(2px)", opacity: .3 }, { rotate: "0deg", filter: "blur(0)", opacity: 1 }], { duration: 380, easing: OUT }); }); }), true); }); }
  function burger(sels) {
    var X = '<path d="M5.500 5.500l13 13M18.500 5.500l-13 13"/>';
    sels.forEach(function (sel) { all(sel).forEach(function (b) {
      var svg = b.querySelector("svg"); if (!svg) return; var bars = svg.innerHTML, open = b.getAttribute("aria-expanded") === "true";
      var paint = guard(function () { var o = b.getAttribute("aria-expanded") === "true"; if (o === open) return; open = o; var old = svg.cloneNode(true); svg.innerHTML = o ? X : bars; if (!off()) trade(b, old); });
      /* after the click has run its course: the page may still ask what was clicked, so the old lines must be there until then */
      new MutationObserver(function () { setTimeout(paint, 0); }).observe(b, { attributes: true, attributeFilter: ["aria-expanded"] });
    }); });
  }

  /* ---------- open: the search box grows out of its icon ---------- */
  function open(pairs) {
    pairs.forEach(function (p) {
      var btn = p[0], box = p[1], up = false, t = 0;
      var look = guard(function () {
        t = 0; var b = all(box)[0], on = !!b && b.offsetWidth > 0; if (on === up) return; up = on; if (!on || off()) return;
        var from = all(btn).filter(seen)[0]; if (!from) return; var a = from.getBoundingClientRect(), r = b.getBoundingClientRect(), h = Math.min(a.height, r.height), w = Math.min(a.width, r.width);
        var dx = a.left + a.width / 2 - (r.left + r.width / 2), dy = a.top - r.top, R = parseFloat(getComputedStyle(b).borderRadius) || 12, side = Math.max(0, (r.width - w) / 2), first = Math.min(68, r.height);
        b.animate([
          { translate: dx + "px " + dy + "px", clipPath: "inset(0 " + side + "px " + (r.height - h) + "px " + side + "px round 24px)", opacity: .4 },
          { translate: "0 0", clipPath: "inset(0 0 " + (r.height - first) + "px 0 round " + Math.max(R, 18) + "px)", opacity: 1, offset: .62 },
          { translate: "0 0", clipPath: "inset(0 0 0 0 round " + R + "px)", opacity: 1 }
        ], { duration: 380, easing: OUT });
      });
      new MutationObserver(function () { if (!t) t = requestAnimationFrame(look); }).observe(D.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "open", "class"] });
    });
  }

  /* ---------- stagger ---------- */
  function stagger(list) {
    list.forEach(function (s) {
      var up = new WeakMap(), t = 0, look = guard(function () {
        t = 0; all(s[0]).forEach(function (box) {
          var on = box.offsetWidth > 0 && getComputedStyle(box).visibility !== "hidden" && (!s[2] || !!box.closest(s[2])), was = up.get(box); up.set(box, on); if (!on || was || was === undefined || off()) return;
          all(s[1], box).filter(function (x) { return x.offsetWidth; }).slice(0, 14).forEach(function (x, i) { x.animate([{ opacity: 0, translate: "0 8px" }, { opacity: 1, translate: "0 0" }], { duration: 260, delay: i * 32, easing: OUT, fill: "backwards" }); });
        });
      });
      look(); new MutationObserver(function () { if (!t) t = requestAnimationFrame(look); }).observe(D.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "open", "class", "aria-expanded"] });
    });
  }

  /* ---------- ring to tick ---------- */
  function tick(px, color) {
    var e = mk("span", "display:inline-block;flex:none;vertical-align:-.18em;width:" + px + ";height:" + px + ";margin-right:.45em;color:" + (color || "currentColor"));
    e.className = "lm-tick"; e.innerHTML = '<svg viewBox="0 0 24 24" width="100%" height="100%" fill="none" style="display:block;overflow:visible"><circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="2.200" pathLength="1" stroke-dasharray="1" transform="rotate(-90 12 12)"/><circle cx="12" cy="12" r="11" fill="currentColor"/><path d="M7.300 12.400l3.200 3.200 6.300-6.900" stroke="var(--lm-tick,#fff)" stroke-width="2.400" stroke-linecap="round" stroke-linejoin="round" pathLength="1" stroke-dasharray="1"/></svg>';
    if (!off()) { var s = e.firstChild.children, o = { fill: "backwards" }; s[0].animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 420, easing: "cubic-bezier(.5,0,.2,1)", fill: o.fill }); s[1].style.transformOrigin = "12px 12px"; s[1].animate([{ transform: "scale(0)" }, { transform: "scale(1)" }], { duration: 260, delay: 380, easing: BACK, fill: o.fill }); s[2].animate([{ strokeDashoffset: 1 }, { strokeDashoffset: 0 }], { duration: 240, delay: 540, easing: "ease-out", fill: o.fill }); }
    return e;
  }

  /* ---------- glow ---------- */
  function glow(cfg) {
    var e = null, on = false, wait = 0, spin = [], color = cfg.color || "#5b9dff";
    var build = function () {
      var edge = "linear-gradient(90deg,#000,transparent 26px,transparent calc(100% - 26px),#000),linear-gradient(#000,transparent 26px,transparent calc(100% - 26px),#000)";
      e = mk("div", "position:fixed;inset:0;z-index:2147483000;pointer-events:none;overflow:hidden;opacity:0;transition:opacity .45s ease;contain:strict"); e.className = "lm-glow";
      e.style.boxShadow = "inset 0 0 0 1px color-mix(in srgb," + color + " 55%,transparent),inset 0 0 34px color-mix(in srgb," + color + " 32%,transparent)";
      var m = mk("div", "position:absolute;inset:0"); m.style.webkitMaskImage = edge; m.style.maskImage = edge;
      var c = mk("div", "position:absolute;left:50%;top:50%;width:150vmax;height:150vmax;margin:-75vmax 0 0 -75vmax"); c.style.background = "conic-gradient(transparent 0 8%," + color + " 24%,transparent 42% 58%," + color + " 74%,transparent 92%)"; c.style.opacity = ".75"; m.appendChild(c); e.appendChild(m); D.body.appendChild(e);
      spin = [c.animate([{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }], { duration: 7000, iterations: Infinity })]; spin[0].pause();
    };
    return function (v) {
      v = !!v && !calm.matches && able; if (v === on) return; on = v; clearTimeout(wait);
      if (v) wait = setTimeout(function () { if (!e) build(); void e.offsetWidth; spin[0].play(); e.style.opacity = "1"; }, 250);          // quick answers never flash
      else if (e) { e.style.opacity = "0"; wait = setTimeout(function () { spin[0].pause(); }, 500); }
    };
  }
  function glowWhen(sel, color) { var set = glow({ color: color }), t = 0, look = function () { t = 0; set(!!D.querySelector(sel)); }; new MutationObserver(function () { if (!t) t = requestAnimationFrame(look); }).observe(D.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["disabled", "hidden", "data-state", "class", "data-busy"] }); look(); }

  /* ---------- arc ---------- */
  var arc = guard(function (from, to, look) {
    if (off() || !from || !to) return; var a = from.getBoundingClientRect(), b = to.getBoundingClientRect(); if (!a.width || !b.width) return;
    var f = mk("div", "position:fixed;left:0;top:0;width:44px;height:44px;margin:-22px 0 0 -22px;z-index:2147482000;pointer-events:none"), i = look ? look.cloneNode(true) : mk("i", "display:block;width:14px;height:14px;margin:15px;border-radius:50%;background:currentColor"); if (look) i.style.cssText = "width:100%;height:100%;object-fit:contain;display:block;animation:none"; f.appendChild(i); D.body.appendChild(f);
    var x0 = a.left + a.width / 2, y0 = a.top + a.height / 2, x1 = b.left + b.width / 2, y1 = b.top + b.height / 2, high = Math.min(y0, y1) - 70, o = { duration: 560, fill: "both" };
    f.animate([{ transform: "translateX(" + x0 + "px)" }, { transform: "translateX(" + x1 + "px)" }], { duration: 560, fill: "both", easing: "cubic-bezier(.4,.1,.7,.9)" });
    i.animate([{ translate: "0 " + y0 + "px", scale: 1, easing: "cubic-bezier(.2,.7,.5,1)" }, { translate: "0 " + Math.max(24, high) + "px", scale: 1.05, offset: .42, easing: "cubic-bezier(.5,0,.8,.5)" }, { translate: "0 " + y1 + "px", scale: .35 }], o);
    f.animate([{ opacity: 1 }, { opacity: 1, offset: .85 }, { opacity: 0 }], o);
    setTimeout(function () { f.remove(); to.animate([{ scale: "1 1" }, { scale: "1.06 .92", offset: .35 }, { scale: ".98 1.03", offset: .7 }, { scale: "1 1" }], { duration: 280, easing: "ease-out" }); }, 560);
  });

  /* ---------- squash ---------- */
  function squash(list) { list.forEach(function (s) { D.addEventListener("click", guard(function (e) { var b = e.target.closest && e.target.closest(s[0]); if (!b || off()) return; var k = s[1] ? b.querySelector(s[1]) : b; if (k) k.animate([{ scale: "1 1" }, { scale: "1.32 .84", offset: .4 }, { scale: ".94 1.05", offset: .75 }, { scale: "1 1" }], { duration: 300, easing: "ease-in-out", pseudoElement: s[2] || undefined }); }), true); }); }

  window.LabMotion = { roll: roll, morph: morph, swap: swap, turn: turn, burger: burger, open: open, stagger: stagger, tick: tick, glow: glow, glowWhen: glowWhen, arc: arc, squash: squash, off: off,
    start: function (c) { ["roll", "morph", "swap", "turn", "burger", "open", "stagger", "squash"].forEach(function (k) { if (c[k]) guard(window.LabMotion[k])(c[k]); }); if (c.glow) guard(glowWhen)(c.glow[0], c.glow[1]); } };
})();

/* ---------- this site ---------- */
LabMotion.start({
  roll: ["#q-count", "#q-max"],
  morph: ["#theme", "#ask-go"],
  open: [["#find", ".palette .pal-in"]],
  stagger: [["#more", "a"]],
  glow: ["#ask-go[data-state=stop]", "var(--accent)"]
});
