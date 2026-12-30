/* The site's own trained matcher: reads a question in everyday words and ranks the site's variables by how well each fits.
   A small text model (MiniLM, 6 layers) trained on this site's datasets; model/ has the training and model/pack.py the file it
   reads. Everything runs in the visitor's browser with no library: the question is never sent anywhere. The model file is
   fetched only when a question needs it. Also used by Node (scripts/build_matcher_index.mjs, tests/check_matcher.mjs). */
(function (root) {
  const H = 384, HEADS = 12, HD = 32, LAYERS = 6, MAX = 64;
  function open(buf) {
    const n = new DataView(buf).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n))), base = 4 + n, T = head.tensors, W = {};
    const f32 = (at, len) => new Float32Array(buf, base + at, len);
    for (const [k, t] of Object.entries(T)) {
      const [r, c = 1] = t.shape;
      if (t.kind === "f32") W[k] = f32(t.at[0], r * c);
      else if (t.kind === "q4") W[k] = { q: new Uint8Array(buf, base + t.at[0], r * c / 2), s: f32(t.at[1], r * c / 32) };
      else { const q = new Int8Array(buf, base + t.at[0], r * c), s = f32(t.at[1], r), w = new Float32Array(r * c); for (let i = 0; i < r; i++) for (let j = 0; j < c; j++) w[i * c + j] = q[i * c + j] * s[i]; W[k] = w; }
    }
    return { W, vocab: new Map(head.vocab.map((t, i) => [t, i])) };
  }
  function tokens(vocab, text) {
    const s = text.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, ""), out = [], unk = vocab.get("[UNK]");
    for (const w of s.match(/[\p{L}\p{N}]+|[^\p{L}\p{N}\s]/gu) || []) {
      const got = [];
      for (let i = 0; i < w.length;) { let j = w.length, id; for (; j > i; j--) if ((id = vocab.get((i ? "##" : "") + w.slice(i, j))) !== undefined) break; if (j === i) { got.length = 0; got.push(unk); break; } got.push(id); i = j; }
      out.push(...got);
    }
    return [vocab.get("[CLS]"), ...out.slice(0, MAX - 2), vocab.get("[SEP]")];
  }
  /* x (n rows of a) times w, plus b: n rows of c */
  function dense(x, n, a, w, b) {
    const c = b.length, y = new Float32Array(n * c);
    for (let i = 0; i < n; i++) for (let o = 0; o < c; o++) {
      let s0 = 0, s1 = 0, s2 = 0, s3 = 0; const p = i * a, q = o * a;
      for (let k = 0; k < a; k += 4) { s0 += x[p + k] * w[q + k]; s1 += x[p + k + 1] * w[q + k + 1]; s2 += x[p + k + 2] * w[q + k + 2]; s3 += x[p + k + 3] * w[q + k + 3]; }
      y[i * c + o] = s0 + s1 + s2 + s3 + b[o];
    }
    return y;
  }
  function norm(x, n, g, b) { for (let i = 0; i < n; i++) { const p = i * H; let m = 0, v = 0; for (let k = 0; k < H; k++) m += x[p + k]; m /= H; for (let k = 0; k < H; k++) v += (x[p + k] - m) ** 2; v = Math.sqrt(v / H + 1e-12); for (let k = 0; k < H; k++) x[p + k] = (x[p + k] - m) / v * g[k] + b[k]; } return x; }
  function gelu(x) { for (let i = 0; i < x.length; i++) { const z = x[i] / Math.SQRT2, a = Math.abs(z), t = 1 / (1 + 0.3275911 * a), e = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-a * a); x[i] *= 0.5 * (1 + (z < 0 ? -e : e)); } return x; }
  function embed(M, text) {
    const { W, vocab } = M, ids = tokens(vocab, text), n = ids.length, E = W["e.word_embeddings.weight"], P = W["e.position_embeddings.weight"], S = W["e.token_type_embeddings.weight"];
    let x = new Float32Array(n * H);
    ids.forEach((id, i) => { for (let k = 0; k < H; k++) { const at = id * H + k, q = E.q[at >> 1]; x[i * H + k] = ((at & 1 ? q >> 4 : q & 15) - 8) * E.s[at >> 5] + P[i * H + k] + S[k]; } });
    norm(x, n, W["e.LayerNorm.weight"], W["e.LayerNorm.bias"]);
    for (let l = 0; l < LAYERS; l++) {
      const w = k => W[`l${l}.${k}.weight`], b = k => W[`l${l}.${k}.bias`], Q = dense(x, n, H, w("attention.self.query"), b("attention.self.query")), K = dense(x, n, H, w("attention.self.key"), b("attention.self.key")), V = dense(x, n, H, w("attention.self.value"), b("attention.self.value")), A = new Float32Array(n * H), row = new Float32Array(n);
      for (let h = 0; h < HEADS; h++) for (let i = 0; i < n; i++) {
        let top = -Infinity, sum = 0;
        for (let j = 0; j < n; j++) { let s = 0; for (let k = 0; k < HD; k++) s += Q[i * H + h * HD + k] * K[j * H + h * HD + k]; row[j] = s / Math.sqrt(HD); if (row[j] > top) top = row[j]; }
        for (let j = 0; j < n; j++) sum += row[j] = Math.exp(row[j] - top);
        for (let j = 0; j < n; j++) { const a = row[j] / sum; for (let k = 0; k < HD; k++) A[i * H + h * HD + k] += a * V[j * H + h * HD + k]; }
      }
      const o = dense(A, n, H, w("attention.output.dense"), b("attention.output.dense")); for (let i = 0; i < o.length; i++) o[i] += x[i];
      norm(o, n, w("attention.output.LayerNorm"), b("attention.output.LayerNorm"));
      const f = dense(gelu(dense(o, n, H, w("intermediate.dense"), b("intermediate.dense"))), n, 4 * H, w("output.dense"), b("output.dense")); for (let i = 0; i < f.length; i++) f[i] += o[i];
      x = norm(f, n, w("output.LayerNorm"), b("output.LayerNorm"));
    }
    const m = new Float32Array(H); for (let i = 0; i < n; i++) for (let k = 0; k < H; k++) m[k] += x[i * H + k];
    const len = Math.hypot(...m); for (let k = 0; k < H; k++) m[k] /= len; return m;
  }
  /* the index: every variable's own numbers, 8 bits each, written by scripts/build_matcher_index.mjs */
  const pack = v => { const q = new Int8Array(H); for (let k = 0; k < H; k++) q[k] = Math.round(Math.max(-1, Math.min(1, v[k] * 4)) * 127); return q; };
  function rank(M, index, text) {
    const q = embed(M, text), { ids, data } = index;
    return ids.map((id, i) => { let s = 0, z = 0; for (let k = 0; k < H; k++) { const d = data[i * H + k]; s += q[k] * d; z += d * d; } return { id, score: s / Math.sqrt(z) }; }).sort((a, b) => b.score - a.score);
  }
  function unpackIndex(j) { const s = atob(j.data), data = new Int8Array(s.length); for (let i = 0; i < s.length; i++) data[i] = s.charCodeAt(i) << 24 >> 24; return { ids: j.ids, data }; }

  let ready = null;
  /* the browser's way in: loads once, reports progress from 0 to 1, resolves to a function that ranks a question */
  function load(progress) {
    return ready || (ready = (async () => {
      const get = async (u, tell) => {
        const box = tell && typeof caches !== "undefined" ? await caches.open("odc-matcher-1").catch(() => null) : null, kept = box && await box.match(u).catch(() => null); if (kept) return kept.arrayBuffer();   // the model is kept after the first time
        const r = await fetch(u); if (!r.ok) throw new Error(`${u}: ${r.status}`); if (box) await box.put(u, r.clone()).catch(() => null); if (!tell || !r.body) return r.arrayBuffer(); const total = +r.headers.get("content-length") || 16e6, rd = r.body.getReader(), got = []; let n = 0; for (;;) { const { done, value } = await rd.read(); if (done) break; got.push(value); n += value.length; tell(Math.min(1, n / total)); } const out = new Uint8Array(n); let at = 0; got.forEach(g => { out.set(g, at); at += g.length; }); return out.buffer; };
      const [buf, idx] = await Promise.all([get("assets/matcher/model.bin?v=1", progress || (() => {})), get("data/matcher-index.json")]);
      const M = open(buf), index = unpackIndex(JSON.parse(new TextDecoder().decode(idx)));
      return text => rank(M, index, text);
    })().catch(e => { ready = null; throw e; }));
  }
  root.Matcher = { load, open, embed, rank, pack, unpackIndex, loaded: () => !!ready };
})(typeof window === "undefined" ? globalThis : window);
