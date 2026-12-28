// Node 22+. The paid providers and their lock (ai/lib/providers.mts and the route in data-ai.mts). STAND-INS ONLY: no key, no
// traffic, nothing spent. It shows that the adapters speak each provider's format as documented and that the lock holds; it does
// NOT show that any provider answers with a real key.
//   cd ai && npm ci && cd .. && node tests/check_paid_guard.mjs
import assert from "node:assert/strict";
import { choose, hold, limits, registry, report, settle, used } from "../ai/lib/providers.mts";
const keys = { OPENAI_API_KEY: "sk-o", ANTHROPIC_API_KEY: "sk-a", XAI_API_KEY: "sk-x" }, open = { ALLOW_PAID_AI: "true", ZERO_COST: "off", MONTHLY_AI_BUDGET_USD: "1", DAILY_AI_BUDGET_USD: "0.5", MAX_BILLABLE_REQUEST_USD: "0.05" };
const E = o => k => o[k], task = { tokens: 4000, maxOut: 1400, tier: "standard", image: false, sensitive: false }; let n = 0; const ok = m => { n++; console.log("ok   " + m); };
const mem = (slow = 0) => { const m = new Map(); return { m, set: async (k, v) => { await new Promise(r => setTimeout(r, Math.random() * slow)); m.set(k, v); }, list: async ({ prefix }) => { await new Promise(r => setTimeout(r, Math.random() * slow)); return { blobs: [...m.keys()].filter(k => k.startsWith(prefix)).map(key => ({ key })) }; } }; };

assert.equal(limits(E({})).open, false); assert.deepEqual(choose(E(keys), task), []); ok("with keys set and nothing else, no paid model can be chosen");
for (const miss of Object.keys(open)) { const o = { ...keys, ...open }; delete o[miss]; assert.equal(limits(E(o)).open, false, miss); }
for (const [k, v] of [["ALLOW_PAID_AI", "yes"], ["ALLOW_PAID_AI", "1"], ["MONTHLY_AI_BUDGET_USD", "-3"], ["DAILY_AI_BUDGET_USD", "lots"], ["MAX_BILLABLE_REQUEST_USD", "0"], ["ZERO_COST", "of"]]) assert.equal(limits(E({ ...keys, ...open, [k]: v })).open, false, k + "=" + v); ok("each switch missing or misspelt keeps the lock shut");
let c = choose(E({ ...keys, ...open }), task); assert.ok(c.length >= 3 && c[0].worst <= c[1].worst && ["gpt-6-luna", "claude-haiku-5-5"].includes(c[0].model.id)); ok("the cheapest suitable model comes first: " + c.map(x => `${x.model.id} $${x.worst.toFixed(5)}`).join(", "));
c = choose(E({ ...keys, ...open }), { ...task, tier: "advanced" }); assert.ok(c.every(x => x.model.tier === "advanced")); ok("a hard task goes to the advanced models only");
c = choose(E({ ...keys, ...open, AI_QUALITY: '{"gpt-6-luna":0.4,"claude-haiku-5-5":0.9}' }), task); assert.equal(c[0].model.id, "claude-haiku-5-5"); assert.ok(!c.some(x => x.model.id === "gpt-6-luna")); ok("a model that measured below the threshold is skipped, however cheap");
assert.ok(!choose(E({ ...keys, ...open }), { ...task, sensitive: true }).some(x => x.provider.name === "Grok")); ok("private text does not go to a provider whose training terms are unverified");
assert.ok(!choose(E({ ...keys, ...open, OPENAI_MODEL: "gpt-unknown" }), task).some(x => x.model.id === "gpt-unknown")); ok("a model without a known price is never chosen");
assert.deepEqual(choose(E({ ...keys, ...open, MAX_BILLABLE_REQUEST_USD: "0.0000001" }), task), []); ok("a request that could cost more than the limit for one request is not made");
assert.equal(registry(E({ OPENAI_BASE_URL: "https://gw.test/openai" }))[0].url, "https://gw.test/openai/v1/chat/completions"); ok("a gateway's key goes to the gateway's address, not to another");
assert.ok(!JSON.stringify(report(E({ ...keys, ...open }))).includes("sk-")); ok("the status report holds no key");

const env = E({ ...keys, ...open }), st = mem(4), got = await Promise.all(Array.from({ length: 80 }, () => hold(env, st, 0.04))), s = await used(st);
assert.ok(got.filter(Boolean).length === 12 && s.day <= .5 + 1e-9); ok(`80 requests at once: ${got.filter(Boolean).length} let through, ${s.day.toFixed(2)} of 0.50 dollars set aside`);
{ const other = await Promise.all([1, 2, 3, 4].map(k => import(`../ai/lib/providers.mts?instance-${k}`))), sh = mem(4), g = await Promise.all(other.flatMap(o => Array.from({ length: 20 }, () => o.hold(env, sh, 0.04)))), t = await used(sh); assert.ok(g.filter(Boolean).length <= 12 && t.day <= .5 + 1e-9); ok(`the same from four separate instances: ${g.filter(Boolean).length} let through, never over the budget`); }
const s2 = mem(); assert.ok(await hold(env, s2, .05)); await settle(s2, .05, .002); assert.ok(Math.abs((await used(s2)).day - .002) < 1e-6); ok("the real cost replaces the amount set aside");
assert.equal(await hold(env, { set: async () => { throw new Error("down"); }, list: async () => ({ blobs: [] }) }, .01), false); assert.equal(await hold(env, { set: async () => {}, list: async () => { throw new Error("down"); } }, .01), false); ok("if the ledger cannot be written or read, nothing is bought");

/* through the service itself */
const vars = { DATA_AI_STORE: "memory", FREE_AI_KEY: "groq-key", GEMINI_API_KEY: "g-key", ...keys }; globalThis.Netlify = { env: { get: k => vars[k] } };
let hits = [], free = "down", paidStatus = 200;
const sse = (...o) => new Response(o.map(x => "data: " + JSON.stringify(x) + "\n\n").join(""), { headers: { "content-type": "text/event-stream" } });
globalThis.fetch = async (u, i) => { u = String(u.url || u); if (u.includes("datasets.json")) return Response.json({ datasets: [] }); const b = JSON.parse(i.body), h = i.headers; hits.push({ u, b, h });
  const openai = t => Response.json({ choices: [{ finish_reason: "stop", message: { content: t } }], usage: { prompt_tokens: 3000, completion_tokens: 200 } });
  if (/groq|googleapis/.test(u)) return free === "down" ? new Response('{"error":"daily quota exceeded per day"}', { status: 429 }) : openai("free answer from " + (u.includes("groq") ? "groq" : "gemini"));
  if (paidStatus !== 200) return new Response("{}", { status: paidStatus });
  if (u.includes("anthropic")) return b.stream ? sse({ type: "message_start", message: { usage: { input_tokens: 3000 } } }, { type: "content_block_start", index: 0, content_block: { type: "text", text: "" } }, { type: "content_block_delta", index: 0, delta: { type: "text_delta", text: "claude answer" } }, { type: "message_delta", delta: { stop_reason: "end_turn" }, usage: { output_tokens: 200 } }) : Response.json({ content: [{ type: "text", text: "claude answer" }], stop_reason: "end_turn", usage: { input_tokens: 3000, output_tokens: 200 } });
  return openai("paid answer from " + new URL(u).hostname); };
const load = async t => (await import(`../ai/netlify/functions/data-ai.mts?paid-${t}`)).default, ctx = { waitUntil: p => p }, H = { origin: "https://studio.sahillab.com", "content-type": "application/json" };
const post = async (fn, o = {}) => { hits = []; const r = await fn(new Request("https://x/api/data-ai", { method: "POST", headers: H, body: JSON.stringify({ mode: "file", file: { name: "", kind: "none" }, messages: [{ role: "user", content: "What is inflation?" }], ...o }) }), ctx); const t = await r.text(); let j = {}; try { j = JSON.parse(t.trim().split("\n").pop()); } catch {} return { status: r.status, j, t, paid: hits.filter(h => /openai\.com|anthropic|x\.ai/.test(h.u)) }; };
let r = await post(await load("a")); assert.equal(r.paid.length, 0); assert.equal(r.status, 429); ok("free allowance used up, all keys set, settings as shipped: no paid request, and the visitor is asked to try again");
Object.assign(vars, open); vars.ANTHROPIC_API_KEY = ""; r = await post(await load("b")); assert.equal(r.j.provider, "OpenAI"); assert.equal(r.paid[0].b.model, "gpt-6-luna"); assert.equal(r.paid[0].b.store, false); assert.ok(r.paid[0].b.max_completion_tokens && !("temperature" in r.paid[0].b)); assert.ok(r.j.usage.usd > 0 && r.j.usage.usd < .001); ok(`when allowed: OpenAI's format, and the cost is reported (${r.j.usage.usd} dollars)`);
Object.assign(vars, { OPENAI_API_KEY: "", ANTHROPIC_API_KEY: "sk-a" }); r = await post(await load("c")); assert.equal(r.j.provider, "Claude"); assert.equal(r.paid[0].h["x-api-key"], "sk-a"); assert.equal(r.paid[0].h["anthropic-version"], "2023-06-01"); assert.ok(r.t.includes("claude answer")); r = await post(await load("c2"), { stream: true }); assert.ok(r.t.includes("claude answer") && r.j.t === "done" && r.j.usage.usd > 0); ok("Claude's Messages format, plain and streamed");
Object.assign(vars, { ANTHROPIC_API_KEY: "", XAI_API_KEY: "sk-x" }); r = await post(await load("d")); assert.equal(r.j.provider, "Grok"); assert.equal(r.paid[0].u, "https://api.x.ai/v1/chat/completions"); ok("Grok's format");
r = await post(await load("e"), { options: { sensitive: true } }); assert.equal(r.paid.length, 0); assert.ok(!hits.some(h => h.u.includes("googleapis"))); ok("text marked private goes neither to Gemini's free quota nor to Grok");
vars.ALLOW_PROVIDER_FALLBACK = "false"; r = await post(await load("f")); assert.equal(r.paid.length, 0); delete vars.ALLOW_PROVIDER_FALLBACK; ok("ALLOW_PROVIDER_FALLBACK=false stops the step from free to paid");
free = "up"; r = await post(await load("g")); assert.equal(r.paid.length, 0); assert.ok(r.t.includes("free answer")); ok("while a free service answers, nothing is bought even when buying is allowed");
free = "down"; paidStatus = 500; const f5 = await load("h"); for (let k = 0; k < 4; k++) await post(f5); assert.equal((await post(f5)).paid.length, 0); ok("a paid provider that keeps failing is rested instead of being asked again and again");
console.log(`\n${n} checks passed, all with stand-ins`);
