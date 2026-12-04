import type { EvidenceSpan, Finding } from "@/lib/types";

export interface Piece {
  text: string;
  /** Findings whose evidence covers this piece, in input order. */
  findingIds: string[];
  role: "trigger" | "context" | null;
}

/**
 * Split a segment's text into pieces annotated with the findings whose evidence spans cover them.
 * Spans are clamped to the text and overlaps are handled by splitting at every boundary.
 */
export function buildPieces(text: string, findings: Finding[], segmentId: string): Piece[] {
  const spans: { start: number; end: number; findingId: string; role: EvidenceSpan["role"] }[] = [];
  for (const f of findings) {
    for (const e of f.evidence) {
      if (e.segmentId !== segmentId) continue;
      const start = Math.max(0, Math.min(text.length, e.start));
      const end = Math.max(start, Math.min(text.length, e.end));
      if (end > start) spans.push({ start, end, findingId: f.id, role: e.role });
    }
  }
  if (spans.length === 0) return [{ text, findingIds: [], role: null }];
  const cuts = Array.from(new Set([0, text.length, ...spans.flatMap((s) => [s.start, s.end])])).sort((a, b) => a - b);
  const pieces: Piece[] = [];
  for (let i = 0; i < cuts.length - 1; i++) {
    const [a, b] = [cuts[i], cuts[i + 1]];
    const covering = spans.filter((s) => s.start <= a && s.end >= b);
    pieces.push({
      text: text.slice(a, b),
      findingIds: covering.map((s) => s.findingId),
      role: covering.length ? (covering.some((s) => s.role === "trigger") ? "trigger" : "context") : null,
    });
  }
  return pieces;
}

/** Segment IDs referenced by a finding, in evidence order (trigger spans first). */
export function evidenceSegmentIds(f: Finding): string[] {
  const ordered = [...f.evidence].sort((a, b) => (a.role === b.role ? 0 : a.role === "trigger" ? -1 : 1));
  return Array.from(new Set(ordered.map((e) => e.segmentId)));
}

export function findingsForSegment(findings: Finding[], segmentId: string): Finding[] {
  return findings.filter((f) => f.evidence.some((e) => e.segmentId === segmentId));
}
