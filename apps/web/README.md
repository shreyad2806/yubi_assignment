# VoiceGuard Web Console

Next.js App Router, TypeScript, and Tailwind operations console. Every application route reads workspace-scoped data from the FastAPI service. The only remaining mock records are isolated test fixtures under `src/lib/mock-data`; application API exports contain no mock-backed fallback functions.

## Run locally

1. Start PostgreSQL and apply the backend migrations.
2. Start PostgreSQL, the FastAPI API, and the evaluation worker. If you run the API locally, keep a second terminal open for the worker command below. If you use Docker Compose, the `worker` service is started automatically.
3. Copy `.env.example` to `.env.local` and configure `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_WORKSPACE_ID` for an active workspace.
4. Run:

```bash
cd apps/web
npm ci
npm run dev
```

Verification:

```bash
npm run typecheck
npm test
npm run lint
npm run build
```

## Routes

| Route | Functionality |
|---|---|
| `/` | Workspace KPIs, evaluation trends, critical open findings, and a primary Try VoiceGuard entry point |
| `/calls` | Workspace-scoped call search and status filtering |
| `/calls/[callId]` | Persisted transcript, findings, and evaluation history |
| `/evaluations` | Evaluation run list, status filter, and run detail |
| `/policies` | Policy list/search, deterministic policy creation, activation, and archival |
| `/audit` | Workspace audit events with entity-type filter |
| `/settings` | Runtime configuration and API health check |
| `/try-voiceguard` | Download synthetic CSVs, select an active workspace agent, import calls, monitor persisted evaluation progress, and navigate to call/evaluation detail |

## Data and runtime behavior

- API requests require `NEXT_PUBLIC_API_BASE_URL` and `NEXT_PUBLIC_WORKSPACE_ID`; the client sends `X-Workspace-ID` on workspace-scoped requests.
- API failures are shown as errors; the application does not substitute mock responses.
- Empty workspaces render empty states rather than fabricated records.
- Synthetic CSV datasets are explicit evaluator fixtures, not dashboard data.
- Test-only fixtures remain under `src/lib/mock-data` for deterministic unit tests. They are not imported by application routes or the production API client.
- The settings page exposes only capabilities supported by the API; unsupported account/provider management is identified as unavailable.
- Policy versions are immutable. The UI creates a new deterministic policy and supports activation/archival; it does not offer semantic provider configuration or in-place version editing.
- Evaluation progress and outcomes come from persisted API records; the worker must be running for queued calls to be processed.
