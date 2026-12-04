import { describe, expect, it } from "vitest";
import { CALLS } from "@/lib/mock-data/calls";
import { DEFAULT_FILTERS, applyFilters, parseFilters, serializeFilters } from "@/lib/calls-filter";

describe("call filters", () => {
  it("round-trips through URL search params and omits defaults", () => {
    const f = { ...DEFAULT_FILTERS, status: "violation" as const, severity: "critical" as const, page: 2 };
    const qs = serializeFilters(f);
    expect(qs).toBe("status=violation&severity=critical&page=2");
    expect(parseFilters(new URLSearchParams(qs))).toMatchObject({ status: "violation", severity: "critical", page: 2 });
  });
  it("ignores invalid param values", () => {
    const f = parseFilters(new URLSearchParams("status=bogus&page=-3&sort=nope&size=7"));
    expect(f.status).toBe("");
    expect(f.page).toBe(1);
    expect(f.sort).toBe(DEFAULT_FILTERS.sort);
    expect(f.size).toBe(DEFAULT_FILTERS.size);
  });
  it("filters by status and severity", () => {
    const rows = applyFilters(CALLS, { ...DEFAULT_FILTERS, status: "violation", severity: "critical" });
    expect(rows.length).toBeGreaterThan(0);
    expect(rows.every((c) => c.status === "violation" && c.highestSeverity === "critical")).toBe(true);
  });
  it("searches transcript text and call IDs", () => {
    const byText = applyFilters(CALLS, { ...DEFAULT_FILTERS, q: "supervisor" });
    expect(byText.length).toBeGreaterThan(0);
    const id = CALLS[3].id;
    expect(applyFilters(CALLS, { ...DEFAULT_FILTERS, q: id }).map((c) => c.id)).toContain(id);
  });
  it("sorts by duration both ways", () => {
    const asc = applyFilters(CALLS, { ...DEFAULT_FILTERS, sort: "durationSec", dir: "asc" });
    const desc = applyFilters(CALLS, { ...DEFAULT_FILTERS, sort: "durationSec", dir: "desc" });
    expect(asc[0].durationSec).toBeLessThanOrEqual(asc[asc.length - 1].durationSec);
    expect(desc[0].durationSec).toBeGreaterThanOrEqual(desc[desc.length - 1].durationSec);
  });
});

describe("mock data integrity", () => {
  it("never records deterministic findings with a confidence value", async () => {
    const { ALL_FINDINGS } = await import("@/lib/mock-data/calls");
    expect(ALL_FINDINGS.filter((f) => f.evaluator === "deterministic").every((f) => f.confidence === null)).toBe(true);
  });
  it("never marks a call with an evaluation_error finding as passed", async () => {
    const { getFindings } = await import("@/lib/mock-data/calls");
    const bad = CALLS.filter((c) => getFindings(c.id).some((f) => f.outcome === "evaluation_error") && c.status === "passed");
    expect(bad).toEqual([]);
  });
  it("points every evidence span at an existing segment with in-range offsets", async () => {
    const { getFindings, getSegments } = await import("@/lib/mock-data/calls");
    for (const c of CALLS) {
      const segs = getSegments(c.id);
      for (const f of getFindings(c.id)) {
        for (const e of f.evidence) {
          const seg = segs.find((s) => s.id === e.segmentId);
          expect(seg, `${f.id} -> ${e.segmentId}`).toBeTruthy();
          expect(e.start).toBeGreaterThanOrEqual(0);
          expect(e.end).toBeLessThanOrEqual(seg!.text.length);
        }
      }
    }
  });
});
