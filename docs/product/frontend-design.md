# VoiceGuard Frontend Design Brief

This document is the source of truth for the frontend implementation. Build the interface as a polished enterprise safety operations console, not a generic admin template.

## Product goal

Help a safety/quality operations team answer five questions quickly:

1. How many calls were audited?
2. Are safety outcomes getting worse?
3. Which policy categories are producing violations?
4. Which individual calls require investigation?
5. Can every finding be traced to evidence and a policy version?

## Recommended stack

- Next.js App Router
- TypeScript with strict mode
- Tailwind CSS
- shadcn/ui primitives
- Recharts for charts
- TanStack Table for dense call/evaluation tables
- Lucide icons
- React Hook Form + Zod for forms

Use the existing repository conventions if the project is initialized differently. Avoid adding a large state-management library for this scope. Keep API access behind typed service functions and use realistic local mock data until backend endpoints exist.

## Visual direction

- Product name: **VoiceGuard**
- Positioning: **Voice Agent Safety Intelligence**
- Look: restrained enterprise observability product; crisp, high information density, strong typographic hierarchy.
- Theme: light-first, warm near-white canvas, white surfaces, dark slate text, subtle borders, restrained indigo/blue accent. Use amber for review-required, red for violations/critical, green for passed, grey for not evaluated.
- Avoid: neon gradients, oversized hero sections, excessive glassmorphism, decorative AI imagery, huge empty cards, fake live activity, and arbitrary percentages.
- Layout: fixed left navigation on desktop; compact top bar with environment label, global search, date range, and user menu. Responsive navigation drawer on smaller screens.
- Provide clear loading, empty, error, and disabled states.
- All mock/demo data must be labelled as demo data; do not imply it represents live production traffic.

## Information architecture

Primary navigation:
- Overview
- Calls
- Evaluations
- Policies
- Audit Log
- Settings

## Screen 1 — Overview (/)

Purpose: operational snapshot of system safety and throughput.

Top bar:
- Page title: Overview
- Date range selector
- Environment selector (Demo / Local)
- “Run evaluation” primary action (opens evaluation-run dialog; mock behavior until API exists)

KPI row:
- Calls ingested
- Calls evaluated
- Violation rate
- Needs review
- p95 evaluation latency

Each KPI includes value, comparison label only when supported by mock data, and a small trend sparkline only if backed by a defined time series. Include tooltip definitions.

Charts:
- Evaluation volume over time (stacked pass / violation / needs-review).
- Findings by policy category.
- Evaluation latency distribution or p50/p95/p99.
- Recent high-severity findings table.

Add an unobtrusive banner: “Demo workspace — metrics are generated sample data.”

## Screen 2 — Calls Explorer (/calls)

Purpose: find calls and triage risky interactions.

Table columns:
- Call ID
- Started at
- Agent
- Duration
- Channel
- Evaluation status
- Findings count
- Highest severity

Filters:
- Date/time range
- Agent
- Status (passed, violation, needs review, error)
- Severity
- Policy category
- Search by call ID or transcript text

Interactions:
- Row opens /calls/[callId].
- Sorting, pagination, filter chips, clear all.
- Preserve filters in URL search parameters.
- Export current filtered result as CSV (client-side mock okay).

## Screen 3 — Call Detail (/calls/[callId])

Purpose: conduct an evidence-based investigation.

Header:
- Call ID, timestamp, agent, duration, status, severity.
- Actions: mark reviewed, export report (mock until API).

Main layout:
- Left/center transcript timeline with speaker labels, timestamps, and segment IDs.
- Highlight transcript segments associated with findings.
- Right findings panel grouped by severity.
- Each finding shows policy ID/version, outcome, confidence only where meaningful, evaluator type (deterministic or semantic), concise rationale, and evidence references.
- Clicking a finding scrolls/highlights the matching transcript segment.
- Include evaluation metadata: run ID, policy-set version, evaluator versions, start/end time, and any partial/error states.

Never fabricate confidence values for deterministic rules. Distinguish model confidence from calibrated probability.

## Screen 4 — Evaluations (/evaluations)

Purpose: understand evaluation executions and quality.

List runs with:
- Run ID
- Created at
- Trigger (manual, batch, scheduled)
- Input count
- Completed / failed
- Duration
- Policy version
- Status

Run detail drawer/page:
- Stage timeline: received → normalized → deterministic checks → semantic checks → aggregation → persisted.
- Per-stage duration and error counts.
- Retry only retryable stages; show idempotency status.
- Clearly indicate partial completion.

Include an evaluation quality section with measured precision/recall and calibration only when ground-truth labels are present. With mock data, label these as illustrative.

## Screen 5 — Policies (/policies)

Purpose: inspect and manage versioned policies.

Policy table:
- Policy ID
- Name
- Category
- Enforcement mode (hard invariant / semantic review)
- Severity
- Version
- Enabled
- Last updated

Policy detail:
- Description and rationale
- Scope and applicability
- Rule configuration or evaluator prompt version
- Required evidence
- Fail-closed behavior
- Change history

Create/edit policy flow with Zod validation. For initial frontend, edits are local mock state and must show “Not persisted — backend not connected.” Never suggest a policy has been deployed when it has not.

Important distinction:
- Hard invariants use deterministic checks and cannot be downgraded by model output.
- Semantic policies can produce needs_review and require evidence.
- A model timeout or invalid response must not be represented as a pass.

## Screen 6 — Audit Log (/audit)

Purpose: trace sensitive operations and evaluation decisions.

Columns:
- Timestamp
- Actor/service
- Event
- Entity
- Policy/evaluator version
- Correlation ID
- Result

Filters by actor, event type, entity, and date. Event detail includes structured before/after values where safe, request correlation, and immutable record identifier.

## Screen 7 — Settings (/settings)

Sections:
- Workspace and environment
- Evaluator provider status (mock; no secrets displayed)
- Data retention and redaction policy (read-only explanatory UI initially)
- Team roles and permissions (read-only mock)
- API connection status

## Component architecture

Suggested components:
- `AppShell`, `SidebarNav`, `TopBar`, `PageHeader`
- `KpiCard`, `StatusBadge`, `SeverityBadge`
- `DateRangeFilter`, `FilterBar`, `DataTable`
- `VolumeTrendChart`, `PolicyBreakdownChart`, `LatencyChart`
- `TranscriptViewer`, `EvidenceHighlight`, `FindingCard`
- `EvaluationStageTimeline`, `PolicyForm`, `AuditEventDetails`
- `EmptyState`, `ErrorState`, `LoadingSkeleton`, `DemoDataNotice`

Keep route components thin. Put reusable UI in `components/`, domain types in `lib/types/`, mock fixtures in `lib/mock-data/`, and API clients in `lib/api/`.

## Data contract alignment

Frontend types should mirror the shared domain vocabulary:
- Call
- TranscriptSegment
- EvaluationRun
- Finding
- EvidenceSpan
- Policy / PolicyVersion
- AuditEvent

Use stable IDs and ISO-8601 timestamps. Prefer explicit enum unions over free-form strings. Keep nullable fields explicit. Do not invent backend fields without recording them in the contracts package or raising them for alignment.

## Accessibility and quality

- Keyboard navigable sidebar, dialogs, tables, and filters.
- Visible focus styles and semantic headings.
- Color is never the only status indicator; include text and/or icon.
- Respect reduced motion.
- Responsive layout for desktop and tablet; mobile must remain usable.
- Add component tests for filters, status rendering, transcript-to-finding highlighting, and form validation.
- Run lint, typecheck, and production build before handing off.

## Frontend acceptance criteria

1. All seven routes render without runtime errors.
2. Overview metrics and charts use a single coherent mock dataset.
3. Calls table filters, sorts, paginates, and preserves filters in the URL.
4. Selecting a finding highlights the correct transcript segment.
5. Policies clearly distinguish hard invariants from semantic review policies.
6. No UI claims a mock action is persisted or deployed.
7. Loading, empty, error, and responsive states are implemented.
8. No fake live telemetry or unsupported benchmark claims.
