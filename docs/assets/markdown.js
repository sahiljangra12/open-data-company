/* Markdown for chat answers, as ChatGPT and Claude show them: headings, paragraphs, bold and italic, inline code, code blocks
   with a language label, a Copy button and light highlighting, nested lists, tables, quotes, rules, links, and maths with
   KaTeX ($...$ inline, $$...$$ on its own lines; the KaTeX files load only when an answer has maths).
   Everything is built as DOM nodes from the text, never as HTML, so an answer cannot inject markup.
   Works while an answer is still streaming in: an unfinished code block is shown as code so far.
   Markdown.render(text) -> DocumentFragment.   Needs nothing else; used by Data AI (ask.js) and Data AI Studio (chat.js). */
const Markdown = (() => {
  const E = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const KATEX = new URL("../vendor/katex/", document.currentScript ? document.currentScript.src : location.href).href;
  let katexLoading = null;
  function loadKatex() {
    if (window.katex) return Promise.resolve(window.katex);
    return katexLoading || (katexLoading = new Promise((ok, no) => {
      const css = document.createElement("link"); css.rel = "stylesheet"; css.href = KATEX + "katex.min.css"; document.head.append(css);
      const s = document.createElement("script"); s.src = KATEX + "katex.min.js"; s.onload = () => ok(window.katex); s.onerror = () => no(new Error("KaTeX did not load")); document.head.append(s);
    }));
  }
  function mathNode(tex, display) {
    const n = E(display ? "div" : "span", display ? "md-math md-math-block" : "md-math", tex);
    const draw = k => { try { k.render(tex, n, { displayMode: display, throwOnError: false, output: "htmlAndMathml", strict: "ignore", trust: false }); } catch (e) { n.textContent = tex; } };
    if (window.katex) draw(window.katex); else loadKatex().then(draw).catch(() => { n.classList.add("md-math-raw"); });
    return n;
  }

  /* ---------- inline: code, maths, links, bold, italic, strike ---------- */
  const SAFE = /^(https?:\/\/|mailto:|#|\.{0,2}\/|[a-z0-9][\w.-]*\.html?\b)/i;
  function inline(parent, s) {
    s = String(s);
    const re = /(`+)([\s\S]*?[^`])\1(?!`)|\$\$([^$]+?)\$\$|(?<![\\$\w])\$(?!\s)([^$\n]+?[^\s\\$])\$(?![\w$])|\\\((.+?)\\\)|\[([^\]\n]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)|(https?:\/\/[^\s<>()]+[^\s<>().,;:!?'"])|\*\*\*([^*\n]+?)\*\*\*|\*\*([^\n]+?)\*\*|__([^_\n]+?)__|(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])|(?<![\w_])_(?!\s)([^_\n]+?)(?<!\s)_(?![\w_])|~~([^~\n]+?)~~/g;
    let at = 0, m;
    while ((m = re.exec(s))) {
      if (m.index > at) parent.append(document.createTextNode(s.slice(at, m.index).replace(/\\([\\`*_{}\[\]()#+\-.!$|])/g, "$1")));
      if (m[1]) parent.append(E("code", "md-ic", m[2].replace(/^ (.*) $/, "$1")));
      else if (m[3] != null) parent.append(mathNode(m[3].trim(), false));
      else if (m[4] != null) parent.append(mathNode(m[4], false));
      else if (m[5] != null) parent.append(mathNode(m[5], false));
      else if (m[6] != null) { const href = m[7]; if (SAFE.test(href) && !/^javascript:/i.test(href)) { const a = E("a"); a.href = href; if (/^https?:/i.test(href)) { a.target = "_blank"; a.rel = "noopener noreferrer"; } inline(a, m[6]); parent.append(a); } else inline(parent, m[6]); }
      else if (m[8]) { const a = E("a", "", m[8]); a.href = m[8]; a.target = "_blank"; a.rel = "noopener noreferrer"; parent.append(a); }
      else if (m[9]) { const b = E("strong"), i = E("em"); inline(i, m[9]); b.append(i); parent.append(b); }
      else if (m[10] || m[11]) { const b = E("strong"); inline(b, m[10] || m[11]); parent.append(b); }
      else if (m[12] || m[13]) { const i = E("em"); inline(i, m[12] || m[13]); parent.append(i); }
      else if (m[14]) { const d = E("del"); inline(d, m[14]); parent.append(d); }
      at = re.lastIndex;
    }
    if (at < s.length) parent.append(document.createTextNode(s.slice(at).replace(/\\([\\`*_{}\[\]()#+\-.!$|])/g, "$1")));
    return parent;
  }

  /* ---------- code blocks, with light highlighting ---------- */
  const KW = {
    py: "False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield print self",
    js: "async await break case catch class const continue default delete do else export extends false finally for from function if import in instanceof let new null of return super switch this throw true try typeof undefined var void while yield",
    r: "if else repeat while function for in next break TRUE FALSE NULL Inf NaN NA library return",
    sql: "select from where group by order having join left right inner outer on as and or not in is null limit insert into values update set delete create table with distinct count sum avg min max case when then else end union all",
    sh: "if then else elif fi for in do done while case esac function return export echo cd ls cat grep sudo pip npm python",
  };
  const LANG = { python: "py", py: "py", javascript: "js", js: "js", ts: "js", typescript: "js", jsx: "js", json: "js", java: "js", c: "js", cpp: "js", "c++": "js", go: "js", rust: "js", r: "r", sql: "sql", bash: "sh", sh: "sh", shell: "sh", zsh: "sh", console: "sh" };
  function highlight(code, lang) {
    const k = LANG[(lang || "").toLowerCase()], frag = document.createDocumentFragment();
    if (!k) { frag.append(document.createTextNode(code)); return frag; }
    const words = new Set(KW[k].split(" ")), comment = k === "py" || k === "r" || k === "sh" ? "#[^\\n]*" : k === "sql" ? "--[^\\n]*" : "\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?\\*\\/";
    const re = new RegExp(`(${comment})|("""[\\s\\S]*?"""|'''[\\s\\S]*?'''|"(?:\\\\.|[^"\\\\\\n])*"|'(?:\\\\.|[^'\\\\\\n])*'|\`(?:\\\\.|[^\`\\\\])*\`)|\\b(\\d+(?:\\.\\d+)?(?:e[+-]?\\d+)?)\\b|\\b([A-Za-z_][\\w]*)\\b(\\s*\\()?`, k === "sql" ? "gi" : "g");
    let at = 0, m;
    while ((m = re.exec(code))) {
      if (m.index > at) frag.append(document.createTextNode(code.slice(at, m.index)));
      if (m[1]) frag.append(E("span", "tk-c", m[1]));
      else if (m[2]) frag.append(E("span", "tk-s", m[2]));
      else if (m[3]) frag.append(E("span", "tk-n", m[3]));
      else if (m[4]) { const w = m[4]; frag.append(words.has(k === "sql" ? w.toLowerCase() : w) ? E("span", "tk-k", w) : m[5] ? E("span", "tk-f", w) : document.createTextNode(w)); if (m[5]) frag.append(document.createTextNode(m[5])); }
      at = re.lastIndex;
    }
    if (at < code.length) frag.append(document.createTextNode(code.slice(at)));
    return frag;
  }
  function codeBlock(code, lang) {
    const box = E("div", "md-code"), bar = E("div", "md-code-bar"), btn = E("button", "md-copy", "Copy");
    btn.type = "button"; btn.setAttribute("aria-label", "Copy the code");
    btn.onclick = async () => { try { await navigator.clipboard.writeText(code); btn.textContent = "Copied"; } catch (e) { const r = document.createRange(); r.selectNodeContents(pre); const s = getSelection(); s.removeAllRanges(); s.addRange(r); btn.textContent = "Selected"; } setTimeout(() => { btn.textContent = "Copy"; }, 1600); };
    bar.append(E("span", "md-lang", lang || "code"), btn);
    const pre = E("pre"), c = E("code"); c.append(highlight(code, lang)); pre.append(c); box.append(bar, pre); return box;
  }

  /* ---------- blocks ---------- */
  function table(rows, out) {
    const cells = r => r.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, "|"));
    const head = cells(rows[0]), align = rows[1] ? cells(rows[1]).map(c => (/^:-+:$/.test(c) ? "center" : /^-+:$/.test(c) ? "right" : "")) : [];
    const wrap = E("div", "md-table anstable"), t = E("table"), th = E("thead"), tb = E("tbody"), tr = E("tr");
    head.forEach((h, i) => { const c = inline(E("th"), h); if (align[i]) c.style.textAlign = align[i]; tr.append(c); }); th.append(tr);
    rows.slice(2).forEach(r => { const row = E("tr"); cells(r).forEach((v, i) => { const c = inline(E("td"), v); if (align[i]) c.style.textAlign = align[i]; row.append(c); }); tb.append(row); });
    t.append(th, tb); wrap.append(t); out.append(wrap);
  }
  function list(lines, out) {                                          // nested lists by indentation
    const stack = [];                                                  // { el, indent }
    for (const line of lines) {
      const m = /^(\s*)([-*+•]|\d+[.)])\s+(.*)$/.exec(line);
      if (!m) { const li = stack.length && stack[stack.length - 1].el.lastElementChild; if (li) { li.append(" "); inline(li, line.trim()); } continue; }
      const ind = m[1].replace(/\t/g, "    ").length, ordered = /\d/.test(m[2]);
      while (stack.length && ind < stack[stack.length - 1].indent) stack.pop();
      let top = stack[stack.length - 1];
      if (!top || ind > top.indent) {
        const l = E(ordered ? "ol" : "ul"); if (ordered && +m[2].replace(/\D/g, "") !== 1) l.start = +m[2].replace(/\D/g, "");
        if (top && top.el.lastElementChild) top.el.lastElementChild.append(l); else out.append(l);
        stack.push(top = { el: l, indent: ind });
      }
      const li = E("li"), task = /^\[( |x|X)\]\s+(.*)$/.exec(m[3]);
      if (task) { const box = E("input"); box.type = "checkbox"; box.disabled = true; box.checked = task[1] !== " "; li.append(box, " "); inline(li, task[2]); } else inline(li, m[3]);
      top.el.append(li);
    }
  }
  function render(text) {
    const out = document.createDocumentFragment(), lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
    let i = 0, para = [];
    const flush = () => { if (para.length) { const p = E("p"); para.forEach((l, k) => { if (k) { if (/ {2}$|\\$/.test(para[k - 1])) p.append(E("br")); else p.append(" "); } inline(p, l.replace(/ {2,}$|\\$/, "")); }); out.append(p); para = []; } };
    while (i < lines.length) {
      const line = lines[i], t = line.trim();
      const fence = /^(\s*)(```+|~~~+)\s*([\w+#.-]*)/.exec(line);
      if (fence) {                                                     // a code block; unfinished while streaming
        flush(); const mark = fence[2], body = []; i++;
        while (i < lines.length && !lines[i].trim().startsWith(mark)) { body.push(lines[i].startsWith(fence[1]) ? lines[i].slice(fence[1].length) : lines[i]); i++; }
        i++; out.append(codeBlock(body.join("\n"), fence[3])); continue;
      }
      if (t === "$$" || /^\$\$.+\$\$$/.test(t) || /^\\\[/.test(t)) {      // display maths
        flush();
        if (t !== "$$" && !/^\\\[$/.test(t) && (/^\$\$.+\$\$$/.test(t) || /\\\]$/.test(t))) { out.append(mathNode(t.replace(/^\$\$|\$\$$|^\\\[|\\\]$/g, "").trim(), true)); i++; continue; }
        const end = t === "$$" ? "$$" : "\\]", body = [t.replace(/^\\\[/, "")].filter(x => x && x !== "$$"); i++;
        while (i < lines.length && !lines[i].trim().endsWith(end)) body.push(lines[i++]);
        if (i < lines.length) { const last = lines[i].trim().slice(0, -end.length); if (last) body.push(last); i++; }
        out.append(mathNode(body.join("\n").trim(), true)); continue;
      }
      if (!t) { flush(); i++; continue; }
      const h = /^(#{1,6})\s+(.*?)\s*#*$/.exec(t);
      if (h) { flush(); out.append(inline(E("h" + Math.min(6, h[1].length + 2), "md-h"), h[2])); i++; continue; }
      if (/^([-*_])(\s*\1){2,}$/.test(t)) { flush(); out.append(E("hr")); i++; continue; }
      if (/^\|.*\|$/.test(t) || (/\|/.test(t) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1]))) {
        if (i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
          flush(); const rows = []; while (i < lines.length && /\|/.test(lines[i]) && lines[i].trim()) rows.push(lines[i++]); table(rows, out); continue;
        }
      }
      if (/^>\s?/.test(t)) { flush(); const q = []; while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, "")); const bq = E("blockquote"); bq.append(render(q.join("\n"))); out.append(bq); continue; }
      if (/^\s*([-*+•]|\d+[.)])\s+/.test(line)) {
        flush(); const items = [];
        while (i < lines.length && (/^\s*([-*+•]|\d+[.)])\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length) || (!lines[i].trim() && i + 1 < lines.length && /^\s*([-*+•]|\d+[.)])\s+/.test(lines[i + 1])))) { if (lines[i].trim()) items.push(lines[i]); i++; }
        list(items, out); continue;
      }
      para.push(t); i++;
    }
    flush();
    return out;
  }
  const plain = text => String(text || "").replace(/```[\s\S]*?```/g, " (code) ").replace(/\$\$[\s\S]*?\$\$/g, " ").replace(/[*_`#>|]/g, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  return { render, inline, plain, loadKatex };
})();
if (typeof module !== "undefined") module.exports = Markdown;
