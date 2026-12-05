# VoiceGuard Database Schema Architecture

This document defines the Stage 2 relational PostgreSQL schema for **VoiceGuard**, implemented with SQLAlchemy 2.x (async) and managed via Alembic (`services/api/migrations/`).

> **Scope note:** Stage 2 establishes the schema, constraints, indexes, and initial migration (`0aa184a15c02`). Stage 3 adds a minimal migration (`ae769213912f`) for idempotency payload fingerprinting (`calls.request_fingerprint`), duplicate active-job prevention (`uq_evaluation_jobs_active_call`), and explicit version change summaries (`policy_versions.change_summary`). Evaluation workers, findings generation, and authentication integrations belong to subsequent stages.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    workspaces ||--o{ workspace_memberships : "has"
    users ||--o{ workspace_memberships : "belongs_to"
    workspaces ||--o{ agents : "owns"
    workspaces ||--o{ calls : "owns"
    agents ||--o{ calls : "handles"
    calls ||--o{ transcript_segments : "contains"
    workspaces ||--o{ policies : "owns"
    policies ||--o{ policy_versions : "versions"
    policies }o--o| policy_versions : "current_version"
    calls ||--o{ evaluation_runs : "evaluated_by"
    evaluation_runs ||--o{ evaluation_run_policies : "evaluates"
    policy_versions ||--o{ evaluation_run_policies : "snapshot_in"
    evaluation_runs ||--o{ findings : "emits"
    evaluation_run_policies ||--o{ findings : "produces"
    findings ||--o{ evidence_spans : "supported_by"
    transcript_segments ||--o{ evidence_spans : "referenced_by"
    calls ||--o{ evaluation_jobs : "queued_for"
    evaluation_runs ||--o{ evaluation_jobs : "linked_to"
    workspaces ||--o{ audit_events : "records"
    users ||--o{ audit_events : "acts_in"
```

---

## 2. Tables, Ownership & Field Mapping

All 14 tables use PostgreSQL `UUID` primary keys (`id`, defaulted with `gen_random_uuid()`) and timezone-aware UTC `TIMESTAMP WITH TIME ZONE` columns.

### 2.1 `workspaces` & `users` & `workspace_memberships`

| Table | Purpose | Key Fields & Types | Constraints / Ownership |
|---|---|---|---|
| `workspaces` | Tenant boundary for all operational & audit data | `id` (UUID PK), `name` (VARCHAR 255), `slug` (VARCHAR 128), `status` (VARCHAR 32), `settings` (JSONB), `created_at`, `updated_at` | `UNIQUE(slug)`, `status IN ('active', 'suspended', 'archived')` |
| `users` | Platform user identities | `id` (UUID PK), `email` (VARCHAR 320), `full_name` (VARCHAR 255), `status` (VARCHAR 32), `created_at`, `updated_at` | `UNIQUE(email)`, `status IN ('active', 'invited', 'disabled')` |
| `workspace_memberships` | Role assignment per `(workspace, user)` | `id` (UUID PK), `workspace_id` (FK), `user_id` (FK), `role`, `status`, `invited_by_user_id` (nullable FK), `joined_at`, `created_at`, `updated_at` | `UNIQUE(workspace_id, user_id)`, `UNIQUE(workspace_id, id)`, `role IN ('owner', 'admin', 'analyst', 'viewer')`, `status IN ('active', 'invited', 'suspended')` |

### 2.2 `agents`, `calls`, `transcript_segments`

| Table | Purpose | Key Fields & Types | Constraints / Ownership |
|---|---|---|---|
| `agents` | Voice agent definitions owned by a workspace | `id` (UUID PK), `workspace_id` (FK), `external_agent_id` (nullable VARCHAR 255), `name`, `description` (TEXT), `environment`, `status`, `metadata` (JSONB), `created_at`, `updated_at` | `UNIQUE(workspace_id, id)`, partial `UNIQUE(workspace_id, external_agent_id) WHERE external_agent_id IS NOT NULL`, `status IN ('active', 'inactive', 'archived')` |
| `calls` | Ingested voice-agent call records | `id` (UUID PK), `workspace_id` (FK), `agent_id`, `external_call_id`, `idempotency_key`, `request_fingerprint` (VARCHAR 64), `direction`, `status`, `transcript_status`, `channel`, `customer_ref`, `started_at`, `ended_at`, `duration_seconds` (INT), `raw_payload` (JSONB), `metadata` (JSONB), `created_at`, `updated_at` | `UNIQUE(workspace_id, id)`, composite FK `(workspace_id, agent_id) -> agents(workspace_id, id)`, partial unique indexes on `external_call_id` and `idempotency_key`, `duration_seconds >= 0`, `ended_at >= started_at` |
| `transcript_segments` | Ordered utterances inside a call | `id` (UUID PK), `workspace_id` (FK), `call_id`, `sequence_number` (INT), `speaker`, `speaker_label`, `text` (TEXT), `start_offset_ms` (INT), `end_offset_ms` (INT), `confidence` (FLOAT), `is_redacted` (BOOL), `metadata` (JSONB), `created_at` | `UNIQUE(call_id, sequence_number)`, `UNIQUE(workspace_id, id)`, `UNIQUE(workspace_id, call_id, id)`, composite FK `(workspace_id, call_id) -> calls(workspace_id, id)`, `sequence_number >= 0`, `start_offset_ms >= 0`, `end_offset_ms >= start_offset_ms`, `0.0 <= confidence <= 1.0` |

### 2.3 `policies` & `policy_versions`

| Table | Purpose | Key Fields & Types | Constraints / Ownership |
|---|---|---|---|
| `policies` | Workspace-scoped policy containers | `id` (UUID PK), `workspace_id` (FK), `policy_key` (VARCHAR 128), `name`, `category`, `description`, `status`, `current_version_id` (nullable UUID), `created_by_user_id` (nullable FK), `created_at`, `updated_at` | `UNIQUE(workspace_id, id)`, `UNIQUE(workspace_id, policy_key)`, `status IN ('draft', 'active', 'disabled', 'archived')`, composite circular FK `(workspace_id, id, current_version_id) -> policy_versions(workspace_id, policy_id, id)` |
| `policy_versions` | Immutable versioned policy definitions | `id` (UUID PK), `workspace_id` (FK), `policy_id`, `version_number` (INT), `version_label`, `severity`, `evaluation_mode`, `rule_definition` (JSONB), `change_summary` (TEXT), `rationale`, `content_hash` (VARCHAR 64), `is_published` (BOOL), `created_by_user_id` (nullable FK), `created_at` | `UNIQUE(policy_id, version_number)`, `UNIQUE(workspace_id, id)`, `UNIQUE(workspace_id, policy_id, id)`, composite FK `(workspace_id, policy_id) -> policies(workspace_id, id)`, `version_number > 0`, `severity IN ('critical', 'high', 'medium', 'low')`, `evaluation_mode IN ('deterministic', 'semantic', 'hybrid')` |

### 2.4 `evaluation_runs` & `evaluation_run_policies`

| Table | Purpose | Key Fields & Types | Constraints / Ownership |
|---|---|---|---|
| `evaluation_runs` | Execution records for evaluating one call | `id` (UUID PK), `workspace_id` (FK), `call_id`, `trigger_type`, `status`, `overall_outcome` (nullable), `engine_version`, `semantic_provider`, `semantic_model`, `semantic_metadata` (JSONB), `semantic_config` (JSONB), `policy_snapshot_hash`, `total_policies`, `passed_count`, `violation_count`, `needs_review_count`, `not_applicable_count`, `error_count`, `started_at`, `completed_at`, `duration_ms`, `error_details` (JSONB), `created_at` | `UNIQUE(workspace_id, id)`, `UNIQUE(workspace_id, call_id, id)`, composite FK `(workspace_id, call_id) -> calls(workspace_id, id)`, non-negative counts with `sum <= total_policies`, `duration_ms >= 0`, `completed_at >= started_at` |
| `evaluation_run_policies` | Per-policy-version outcome inside a run | `id` (UUID PK), `workspace_id` (FK), `evaluation_run_id`, `policy_version_id`, `status`, `outcome` (nullable), `score` (nullable FLOAT), `evaluation_details` (JSONB), `error_details` (JSONB), `started_at`, `completed_at`, `created_at` | `UNIQUE(evaluation_run_id, policy_version_id)`, `UNIQUE(workspace_id, id)`, `UNIQUE(workspace_id, evaluation_run_id, policy_version_id, id)`, composite FKs to `evaluation_runs` and `policy_versions`, `0.0 <= score <= 1.0`, `completed_at >= started_at` |

### 2.5 `findings` & `evidence_spans`

| Table | Purpose | Key Fields & Types | Constraints / Ownership |
|---|---|---|---|
| `findings` | Auditable findings emitted by evaluators or human review | `id` (UUID PK), `workspace_id` (FK), `call_id`, `evaluation_run_id`, `evaluation_run_policy_id`, `policy_version_id`, `rule_key`, `severity`, `outcome`, `confidence` (nullable FLOAT), `source`, `status`, `title`, `rationale`, `details` (JSONB), `created_at`, `updated_at` | `UNIQUE(workspace_id, id)`, `UNIQUE(workspace_id, call_id, id)`, composite FKs `(workspace_id, call_id, evaluation_run_id) -> evaluation_runs` and `(workspace_id, evaluation_run_id, policy_version_id, evaluation_run_policy_id) -> evaluation_run_policies`, `0.0 <= confidence <= 1.0` |
| `evidence_spans` | Segment-level transcript evidence attached to a finding | `id` (UUID PK), `workspace_id` (FK), `call_id`, `finding_id`, `transcript_segment_id`, `char_start`, `char_end`, `start_offset_ms`, `end_offset_ms`, `quoted_text`, `evidence_type`, `explanation`, `metadata` (JSONB), `created_at` | Composite FKs `(workspace_id, call_id, finding_id) -> findings` and `(workspace_id, call_id, transcript_segment_id) -> transcript_segments`, non-negative offsets, `char_end >= char_start`, `end_offset_ms >= start_offset_ms` |

### 2.6 `evaluation_jobs` & `audit_events`

| Table | Purpose | Key Fields & Types | Constraints / Ownership |
|---|---|---|---|
| `evaluation_jobs` | PostgreSQL-backed asynchronous evaluation queue | `id` (UUID PK), `workspace_id` (FK), `call_id`, `evaluation_run_id` (nullable), `status`, `priority` (INT), `attempts`, `max_attempts`, `available_at`, `locked_by`, `locked_at`, `last_error`, `payload` (JSONB), `created_at`, `updated_at` | Composite FKs to `calls(workspace_id, id)` and `evaluation_runs(workspace_id, call_id, id)`, `attempts >= 0`, `max_attempts >= 1`, `attempts <= max_attempts`, partial queue index on pending jobs, partial unique index `uq_evaluation_jobs_active_call` on `(workspace_id, call_id) WHERE status IN ('pending', 'processing')` |
| `audit_events` | Append-only workspace audit trail | `id` (UUID PK), `workspace_id` (FK), `actor_user_id` (nullable FK), `action`, `entity_type`, `entity_id`, `call_id` (nullable), `agent_id` (nullable), `request_id`, `ip_address` (INET), `details` (JSONB), `created_at` | Composite FKs `(workspace_id, call_id) -> calls` and `(workspace_id, agent_id) -> agents` (`MATCH SIMPLE`), non-empty `action` and `entity_type` |

---

## 3. Enum Values & State Distinctions

- **Workspaces**: `status` ∈ `active`, `suspended`, `archived`.
- **Users**: `status` ∈ `active`, `invited`, `disabled`.
- **Workspace Memberships**: `role` ∈ `owner`, `admin`, `analyst`, `viewer`; `status` ∈ `active`, `invited`, `suspended`.
- **Agents**: `status` ∈ `active`, `inactive`, `archived`.
- **Calls**: `direction` ∈ `inbound`, `outbound`, `web`; `status` ∈ `ingested`, `evaluating`, `evaluated`, `failed`, `archived`; `transcript_status` ∈ `pending`, `available`, `missing`, `partial`.
- **Transcript Segments**: `speaker` ∈ `agent`, `customer`, `system`, `unknown`.
- **Policies & Policy Versions**: `policies.status` ∈ `draft`, `active`, `disabled`, `archived`; `severity` ∈ `critical`, `high`, `medium`, `low`; `evaluation_mode` ∈ `deterministic`, `semantic`, `hybrid`.
- **Evaluation Runs**:
  - `trigger_type` ∈ `api`, `manual`, `batch`, `scheduled`, `replay`.
  - `status` (execution lifecycle) ∈ `pending`, `running`, `completed`, `partial`, `failed`, `cancelled`.
  - `overall_outcome` (safety verdict, nullable while in progress) ∈ `pass`, `violation`, `needs_review`, `evaluation_error` — **intentionally excludes `not_applicable`**.
- **Evaluation Run Policies**:
  - `status` ∈ `pending`, `running`, `completed`, `failed`, `skipped`.
  - `outcome` ∈ `pass`, `violation`, `needs_review`, `not_applicable`, `evaluation_error`.
- **Findings**: `source` ∈ `deterministic`, `semantic`, `human`; `outcome` ∈ `pass`, `violation`, `needs_review`, `not_applicable`, `evaluation_error`; `status` ∈ `open`, `acknowledged`, `resolved`, `dismissed`, `false_positive`.
- **Evidence Spans**: `evidence_type` ∈ `supporting`, `contradicting`, `context`.
- **Evaluation Jobs**: `status` ∈ `pending`, `processing`, `completed`, `failed`, `cancelled`.

### Evaluation Outcome Semantics
- An evaluation run aggregates per-policy outcomes (`pass`, `violation`, `needs_review`, `not_applicable`, `evaluation_error`) into an overall verdict where `not_applicable` on individual policies does not produce an overall `not_applicable` run outcome.
- `evaluation_error` is a first-class failure state and **must never be treated as `pass`** (fail-closed on hard invariants).

---

## 4. Tenant Isolation Strategy

1. **Database-enforced composite keys**: Every tenant-owned table includes `workspace_id NOT NULL`. Parent tables expose `UNIQUE(workspace_id, id)` so child tables enforce same-workspace membership via composite foreign keys (`calls -> agents`, `transcript_segments -> calls`, `policy_versions -> policies`, `policies.current_version_id -> policy_versions`, `evaluation_runs -> calls`, `evaluation_run_policies -> evaluation_runs`, `evaluation_run_policies -> policy_versions`, `findings -> evaluation_runs`, `findings -> evaluation_run_policies`, `evidence_spans -> findings`, `evidence_spans -> transcript_segments`, `evaluation_jobs -> calls`, `evaluation_jobs -> evaluation_runs`, `audit_events -> calls/agents`).
2. **Repository & service-layer filtering (mandatory)**: PostgreSQL Row-Level Security (RLS) is intentionally not enabled in Stage 2. All future repository queries, updates, and mutations must explicitly scope `WHERE workspace_id = :workspace_id` from the authenticated tenant context.

---

## 5. Policy Version Immutability & Circular FK Design

- `policies.current_version_id` references `policy_versions(workspace_id, policy_id, id)` while `policy_versions(workspace_id, policy_id)` references `policies(workspace_id, id)`.
- **Migration resolution**:
  1. `upgrade()` creates `policies` without `fk_policies_current_version`.
  2. `upgrade()` creates `policy_versions`.
  3. `upgrade()` adds `fk_policies_current_version` (`(workspace_id, id, current_version_id) -> policy_versions(workspace_id, policy_id, id)`), guaranteeing the selected version belongs to the same policy and workspace.
  4. `downgrade()` explicitly drops `fk_policies_current_version` before dropping `policy_versions` and `policies`.
- **Immutability contract**: `policy_versions` has no `updated_at` column and is append-only by application convention. Any edit to rule definitions, severity, or mode must insert a new `PolicyVersion` with `version_number + 1`, recompute `content_hash`, and update `policies.current_version_id`.

---

## 6. Evidence Traceability

- `findings` carries `(workspace_id, call_id, evaluation_run_id)` constrained against `evaluation_runs(workspace_id, call_id, id)` and `(workspace_id, evaluation_run_id, policy_version_id, evaluation_run_policy_id)` constrained against `evaluation_run_policies`.
- `evidence_spans` carries `(workspace_id, call_id)` with composite FKs to both `findings(workspace_id, call_id, id)` and `transcript_segments(workspace_id, call_id, id)`, guaranteeing at the PostgreSQL level that evidence cannot point to a transcript segment from another call or workspace.
- Service-layer validation in Stage 3+ should additionally verify that `char_start`/`char_end` bounds fall within `transcript_segments.text` length and `quoted_text` matches the referenced slice.

---

## 7. Index Strategy

- **Calls**: `(workspace_id, started_at DESC)`, `(workspace_id, agent_id, started_at DESC)`, `(workspace_id, status)`, plus partial unique indexes `(workspace_id, external_call_id) WHERE external_call_id IS NOT NULL` and `(workspace_id, idempotency_key) WHERE idempotency_key IS NOT NULL`.
- **Agents**: partial unique index `(workspace_id, external_agent_id) WHERE external_agent_id IS NOT NULL`, `(workspace_id, status)`.
- **Transcript Segments**: `(call_id, sequence_number)`, `(workspace_id, call_id)`.
- **Policies & Versions**: `policies(workspace_id, status)`, `policy_versions(policy_id, version_number)`, `policy_versions(workspace_id, policy_id)`.
- **Evaluations & Findings**: `evaluation_runs(workspace_id, created_at DESC)`, `(workspace_id, call_id)`, `(workspace_id, status)`, `evaluation_run_policies(evaluation_run_id, policy_version_id)`, `findings(workspace_id, created_at DESC)`, `(workspace_id, severity, status)`, `evidence_spans(finding_id)`, `evidence_spans(transcript_segment_id)`.
- **Pending Job Queue**: partial index `ix_evaluation_jobs_pending_queue` on `(priority DESC, available_at) WHERE status = 'pending'`, plus partial unique index `uq_evaluation_jobs_active_call` on `(workspace_id, call_id) WHERE status IN ('pending', 'processing')` to prevent duplicate queued jobs per call during ingestion.
- **Audit Events**: `(workspace_id, created_at DESC)`, `(workspace_id, entity_type, entity_id)`.

---

## 8. Deletion & Retention Considerations

- Historical records (`calls`, `transcript_segments`, `policies`, `policy_versions`, `evaluation_runs`, `evaluation_run_policies`, `findings`, `evidence_spans`, `evaluation_jobs`, `audit_events`) use `ON DELETE RESTRICT` on business-critical parent foreign keys so audit trails and evaluation provenance cannot be silently cascade-deleted.
- Optional user references (`invited_by_user_id`, `created_by_user_id`, `actor_user_id`) use `ON DELETE SET NULL` to preserve records if a user reference is cleared.
- `audit_events` is append-only; secrets, tokens, passwords, and API keys must never be stored in `audit_events.details`.

---

## 9. Running Migrations

From `services/api/` (with `DATABASE_URL` configured for `postgresql+asyncpg://`):

```bash
# Apply all migrations
uv run alembic upgrade head

# Check current revision
uv run alembic current

# Revert to empty schema
uv run alembic downgrade base
```

Inside Docker Compose:

```bash
docker compose exec api alembic upgrade head
```
