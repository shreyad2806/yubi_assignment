import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StatusBadge, SeverityBadge, OutcomeBadge } from "@/components/ui/badges";
import { CallInvestigation } from "@/components/calls/CallInvestigation";
import { PolicyForm } from "@/components/policies/PolicyForm";
import { Tabs } from "@/components/ui/Tabs";
import { Modal } from "@/components/ui/Modal";
import { CALLS, getFindings, getSegments } from "@/lib/mock-data/calls";
import { POLICY_BY_ID } from "@/lib/mock-data/policies";
import { policyFormSchema } from "@/lib/policy-schema";

describe("status rendering", () => {
  it("shows text and an icon, not only colour", () => {
    const { container } = render(
      <>
        <StatusBadge status="violation" />
        <SeverityBadge severity="critical" />
        <OutcomeBadge outcome="evaluation_error" />
      </>,
    );
    expect(screen.getByText("Violation")).toBeInTheDocument();
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("Evaluation error")).toBeInTheDocument();
    expect(container.querySelectorAll("svg").length).toBe(3);
  });
  it("renders a dash for no severity", () => {
    render(<SeverityBadge severity={null} />);
    expect(screen.getByLabelText("No severity")).toBeInTheDocument();
  });
});

describe("transcript-to-evidence highlighting", () => {
  const call = CALLS.find((c) => c.status === "violation" && getFindings(c.id).length === 1 && getFindings(c.id)[0].evidence.some((e) => e.role === "trigger"))!;
  const segments = getSegments(call.id);
  const findings = getFindings(call.id);
  const finding = findings[0];
  const evidenceIds = new Set(finding.evidence.map((e) => e.segmentId));

  it("highlights the matching segment when a finding is selected", async () => {
    const user = userEvent.setup();
    const { container } = render(<CallInvestigation segments={segments} findings={findings} agentLabel="Agent" />);
    expect(container.querySelectorAll('[data-highlighted="true"]').length).toBe(0);
    await user.click(screen.getByRole("button", { name: new RegExp(`${POLICY_BY_ID[finding.policyId].name}.*Highlight evidence`) }));
    const lit = Array.from(container.querySelectorAll('[data-highlighted="true"]')).map((el) => el.getAttribute("data-segment-id"));
    expect(new Set(lit)).toEqual(evidenceIds);
    const marks = container.querySelectorAll('mark[data-selected="true"]');
    expect(marks.length).toBeGreaterThan(0);
    const trigger = finding.evidence.find((e) => e.role === "trigger")!;
    const seg = segments.find((s) => s.id === trigger.segmentId)!;
    expect(container.querySelector('mark[data-evidence="trigger"][data-selected="true"]')?.textContent).toBe(seg.text.slice(trigger.start, trigger.end));
  });

  it("selects the finding when a flagged transcript segment is clicked", async () => {
    const user = userEvent.setup();
    const onSel = vi.fn();
    const { container } = render(<CallInvestigation segments={segments} findings={findings} agentLabel="Agent" onSelectionChange={onSel} />);
    const triggerSeg = finding.evidence.find((e) => e.role === "trigger")!.segmentId;
    await user.click(container.querySelector(`[data-segment-id="${triggerSeg}"] [role="button"]`)!);
    expect(onSel).toHaveBeenCalledWith(finding.id);
    expect(container.querySelector(`[data-finding-id="${finding.id}"]`)).toHaveAttribute("data-selected", "true");
  });

  it("never shows a confidence score for deterministic findings", () => {
    const det = CALLS.map((c) => getFindings(c.id)).flat().find((f) => f.evaluator === "deterministic")!;
    const c = CALLS.find((x) => x.id === det.callId)!;
    render(<CallInvestigation segments={getSegments(c.id)} findings={getFindings(c.id)} agentLabel="Agent" />);
    expect(screen.getAllByText(/no confidence score/i).length).toBeGreaterThan(0);
  });
});

describe("tabs and modal keyboard behaviour", () => {
  it("moves between tabs with arrow keys", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Tabs label="t" tabs={[{ id: "a", label: "A" }, { id: "b", label: "B" }]} value="a" onChange={onChange} />);
    screen.getByRole("tab", { name: "A" }).focus();
    await user.keyboard("{ArrowRight}");
    expect(onChange).toHaveBeenCalledWith("b");
  });
  it("closes the modal on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(<Modal open onClose={onClose} title="Test"><button>inside</button></Modal>);
    expect(screen.getByRole("dialog", { name: "Test" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});

describe("policy form validation", () => {
  it("shows validation errors and does not submit invalid input", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(
      <>
        <PolicyForm formId="f" onSubmit={onSubmit} />
        <button type="submit" form="f">Save</button>
      </>,
    );
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Name must be at least 3 characters/)).toBeInTheDocument();
    expect(screen.getByText(/at least 20 characters/)).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText(/Not persisted — backend not connected/)).toBeInTheDocument();
  });
  it("submits a valid semantic policy", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(
      <>
        <PolicyForm formId="f" onSubmit={onSubmit} />
        <button type="submit" form="f">Save</button>
      </>,
    );
    await user.type(screen.getByLabelText("Name"), "Promise of guaranteed returns");
    await user.type(screen.getByLabelText("Description"), "Agents must not promise guaranteed investment returns.");
    await user.type(screen.getByLabelText("Rationale"), "Guarantees are misleading.");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
  });
  it("requires an UPPER-KEBAB rule id for hard invariants and bounds the semantic threshold", () => {
    const base = { name: "Valid name", category: "Conduct", severity: "high", description: "x".repeat(25), rationale: "y".repeat(12), scopeNote: "All", requiredEvidence: "a", failClosed: "z".repeat(12), enabled: true };
    expect(policyFormSchema.safeParse({ ...base, mode: "hard_invariant", ruleId: "bad id", expression: "MATCHES /x/i" }).success).toBe(false);
    expect(policyFormSchema.safeParse({ ...base, mode: "hard_invariant", ruleId: "PII-PAN-REQUEST", expression: "MATCHES /x/i" }).success).toBe(true);
    expect(policyFormSchema.safeParse({ ...base, mode: "semantic_review", promptVersion: "p1.0", reviewThreshold: 0.2 }).success).toBe(false);
    expect(policyFormSchema.safeParse({ ...base, mode: "semantic_review", promptVersion: "p1.0", reviewThreshold: 0.8 }).success).toBe(true);
  });
  it("distinguishes hard invariant policy data from semantic", () => {
    expect(POLICY_BY_ID["POL-001"].rule.kind).toBe("deterministic");
    expect(POLICY_BY_ID["POL-004"].rule.kind).toBe("semantic");
    void within;
  });
});
