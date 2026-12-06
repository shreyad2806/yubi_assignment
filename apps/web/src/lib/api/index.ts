/**
 * Public frontend API surface.
 *
 * All application data access must use the workspace-scoped HTTP client.
 * Synthetic fixtures remain isolated under __tests__ for deterministic unit tests.
 */
export { ApiError, voiceguardApi } from "./client";
export type {
  ApiAuditEvent,
  ApiCallSummary,
  ApiEvaluation,
  ApiEvidence,
  ApiFinding,
  ApiPolicy,
  ApiPolicySummary,
  CallInvestigation,
  DashboardSummary,
  DashboardTrend,
  Page,
} from "./client";
