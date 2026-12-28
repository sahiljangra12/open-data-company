/* The paid AI providers: what each one is, what it costs, and the lock that keeps all of them shut.

   Nothing in this file runs a paid request unless every one of these is true, checked here on the server for each request:
     ALLOW_PAID_AI=true, ZERO_COST=off, and MONTHLY_AI_BUDGET_USD, DAILY_AI_BUDGET_USD and MAX_BILLABLE_REQUEST_USD above zero.
   Unset, misspelt or negative values count as "no" and as zero. A key alone opens nothing: Netlify's AI Gateway can add
   OPENAI_API_KEY, ANTHROPIC_API_KEY and their base addresses to a site by itself.

     OPENAI_API_KEY      OPENAI_MODEL,    OPENAI_ADVANCED_MODEL      (OPENAI_BASE_URL is honoured)
     ANTHROPIC_API_KEY   ANTHROPIC_MODEL, ANTHROPIC_ADVANCED_MODEL   (ANTHROPIC_BASE_URL is honoured)
     XAI_API_KEY         XAI_MODEL,       XAI_ADVANCED_MODEL
     GEMINI_PAID_API_KEY GEMINI_PAID_MODEL, GEMINI_PAID_ADVANCED_MODEL   a key of a project WITH billing; GEMINI_API_KEY stays the free route
     <NAME>_PRICE_IN / _PRICE_OUT and <NAME>_ADVANCED_PRICE_IN / _OUT    dollars per million tokens (NAME: OPENAI, ANTHROPIC, XAI, GEMINI_PAID)
     AI_QUALITY          optional JSON of measured scores, e.g. {"claude-haiku-5-5":0.93}; a model below AI_QUALITY_MIN (0.8) is skipped
   A model whose price is not known is never called. */
export type Env = (k: string) => string | undefined;
export type Tier = "standard" | "advanced";
export type Model = { id: string; tier: Tier; in: number; out: number };
export type Provider = { name: string; env: string; kind: "openai" | "anthropic"; url: string; key: string; models: Model[]; vision: boolean; tools: boolean; stream: boolean; context: number; training: "no" | "yes" | "unverified"; headers?: Record<string, string> };

/* Published prices, read from the providers' own pages on 28 Dec 2026. Prompts here stay far under 100,000 tokens, where some of them rise. */
const KNOWN: Record<string, [number, number]> = {
  "gpt-6-luna": [0.10, 0.50], "gpt-6.1-terra": [1, 5], "gpt-6.2-sol": [2, 10],
  "claude-haiku-5-5": [0.10, 0.50], "claude-sonnet-5-6": [2, 10], "claude-opus-5-6": [4, 20],
  "grok-4.7": [2, 6],
};
const money = (v: string | undefined) => { const n = Number(v); return v !== undefined && v.trim() !== "" && Number.isFinite(n) && n > 0 ? n : 0; };

export type Limits = { open: boolean; why: string; month: number; day: number; request: number; fallback: boolean };
export function limits(env: Env): Limits {
  const month = money(env("MONTHLY_AI_BUDGET_USD")), day = money(env("DAILY_AI_BUDGET_USD")), request = money(env("MAX_BILLABLE_REQUEST_USD"));
  const why = (env("ALLOW_PAID_AI") || "").trim().toLowerCase() !== "true" ? "ALLOW_PAID_AI is not true" : (env("ZERO_COST") || "").trim().toLowerCase() !== "off" ? "the zero-cost lock is on"
    : !month ? "the monthly budget is zero" : !day ? "the daily budget is zero" : !request ? "the limit for one request is zero" : "";
  return { open: !why, why, month, day, request, fallback: (env("ALLOW_PROVIDER_FALLBACK") || "true").trim().toLowerCase() !== "false" };
}

export function registry(env: Env): Provider[] {
  const models = (e: string, standard: string, advanced: string): Model[] => ([["standard", env(`${e}_MODEL`) || standard, `${e}_PRICE`], ["advanced", env(`${e}_ADVANCED_MODEL`) || advanced, `${e}_ADVANCED_PRICE`]] as [Tier, string, string][])
    .filter(([, id]) => id).map(([tier, id, p]) => ({ id, tier, in: money(env(p + "_IN")) || (KNOWN[id] || [0, 0])[0], out: money(env(p + "_OUT")) || (KNOWN[id] || [0, 0])[1] }));
  const at = (base: string | undefined, standard: string, path: string) => (base || standard).replace(/\/+$/, "") + path;
  const openai = env("OPENAI_BASE_URL");
  return [
    { name: "OpenAI", env: "OPENAI_API_KEY", kind: "openai", url: openai ? at(openai, "", /\/v1\/?$/.test(openai) ? "/chat/completions" : "/v1/chat/completions") : "https://api.openai.com/v1/chat/completions", key: env("OPENAI_API_KEY") || "", models: models("OPENAI", "gpt-6-luna", "gpt-6.2-sol"), vision: true, tools: true, stream: true, context: 272000, training: "no" },
    { name: "Claude", env: "ANTHROPIC_API_KEY", kind: "anthropic", url: at(env("ANTHROPIC_BASE_URL"), "https://api.anthropic.com", "/v1/messages"), key: env("ANTHROPIC_API_KEY") || "", models: models("ANTHROPIC", "claude-haiku-5-5", "claude-sonnet-5-6"), vision: true, tools: true, stream: true, context: 1000000, training: "no" },
    { name: "Gemini (paid)", env: "GEMINI_PAID_API_KEY", kind: "openai", url: "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", key: env("GEMINI_PAID_API_KEY") || "", models: models("GEMINI_PAID", "", ""), vision: true, tools: true, stream: true, context: 1000000, training: "no" },
    { name: "Grok", env: "XAI_API_KEY", kind: "openai", url: "https://api.x.ai/v1/chat/completions", key: env("XAI_API_KEY") || "", models: models("XAI", "grok-4.7", "grok-4.7"), vision: true, tools: true, stream: true, context: 500000, training: "unverified" },
  ];
}
/* What the page and the owner may know: never a key, only whether one is set. */
export function report(env: Env) {
  const L = limits(env);
  return registry(env).map(p => { const priced = p.models.filter(m => m.in && m.out); return { name: p.name, active: L.open && !!p.key && priced.length > 0, why: !p.key ? `${p.env} is not set` : !priced.length ? "no model with a known price" : L.why || "ready", models: p.models.map(m => ({ id: m.id, tier: m.tier, usd_per_million: m.in && m.out ? [m.in, m.out] : null })), vision: p.vision, tools: p.tools, stream: p.stream, context: p.context, training_on_requests: p.training }; });
}

export type Task = { tokens: number; maxOut: number; tier: Tier; image: boolean; sensitive: boolean };
export type Choice = { provider: Provider; model: Model; worst: number };
/* The cheapest models that can do the task and are good enough, cheapest first. "worst" is the most the call can cost. */
export function choose(env: Env, t: Task, resting: (name: string) => boolean = () => false): Choice[] {
  const L = limits(env); if (!L.open) return [];
  let q: Record<string, number> = {}; try { q = JSON.parse(env("AI_QUALITY") || "{}"); } catch { q = {}; }
  const min = money(env("AI_QUALITY_MIN")) || 0.8, out: Choice[] = [];
  for (const provider of registry(env)) {
    if (!provider.key || resting(provider.name) || (t.image && !provider.vision) || (t.sensitive && provider.training !== "no") || t.tokens + t.maxOut > provider.context) continue;
    for (const model of provider.models) {
      if (!model.in || !model.out || (t.tier === "advanced" && model.tier !== "advanced") || (typeof q[model.id] === "number" && q[model.id] < min)) continue;
      const worst = (t.tokens * model.in + t.maxOut * model.out) / 1e6;
      if (worst <= L.request) out.push({ provider, model, worst });
    }
  }
  return out.sort((a, b) => a.worst - b.worst || (q[b.model.id] || 0) - (q[a.model.id] || 0)).filter((c, i, a) => a.findIndex(x => x.provider.name === c.provider.name && x.model.id === c.model.id) === i);
}

/* ---------- the ledger ----------
   One small entry for each amount, never rewritten. The most a call can cost is written down FIRST and the total read
   afterwards, own entry included: two requests at the same moment both see both amounts, so at worst both are refused,
   and together they can never go over. Any doubt (the store does not answer) means no. */
export type Store = { set: (k: string, v: string) => Promise<unknown>; list: (o: { prefix: string }) => Promise<{ blobs: { key: string }[] }> };
const entry = (usd: number) => { const n = new Date(), i = n.toISOString(); return `paid/${i.slice(0, 7)}/${i.slice(8, 10)}/${n.getTime()}-${Math.random().toString(36).slice(2, 10)}_${Math.round(usd * 1e6)}`; };
export async function used(store: Store) {
  const i = new Date().toISOString(), pre = `paid/${i.slice(0, 7)}/`, { blobs } = await store.list({ prefix: pre }); let month = 0, day = 0;
  for (const b of blobs) { const n = Number(b.key.split("_").pop()); if (!Number.isFinite(n)) throw new Error("unreadable ledger entry"); month += n / 1e6; if (b.key.startsWith(pre + i.slice(8, 10) + "/")) day += n / 1e6; }
  return { month, day };
}
let queue: Promise<unknown> = Promise.resolve();                  // requests of one instance ask in turn, so a burst does not refuse itself
export function hold(env: Env, store: Store, usd: number): Promise<boolean> { const run = queue.then(() => holdNow(env, store, usd)); queue = run.catch(() => {}); return run; }
async function holdNow(env: Env, store: Store, usd: number): Promise<boolean> {
  const L = limits(env); if (!L.open || !(usd > 0) || usd > L.request) return false;
  const up = Math.ceil(usd * 1e6) / 1e6;
  try {
    await store.set(entry(up), "1"); const s = await used(store), over = 1e-9;
    if (s.month <= L.month + over && s.day <= L.day + over) return true;
    await store.set(entry(-up), "1"); return false;
  } catch { return false; }                                       // an amount that was written stays written: too careful rather than too free
}
export const settle = (store: Store, held: number, real: number) => store.set(entry(real - Math.ceil(held * 1e6) / 1e6), "1");

/* ---------- Claude's own format (Messages API) ---------- */
export async function callClaude(c: Choice, system: string, messages: unknown[], tools: { name: string; description?: string; input_schema: unknown }[], maxOut: number, onText: ((p: string) => void) | undefined, signal: AbortSignal, wrote: () => void) {
  const r = await fetch(c.provider.url, { method: "POST", signal, headers: { "content-type": "application/json", "x-api-key": c.provider.key, "anthropic-version": "2023-06-01" },
    body: JSON.stringify({ model: c.model.id, max_tokens: maxOut, system, messages, ...(tools.length ? { tools } : {}), thinking: { type: "disabled" }, stream: !!onText }) });
  if (!r.ok) throw Object.assign(new Error(`Claude ${r.status}: ${(await r.text()).slice(0, 200)}`), { status: r.status });
  if (!onText || !r.body) { const j: any = await r.json(); return { content: j.content || [], stop_reason: j.stop_reason, usage: { input_tokens: j.usage?.input_tokens, output_tokens: j.usage?.output_tokens } }; }
  const content: any[] = [], usage: any = {}; let stop = "", buf = ""; const reader = r.body.getReader(), dec = new TextDecoder();
  for (;;) {
    const { value, done } = await reader.read(); if (done) break; buf += dec.decode(value, { stream: true }); let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (!line.startsWith("data:")) continue; let o: any; try { o = JSON.parse(line.slice(5)); } catch { continue; }
      if (o.type === "error") throw Object.assign(new Error("Claude stopped: " + (o.error && o.error.type)), { status: 502 });
      if (o.type === "message_start") usage.input_tokens = o.message?.usage?.input_tokens;
      if (o.type === "content_block_start") content[o.index] = o.content_block.type === "tool_use" ? { ...o.content_block, input: "" } : { ...o.content_block };
      if (o.type === "content_block_delta") { const b = content[o.index]; if (o.delta.type === "text_delta") { b.text = (b.text || "") + o.delta.text; wrote(); onText(o.delta.text); } if (o.delta.type === "input_json_delta") b.input += o.delta.partial_json; }
      if (o.type === "message_delta") { stop = o.delta?.stop_reason || stop; usage.output_tokens = o.usage?.output_tokens; }
    }
  }
  for (const b of content) if (b && b.type === "tool_use") { try { b.input = JSON.parse(b.input || "{}"); } catch { b.input = {}; } }
  if (!stop) throw Object.assign(new Error("Claude's answer broke off"), { status: 502 });
  return { content: content.filter(Boolean), stop_reason: stop, usage };
}
