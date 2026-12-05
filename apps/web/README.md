# VoiceGuard Web Console

Next.js (App Router, TypeScript strict) operations console for VoiceGuard. The dashboard, calls, evaluations, policies, audit, and settings screens use workspace-scoped FastAPI endpoints. The Try VoiceGuard page imports synthetic CSV datasets and displays persisted asynchronous evaluation progress.

## Run

```bash
cd apps/web
npm install
npm run dev        # http://localhost:3000
npm run lint && npm run typecheck && npm test && npm run build
```

## Screens

| `/try-voiceguard` | Evaluator quickstart: download synthetic CSVs, select a workspace agent, import calls, and monitor persisted evaluation outcomes |

| Route | Screen |
|---|---|
| `/` | Overview: KPIs, volume, findings by category, latency, recent high-severity findings |
| `/calls` | Calls Explorer: filters, sort, pagination, CSV export; state kept in the URL |
| `/calls/[callId]` | Call Detail: transcript ⇄ finding evidence highlighting, metadata tab |
| `/evaluations` | Runs table, stage-timeline drawer (`?run=`), illustrative quality metrics |
| `/policies` | Policy table, detail drawer, Zod-validated create/edit (local only) |
| `/audit` | Audit log with filters and event detail drawer (`?event=`) |
| `/settings` | Workspace, provider status, retention, roles, API status (read-only) |

## Structure

- `src/lib/types` domain types (mirror `docs/architecture/domain-model.md`)
- `src/lib/mock-data` contains legacy fixtures used only by components not yet migrated
- `src/lib/api` contains the typed workspace-scoped HTTP client
- `src/components` reusable UI (`DataTable`, `Modal`, `Tabs`, badges, charts, `TranscriptViewer`, `FindingCard`, `EvaluationStageTimeline`, `PolicyForm`)

## Honesty rules enforced in the UI

- Banners label all data as demo; quality metrics are labelled illustrative.
- Policy edits, "mark reviewed", retries and run requests are in-memory only and say "not persisted".
- Deterministic findings never show a confidence; semantic confidence is labelled uncalibrated.
- `evaluation_error` is never counted or displayed as a pass.
- Previous-period comparisons appear only where the 14-day dataset supports them.
