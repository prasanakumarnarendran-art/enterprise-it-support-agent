# Step 12 · Chat monitoring

Sign in, select LangGraph agent, send “My VPN is down”, then open **My usage**. This path runs a simulated diagnostic locally. Expect one successful request, a tool duration, zero model tokens and zero estimated cost. Refresh the panel after another request.

GET /usage returns the signed-in employee's latest 100 chat attempts in the past 30 days. It covers /chat, /agent/chat and /langgraph/chat after authentication and request validation. Duration includes context loading, processing and saving messages, excluding monitoring exports and network time to the browser. Totals apply to the displayed requests. Sessions, history reads and ticket decision endpoints are outside this scope.

Local SQLite storage under backend/.monitoring is ignored by Git. Old events are removed on read or write. The owner UUID is used locally to scope queries. Keep this directory private. The app's monitoring events omit employee text, ticket descriptions, credentials and user identifiers. Do not enable separate automatic content tracing for employee data.

## Estimates

The [GPT-6 Luna standard text rates](https://developers.openai.com/api/docs/models/gpt-6-luna) used in backend/app/monitoring.py are USD per million tokens. Input is $0.10, cached reads $0.01, cache writes $0.125 and output $0.50. Cache categories use the details supplied by the API or adapter. Unclassified input is charged at the regular input rate. Add or revise PRICES if the configured model or rates change. Missing model usage or an unpriced model yields an unavailable cost. No model call costs zero. Estimates exclude special service tiers, discounts and fees. Use the provider invoice for billing.

## Optional exports

Edit backend/.env locally and restart FastAPI. Do not commit credentials.

* LangSmith — set SUPPORT_LANGSMITH_ENABLED=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT. Use a private project. Leave generic LANGSMITH_TRACING and LANGCHAIN_TRACING_V2 off. The app submits a summary run per request with mode, timings, usage and status. It does not upload the conversation.
* OpenTelemetry — set SUPPORT_OTLP_ENDPOINT to a trusted OTLP/HTTP collector base URL such as http://127.0.0.1:4318. The exporter appends /v1/traces and /v1/metrics. Use HTTPS for remote collectors. Look for service enterprise-it-support and span support.chat. Counters include support.requests, support.input_tokens, support.output_tokens and support.estimated_usd. Histograms include support.duration and support.tool.duration in milliseconds. Metrics export periodically.
* Leave both integrations unset for local-only operation. A missing external collector does not disable the local dashboard.
