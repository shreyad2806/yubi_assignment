# Frontend API integration

The Next.js console uses the workspace-scoped FastAPI service under `/api/v1`.

## Local configuration

Copy `.env.example` to `.env.local` and set:

- `NEXT_PUBLIC_API_BASE_URL`: FastAPI origin (for example `http://localhost:8000`) or its complete `/api/v1` base URL.
- `NEXT_PUBLIC_WORKSPACE_ID`: UUID of an active workspace in the same database used by the API.

The client sends `X-Workspace-ID` on every request. The API validates this UUID and scopes all data access to that workspace. Do not put database credentials or private API secrets in `NEXT_PUBLIC_*` variables.

## Client contract

Import `voiceguardApi` and its response types from `@/lib/api`. The client centralizes URL construction, JSON parsing, workspace headers, no-store requests, and structured `ApiError` failures. It intentionally does not fall back to mock fixtures when the API is unavailable: screens should show their error/empty states rather than present sample data as live records.

Available operations cover dashboard summary/trends, calls, call investigations, findings/evidence, evaluations, audit events, and policy list/detail/create/version/activate/archive.

## Current migration boundary

The existing screen-level view models and several components still consume demo fixtures. The typed transport is the Stage 8 integration foundation; each screen must be migrated to the real API contract before the demo-data notice can be removed. Unsupported backend metrics (for example latency percentiles or semantic calibration) must remain explicitly unavailable/illustrative, never be inferred from counts.
