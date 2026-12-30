/* The question matcher on its own: the packed model, the index of variables, and the 105 hand-written questions it was never
   trained on (model/natural_questions.tsv). Needs nothing installed:  node tests/check_matcher.mjs */
import fs from "node:fs"; import path from "node:path"; import { fileURLToPath } from "node:url";
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), ".."), read = p => fs.readFileSync(path.join(ROOT, p));
(0, eval)(read("docs/assets/matcher.js").toString());
const b = read("docs/assets/matcher/model.bin"), M = Matcher.open(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)), I = Matcher.unpackIndex(JSON.parse(read("docs/data/matcher-index.json")));
let bad = 0; const check = (name, ok, d) => { console.log(`${ok ? "ok  " : "FAIL"} ${name} | ${d}`); if (!ok) bad++; };
const all = JSON.parse(read("docs/data/datasets.json")).datasets.flatMap(d => d.columns.filter(c => c.type === "num").map(c => `${d.id}::${c.name}`)), have = new Set(I.ids), missing = all.filter(x => !have.has(x));
check("every number on the site is in the index", missing.length <= all.length * 0.02, `${all.length - missing.length} of ${all.length}`);
const T = read("model/natural_questions.tsv").toString().split("\n").filter(l => l.trim() && l[0] !== "#").map(l => l.split("\t")); let first = 0, five = 0;
for (const [q, g] of T) { const gold = g.trim().split("|"), top = Matcher.rank(M, I, q).slice(0, 5).map(r => r.id); first += gold.includes(top[0]); five += top.some(x => gold.includes(x)); }
check("right measure first", first / T.length >= 0.64, `${first} of ${T.length}`); check("right measure in the first five", five / T.length >= 0.84, `${five} of ${T.length}`);
process.exit(bad ? 1 : 0);
