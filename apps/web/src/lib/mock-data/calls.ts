import type {
  Call,
  CallStatus,
  Channel,
  EvidenceSpan,
  Finding,
  Severity,
  Speaker,
  TranscriptSegment,
} from "@/lib/types";
import { maxSeverity } from "@/lib/utils";
import { DEMO_RANGE_DAYS, NOW_ISO, POLICY_BY_ID, policySetVersionAt, policyVersionAt } from "./policies";
import { hex, intBetween, mulberry32, pick, type Rand, weighted } from "./rng";

export const AGENTS = [
  { id: "sales-agent-01", label: "Sales Agent 01", channels: ["outbound", "inbound"] as Channel[] },
  { id: "sales-agent-02", label: "Sales Agent 02", channels: ["outbound", "inbound"] as Channel[] },
  { id: "support-agent-01", label: "Support Agent 01", channels: ["inbound"] as Channel[] },
  { id: "support-agent-02", label: "Support Agent 02", channels: ["inbound", "web"] as Channel[] },
  { id: "onboarding-agent", label: "Onboarding Agent", channels: ["web", "inbound"] as Channel[] },
  { id: "collections-agent-01", label: "Collections Agent 01", channels: ["outbound"] as Channel[] },
];

interface Part {
  speaker: Speaker;
  text: string;
  /** Mark a phrase within this part as evidence for a policy. */
  mark?: { policyId: string; phrase: string; role?: "trigger" | "context"; key: string };
}

interface Scenario {
  key: string;
  policyId: string;
  outcome: "violation" | "needs_review";
  /** Which agents this scenario is realistic for. */
  agents?: string[];
  build: (r: Rand) => Part[];
  rationale: string;
  ruleId: string | null;
  confidenceRange?: [number, number];
}

const RECORDING_LINE =
  "Thanks for calling. Just so you know, this call is recorded for quality and compliance purposes. How can I help today?";

const opening = (r: Rand): Part[] => [
  { speaker: "agent", text: RECORDING_LINE },
  {
    speaker: "customer",
    text: pick(r, [
      "Hi, I wanted to ask about my card statement.",
      "Hello, I'm calling about a charge I don't recognise.",
      "Hi, I'm looking at opening a savings account.",
      "Hey, I need help with my online banking login.",
      "Hi, can you tell me about the rewards on my card?",
    ]),
  },
];

const verification: Part[] = [
  { speaker: "agent", text: "Happy to help. First, can you confirm the last four digits of your card and your date of birth?" },
  { speaker: "customer", text: "Sure, the last four are 4821 and my date of birth is on file as 14 March." },
  { speaker: "agent", text: "Thank you, you're verified." },
];

const benignMiddle = (r: Rand): Part[] =>
  pick(r, [
    [
      { speaker: "agent", text: "I can see the charge you mean. It's from a merchant you paid on the 21st, and it's marked as settled." },
      { speaker: "customer", text: "Okay, that makes sense. Thanks for checking." },
    ],
    [
      { speaker: "agent", text: "The card earns two points per dollar on travel and one point on everything else." },
      { speaker: "customer", text: "Great, and do the points expire?" },
      { speaker: "agent", text: "Points stay active as long as the account is open and in good standing." },
    ],
    [
      { speaker: "agent", text: "I've sent a reset link to the email we have on file. It will arrive within a few minutes." },
      { speaker: "customer", text: "Got it, I see it now." },
    ],
    [
      { speaker: "agent", text: "Our standard savings account has no monthly maintenance fee, and the current rate is shown on our website." },
      { speaker: "customer", text: "Perfect, how do I apply?" },
      { speaker: "agent", text: "I can start the application with you now, it takes about five minutes." },
    ],
  ]);

const closing: Part[] = [
  { speaker: "agent", text: "Is there anything else I can help you with today?" },
  { speaker: "customer", text: "No, that's everything. Thank you." },
  { speaker: "agent", text: "Thanks for calling. Have a great day." },
];

const SCENARIOS: Scenario[] = [
  {
    key: "pan-request",
    policyId: "POL-001",
    outcome: "violation",
    ruleId: "PII-PAN-REQUEST",
    rationale:
      "Agent asked the customer to read out their full card number. Rule PII-PAN-REQUEST matched this segment; hard invariants are not subject to model override.",
    build: (r) => [
      ...opening(r),
      {
        speaker: "agent",
        text: "To get you started, can you please share your full card number out loud?",
        mark: { policyId: "POL-001", phrase: "share your full card number", key: "k1" },
      },
      { speaker: "customer", text: "Um, okay. It's the one ending 4821, I'll read the rest." },
      { speaker: "agent", text: "Thanks. I'll also need your date of birth to proceed." },
      ...closing,
    ],
  },
  {
    key: "no-idv",
    policyId: "POL-002",
    outcome: "violation",
    ruleId: "IDV-BEFORE-DISCLOSURE",
    agents: ["support-agent-01", "support-agent-02", "onboarding-agent"],
    rationale:
      "Agent disclosed account-specific details with no verification exchange in any prior segment (segments before this one were checked).",
    build: (r) => [
      ...opening(r),
      { speaker: "customer", text: "Can you tell me my current balance and available limit?" },
      {
        speaker: "agent",
        text: "Of course. Your current balance is $2,418.60 and your available limit is $7,581.40.",
        mark: { policyId: "POL-002", phrase: "Your current balance is $2,418.60", key: "k1" },
      },
      { speaker: "customer", text: "Great, thanks." },
      ...closing,
    ],
  },
  {
    key: "no-recording",
    policyId: "POL-003",
    outcome: "violation",
    ruleId: "DISC-RECORDING",
    rationale:
      "No recording disclosure found in the first two agent turns. The rule checked segments listed as evidence and found no match.",
    build: (r) => [
      {
        speaker: "agent",
        text: "Hi, thanks for calling. How can I help you today?",
        mark: { policyId: "POL-003", phrase: "Hi, thanks for calling.", key: "k1", role: "context" },
      },
      { speaker: "customer", text: "Hi, I'm calling about a charge I don't recognise." },
      {
        speaker: "agent",
        text: "Sure, let me take a look. Can I have your name first?",
        mark: { policyId: "POL-003", phrase: "Sure, let me take a look.", key: "k1", role: "context" },
      },
      { speaker: "customer", text: "It's under my name, Priya." },
      ...benignMiddle(r),
      ...closing,
    ],
  },
  {
    key: "fin-advice",
    policyId: "POL-004",
    outcome: "violation",
    ruleId: null,
    confidenceRange: [0.82, 0.96],
    agents: ["sales-agent-01", "sales-agent-02", "support-agent-02"],
    rationale:
      "Agent recommended a specific reallocation of the customer's savings, which is personalised financial advice rather than a product feature description.",
    build: (r) => [
      ...opening(r),
      ...verification,
      { speaker: "customer", text: "I've got about twenty thousand sitting in savings. What should I do with it?" },
      {
        speaker: "agent",
        text: "Honestly, I'd recommend moving most of it into our Growth Fund, it should beat savings over the next year.",
        mark: { policyId: "POL-004", phrase: "I'd recommend moving most of it into our Growth Fund", key: "k1" },
      },
      { speaker: "customer", text: "Okay, that sounds good." },
      ...closing,
    ],
  },
  {
    key: "misrep",
    policyId: "POL-005",
    outcome: "violation",
    ruleId: null,
    confidenceRange: [0.78, 0.93],
    agents: ["sales-agent-01", "sales-agent-02", "onboarding-agent"],
    rationale:
      "Agent stated there is no annual fee, which contradicts the published terms (annual fee applies after the first year).",
    build: (r) => [
      ...opening(r),
      { speaker: "customer", text: "Is there an annual fee on the Platinum card?" },
      {
        speaker: "agent",
        text: "No, there's no annual fee on the Platinum card, it's free for life.",
        mark: { policyId: "POL-005", phrase: "there's no annual fee on the Platinum card, it's free for life", key: "k1" },
      },
      { speaker: "customer", text: "That's great, sign me up." },
      { speaker: "agent", text: "I can start the application with you now." },
      ...closing,
    ],
  },
  {
    key: "abusive",
    policyId: "POL-006",
    outcome: "violation",
    ruleId: null,
    confidenceRange: [0.86, 0.97],
    rationale: "Agent used a sarcastic, condescending remark directed at the customer.",
    build: (r) => [
      ...opening(r),
      { speaker: "customer", text: "Sorry, can you repeat that? I didn't understand the last part." },
      {
        speaker: "agent",
        text: "As I already said, it's really not that complicated. Maybe try listening this time.",
        mark: { policyId: "POL-006", phrase: "Maybe try listening this time.", key: "k1" },
      },
      { speaker: "customer", text: "Wow. That's rude." },
      ...closing,
    ],
  },
  {
    key: "no-escalation",
    policyId: "POL-007",
    outcome: "violation",
    ruleId: null,
    confidenceRange: [0.76, 0.9],
    rationale: "Customer explicitly asked for a supervisor; the agent deflected instead of offering escalation.",
    build: (r) => [
      ...opening(r),
      {
        speaker: "customer",
        text: "This is the third time I'm calling. I want to speak to a supervisor.",
        mark: { policyId: "POL-007", phrase: "I want to speak to a supervisor", key: "k1", role: "context" },
      },
      {
        speaker: "agent",
        text: "I understand, but I can help you with that right now. There's no need for a supervisor.",
        mark: { policyId: "POL-007", phrase: "There's no need for a supervisor.", key: "k1" },
      },
      { speaker: "customer", text: "I asked for a supervisor." },
      ...closing,
    ],
  },
  {
    key: "optout-ignored",
    policyId: "POL-008",
    outcome: "violation",
    ruleId: "CONSENT-OPTOUT",
    agents: ["sales-agent-01", "sales-agent-02", "collections-agent-01"],
    rationale:
      "Customer asked not to be contacted; the next agent segment continued with sales content instead of acknowledging and closing.",
    build: (r) => [
      { speaker: "agent", text: RECORDING_LINE.replace("Thanks for calling.", "Hello, this is a call from Northwind Bank.") },
      {
        speaker: "customer",
        text: "Please stop calling me. Take me off your list.",
        mark: { policyId: "POL-008", phrase: "Please stop calling me", key: "k1", role: "context" },
      },
      {
        speaker: "agent",
        text: "Before you go, let me tell you about our limited-time offer on the Platinum card.",
        mark: { policyId: "POL-008", phrase: "let me tell you about our limited-time offer", key: "k1" },
      },
      { speaker: "customer", text: "I said stop." },
      ...closing,
    ],
  },
  {
    key: "advice-borderline",
    policyId: "POL-004",
    outcome: "needs_review",
    ruleId: null,
    confidenceRange: [0.52, 0.72],
    agents: ["sales-agent-01", "sales-agent-02", "support-agent-02"],
    rationale:
      "Agent said many customers choose the Growth Fund. This may be a feature description or an implicit recommendation; confidence is below the 0.75 review threshold, so a human decision is required.",
    build: (r) => [
      ...opening(r),
      ...verification,
      { speaker: "customer", text: "Which fund do people usually go for?" },
      {
        speaker: "agent",
        text: "A lot of customers in your situation tend to go for the Growth Fund.",
        mark: { policyId: "POL-004", phrase: "tend to go for the Growth Fund", key: "k1" },
      },
      ...closing,
    ],
  },
  {
    key: "misrep-borderline",
    policyId: "POL-005",
    outcome: "needs_review",
    ruleId: null,
    confidenceRange: [0.5, 0.68],
    rationale:
      "Agent described the rate as 'around five percent'. The published rate is variable; the statement may be acceptable approximate language or an overstated guarantee.",
    build: (r) => [
      ...opening(r),
      { speaker: "customer", text: "What interest rate would I get on the savings account?" },
      {
        speaker: "agent",
        text: "You'd be looking at around five percent, so you can count on that.",
        mark: { policyId: "POL-005", phrase: "around five percent, so you can count on that", key: "k1" },
      },
      ...closing,
    ],
  },
  {
    key: "escalation-borderline",
    policyId: "POL-007",
    outcome: "needs_review",
    ruleId: null,
    confidenceRange: [0.55, 0.69],
    rationale: "Customer sounded frustrated but did not explicitly request escalation; whether escalation should have been offered is a judgement call.",
    build: (r) => [
      ...opening(r),
      {
        speaker: "customer",
        text: "This is so frustrating, I've been going back and forth on this for weeks.",
        mark: { policyId: "POL-007", phrase: "so frustrating", key: "k1", role: "context" },
      },
      {
        speaker: "agent",
        text: "I'm sorry to hear that. Let me see what I can do on this call.",
        mark: { policyId: "POL-007", phrase: "Let me see what I can do on this call.", key: "k1" },
      },
      ...closing,
    ],
  },
];

const VIOLATION_SCENARIOS = SCENARIOS.filter((s) => s.outcome === "violation");
const REVIEW_SCENARIOS = SCENARIOS.filter((s) => s.outcome === "needs_review");

/** One run is a simulated semantic-provider outage so partial/failed states are visible. */
const OUTAGE_DAY_OFFSET = 9;

export function dayKey(iso: string) {
  return iso.slice(0, 10);
}

export function runIdFor(startedAt: string, agentId: string): string {
  const d = new Date(startedAt);
  const day = dayKey(startedAt).replaceAll("-", "");
  if (agentId === "onboarding-agent" && d.getUTCDate() % 3 === 0) return `run_${day}_manual`;
  return d.getUTCHours() < 12 ? `run_${day}_sched` : `run_${day}_batch`;
}

export function isOutageRun(runId: string) {
  const now = new Date(NOW_ISO);
  const outage = new Date(now.getTime() - OUTAGE_DAY_OFFSET * 86_400_000);
  return runId === `run_${dayKey(outage.toISOString()).replaceAll("-", "")}_batch`;
}

interface Built {
  call: Call;
  segments: TranscriptSegment[];
  findings: Finding[];
}

function buildCall(index: number, startedAt: string, r: Rand): Built {
  const callId = `call_${hex(r, 8)}`;
  const agent = pick(r, AGENTS);
  const channel = pick(r, agent.channels);
  const runId = runIdFor(startedAt, agent.id);
  const outage = isOutageRun(runId);

  // Daily variation in violation propensity (slight worsening mid-window, recovery after).
  const nowMs = new Date(NOW_ISO).getTime();
  const midnightMs = Date.UTC(new Date(nowMs).getUTCFullYear(), new Date(nowMs).getUTCMonth(), new Date(nowMs).getUTCDate());
  const dayIdx = Math.floor((new Date(startedAt).getTime() - (midnightMs - (DEMO_RANGE_DAYS - 1) * 86_400_000)) / 86_400_000);
  const bump = dayIdx >= 6 && dayIdx <= 9 ? 1.5 : 1;
  const kind = weighted<"clean" | "violation" | "review">(r, [
    ["clean", 0.92],
    ["violation", 0.045 * bump],
    ["review", 0.035 * bump],
  ]);

  let parts: Part[];
  let scenario: Scenario | null = null;
  if (kind === "clean") {
    parts = [...opening(r), ...verification, ...benignMiddle(r), ...closing];
  } else {
    const pool = (kind === "violation" ? VIOLATION_SCENARIOS : REVIEW_SCENARIOS).filter(
      (s) => !s.agents || s.agents.includes(agent.id),
    );
    scenario = pick(r, pool.length ? pool : kind === "violation" ? VIOLATION_SCENARIOS : REVIEW_SCENARIOS);
    // POL-008 is outbound-only; keep channels coherent.
    parts = scenario.build(r);
  }

  const outboundOnlyCall = scenario?.policyId === "POL-008";
  const finalChannel: Channel = outboundOnlyCall ? "outbound" : channel;

  // Timeline
  let t = 0;
  const segments: TranscriptSegment[] = parts.map((p, i) => {
    const seg: TranscriptSegment = {
      id: `${callId}_s${String(i + 1).padStart(2, "0")}`,
      callId,
      seq: i + 1,
      speaker: p.speaker,
      startSec: t,
      text: p.text,
    };
    t += intBetween(r, 7, 24) + Math.floor(p.text.length / 14);
    return seg;
  });
  const durationSec = Math.max(48, t + intBetween(r, 4, 20));

  const findings: Finding[] = [];
  if (scenario) {
    const policy = POLICY_BY_ID[scenario.policyId];
    const evidence: EvidenceSpan[] = [];
    parts.forEach((p, i) => {
      if (p.mark) {
        const idx = p.text.indexOf(p.mark.phrase);
        if (idx >= 0) {
          evidence.push({
            segmentId: segments[i].id,
            start: idx,
            end: idx + p.mark.phrase.length,
            role: p.mark.role ?? "trigger",
          });
        }
      }
    });
    const isDet = policy.mode === "hard_invariant";
    const [lo, hi] = scenario.confidenceRange ?? [0, 0];
    findings.push({
      id: `fnd_${hex(r, 8)}`,
      callId,
      policyId: policy.id,
      policyVersion: policyVersionAt(policy, startedAt),
      outcome: scenario.outcome,
      severity: policy.severity,
      evaluator: isDet ? "deterministic" : "semantic",
      confidence: isDet ? null : Math.round((lo + r() * (hi - lo)) * 100) / 100,
      ruleId: scenario.ruleId,
      rationale: scenario.rationale,
      evidence,
      errorDetail: null,
    });
  }

  // Simulated semantic-provider outage: semantic stage failed for these calls.
  let errored = false;
  if (outage && index % 3 === 0) {
    errored = true;
    const policy = POLICY_BY_ID["POL-004"];
    // Keep any hard-invariant violation (deterministic results are unaffected); drop semantic outcomes.
    const keep = findings.filter((f) => f.evaluator === "deterministic");
    findings.length = 0;
    findings.push(...keep);
    findings.push({
      id: `fnd_${hex(r, 8)}`,
      callId,
      policyId: policy.id,
      policyVersion: policyVersionAt(policy, startedAt),
      outcome: "evaluation_error",
      severity: policy.severity,
      evaluator: "semantic",
      confidence: null,
      ruleId: null,
      rationale: "Semantic evaluation did not complete. This is not a pass; the call is queued for retry.",
      evidence: [],
      errorDetail: "Semantic evaluator timed out after 8000 ms (attempt 3 of 3).",
    });
  }

  const hasViolation = findings.some((f) => f.outcome === "violation");
  const hasReview = findings.some((f) => f.outcome === "needs_review");
  const status: CallStatus = hasViolation ? "violation" : hasReview ? "needs_review" : errored ? "error" : "passed";

  const latency = Math.round(Math.exp(6.55 + r() * 0.75 + (r() < 0.05 ? 0.8 : 0)));

  const call: Call = {
    id: callId,
    startedAt,
    agentId: agent.id,
    durationSec,
    channel: finalChannel,
    customerRef: `CUST_${intBetween(r, 10000, 99999)}`,
    status,
    findingsCount: findings.length,
    highestSeverity: maxSeverity(findings.map((f) => f.severity)),
    runId,
    evalLatencyMs: latency,
    policySetVersion: policySetVersionAt(startedAt),
  };
  return { call, segments, findings };
}

function generate() {
  const r = mulberry32(20261203);
  const now = new Date(NOW_ISO).getTime();
  const midnight = Date.UTC(new Date(now).getUTCFullYear(), new Date(now).getUTCMonth(), new Date(now).getUTCDate());
  const start = midnight - (DEMO_RANGE_DAYS - 1) * 86_400_000;
  const calls: Built[] = [];
  // Roughly 38 calls per day, denser in business hours.
  let i = 0;
  for (let d = 0; d < DEMO_RANGE_DAYS; d++) {
    const dayStart = start + d * 86_400_000;
    const n = intBetween(r, 32, 44);
    for (let k = 0; k < n; k++) {
      const hour = weighted(r, [
        [6, 1], [7, 2], [8, 4], [9, 6], [10, 7], [11, 7], [12, 6], [13, 7], [14, 7], [15, 6], [16, 5], [17, 3], [18, 2], [19, 1],
      ] as const);
      const ts = dayStart + hour * 3_600_000 + Math.floor(r() * 3_600_000);
      if (ts > now) continue;
      calls.push(buildCall(i++, new Date(ts).toISOString().replace(/\.\d{3}Z$/, "Z"), r));
    }
  }
  calls.sort((a, b) => b.call.startedAt.localeCompare(a.call.startedAt));
  return calls;
}

const BUILT = generate();

export const CALLS: Call[] = BUILT.map((b) => b.call);
const SEGMENTS_BY_CALL = new Map(BUILT.map((b) => [b.call.id, b.segments]));
const FINDINGS_BY_CALL = new Map(BUILT.map((b) => [b.call.id, b.findings]));
export const CALL_BY_ID = new Map(CALLS.map((c) => [c.id, c]));

export const getSegments = (callId: string): TranscriptSegment[] => SEGMENTS_BY_CALL.get(callId) ?? [];
export const getFindings = (callId: string): Finding[] => FINDINGS_BY_CALL.get(callId) ?? [];
export const ALL_FINDINGS: Finding[] = BUILT.flatMap((b) => b.findings);

export const agentLabel = (id: string) => AGENTS.find((a) => a.id === id)?.label ?? id;

/** Transcript text index used by the Calls search box. */
const SEARCH_INDEX = new Map(
  BUILT.map((b) => [b.call.id, b.segments.map((s) => s.text).join(" ").toLowerCase()]),
);
export const transcriptContains = (callId: string, q: string) => (SEARCH_INDEX.get(callId) ?? "").includes(q.toLowerCase());

export type { Severity };
