# Data AI Studio cloud routing

The existing Netlify Claude configuration is required. Standard Studio requests with options.studio enabled use OpenAI when the four server variables below are configured. Research, Deep and images stay on Claude. The Open Data Company chat and site search keep their existing routes. Studio sends prompts, saved context, file summaries, tool results and any attached images to hosted services in automatic mode. Local and built-in modes bypass generation on the server.

Set STUDIO_OPENAI_KEY in the Netlify function secret store, STUDIO_OPENAI_MODEL to a Chat Completions model with function calling and streaming, and STUDIO_OPENAI_PRICE_IN and STUDIO_OPENAI_PRICE_OUT to its current USD rates per million tokens. Leave them unset to keep Claude first. Never put secrets in GitHub Pages. Redeploy the ai directory using the existing deployment workflow after changing function settings.

The shared day and month allowances apply. A conservative estimate reserves capacity before an OpenAI request. On rejection, Claude may retry if there is room and no text was shown. Ambiguous failures keep the reservation. The existing free backup can still answer after budget exhaustion. Provider-side spending limits are advised because multiple function instances can run concurrently.

Run node tests/check_ai_service.mjs and node tests/check_studio_provider.mjs at the repository root after npm ci in ai. Both use stand-ins. No questions, answers or attachments feed the training job.

## Free AI services (answer first, at no cost)

The function tries a chain of free services before Claude: Gemini first for files and pictures, Groq first for quick chat, then OpenRouter, NVIDIA, SambaNova and Cloudflare. When one service is full, out of its daily allowance or down, the next one answers; a full service is rested for as long as it asked. Claude is used only when every free service has failed and the day's allowance has room. Set `FREE_FIRST=off` to put Claude back in front.

A service is used once its key is set in Netlify (Project configuration → Environment variables). Keys stay on Netlify, never in GitHub:

| Variable | Where to get it (free, no card) | Model variable |
|---|---|---|
| `GEMINI_API_KEY` | aistudio.google.com → Get API key | `GEMINI_MODEL` (comma-separated, tried in turn; default `gemini-4-hydrogen,gemini-flash-latest`) |
| `FREE_AI_KEY` (or `GROQ_API_KEY`) | console.groq.com → API Keys | `FREE_AI_MODEL`, `FREE_AI_VISION_MODEL` |
| `OPENROUTER_API_KEY` | openrouter.ai → Keys | `OPENROUTER_MODEL` (default `openrouter/free`) |
| `NVIDIA_API_KEY` | build.nvidia.com → Get API key | `NVIDIA_MODEL` |
| `SAMBANOVA_API_KEY` | cloud.sambanova.ai → API keys | `SAMBANOVA_MODEL` |
| `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` | dash.cloudflare.com → Workers AI | `CLOUDFLARE_MODEL` |

Free model names change often: change the model variable, no code change needed. The default order is the fastest first: Groq (three models, each with its own per-minute allowance), Cloudflare, Gemini, SambaNova, OpenRouter, then NVIDIA (reliable but 15–30 s a step). A service out of its daily allowance is skipped until the next day on every instance. `FREE_ORDER` (e.g. `Gemini,Groq,OpenRouter`) changes the order. `GET /api/data-ai?probe=free` checks every key with a one-word call and says which services answer. Checked by `node tests/check_free_chain.mjs`.

## Who may call it

A POST, or a `?probe=` check, must come from one of the addresses in `ORIGINS`; a browser adds that by itself. From a terminal, send it: `curl -H "Origin: https://studio.sahillab.com" "https://open-data-ai.netlify.app/api/data-ai?probe=free"`. This keeps casual scripts off the allowance. It is not a login: a script can send the same header, so the rate limit and the daily and monthly budget remain the real guard.

## Code requests

A request with `options.task: "code"` (the studio's Python, R, Stata, SPSS and Excel boxes) goes through the usual chain with no tools, so the reply is code and not a tool call.

Optional: set `CODE_MODEL=thinkingmachines/inkling-2-mini` and redeploy to try Inkling 2 Mini first, hosted by NVIDIA on the existing `NVIDIA_API_KEY`. It gets at most 12 seconds, then the usual chain answers. It is off by default: on 22 December 2026 NVIDIA's free endpoint answered 0 of 10 test requests in time.

## The zero-cost lock

`ZERO_COST` decides whether a paid model may ever be called. Unset, it is `studio`.

| Value | Data AI Studio | Open Data Company's chat and site search |
|---|---|---|
| `studio` (default) | Free services only. If all of them fail, the visitor is told to try again | Unchanged: Claude inside the daily and monthly budget, then the free services |
| `all` | Free services only | Free services only; site search is off |
| `off` | Paid routes allowed, inside the budgets | Unchanged |

Any other value counts as `all`. The lock is checked again at the two places where a paid request would be sent. `node tests/check_zero_cost.mjs` sets every paid key, takes every free service down, and checks that no paid address is called.

## Many people at once

`node tests/check_load.mjs [people]` sends the function many requests at the same moment, with stand-in AI services. On 24 December 2026, on a two-core machine: 200 people asking the same question about their own files all got their own answer, half within 0.4 s and 95% within 0.6 s (the stand-in itself takes 0.15 to 0.4 s). With the free services full after 30 calls, 30 were answered, 170 were told plainly to wait, and no paid address was called. Nobody received another person's data in 900 requests.

This measures one instance of this function. It says nothing about the speed or the real limits of the free AI services, or about Netlify, which were not load-tested: that would use up the day's free allowance for real visitors.

## Paid providers, shut by default (28 Dec 2026)

`ai/lib/providers.mts` can call OpenAI, Claude, Grok and a billed Gemini project directly. As shipped, none is ever called. A paid model is asked only when every free service has failed **and** all of these are set in Netlify:

| Variable | Shipped | To open |
|---|---|---|
| `ALLOW_PAID_AI` | false | `true` |
| `ZERO_COST` | studio | `off` (this also reopens the older paid routes above, inside `DATA_AI_DAILY_USD` and `DATA_AI_MONTHLY_USD`) |
| `MONTHLY_AI_BUDGET_USD`, `DAILY_AI_BUDGET_USD`, `MAX_BILLABLE_REQUEST_USD` | 0 | amounts in dollars |
| `ALLOW_PROVIDER_FALLBACK` | true | `false` stops the step from free to paid |
| `ALLOW_RAW_DATA_CLOUD_UPLOAD` | false | `true` lets the model ask for rows of a table |

Keys: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `XAI_API_KEY`, `GEMINI_PAID_API_KEY`. Model names and prices are variables too (see the top of the file). A model without a known price is never called.

- The most a call can cost is written to the ledger before the call and corrected afterwards. The total is read after writing, so requests at the same moment cannot go over the budget together.
- A free service that reports a cost above zero is rested for 30 days. Only OpenRouter reports this. **Whether the Gemini, Groq, NVIDIA and Cloudflare accounts are free is set in those accounts, and this code cannot see it.** Check that no billing is attached.
- Requests the studio marks as private go only to services whose terms rule out training on them (Groq, Cloudflare). Gemini's unpaid quota is left out: its terms say requests are used to improve Google's products and ask for no personal or confidential text.
- A service that fails three times in a row rests for two minutes.

`GET /api/data-ai` lists each provider, whether it is active and why not. `node tests/check_paid_guard.mjs` checks all of this with stand-ins: no provider here has been tried with a real key.
