# Data AI Studio cloud routing

The existing Netlify Claude configuration is required. Standard Studio requests with options.studio enabled use OpenAI when the four server variables below are configured. Research, Deep and images stay on Claude. The Open Data Company chat and site search keep their existing routes. Studio sends prompts, saved context, file summaries, tool results and any attached images to hosted services in automatic mode. Local and built-in modes bypass generation on the server.

Set STUDIO_OPENAI_KEY in the Netlify function secret store, STUDIO_OPENAI_MODEL to a Chat Completions model with function calling and streaming, and STUDIO_OPENAI_PRICE_IN and STUDIO_OPENAI_PRICE_OUT to its current USD rates per million tokens. Leave them unset to keep Claude first. Never put secrets in GitHub Pages. Redeploy the ai directory using the existing deployment workflow after changing function settings.

The shared day and month allowances apply. A conservative estimate reserves capacity before an OpenAI request. On rejection, Claude may retry if there is room and no text was shown. Ambiguous failures keep the reservation. The existing free backup can still answer after budget exhaustion. Provider-side spending limits are advised because multiple function instances can run concurrently.

Run node tests/check_ai_service.mjs and node tests/check_studio_provider.mjs at the repository root after npm ci in ai. Both use stand-ins. No questions, answers or attachments feed the training job.
