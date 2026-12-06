# VoiceGuard deployment

## Deployment topology

- **Frontend:** Vercel project `voiceguard`, Git repository `shreyad2806/yubi_assignment`, root directory `apps/web`, production branch `main`.
- **API:** Render Docker web service built from `services/api/Dockerfile`.
- **Worker:** Separate Render background worker using the same Docker image and PostgreSQL queue.
- **Database:** Render-managed PostgreSQL 16.

The repository root contains `render.yaml`, a Render Blueprint for these services. It uses the smallest currently listed paid compute plans for the API, worker, and persistent PostgreSQL database. Applying the Blueprint creates billable resources. Review Render's current pricing and approve the plan before selecting **Apply** in the Render Dashboard; no Render resources are created automatically by a Git push.

## Render setup

1. Connect the GitHub repository `shreyad2806/yubi_assignment` to Render.
2. In Render, choose **New → Blueprint**, select this repository and branch `main`, then review `render.yaml`.
3. Confirm the API, background worker, and PostgreSQL plans and any associated charges before applying.
4. For the API's `CORS_ORIGINS` environment variable, enter the Vercel production origins as a comma-separated list. The Vercel project currently has these assigned domains:
   - `https://voiceguard-shreyad.vercel.app`
   - `https://voiceguard-sigma.vercel.app`
5. Wait for the API's first successful deploy. The API's initial deploy hook runs the idempotent demo seed and prints **Demo workspace ID** and **Agent ID** in the service logs.
6. Copy the API's public `onrender.com` URL and the seeded **Demo workspace ID**. Do not use a database password in the frontend.

The Render configuration runs Alembic migrations before the API starts. The dedicated worker continuously processes the PostgreSQL-backed evaluation queue. Keep the API and worker in the same Render region as the database.

## Vercel environment variables

The Vercel project is already linked to the GitHub repository with root directory `apps/web`. Configure these variables for **Production** (and Preview only if a separate preview backend/workspace is available):

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | The Render API origin, e.g. `https://voiceguard-api.onrender.com` (no `/api/v1` suffix required) |
| `NEXT_PUBLIC_WORKSPACE_ID` | The **Demo workspace ID** printed by the Render seed hook |

Redeploy the Vercel production deployment after setting both variables. The browser sends the workspace ID in `X-Workspace-ID`; it is not a secret or an authentication mechanism. The current challenge demo uses synthetic records only and should not be populated with real customer transcripts or personal data until proper user authentication and authorization are implemented.

## Post-deployment smoke tests

1. Open `https://voiceguard-shreyad.vercel.app` and confirm the dashboard loads without an API configuration or CORS error.
2. Confirm the API responds at `https://<render-api-host>/health` and `/ready`.
3. Open **Try VoiceGuard**, confirm the seeded demo agent is available, and import one sample CSV.
4. Confirm the worker processes the queued jobs and the progress view reaches terminal states.
5. Open **Calls** and **Evaluations**; verify the original call-start timestamps and evaluation completion timestamps are shown with a timezone.
6. Upload the same CSV again. The UI should report existing calls reused and should not increase the call count.

## Render free-tier warning

This Blueprint deliberately uses persistent paid PostgreSQL and a separately managed worker. Render's free Postgres expires after 30 days, and free compute plans are not available for background workers. Free web services can also spin down after inactivity. See [Render's free instance limitations](https://render.com/docs/free) and [Blueprint reference](https://render.com/docs/blueprint-spec).
