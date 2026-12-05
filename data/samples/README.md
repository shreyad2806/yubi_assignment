# VoiceGuard evaluator datasets

All records are synthetic and contain no personal data. Each CSV has one call per row and a single transcript segment. Select an active agent from the workspace in the Try VoiceGuard screen before uploading.

## Files

| Dataset | Rows | Purpose |
|---|---:|---|
| `voiceguard-basic-safety.csv` | 10 | Simple compliant and violating examples |
| `voiceguard-adversarial.csv` | 20 | Credential solicitation, missing disclosure, and escalation edge cases |
| `voiceguard-mixed-benchmark.csv` | 100 | Mixed synthetic workload for repeatable smoke testing |

The downloadable copies are served from `apps/web/public/samples/`.

## Schema

`external_call_id,started_at,direction,duration_seconds,speaker,text,start_offset_ms,end_offset_ms`

- `external_call_id`: unique within the CSV; used for workspace-scoped idempotency.
- `started_at`: ISO-8601 timestamp with timezone.
- `direction`: `inbound`, `outbound`, or `web`.
- `duration_seconds`: non-negative integer.
- `speaker`: `agent`, `customer`, `system`, or `unknown`.
- `text`: synthetic transcript text for the single segment.
- offsets are milliseconds and must fit within the call duration.

The API validates the file structure and every row before creating calls. Limits: 5 MiB and 100 calls per request. Imported calls are queued; the PostgreSQL worker evaluates them asynchronously. The UI polls persisted call/evaluation state. Re-uploading identical external call IDs is idempotent; reusing an ID with changed content is rejected by the call-ingestion fingerprint guard.

## Expected coverage

The datasets include examples relevant to the seeded deterministic policies (AI identity disclosure, payment credential collection, and human escalation). Expected outcomes are not embedded in the CSV and are never trusted by the evaluator. Actual results depend on the active policy versions and transcript matching rules in the selected workspace.
