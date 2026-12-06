# NeuroRoute Hosted Operator Handoff (Cloudflare Workers AI + Render + Supabase + Vercel)

This guide consolidates the exact operator actions required to deploy NeuroRoute publicly with **zero mandatory billing**.

## 1. Eligible Account Prerequisites

1. **Cloudflare Account (18+ operator, no credit card required):**
   - Free tier provides **10,000 Neurons/day** on Workers Free.
   - Create an API token with **Workers AI: Read & Edit** permission.
   - Record `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` in your password manager (never commit to Git).
   - **Vision Model License (one-time per account):** Before `@cf/meta/llama-3.2-11b-vision-instruct` can be called, run the one-time license acceptance call:

```powershell
$headers = @{ Authorization = "Bearer $env:CLOUDFLARE_API_TOKEN"; "Content-Type" = "application/json" }
Invoke-RestMethod -Method Post `
  -Uri "https://api.cloudflare.com/client/v4/accounts/$env:CLOUDFLARE_ACCOUNT_ID/ai/run/@cf/meta/llama-3.2-11b-vision-instruct" `
  -Headers $headers -Body '{"prompt":"agree"}'
```

2. **Render Account (16+ operator, no credit card required):**
   - Free Web Service provides **512 MB RAM**, ~0.1 CPU, 750 free hours/month, and spins down after 15 minutes of inactivity (~1 minute cold start).
   - Connect the GitHub repository (`samruthan7/NeuroRoute`) and deploy the Blueprint in `render.yaml`.
   - Set secret environment variables in Render (`sync: false` in `render.yaml`):
     - `DATABASE_URL`: Supabase runtime PostgreSQL DSN (`neuroroute_app` with `sslmode=verify-full`)
     - `CLOUDFLARE_ACCOUNT_ID`
     - `CLOUDFLARE_API_TOKEN`
     - `GUEST_PROVISION_SECRET`: Random 64-hex-character secret shared with Vercel
     - `TAVILY_API_KEY`: Optional web search key
   - `render.yaml` keeps `NEUROROUTE_ENABLE_NLI=false`, `NEUROROUTE_CLOUD_MODE=cloud_only`, and `NEUROROUTE_MAX_CONCURRENT_EXECUTIONS=4` so peak RAM stays safely within 512 MB.

3. **Vercel Production Environment (`neuro-route-orpin.vercel.app`):**
   - Set server-side environment variables on the Vercel Production target:
     - `STUDIO_MODE=production`
     - `STUDIO_ORIGIN=https://neuro-route-orpin.vercel.app`
     - `NEUROROUTE_API_ORIGIN=https://<your-render-service>.onrender.com`
     - `GUEST_PROVISION_SECRET=<matching 64-hex secret>`
     - `STUDIO_SESSION_KEY=<existing 64-hex key>`

## 2. Post-Deploy Verification

Once Render reports `/healthz` and `/readyz` healthy and Vercel Production is redeployed:

1. Verify `/api/assistant/status` returns `backend_available: true`, `live_inference_available: true`, `vision_available: true`, `audio_available: true`, `embedding_available: true`, `nli_available: false`, and `trained_estimators_available: true`.
2. Measure Render container startup duration and peak memory under concurrent requests in the Render Metrics dashboard.
3. Run the production smoke & acceptance suite and separately versioned `benchmarks/runner/prod_eval.py` against the live hosted URL.
