"""Sends each request to each model and saves the replies. Runs no model-written code (score.py does that, in a job without keys).
Keys come from the environment only and are never printed. Uses free services only."""
import json, os, time, urllib.error, urllib.request
from cases import cases, table
NV, GQ = os.environ.get("NVIDIA_URL", "https://integrate.api.nvidia.com/v1/chat/completions"), os.environ.get("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions")
MODELS = [("Inkling 2 Mini (NVIDIA)", NV, "NVIDIA_API_KEY", "thinkingmachines/inkling-2-mini"), ("gpt-oss-120b (Groq, used now)", GQ, "GROQ_API_KEY", "openai/gpt-oss-120b")]
WAIT = 60   # longer than the studio allows (12 s for Inkling), so that a slow answer can still be judged for quality
def brief(d):   # the studio's own wording (assist.js, cloud()), plus one line so the answer can be checked
    kind = lambda c: "num" if d[c].dtype.kind in "if" else "date" if c == "order_date" else "cat"
    cols = [f"{c} ({kind(c)}" + (": " + ", ".join(map(str, d[c].value_counts().index[:6])) if kind(c) == "cat" else "") + ")" for c in d.columns]
    return ("Write Python with pandas (the DataFrame is `df`; statsmodels and scipy are available) code for the request. Reply with one fenced code block only, using the exact variable names below, no tools, no explanation.\n"
            f"Store the final answer as a single number in a variable named `result`.\n{len(d)} rows. Variables:\n" + "\n".join(cols))
def call(url, key, model, sys, q):
    body = json.dumps(dict(model=model, messages=[dict(role="system", content=sys), dict(role="user", content=q)], max_tokens=4000, reasoning_effort="low")).encode()
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, {"content-type": "application/json", "authorization": "Bearer " + key, "user-agent": "data-ai-studio-test"}), timeout=WAIT) as r: j = json.load(r)
        return dict(text=j["choices"][0]["message"].get("content") or "", seconds=round(time.time() - t, 2))
    except urllib.error.HTTPError as e: return dict(error=f"HTTP {e.code}", seconds=round(time.time() - t, 2))
    except Exception as e: return dict(error=type(e).__name__, seconds=round(time.time() - t, 2))
def main():
    d = table(); sys, out = brief(d), []
    for name, url, var, model in MODELS:
        key = os.environ.get(var, "")
        if not key: print(f"::warning::{var} is not set, so {name} was not tested"); continue
        for i, q, _ in cases(d):
            r = call(url, key, model, sys, q); out.append(dict(model=name, id=i, **r)); print(name, i, r.get("error", "answered"), r["seconds"], "s", flush=True)
            time.sleep(float(os.environ.get("PAUSE", 8)))   # stays inside the free per-minute limits
    json.dump(out, open("replies.json", "w"), indent=1)
main()
