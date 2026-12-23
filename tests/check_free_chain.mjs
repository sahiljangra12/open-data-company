// Node 22+. Checks the chain of free AI services in ai/netlify/functions/data-ai.mts with stand-ins: no keys, no traffic.
//   cd ai && npm ci && cd .. && node tests/check_free_chain.mjs
import assert from "node:assert/strict";
const vars = { DATA_AI_STORE: "memory", GEMINI_API_KEY: "g-key", FREE_AI_KEY: "groq-key", OPENROUTER_API_KEY: "or-key",
  NVIDIA_API_KEY: "nv-key", DATA_AI_DAILY_USD: "1", DATA_AI_MONTHLY_USD: "1" };
globalThis.Netlify = { env: { get: k => vars[k] } };
const host = u => new URL(u).hostname.split(".").slice(-2, -1)[0];          // generativelanguage.googleapis.com -> googleapis
const hits = [], plan = {};                                                   // plan[host] = list of statuses to answer with, in turn
globalThis.fetch = async (url, init) => {
  if (String(url).includes("datasets.json")) return Response.json({ datasets: [] });
  const h = host(String(url)), body = JSON.parse(init.body);
  hits.push({ h, model: body.model, tools: !!body.tools, auth: init.headers.authorization, pic: JSON.stringify(body.messages).includes("image_url"), referer: init.headers["HTTP-Referer"] });
  const status = (plan[h] || []).shift() || 200;
  if (status === 429) return new Response("{}", { status, headers: { "retry-after": "20" } });
  if (status !== 200) return new Response("{}", { status });
  return Response.json({ choices: [{ finish_reason: "stop", message: { content: `answer from ${h}` } }], usage: { prompt_tokens: 10, completion_tokens: 5 } });
};
const ctx = { waitUntil: () => {} };
const load = async tag => (await import(`../ai/netlify/functions/data-ai.mts?${tag}`)).default;
const post = async (fn, body) => { const r = await fn(new Request("https://x/api/data-ai", { method: "POST", headers: { origin: "https://sahiljangra12.github.io", "content-type": "application/json" }, body: JSON.stringify(body) }), ctx); return { status: r.status, j: await r.json() }; };
const table = { mode: "file", file: { name: "s.csv", kind: "table", brief: "sales (number)" }, messages: [{ role: "user", content: "Average sales?" }] };
const chat = { mode: "file", file: { name: "", kind: "none" }, messages: [{ role: "user", content: "What is machine learning?" }] };

let fn = await load("a");
let r = await post(fn, table);
assert.equal(r.j.provider, "Groq"); assert.equal(hits[0].model, "openai/gpt-oss-120b"); assert.equal(hits[0].auth, "Bearer groq-key");
console.log("ok   a file question goes to the fastest service (Groq) first, with no Claude key needed");

hits.length = 0; r = await post(fn, chat);
assert.equal(r.j.provider, "Groq"); assert.equal(hits[0].h, "groq");
console.log("ok   a quick question with no file goes to Groq first");

hits.length = 0; plan.groq = [429, 200]; r = await post(fn, table);
assert.deepEqual(hits.map(x => x.model), ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]); assert.equal(r.j.provider, "Groq");
console.log("ok   a Groq model over its minute's allowance hands over to Groq's next model (each has its own allowance)");

fn = await load("a2"); hits.length = 0; plan.groq = [404, 200]; r = await post(fn, table);
assert.deepEqual(hits.map(x => x.model), ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]); assert.equal(r.j.provider, "Groq");
console.log("ok   a retired model falls back to the next name");

fn = await load("b"); hits.length = 0; plan.groq = [429, 429, 429, 429]; r = await post(fn, table);
assert.equal(r.j.provider, "OpenRouter"); assert.deepEqual(hits.map(x => x.h), ["groq", "groq", "groq", "groq", "openrouter"]);
hits.length = 0; r = await post(fn, table);
assert.deepEqual(hits.map(x => x.h), ["openrouter"]);
console.log("ok   a full service hands over to the next, and is rested afterwards");

fn = await load("c"); hits.length = 0; plan.groq = [500, 500, 500, 500]; plan.openrouter = [429]; r = await post(fn, table);
assert.equal(r.j.provider, "Gemini"); assert.equal(hits.find(x => x.h === "openrouter").referer, "https://sahiljangra12.github.io/data-ai-studio/");
console.log("ok   two failures in a row still end with an answer (Gemini)");

fn = await load("c2"); hits.length = 0; globalThis.__daily = true; plan.groq = [429, 429, 429, 429];
const realFetch = globalThis.fetch; globalThis.fetch = async (u, i) => { const h = host(String(u)); if (h === "groq" && (plan.groq || []).length) { plan.groq.shift(); hits.push({ h }); return new Response('{"error":{"message":"Rate limit reached: tokens per day (TPD)"}}', { status: 429 }); } return realFetch(u, i); };
r = await post(fn, table); hits.length = 0; r = await post(fn, table); globalThis.fetch = realFetch;
assert.ok(!hits.some(x => x.h === "groq"), "a service out of its daily allowance is skipped");
console.log("ok   a service out of its daily allowance is skipped until tomorrow");

fn = await load("d"); hits.length = 0; plan.groq = [429, 429, 429, 429]; plan.googleapis = [429, 429]; plan.openrouter = [429]; plan.nvidia = [429, 429]; r = await post(fn, table);
assert.equal(r.status, 429); assert.equal(r.j.reason, "slow"); assert.ok(r.j.wait > 0 && r.j.wait <= 65);
console.log("ok   with every free service full and no Claude key, the page is told how long to wait");

fn = await load("e"); hits.length = 0;
r = await post(fn, { mode: "file", file: { name: "p.png", kind: "image", brief: "A photo.", image: { media_type: "image/png", data: "iVBORw0KGgo" + "A".repeat(500) } }, messages: [{ role: "user", content: "What is this?" }] });
assert.equal(r.j.provider, "Gemini"); assert.ok(hits[0].pic);
hits.length = 0; plan.googleapis = [429, 429];
r = await post(fn, { mode: "file", file: { name: "p.png", kind: "image", brief: "A photo.", image: { media_type: "image/png", data: "iVBORw0KGgo" + "A".repeat(500) } }, messages: [{ role: "user", content: "What is this?" }] });
assert.equal(hits.at(-1).h, "groq"); assert.equal(hits.at(-1).model, "qwen/qwen3.8-27b");
console.log("ok   pictures go only to services that can read them (Gemini, then Groq's vision model)");

vars.SAMBANOVA_API_KEY = "sn-key"; fn = await load("e2"); hits.length = 0; plan.googleapis = [429, 429]; plan.groq = [429, 429, 429, 429]; plan.openrouter = [429]; plan.nvidia = [429, 429]; plan.sambanova = [402];
r = await post(fn, table); hits.length = 0; r = await post(fn, table);
assert.ok(!hits.some(x => x.h === "sambanova"));
console.log("ok   a service that asks for payment is skipped afterwards");
delete vars.SAMBANOVA_API_KEY;
const g = await (await fn(new Request("https://x/api/data-ai", { headers: { origin: "https://sahiljangra12.github.io" } }), ctx)).json();
assert.deepEqual(g.free, ["Gemini", "Groq", "OpenRouter", "NVIDIA", "SambaNova"]); assert.ok(g.ai && g.free_first);
vars.ANTHROPIC_API_KEY = "test"; vars.ANTHROPIC_BASE_URL = "http://127.0.0.1:9"; fn = await load("odc"); hits.length = 0;
await post(fn, { messages: [{ role: "user", content: "India life expectancy?" }] }).catch(() => {});
assert.ok(!hits.some(x => x.h === "googleapis"), "Open Data Company chat should try Claude before Gemini");
delete vars.ANTHROPIC_API_KEY; delete vars.ANTHROPIC_BASE_URL;
console.log("ok   Open Data Company's own chat keeps Claude first");
console.log("ok   the health check lists the free services that have keys");

const code = { ...table, options: { task: "code" } };
fn = await load("g0"); hits.length = 0; r = await post(fn, code); assert.equal(hits[0].h, "groq"); assert.equal(hits[0].tools, false);
console.log("ok   a code request goes to Groq, without tools, while Inkling is off (the default)");
vars.CODE_MODEL = "thinkingmachines/inkling-2-mini";
fn = await load("g"); hits.length = 0; r = await post(fn, code);
assert.equal(hits.length, 1); assert.equal(hits[0].model, "thinkingmachines/inkling-2-mini"); assert.equal(hits[0].auth, "Bearer nv-key"); assert.equal(hits[0].tools, false); assert.equal(r.j.provider, "NVIDIA");
hits.length = 0; await post(fn, table); assert.equal(hits[0].h, "groq");
console.log("ok   a code request goes to Inkling 2 Mini, without tools; other questions still go to Groq");
hits.length = 0; plan.nvidia = [429]; r = await post(fn, code);
assert.deepEqual(hits.map(x => x.h), ["nvidia", "groq"]); assert.equal(r.j.provider, "Groq"); assert.equal(hits[1].tools, false);   // no tools for code, whichever service writes it: with tools, models call run_python and the studio gets no code
hits.length = 0; await post(fn, code); assert.equal(hits[0].h, "groq");
console.log("ok   when Inkling is full, Groq writes the code and Inkling is rested");
{ fn = await load("g2"); hits.length = 0; const real = globalThis.fetch; globalThis.fetch = async (u, i) => { if (host(String(u)) === "nvidia") throw new DOMException("The operation timed out.", "TimeoutError"); return real(u, i); };
  r = await post(fn, code); globalThis.fetch = real; assert.equal(r.j.provider, "Groq"); }
console.log("ok   when Inkling is too slow, Groq writes the code");
vars.CODE_MODEL = "off"; fn = await load("g3"); hits.length = 0; await post(fn, code); assert.equal(hits[0].h, "groq"); delete vars.CODE_MODEL;
console.log("ok   CODE_MODEL=off removes Inkling");

vars.ANTHROPIC_API_KEY = "test"; vars.ANTHROPIC_BASE_URL = "http://127.0.0.1:9"; vars.FREE_FIRST = "off";
fn = await load("f"); hits.length = 0;
const gh = await (await fn(new Request("https://x/api/data-ai", { headers: { origin: "https://sahiljangra12.github.io" } }), ctx)).json();
assert.equal(gh.free_first, false);
console.log("ok   FREE_FIRST=off puts Claude back in front");
console.log("all free-chain checks passed");
