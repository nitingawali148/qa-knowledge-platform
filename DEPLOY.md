# Deploying

The backend (FastAPI) goes on **Render** and the frontend (Next.js) on **Vercel**. The browser only talks to Vercel. Vercel's server-side proxy talks to Render with a shared secret. Architecture details are in [`ARCHITECTURE.md`](ARCHITECTURE.md).

```
Browser ──▶ Vercel (frontend/, app/api/[...path] proxy) ──X-Internal-Api-Key──▶ Render (backend/) ──▶ judge / embedding APIs
```

## 1. Backend on Render

**With the blueprint (recommended):** in Render choose *New → Blueprint* and point it at this repo. [`render.yaml`](render.yaml) creates one Python web service with:

- root directory `backend`
- build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`
- health check `/health`
- a generated `INTERNAL_API_SECRET`
- the rate limits and telemetry opt-out

Render then asks for the values marked `sync: false`:

| Variable | Needed | Notes |
|---|---|---|
| `GROQ_API_KEY` | at least one judge key | primary judge and generator |
| `GEMINI_API_KEY` | recommended | also the fallback embedder |
| `NVIDIA_API_KEY` | recommended | judge fallback **and** the default embedder (`nemotron-3.5-embed-1b`) |
| `NVIDIA_API_KEY_2` | optional | a second key is a second quota |

Any other setting in [`.env.example`](.env.example) can be added as an env var on the service (thresholds, model names, `EMBEDDING_PROVIDER`, `HYBRID_ALPHA`, `MAX_UPLOAD_MB`, …).

**Manually:** create a Python web service with the same root directory, build and start commands, then add `INTERNAL_API_SECRET` (any long random string) and the keys above.

**Check it:** `curl https://<service>.onrender.com/health` should return `deepeval_loaded` (true once the background warm-up finishes), the number of configured providers, and the embedder in use.

### Things to know about the host

- **Storage is ephemeral by default.** The knowledge base (`kb/meta.json`, `kb/vectors.npy`) and the activity log (`events.jsonl`) live in `STORAGE_DIR`, which defaults to `backend/storage/`. On an ephemeral disk they are wiped on every deploy and restart. To keep them, attach a persistent disk and point at it, e.g. mount at `/var/data` and set `STORAGE_DIR=/var/data`. Otherwise, re-ingest the [`samples/`](samples/) after each deploy.
- **Cold starts.** Free instances sleep when idle. The first request after a sleep waits for the service to boot. DeepEval imports in a background thread, so knowledge-base routes answer right away; the first evaluation may wait 10–40 s for the import.
- **Run one instance.** Rate limits are in memory: they reset on every restart and aren't shared between instances. Scaling to N instances multiplies every limit by N. Changing that would need a shared store such as Redis.
- **Changing the embedder re-embeds everything.** If you switch `EMBEDDING_PROVIDER` or the embed model, the store notices the new embedder id and re-embeds all chunks in the background on startup, which costs embedding quota.

## 2. Frontend on Vercel

1. *Add New → Project*, import the repo, set **Root Directory** to `frontend`. The framework (Next.js) is detected automatically.
2. Add two environment variables. Both are server-side only; **never** prefix them with `NEXT_PUBLIC_`:

   | Variable | Value |
   |---|---|
   | `BACKEND_URL` | `https://<service>.onrender.com` (no trailing slash) |
   | `INTERNAL_API_SECRET` | exactly the backend's value (copy it from the Render dashboard) |

3. Deploy, then open the site. The sidebar footer shows "Backend online", the primary judge model and the embedder. The Settings page lists the whole chain.

### Limits on the proxy

- **Upload size.** Uploads pass through a Vercel function, and Vercel caps function request bodies at about **4.5 MB**. Larger files fail at Vercel before they reach the backend, even though the backend accepts up to `MAX_UPLOAD_MB` (10 MB). Upload big files in smaller batches, or split them.
- **Duration.** The proxy route sets `maxDuration = 300` seconds, because suites and agent runs on free-tier judges can be slow. If your Vercel plan allows less, long batch runs can time out at the proxy while the backend keeps working. Their results still land in Run History.

### Symptoms of a misconfigured pair

| Symptom | Cause |
|---|---|
| `Backend unreachable at …` (502 from the proxy) | wrong `BACKEND_URL`, or the Render service is asleep/booting |
| `401` on every evaluation, ask or upload | `INTERNAL_API_SECRET` differs between Vercel and Render |
| Every visitor shares one rate-limit bucket | the backend's secret is unset, so it ignores `X-Client-IP` |
| `503 No LLM provider configured` | no judge key on the Render service |
| `502 All providers failed` | every provider in the chain errored or is out of quota; the error lists each one |

## 3. GitHub Actions

Add these as **repository secrets** (*Settings → Secrets and variables → Actions*):

| Secret | Used by |
|---|---|
| `GROQ_API_KEY` | `deepeval-ci.yml`, `backend-integration.yml` |
| `GEMINI_API_KEY` | both (optional fallback) |
| `NVIDIA_API_KEY` | both (optional fallback) |
| `NVIDIA_API_KEY_2` | both (optional fallback) |

You don't need an embedding key or `INTERNAL_API_SECRET`. CI sets `EMBEDDING_PROVIDER=local`, and the integration workflow generates a throwaway secret for each run. `frontend-ci.yml` needs no secrets.

The integration workflow starts the server with `RATE_LIMIT_PER_CLIENT_PER_HOUR=5`, because its atomic-batch test expects a 3-case batch to be rejected after the 4-case suite has used 4 of the 5 calls. Keep the two in step if you change either.

## Quotas seen while building this

Free tiers are enough for demos. These limits showed up in practice:

- **Groq** meters tokens **per model per day**. One heavy session got `openai/gpt-oss-120b` to 199,640 of its 200,000 daily tokens. The chain's second link, `GROQ_MODEL_2=openai/gpt-oss-20b`, is a separate daily bucket on the same key.
- **Gemini** quotas are per model name too, and preview models can return `503 high demand` for long stretches, which is why the defaults are `gemini-3.8-flash` and `gemini-3.5-flash-lite`. Override them with `GEMINI_MODEL_NAME` / `GEMINI_MODEL_NAME_2`.
- **NVIDIA**: on the account used here, only `nvidia/nemotron-3.5-embed-1b` among the embedding models was available (others returned 404). If yours differs, set `NVIDIA_EMBED_MODEL`, or set `EMBEDDING_PROVIDER=gemini` / `local`.

A provider that returns 429 or 503 is cooled down for the period it reports (capped at 15 minutes) and moved to the end of the chain. `GET /api/config` shows each provider's remaining cooldown, and the Settings page shows the same.
