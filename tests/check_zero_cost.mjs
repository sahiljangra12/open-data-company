// Node 22+. The zero-cost lock (ZERO_COST) in ai/netlify/functions/data-ai.mts: every paid key is set and every free service fails,
// and still no request may reach a paid address. Stand-ins only: no keys, no traffic.
//   cd ai && npm ci && cd .. && node tests/check_zero_cost.mjs
import assert from "node:assert/strict";
const vars = { DATA_AI_STORE: "memory", FREE_AI_KEY: "groq-key", GEMINI_API_KEY: "g-key", ANTHROPIC_API_KEY: "paid", ANTHROPIC_BASE_URL: "http://paid.anthropic.test", STUDIO_OPENAI_KEY: "paid", STUDIO_OPENAI_MODEL: "gpt", STUDIO_OPENAI_PRICE_IN: "1", STUDIO_OPENAI_PRICE_OUT: "1", DATA_AI_DEEP_MODEL: "big", DATA_AI_DAILY_USD: "9", DATA_AI_MONTHLY_USD: "9" };
Object.assign(process.env, { ANTHROPIC_API_KEY: "paid", ANTHROPIC_BASE_URL: vars.ANTHROPIC_BASE_URL });
globalThis.Netlify = { env: { get: k => vars[k] } }; const hits = []; let down = true;
globalThis.fetch = async (u, i) => { u = String(u.url || u); if (u.includes("datasets.json")) return Response.json({ datasets: [] }); const paid = /anthropic|api\.openai\.com/.test(u); hits.push({ u, paid });
  if (u.includes("anthropic")) return Response.json({ id: "m", type: "message", role: "assistant", model: "claude", content: [{ type: "text", text: "paid answer" }], stop_reason: "end_turn", usage: { input_tokens: 9, output_tokens: 9 } });
  if (paid) return Response.json({ choices: [{ finish_reason: "stop", message: { content: "paid answer" } }], usage: { prompt_tokens: 9, completion_tokens: 9 } });
  return down ? new Response("{}", { status: 500 }) : Response.json({ choices: [{ finish_reason: "stop", message: { content: "free answer" } }], usage: {} }); };
const load = async t => (await import(`../ai/netlify/functions/data-ai.mts?zero-${t}`)).default, ctx = { waitUntil: () => {} }, H = { origin: "https://sahiljangra12.github.io", "content-type": "application/json" };
const post = async (fn, body) => { hits.length = 0; const r = await fn(new Request("https://x/api/data-ai", { method: "POST", headers: H, body: JSON.stringify(body) }), ctx); const t = await r.text(); return { status: r.status, text: t, paid: hits.filter(h => h.paid).length, free: hits.filter(h => !h.paid).length }; };
const file = { name: "s.csv", kind: "table", brief: "sales (number)" }, q = [{ role: "user", content: "Average sales?" }];
const studio = { table: { mode: "file", file, messages: q }, "no file": { mode: "file", file: { name: "", kind: "none" }, messages: q }, deep: { mode: "file", file, messages: q, options: { deep: true, studio: true } }, research: { mode: "file", file: { name: "", kind: "none" }, messages: q, options: { research: true, studio: true } },
  streamed: { mode: "file", file, messages: q, stream: true, options: { studio: true } }, picture: { mode: "file", file: { name: "p.png", kind: "image", brief: "A photo.", image: { media_type: "image/png", data: "iVBORw0KGgo" + "A".repeat(500) } }, messages: q }, "one question": { mode: "site", site: "Data AI Studio", about: "General questions.", question: "What is inflation?" } };
for (const first of ["on", "off"]) { vars.FREE_FIRST = first; delete vars.ZERO_COST; const fn = await load("d" + first);
  for (const [n, b] of Object.entries(studio)) { const r = await post(fn, b); assert.equal(r.paid, 0, `${n}: a paid address was called`); assert.ok(!r.text.includes("paid answer"), n); }
  console.log(`ok   by default (FREE_FIRST=${first}), with every free service down, no Studio request of ${Object.keys(studio).length} kinds reaches a paid model`); }
vars.FREE_FIRST = "on"; down = false; { const r = await post(await load("up"), studio.table); assert.ok(r.text.includes("free answer") && r.paid === 0); } console.log("ok   with a free service up, Studio is answered by it"); down = true;
{ const r = await post(await load("odc"), { messages: q }); assert.ok(r.paid > 0); } console.log("ok   Open Data Company's own chat is unchanged by the default");
for (const v of ["all", "ALL ", "yes", "stduio"]) { vars.ZERO_COST = v; const fn = await load("v" + v); for (const b of [...Object.values(studio), { messages: q }]) assert.equal((await post(fn, b)).paid, 0, v); const g = await (await fn(new Request("https://x/api/data-ai", { headers: H }), ctx)).json(); assert.equal(g.zero_cost, "all"); assert.equal(g.claude, false); }
console.log("ok   ZERO_COST=all, or any unknown value, closes every paid route");
vars.ZERO_COST = "off"; assert.ok((await post(await load("off"), studio.table)).paid > 0); console.log("ok   ZERO_COST=off restores the paid fallback, so the checks above do test something");
console.log("all zero-cost checks passed");
