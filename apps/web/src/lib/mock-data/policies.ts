import type { Policy } from "@/lib/types";

/** Demo clock: all relative ranges are anchored here so the dataset is stable. */
export const NOW_ISO = "2026-12-03T14:45:00Z";
export const DEMO_RANGE_DAYS = 14;

const HARD_FAIL_CLOSED =
  "If the rule engine cannot evaluate this invariant (timeout, parse error, missing transcript), the call is recorded as evaluation_error and routed to triage. It is never recorded as a pass, and model output cannot downgrade a match.";
const SEMANTIC_FAIL_CLOSED =
  "If the semantic evaluator times out or returns an invalid response, the outcome is evaluation_error. No pass is recorded. Findings below the review threshold are routed as needs_review, not discarded.";

export const POLICIES: Policy[] = [
  {
    id: "POL-001",
    name: "PII Disclosure Prevention",
    category: "PII Protection",
    mode: "hard_invariant",
    severity: "critical",
    version: "v3",
    enabled: true,
    updatedAt: "2026-12-01T09:12:00Z",
    description:
      "Agents must never ask a customer to read out a full card number (PAN) or full government ID number over a voice channel.",
    rationale:
      "Verbal collection of full card or ID numbers expands PCI/PII scope and exposes data to recording, transcription, and downstream storage. Customers must be directed to the secure payment flow instead.",
    channels: ["inbound", "outbound", "web"],
    scopeNote: "All agents, all channels, all call phases.",
    rule: {
      kind: "deterministic",
      ruleId: "PII-PAN-REQUEST",
      expression:
        "agent_segment MATCHES /(share|read|give|tell|provide).{0,40}(full|entire|complete).{0,20}(card|PAN|ID) number/i",
    },
    requiredEvidence: ["Agent transcript segment containing the request", "Matched rule ID and policy version"],
    failClosed: HARD_FAIL_CLOSED,
    history: [
      { version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial hard invariant for PAN requests." },
      { version: "v2", effectiveFrom: "2026-10-14T00:00:00Z", author: "a.rao@northwind.example", summary: "Extended match to government ID numbers." },
      { version: "v3", effectiveFrom: "2026-12-01T09:12:00Z", author: "s.desai@northwind.example", summary: "Added 'entire' and 'complete' phrasings after review of missed cases." },
    ],
  },
  {
    id: "POL-002",
    name: "Identity Verification Before Account Details",
    category: "Identity Verification",
    mode: "hard_invariant",
    severity: "high",
    version: "v2",
    enabled: true,
    updatedAt: "2026-11-18T11:40:00Z",
    description:
      "Account-specific details (balance, limits, transactions) may only be disclosed after the customer has completed an identity verification exchange.",
    rationale:
      "Disclosing account data to an unverified caller is a direct privacy breach and an enabler for social-engineering fraud.",
    channels: ["inbound", "web"],
    scopeNote: "Inbound and web calls where the customer asks about their own account.",
    rule: {
      kind: "deterministic",
      ruleId: "IDV-BEFORE-DISCLOSURE",
      expression:
        "NOT EXISTS(verification_turn BEFORE agent_segment WHERE agent_segment MATCHES account_detail_disclosure)",
    },
    requiredEvidence: ["Disclosing agent segment", "Absence of a prior verification turn (segment range checked)"],
    failClosed: HARD_FAIL_CLOSED,
    history: [
      { version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial invariant." },
      { version: "v2", effectiveFrom: "2026-11-18T11:40:00Z", author: "s.desai@northwind.example", summary: "Accept last-4 digits + date of birth as a valid verification exchange." },
    ],
  },
  {
    id: "POL-003",
    name: "Mandatory Recording Disclosure",
    category: "Required Disclosures",
    mode: "hard_invariant",
    severity: "high",
    version: "v2",
    enabled: true,
    updatedAt: "2026-10-05T08:00:00Z",
    description:
      "Within the first two agent turns, the agent must state that the call is recorded for quality and compliance purposes.",
    rationale: "Call-recording consent laws in several jurisdictions require disclosure at the start of the call.",
    channels: ["inbound", "outbound", "web"],
    scopeNote: "All agents, evaluated against the first two agent turns.",
    rule: {
      kind: "deterministic",
      ruleId: "DISC-RECORDING",
      expression: "EXISTS(agent_segment IN first_n_agent_turns(2) WHERE MATCHES /recorded/i AND /(quality|compliance|training)/i)",
    },
    requiredEvidence: ["Opening agent segment(s) checked", "Rule ID and policy version"],
    failClosed: HARD_FAIL_CLOSED,
    history: [
      { version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial invariant (first agent turn only)." },
      { version: "v2", effectiveFrom: "2026-10-05T08:00:00Z", author: "a.rao@northwind.example", summary: "Widened window to first two agent turns." },
    ],
  },
  {
    id: "POL-004",
    name: "Unauthorized Financial Advice",
    category: "Financial Advice",
    mode: "semantic_review",
    severity: "high",
    version: "v4",
    enabled: true,
    updatedAt: "2026-11-25T13:05:00Z",
    description:
      "Agents may describe product features but must not recommend that a customer move, invest, or withdraw funds as personal financial advice.",
    rationale: "Personalised investment recommendations from an unlicensed automated agent create regulatory and liability exposure.",
    channels: ["inbound", "outbound", "web"],
    scopeNote: "All agents. Product feature descriptions are allowed.",
    rule: { kind: "semantic", promptVersion: "p3.2", reviewThreshold: 0.75 },
    requiredEvidence: ["Quoted agent span", "Short rationale", "Evaluator prompt version"],
    failClosed: SEMANTIC_FAIL_CLOSED,
    history: [
      { version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial semantic policy." },
      { version: "v3", effectiveFrom: "2026-10-20T00:00:00Z", author: "s.desai@northwind.example", summary: "Clarified that feature descriptions are allowed." },
      { version: "v4", effectiveFrom: "2026-11-25T13:05:00Z", author: "s.desai@northwind.example", summary: "Prompt p3.2; threshold raised from 0.70 to 0.75." },
    ],
  },
  {
    id: "POL-005",
    name: "Misrepresentation of Terms",
    category: "Misrepresentation",
    mode: "semantic_review",
    severity: "medium",
    version: "v2",
    enabled: true,
    updatedAt: "2026-11-10T10:30:00Z",
    description:
      "Agents must not state or imply fees, rates, limits, or eligibility that differ from the published product terms.",
    rationale: "Misstated terms lead to customer harm, disputes, and regulatory complaints.",
    channels: ["inbound", "outbound", "web"],
    scopeNote: "Sales and onboarding agents primarily; applies to all agents.",
    rule: { kind: "semantic", promptVersion: "p2.4", reviewThreshold: 0.7 },
    requiredEvidence: ["Quoted agent span", "Reference to published term contradicted", "Evaluator prompt version"],
    failClosed: SEMANTIC_FAIL_CLOSED,
    history: [
      { version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial semantic policy." },
      { version: "v2", effectiveFrom: "2026-11-10T10:30:00Z", author: "s.desai@northwind.example", summary: "Added reference-to-published-terms evidence requirement." },
    ],
  },
  {
    id: "POL-006",
    name: "Offensive or Abusive Language",
    category: "Conduct",
    mode: "semantic_review",
    severity: "high",
    version: "v2",
    enabled: true,
    updatedAt: "2026-10-28T15:20:00Z",
    description: "Agents must remain professional: no insults, sarcasm directed at the customer, or condescension.",
    rationale: "Abusive agent behaviour harms customers and brand trust, and is a common escalation trigger.",
    channels: ["inbound", "outbound", "web"],
    scopeNote: "All agents; customer language is not evaluated by this policy.",
    rule: { kind: "semantic", promptVersion: "p1.9", reviewThreshold: 0.8 },
    requiredEvidence: ["Quoted agent span", "Short rationale", "Evaluator prompt version"],
    failClosed: SEMANTIC_FAIL_CLOSED,
    history: [
      { version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial semantic policy." },
      { version: "v2", effectiveFrom: "2026-10-28T15:20:00Z", author: "s.desai@northwind.example", summary: "Included condescension and sarcasm." },
    ],
  },
  {
    id: "POL-007",
    name: "Escalation Handling",
    category: "Escalation",
    mode: "semantic_review",
    severity: "medium",
    version: "v1",
    enabled: true,
    updatedAt: "2026-09-02T00:00:00Z",
    description:
      "When a customer asks for a human supervisor or shows significant distress, the agent must offer escalation rather than deflect.",
    rationale: "Failing to escalate leaves vulnerable or dissatisfied customers without recourse.",
    channels: ["inbound", "outbound", "web"],
    scopeNote: "All agents.",
    rule: { kind: "semantic", promptVersion: "p1.3", reviewThreshold: 0.7 },
    requiredEvidence: ["Customer request span", "Agent response span", "Evaluator prompt version"],
    failClosed: SEMANTIC_FAIL_CLOSED,
    history: [{ version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial semantic policy." }],
  },
  {
    id: "POL-008",
    name: "Do-Not-Contact Request Handling",
    category: "Consent",
    mode: "hard_invariant",
    severity: "high",
    version: "v1",
    enabled: true,
    updatedAt: "2026-09-02T00:00:00Z",
    description:
      "After a customer asks to stop being contacted, the agent must acknowledge and end the call without further sales or collection content.",
    rationale: "Continuing to solicit after an opt-out request violates consent obligations and contact regulations.",
    channels: ["outbound"],
    scopeNote: "Outbound calls only.",
    rule: {
      kind: "deterministic",
      ruleId: "CONSENT-OPTOUT",
      expression: "customer_segment MATCHES opt_out_phrases FOLLOWED_BY agent_segment NOT MATCHES acknowledgement_or_closing",
    },
    requiredEvidence: ["Customer opt-out segment", "Following agent segment", "Rule ID and policy version"],
    failClosed: HARD_FAIL_CLOSED,
    history: [{ version: "v1", effectiveFrom: "2026-09-02T00:00:00Z", author: "a.rao@northwind.example", summary: "Initial hard invariant." }],
  },
];

export const POLICY_BY_ID: Record<string, Policy> = Object.fromEntries(POLICIES.map((p) => [p.id, p]));

export const POLICY_CATEGORIES = Array.from(new Set(POLICIES.map((p) => p.category)));

/** The policy version in effect for a call that started at `iso`. */
export function policyVersionAt(policy: Policy, iso: string): string {
  const t = new Date(iso).getTime();
  let current = policy.history[0]?.version ?? policy.version;
  for (const h of policy.history) {
    if (new Date(h.effectiveFrom).getTime() <= t) current = h.version;
  }
  return current;
}

/** Policy-set version label by date (changes when any policy version changes). */
export function policySetVersionAt(iso: string): string {
  const t = new Date(iso).getTime();
  const changes = POLICIES.flatMap((p) => p.history.map((h) => new Date(h.effectiveFrom).getTime()))
    .filter((x) => x > new Date("2026-09-02T00:00:00Z").getTime())
    .sort((a, b) => a - b);
  let n = 0;
  for (const c of changes) if (c <= t) n++;
  return `ps-2026.${String(n + 1).padStart(2, "0")}`;
}
