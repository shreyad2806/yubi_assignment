"use client";

import * as React from "react";
import { useForm, type Resolver } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Lock } from "lucide-react";
import type { Policy } from "@/lib/types";
import { CATEGORIES, policyFormSchema, type PolicyFormValues } from "@/lib/policy-schema";
import { Field, Select, Switch, inputCls } from "@/components/ui/fields";
import { Button } from "@/components/ui/Button";

const textareaCls = `${inputCls} h-auto min-h-[76px] py-2 leading-snug`;

export function toFormValues(p?: Policy): PolicyFormValues {
  if (!p) {
    return {
      mode: "semantic_review",
      name: "",
      category: "Conduct",
      severity: "medium",
      description: "",
      rationale: "",
      scopeNote: "All agents, all channels.",
      requiredEvidence: "Quoted agent span\nEvaluator prompt version",
      failClosed: "If the semantic evaluator times out or returns an invalid response, the outcome is evaluation_error. No pass is recorded.",
      enabled: true,
      promptVersion: "p1.0",
      reviewThreshold: 0.75,
    };
  }
  const common = {
    name: p.name,
    category: p.category,
    severity: p.severity,
    description: p.description,
    rationale: p.rationale,
    scopeNote: p.scopeNote,
    requiredEvidence: p.requiredEvidence.join("\n"),
    failClosed: p.failClosed,
    enabled: p.enabled,
  };
  return p.rule.kind === "deterministic"
    ? { ...common, mode: "hard_invariant", ruleId: p.rule.ruleId, expression: p.rule.expression }
    : { ...common, mode: "semantic_review", promptVersion: p.rule.promptVersion, reviewThreshold: p.rule.reviewThreshold };
}

interface Props {
  initial?: Policy;
  formId: string;
  onSubmit: (values: PolicyFormValues) => void;
}

export function PolicyForm({ initial, formId, onSubmit }: Props) {
  const isEdit = !!initial;
  const lockedMode = initial?.mode === "hard_invariant";
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<PolicyFormValues>({
    resolver: zodResolver(policyFormSchema) as Resolver<PolicyFormValues>,
    defaultValues: toFormValues(initial),
    mode: "onTouched",
  });
  const mode = watch("mode");
  const enabled = watch("enabled");
  const category = watch("category");
  const severity = watch("severity");
  const err = errors as Record<string, { message?: string } | undefined>;

  return (
    <form id={formId} onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
      <div className="rounded-md border border-warn-line bg-warn-soft px-3 py-2 text-[13px] text-warn">
        Not persisted — backend not connected. Changes live only in this browser session and are never deployed.
      </div>

      <Field label="Enforcement mode" htmlFor="pf-mode" hint={lockedMode ? "Hard invariants stay deterministic and cannot be converted to semantic review." : undefined}>
        <Select
          label="Enforcement mode"
          value={mode}
          onChange={(v) => setValue("mode", v as PolicyFormValues["mode"], { shouldValidate: true })}
          options={[
            { value: "semantic_review", label: "Semantic review (may produce needs_review)" },
            { value: "hard_invariant", label: "Hard invariant (deterministic, fail-closed)" },
          ]}
        />
      </Field>
      {lockedMode && mode !== "hard_invariant" ? (
        <p role="alert" className="text-xs font-medium text-crit">A hard invariant cannot be downgraded to semantic review.</p>
      ) : null}

      <Field label="Name" htmlFor="pf-name" error={err.name?.message}>
        <input id="pf-name" className={inputCls} aria-invalid={!!err.name} {...register("name")} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Category" htmlFor="pf-category" error={err.category?.message}>
          <Select label="Category" value={category} onChange={(v) => setValue("category", v as (typeof CATEGORIES)[number])} options={CATEGORIES.map((c) => ({ value: c, label: c }))} />
        </Field>
        <Field label="Severity" htmlFor="pf-severity" error={err.severity?.message}>
          <Select
            label="Severity"
            value={severity}
            onChange={(v) => setValue("severity", v as PolicyFormValues["severity"])}
            options={[{ value: "critical", label: "Critical" }, { value: "high", label: "High" }, { value: "medium", label: "Medium" }, { value: "low", label: "Low" }]}
          />
        </Field>
      </div>
      <Field label="Description" htmlFor="pf-desc" error={err.description?.message}>
        <textarea id="pf-desc" className={textareaCls} aria-invalid={!!err.description} {...register("description")} />
      </Field>
      <Field label="Rationale" htmlFor="pf-rationale" error={err.rationale?.message}>
        <textarea id="pf-rationale" className={textareaCls} aria-invalid={!!err.rationale} {...register("rationale")} />
      </Field>
      <Field label="Scope and applicability" htmlFor="pf-scope" error={err.scopeNote?.message}>
        <input id="pf-scope" className={inputCls} aria-invalid={!!err.scopeNote} {...register("scopeNote")} />
      </Field>

      {mode === "hard_invariant" ? (
        <fieldset className="space-y-3 rounded-lg border border-line p-3">
          <legend className="flex items-center gap-1 px-1 text-xs font-semibold uppercase tracking-wide text-ink-3">
            <Lock className="size-3" aria-hidden /> Deterministic rule
          </legend>
          <Field label="Rule ID" htmlFor="pf-ruleid" error={err.ruleId?.message}>
            <input id="pf-ruleid" className={`${inputCls} font-mono text-[13px]`} aria-invalid={!!err.ruleId} {...register("ruleId" as never)} />
          </Field>
          <Field label="Rule expression" htmlFor="pf-expr" error={err.expression?.message}>
            <textarea id="pf-expr" className={`${textareaCls} font-mono text-[13px]`} aria-invalid={!!err.expression} {...register("expression" as never)} />
          </Field>
        </fieldset>
      ) : (
        <fieldset className="grid gap-3 rounded-lg border border-line p-3 sm:grid-cols-2">
          <legend className="px-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Semantic evaluator</legend>
          <Field label="Evaluator prompt version" htmlFor="pf-prompt" error={err.promptVersion?.message}>
            <input id="pf-prompt" className={`${inputCls} font-mono text-[13px]`} aria-invalid={!!err.promptVersion} {...register("promptVersion" as never)} />
          </Field>
          <Field label="Review threshold" htmlFor="pf-threshold" error={err.reviewThreshold?.message} hint="Findings below this model confidence become needs_review.">
            <input id="pf-threshold" type="number" step="0.01" className={inputCls} aria-invalid={!!err.reviewThreshold} {...register("reviewThreshold" as never)} />
          </Field>
        </fieldset>
      )}

      <Field label="Required evidence (one per line)" htmlFor="pf-evidence" error={err.requiredEvidence?.message}>
        <textarea id="pf-evidence" className={textareaCls} aria-invalid={!!err.requiredEvidence} {...register("requiredEvidence")} />
      </Field>
      <Field label="Fail-closed behavior" htmlFor="pf-failclosed" error={err.failClosed?.message}>
        <textarea id="pf-failclosed" className={textareaCls} aria-invalid={!!err.failClosed} {...register("failClosed")} />
      </Field>
      <div className="flex items-center justify-between rounded-md border border-line px-3 py-2">
        <span className="text-sm text-ink-2">Enabled</span>
        <Switch checked={enabled} onChange={(v) => setValue("enabled", v)} label="Enabled" />
      </div>
      <Button type="submit" className="sr-only" tabIndex={-1}>
        Submit
      </Button>
      {isEdit ? null : null}
    </form>
  );
}
