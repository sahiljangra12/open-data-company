// Node 22+. No provider traffic or credentials needed.
import assert from "node:assert/strict";
const vars = { DATA_AI_STORE:"memory", ANTHROPIC_API_KEY:"test", STUDIO_OPENAI_KEY:"test-studio",
  STUDIO_OPENAI_MODEL:"test-model", STUDIO_OPENAI_PRICE_IN:"1", STUDIO_OPENAI_PRICE_OUT:"2",
  DATA_AI_MONTHLY_USD:"2", DATA_AI_DAILY_USD:"1", ZERO_COST:"off" };   // this file tests the paid route, which the zero-cost lock closes by default
globalThis.Netlify = {env:{get:k=>vars[k]}};
const waits = [], ctx = { waitUntil:p=>waits.push(p) };
const fixture = {mode:"file", options:{studio:true}, file:{kind:"table",name:"sales.csv",brief:"sales (number)"},
  messages:[{role:"user",content:"Sum sales"}]};
let calls = 0, mode = "tools";
globalThis.fetch = async (url, init) => {
  assert.equal(url,"https://api.openai.com/v1/chat/completions");
  calls++;
  const body = JSON.parse(init.body);
  assert.equal(init.headers.authorization,"Bearer test-studio");
  assert.equal(body.store,false);
  assert.ok(body.tools.some(t=>t.function.name==="aggregate"));
  if (mode==="tools") return Response.json({choices:[{finish_reason:"tool_calls", message:{tool_calls:[
    {id:"one",function:{name:"aggregate",arguments:'{"stat":"sum","measure":"sales"}'}}]}}],
    usage:{prompt_tokens:500,completion_tokens:10}});
  assert.equal(body.messages.at(-1).tool_call_id,"one");
  assert.ok(body.stream_options.include_usage);
  return new Response('data: {"choices":[{"delta":{"content":"Sales total 42."},"finish_reason":"stop"}]}\n\ndata: {"choices":[],"usage":{"prompt_tokens":700,"completion_tokens":20}}\n\ndata: [DONE]\n\n');
};
async function query(fn, data) {
  const r = await fn(new Request("https://x/api/data-ai",{method:"POST",headers:{origin:"https://sahiljangra12.github.io","content-type":"application/json"},body:JSON.stringify(data)}),ctx);
  const text = await r.text();
  await Promise.all(waits);
  return JSON.parse(text.trim().split("\n").at(-1));
}
const fn = (await import("../ai/netlify/functions/data-ai.mts")).default;
const first = await query(fn,fixture);
assert.equal(first.provider,"OpenAI");
assert.equal(first.usage.usd,0.00052);
assert.equal(first.content[0].input.measure,"sales");
mode = "stream";
const final = await query(fn,{...fixture,stream:true,messages:[...fixture.messages,{role:"assistant",content:first.content},
  {role:"user",content:[{type:"tool_result",tool_use_id:"one",content:"42"}]}]});
assert.equal(final.content[0].text,"Sales total 42.");
assert.equal(final.usage.usd,0.00074);
vars.DATA_AI_DAILY_USD="0.00001";
const capped = (await import("../ai/netlify/functions/data-ai.mts?cap")).default;
assert.equal((await query(capped,fixture)).reason,"budget");
assert.equal(calls,2);
console.log("OK: authenticated tool call, streamed result, cost accounting, spending limit");
