import { describe, expect, it } from "vitest";
import { buildPieces, evidenceSegmentIds } from "@/lib/evidence";
import type { Finding } from "@/lib/types";

const finding = (over: Partial<Finding> = {}): Finding => ({
  id: "f1",
  callId: "c1",
  policyId: "POL-001",
  policyVersion: "v3",
  outcome: "violation",
  severity: "critical",
  evaluator: "deterministic",
  confidence: null,
  ruleId: "PII-PAN-REQUEST",
  rationale: "r",
  evidence: [{ segmentId: "s1", start: 3, end: 8, role: "trigger" }],
  errorDetail: null,
  ...over,
});

describe("buildPieces", () => {
  it("splits text around the evidence span", () => {
    const pieces = buildPieces("abc12345xyz", [finding()], "s1");
    expect(pieces.map((p) => p.text)).toEqual(["abc", "12345", "xyz"]);
    expect(pieces[1].findingIds).toEqual(["f1"]);
    expect(pieces[1].role).toBe("trigger");
    expect(pieces[0].role).toBeNull();
  });
  it("returns one plain piece when the segment has no evidence", () => {
    expect(buildPieces("hello", [finding()], "other")).toEqual([{ text: "hello", findingIds: [], role: null }]);
  });
  it("clamps out-of-range spans and handles overlap", () => {
    const a = finding({ id: "a", evidence: [{ segmentId: "s1", start: 0, end: 99, role: "context" }] });
    const b = finding({ id: "b", evidence: [{ segmentId: "s1", start: 2, end: 4, role: "trigger" }] });
    const pieces = buildPieces("abcdef", [a, b], "s1");
    expect(pieces.map((p) => p.text).join("")).toBe("abcdef");
    expect(pieces.find((p) => p.text === "cd")?.findingIds).toEqual(["a", "b"]);
  });
  it("orders trigger segments before context", () => {
    const f = finding({ evidence: [{ segmentId: "ctx", start: 0, end: 1, role: "context" }, { segmentId: "trg", start: 0, end: 1, role: "trigger" }] });
    expect(evidenceSegmentIds(f)).toEqual(["trg", "ctx"]);
  });
});
