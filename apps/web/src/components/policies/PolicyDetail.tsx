import { Lock, Sparkles } from "lucide-react";
import type { Policy } from "@/lib/types";
import { ModePill, Pill, SeverityBadge } from "@/components/ui/badges";
import { formatDate } from "@/lib/utils";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-ink-3">{title}</h3>
      <div className="text-[13px] leading-relaxed text-ink-2">{children}</div>
    </section>
  );
}

export function PolicyDetail({ policy: p }: { policy: Policy }) {
  return (
    <div className="space-y-5">
      {p.localDraft ? (
        <div className="rounded-md border border-warn-line bg-warn-soft px-3 py-2 text-[13px] text-warn">Local draft — not persisted. Backend not connected; this version has not been deployed.</div>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        <ModePill mode={p.mode} />
        <SeverityBadge severity={p.severity} />
        <Pill>{p.category}</Pill>
        <Pill tone={p.enabled ? "ok" : "neutral"}>{p.enabled ? "Enabled" : "Disabled"}</Pill>
      </div>
      {p.mode === "hard_invariant" ? (
        <p className="flex items-start gap-2 rounded-md bg-accent-soft px-3 py-2 text-[13px] text-accent-strong">
          <Lock className="mt-0.5 size-4 shrink-0" aria-hidden /> Deterministic check — model output cannot downgrade a match.
        </p>
      ) : (
        <p className="flex items-start gap-2 rounded-md bg-subtle px-3 py-2 text-[13px] text-ink-2">
          <Sparkles className="mt-0.5 size-4 shrink-0" aria-hidden /> Semantic policy — can produce needs_review and must attach evidence.
        </p>
      )}
      <Section title="Description">{p.description}</Section>
      <Section title="Rationale">{p.rationale}</Section>
      <Section title="Scope and applicability">
        <p>{p.scopeNote}</p>
        <p className="mt-1 text-ink-3">Channels: {p.channels.join(", ")}</p>
      </Section>
      <Section title={p.rule.kind === "deterministic" ? "Rule configuration" : "Evaluator configuration"}>
        {p.rule.kind === "deterministic" ? (
          <dl className="space-y-2">
            <div><dt className="text-xs text-ink-3">Rule ID</dt><dd className="font-mono text-xs">{p.rule.ruleId}</dd></div>
            <div><dt className="text-xs text-ink-3">Expression</dt><dd><pre className="scroll-thin overflow-x-auto rounded-md bg-navy-900 p-3 font-mono text-xs leading-relaxed text-navy-ink whitespace-pre-wrap">{p.rule.expression}</pre></dd></div>
          </dl>
        ) : (
          <dl className="grid grid-cols-2 gap-3">
            <div><dt className="text-xs text-ink-3">Prompt version</dt><dd className="font-mono text-xs">{p.rule.promptVersion}</dd></div>
            <div><dt className="text-xs text-ink-3">Review threshold</dt><dd className="tnum">{p.rule.reviewThreshold.toFixed(2)} (model confidence, uncalibrated)</dd></div>
          </dl>
        )}
      </Section>
      <Section title="Required evidence">
        <ul className="list-disc space-y-0.5 pl-5">
          {p.requiredEvidence.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      </Section>
      <Section title="Fail-closed behavior">{p.failClosed}</Section>
      <Section title="Change history">
        <ol className="space-y-2 border-l border-line-strong pl-4">
          {[...p.history].reverse().map((h) => (
            <li key={h.version} className="relative">
              <span className="absolute -left-[21px] top-1.5 size-2.5 rounded-full border-2 border-surface bg-accent" aria-hidden />
              <p className="font-medium text-ink">
                <span className="font-mono text-xs">{h.version}</span> · {formatDate(h.effectiveFrom)}
              </p>
              <p>{h.summary}</p>
              <p className="text-xs text-ink-3">{h.author}</p>
            </li>
          ))}
        </ol>
      </Section>
    </div>
  );
}
