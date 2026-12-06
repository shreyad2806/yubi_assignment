# Free deployment: Koyeb + Neon + Vercel

This deployment keeps the Next.js frontend on Vercel, runs FastAPI on Koyeb's single free Web Service, and uses a dedicated Neon PostgreSQL database. It does not use Render.

## Free-tier constraints

- Koyeb Free provides one Web Service per organization (512 MB RAM, 0.1 vCPU, 2 GB SSD), only in Frankfurt or Washington, D.C. It scales to zero after one hour without traffic and cannot run a separate Worker service.
- To fit the free service limit, `RUN_EVALUATION_WORKER=true` runs the PostgreSQL queue worker inside the FastAPI process. Keep the Koyeb service at one instance; do not scale it horizontally because each instance would start a worker.
- Neon Free currently includes 1 GB storage, 100 compute-unit hours per project per month, and 5 GB egress. Compute scales to zero after five minutes of inactivity.
- This is a demo/hobby deployment, not a high-availability production setup. Evaluation jobs will wait while the Koyeb service is asleep; the first API request wakes it.

## 1. Create the Neon database

1. Create a free project at https://console.neon.tech/.
2. Name it `voiceguard` and select the AWS `eu-central-1` (Frankfurt) region to match Koyeb's free Frankfurt region.
3. Create/use the default database and role.
4. In the Neon dashboard, copy the connection string. Use the direct (non-pooled) connection string for Alembic migrations and this single-instance app.
5. Keep the connection string private. Do not commit it or paste it into GitHub.

The API normalizes Neon's `postgresql://` URL to SQLAlchemy's `postgresql+asyncpg://` driver and translates `sslmode=require` to asyncpg's `ssl=require` option.

## 2. Deploy the API on Koyeb

1. Create/sign in at https://app.koyeb.com/.
2. Connect GitHub and grant Koyeb access to `shreyad2806/yubi_assignment`.
3. Create App `voiceguard`, then create a **Web Service** from GitHub.
4. Select repository `shreyad2806/yubi_assignment`, branch `main`.
5. Choose **Dockerfile** builder and set Dockerfile path to `Dockerfile.koyeb` (repository root).
6. Choose the **Free** instance, region **Frankfurt**, and one instance.
7. Expose HTTP port `8000` with route `/:8000`.
8. Add these runtime environment variables:

| Key | Value |
|---|---|
| `DATABASE_URL` | Neon connection string (secret) |
| `APP_ENV` | `production` |
| `DEBUG` | `false` |
| `LOG_LEVEL` | `INFO` |
| `CORS_ORIGINS` | `https://voiceguard-5fumbrrmi-shreyad.vercel.app` (replace with the final Vercel production domain if different) |

`Dockerfile.koyeb` enables the embedded worker, limits the DB pool for the small free instance, applies Alembic migrations, seeds the synthetic demo workspace idempotently, and starts Uvicorn.

9. Deploy and wait for the service to become Healthy.
10. Open `https://<your-service>.koyeb.app/ready`; it should return HTTP 200 and report database readiness. Open `/docs` to verify the API schema.

## 3. Get the demo workspace ID

The container startup runs `python -m scripts.seed_demo`. Read the workspace UUID for slug `voiceguard-demo` from Neon SQL Editor:

```sql
SELECT id, slug, name
FROM workspaces
WHERE slug = 'voiceguard-demo';
```

Copy the `id` value; it is the `NEXT_PUBLIC_WORKSPACE_ID` value.

## 4. Connect Vercel

Open the Vercel project for VoiceGuard → Settings → Environment Variables. Add both variables for **Production** (and Preview if desired):

| Key | Value |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `https://<your-service>.koyeb.app` |
| `NEXT_PUBLIC_WORKSPACE_ID` | UUID returned by the SQL query above |

Save the variables and trigger a new production deployment. The frontend API client adds the `/api/v1` prefix itself, so the base URL must not include `/api/v1`.

## 5. Smoke test

1. Open the Vercel production URL and confirm Overview loads without workspace/API configuration errors.
2. Open Try VoiceGuard and import `voiceguard-basic-safety.csv`.
3. Confirm jobs move from queued to completed while the Koyeb service is awake.
4. Confirm the sample includes both `pass` and `violation` outcomes.
5. Open a violation and verify its evidence points to the transcript segment and invariant.
6. Re-upload the exact same CSV and confirm the UI reports reused calls rather than creating duplicates.
7. Check `/ready` and Koyeb runtime logs if the queue stops processing.

## Operational notes

- Keep Koyeb at one instance while using the embedded worker.
- A free Koyeb service sleeps after one hour without traffic. The worker does not run while the instance is asleep.
- Neon Free compute sleeps after five minutes idle; the first database connection may have cold-start latency.
- Neon Free has no automatic backups and limited restore history. Export important demo data before deleting or changing the Neon project.
- Do not put `DATABASE_URL` in Vercel. Only the public API URL and demo workspace UUID belong in the frontend.
- The workspace header is currently an interim tenant-context mechanism, not user authentication. Do not use this demo workspace for real customer or sensitive call data.
