/**
 * Frontend domain types. These mirror the vocabulary in docs/architecture/domain-model.md.
 * All timestamps are ISO-8601 strings in UTC. Nullable fields are explicit.
 */

export type Severity = "critical" | "high" | "medium" | "low";
export type CallStatus = "passed" | "violation" | "needs_review" | "error";
export type FindingOutcome =
  | "pass"
  | "violation"
  | "needs_review"
  | "not_applicable"
  | "evaluation_error";
export type EvaluatorType = "deterministic" | "semantic";
export type EnforcementMode = "hard_invariant" | "semantic_review";
export type Channel = "inbound" | "outbound" | "web";
export type Speaker = "agent" | "customer";

export type PolicyCategory =
  | "PII Protection"
  | "Identity Verification"
  | "Required Disclosures"
  | "Financial Advice"
  | "Misrepresentation"
  | "Conduct"
  | "Escalation"
  | "Consent";

export interface Call {
  id: string;
  startedAt: string;
  agentId: string;
  durationSec: number;
  channel: Channel;
  customerRef: string;
  status: CallStatus;
  findingsCount: number;
  highestSeverity: Severity | null;
  runId: string;
  evalLatencyMs: number;
  policySetVersion: string;
}

export interface TranscriptSegment {
  id: string;
  callId: string;
  seq: number;
  speaker: Speaker;
  /** Offset from call start in seconds. */
  startSec: number;
  /** Redacted text — synthetic demo data only. */
  text: string;
}

export interface EvidenceSpan {
  segmentId: string;
  /** Character offsets within segment text, end-exclusive. */
  start: number;
  end: number;
  role: "trigger" | "context";
}

export interface Finding {
  id: string;
  callId: string;
  policyId: string;
  policyVersion: string;
  outcome: Exclude<FindingOutcome, "pass" | "not_applicable">;
  severity: Severity;
  evaluator: EvaluatorType;
  /** Model confidence (uncalibrated). Always null for deterministic evaluators. */
  confidence: number | null;
  ruleId: string | null;
  rationale: string;
  evidence: EvidenceSpan[];
  errorDetail: string | null;
}

export interface PolicyVersion {
  version: string;
  effectiveFrom: string;
  author: string;
  summary: string;
}

export type RuleConfig =
  | { kind: "deterministic"; ruleId: string; expression: string }
  | { kind: "semantic"; promptVersion: string; reviewThreshold: number };

export interface Policy {
  id: string;
  name: string;
  category: PolicyCategory;
  mode: EnforcementMode;
  severity: Severity;
  version: string;
  enabled: boolean;
  updatedAt: string;
  description: string;
  rationale: string;
  channels: Channel[];
  scopeNote: string;
  rule: RuleConfig;
  requiredEvidence: string[];
  failClosed: string;
  history: PolicyVersion[];
  /** True when edited locally and not persisted. */
  localDraft?: boolean;
}

export type RunTrigger = "manual" | "batch" | "scheduled";
export type RunStatus = "completed" | "partial" | "failed";
export type StageId =
  | "received"
  | "normalized"
  | "deterministic"
  | "semantic"
  | "aggregation"
  | "persisted";
export type StageStatus = "succeeded" | "partial" | "failed" | "skipped";

export interface RunStage {
  id: StageId;
  name: string;
  status: StageStatus;
  durationMs: number;
  errorCount: number;
  retryable: boolean;
  note: string | null;
}

export interface EvaluationRun {
  id: string;
  createdAt: string;
  endedAt: string;
  trigger: RunTrigger;
  inputCount: number;
  completedCount: number;
  failedCount: number;
  durationMs: number;
  policySetVersion: string;
  deterministicEngineVersion: string;
  semanticEvaluatorVersion: string;
  status: RunStatus;
  idempotencyKey: string;
  idempotencyStatus: "accepted" | "replayed";
  stages: RunStage[];
}

export type AuditEventType =
  | "evaluation.run.started"
  | "evaluation.run.completed"
  | "evaluation.run.partial"
  | "policy.created"
  | "policy.updated"
  | "policy.disabled"
  | "call.reviewed"
  | "report.exported"
  | "settings.updated";

export interface AuditEvent {
  id: string;
  timestamp: string;
  actor: { name: string; kind: "user" | "service" };
  event: AuditEventType;
  entity: { type: "run" | "policy" | "call" | "report" | "workspace"; id: string };
  policyVersion: string | null;
  evaluatorVersion: string | null;
  correlationId: string;
  result: "success" | "failure" | "denied";
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  note: string | null;
}

export type DateRangeKey = "24h" | "7d" | "14d";
export type EnvironmentKey = "demo" | "local";
