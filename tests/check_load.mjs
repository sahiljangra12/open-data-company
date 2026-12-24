// Node 22+. Many people at once on ai/netlify/functions/data-ai.mts, with stand-in AI services: no keys, no traffic, no cost.
// It checks that nobody gets another person's answer, that overload is told plainly and quickly, and that nothing paid is reached.
// It measures this function's own overhead, not the speed of the real AI services or of Netlify.
//   cd ai && npm ci && cd .. && node tests/check_load.mjs [people]
import assert from "node:assert/strict";
const N = Number(process.argv[2] || 200);
const vars = { DATA_AI_STORE: "memory", FREE_AI_KEY: "groq-key", GEMINI_API_KEY: "g-key", ANTHROPIC_API_KEY: "paid", ANTHROPIC_BASE_URL: "http://paid.anthropic.test" };
Object.assign(process.env, { ANTHROPIC_API_KEY: "paid", ANTHROPIC_BASE_URL: vars.ANTHROPIC_BASE_URL });
globalThis.Netlify = { env: { get: k => vars[k] } }; console.warn = console.error = () => {};
let paid = 0, calls = 0, live = 0, peak = 0, cap = Infinity; const wait = ms => new Promise(r => setTimeout(r, ms));
globalThis.fetch = async (u, i) => { u = String(u.url || u); if (u.includes("datasets.json")) return Response.json({ datasets: [] });
  if (/anthropic|api\.openai\.com/.test(u)) { paid++; return new Response("{}", { status: 500 }); }
  if (++calls > cap) return new Response('{"error":{"message":"Rate limit reached, tokens per minute"}}', { status: 429, headers: { "retry-after": "30" } });
  peak = Math.max(peak, ++live); await wait(150 + Math.random() * 250); live--;
  const all = String(i && i.body || ""), ids = [...new Set(all.match(/person-\d+-\w+/g) || [])];         // the stand-in repeats every private mark it was shown
  return Response.json({ choices: [{ finish_reason: "stop", message: { content: "seen " + ids.join(" ") } }], usage: {} }); };
const load = async t => (await import(`../ai/netlify/functions/data-ai.mts?load-${t}`)).default, H = { origin: "https://sahiljangra12.github.io", "content-type": "application/json" };
const one = async (fn, i, ask) => { const mark = `person-${i}-secret`, t0 = performance.now(), r = await fn(new Request("https://x/api/data-ai", { method: "POST", headers: H, body: JSON.stringify({ mode: "file", file: { name: "s.csv", kind: "table", brief: `sales (number), code ${mark}` }, messages: [{ role: "user", content: ask }], options: { studio: true } }) }), { waitUntil: () => {} }); return { i, mark, status: r.status, text: await r.text(), ms: performance.now() - t0 }; };
const at = (rows, p) => { const s = rows.map(r => r.ms).sort((a, b) => a - b); return Math.round(s[Math.min(s.length - 1, Math.floor(p * s.length))]); };
const strangers = rows => rows.filter(r => (r.text.match(/person-\d+-secret/g) || []).some(m => m !== r.mark)).length;
{ const fn = await load("a"), rows = await Promise.all(Array.from({ length: N }, (_, i) => one(fn, i, "Average sales?")));          // the same words from everyone: the hardest case for a shared cache
  const good = rows.filter(r => r.status === 200 && r.text.includes(r.mark)).length; assert.equal(strangers(rows), 0, "someone saw another person's data"); assert.equal(paid, 0);
  console.log(`${N} people at once, same question, own files: ${good} answered, ${N - good} told to wait, 0 mixed up; half within ${at(rows, .5)} ms, 95% within ${at(rows, .95)} ms (the stand-in itself takes 150 to 400); up to ${peak} calls open at once`);
  for (const r of rows.filter(r => !r.text.includes(r.mark))) { const j = JSON.parse(r.text); assert.ok(r.status === 429 && ["busy", "slow"].includes(j.reason) && j.message, r.text.slice(0, 200)); } }
{ calls = 0; cap = 30; const fn = await load("b"), rows = await Promise.all(Array.from({ length: N }, (_, i) => one(fn, i, "Average sales?")));
  const good = rows.filter(r => r.status === 200).length, told = rows.filter(r => r.status === 429 && JSON.parse(r.text).message).length; assert.equal(good + told, N, "every request must end in an answer or a plain message"); assert.equal(strangers(rows), 0); assert.equal(paid, 0); assert.ok(good > 0 && told > 0);
  console.log(`free services full after 30 calls: ${good} answered, ${told} told plainly to wait, slowest ${at(rows, 1)} ms, paid calls ${paid}`); }
{ cap = Infinity; const before = process.memoryUsage().heapUsed, fn = await load("c"); let ok = 0; for (let k = 0; k < 10; k++) { const rows = await Promise.all(Array.from({ length: 50 }, (_, i) => one(fn, k * 50 + i, `Question ${k} about sales?`))); assert.equal(strangers(rows), 0); ok += rows.filter(r => r.status === 200).length; }
  if (globalThis.gc) gc(); console.log(`ten waves of 50: ${ok} of 500 answered, 0 mixed up, memory grew by ${Math.round((process.memoryUsage().heapUsed - before) / 1e6)} MB`); }
console.log("all load checks passed"); process.exit(0);
