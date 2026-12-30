/* Writes docs/data/matcher-index.json: for every numeric variable, the numbers the trained matcher gives its description.
   Runs in the daily refresh after the datasets are built. Only variables whose description changed are worked out again
   (--all redoes every one). Uses the same code and model file as the browser, so the two always agree. */
import fs from "node:fs"; import path from "node:path"; import crypto from "node:crypto"; import { fileURLToPath } from "node:url";
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), ".."), at = (...p) => path.join(ROOT, "docs", ...p), OUT = at("data", "matcher-index.json");
(0, eval)(fs.readFileSync(at("assets", "matcher.js"), "utf8"));
const bin = fs.readFileSync(at("assets", "matcher", "model.bin")), M = Matcher.open(bin.buffer.slice(bin.byteOffset, bin.byteOffset + bin.length)), model = crypto.createHash("sha1").update(bin).digest("hex").slice(0, 10);
const sets = JSON.parse(fs.readFileSync(at("data", "datasets.json"))).datasets, old = new Map();
try { const j = JSON.parse(fs.readFileSync(OUT)); if (j.model === model && !process.argv.includes("--all")) { const { data } = Matcher.unpackIndex(j); j.ids.forEach((id, i) => old.set(`${id} ${j.hash[i]}`, data.slice(i * 384, i * 384 + 384))); } } catch { /* first run */ }
const first = t => { const s = String(t || "").trim().split(/(?<=[.!?])\s/)[0]; return s.length >= 20 && s.length <= 160 ? s : ""; };   // the same wording as model/make_examples.py, which the matcher was trained on
const ids = [], hash = [], rows = []; let fresh = 0;
for (const d of sets) for (const c of d.columns) {
  const id = `${d.id}::${c.name}`; if (c.type !== "num") continue;
  const doc = `${c.title}. ${first(c.description)} Unit: ${c.unit || "none"}. From: ${d.title}`.replace(/ {2}/g, " "), h = crypto.createHash("sha1").update(doc).digest("hex").slice(0, 8);
  let v = old.get(`${id} ${h}`); if (!v) { v = Matcher.pack(Matcher.embed(M, doc)); fresh++; }
  ids.push(id); hash.push(h); rows.push(v);
}
fs.writeFileSync(OUT, JSON.stringify({ model, ids, hash, data: Buffer.concat(rows.map(r => Buffer.from(r.buffer, r.byteOffset, r.length))).toString("base64") }));
console.log(`matcher index: ${ids.length} variables, ${fresh} worked out now`);
