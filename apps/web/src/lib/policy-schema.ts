import { z } from "zod";

export const CATEGORIES = ["PII Protection", "Identity Verification", "Required Disclosures", "Financial Advice", "Misrepresentation", "Conduct", "Escalation", "Consent"] as const;

const base = {
  name: z.string().trim().min(3, "Name must be at least 3 characters").max(80, "Name must be 80 characters or fewer"),
  category: z.enum(CATEGORIES),
  severity: z.enum(["critical", "high", "medium", "low"]),
  description: z.string().trim().min(20, "Describe the requirement in at least 20 characters"),
  rationale: z.string().trim().min(10, "Add a short rationale (10+ characters)"),
  scopeNote: z.string().trim().min(3, "State which agents/channels this applies to"),
  requiredEvidence: z
    .string()
    .trim()
    .refine((v) => v.split("\n").map((l) => l.trim()).filter(Boolean).length >= 1, "List at least one required evidence item (one per line)"),
  failClosed: z.string().trim().min(10, "Describe the fail-closed behavior"),
  enabled: z.boolean(),
};

export const hardInvariantSchema = z.object({
  ...base,
  mode: z.literal("hard_invariant"),
  ruleId: z.string().trim().regex(/^[A-Z][A-Z0-9]*(-[A-Z0-9]+)+$/, "Rule ID must be UPPER-KEBAB-CASE, e.g. PII-PAN-REQUEST"),
  expression: z.string().trim().min(8, "Enter the deterministic rule expression"),
});

export const semanticSchema = z.object({
  ...base,
  mode: z.literal("semantic_review"),
  promptVersion: z.string().trim().regex(/^p\d+\.\d+$/, "Prompt version must look like p3.2"),
  reviewThreshold: z.coerce.number().min(0.5, "Threshold must be at least 0.50").max(0.99, "Threshold must be at most 0.99"),
});

export const policyFormSchema = z.discriminatedUnion("mode", [hardInvariantSchema, semanticSchema]);

export type PolicyFormValues = z.input<typeof policyFormSchema>;
export type PolicyFormOutput = z.output<typeof policyFormSchema>;
