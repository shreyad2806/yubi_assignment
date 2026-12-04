import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { Card } from "@/components/ui/Card";
import { InfoTip } from "@/components/ui/fields";
import { Sparkline } from "@/components/charts/charts";
import { cn } from "@/lib/utils";

export interface KpiCardProps {
  label: string;
  value: string;
  definition: string;
  /** Comparison text, shown only when the dataset supports it. */
  comparison?: { text: string; direction: "up" | "down" | "flat"; good: boolean } | null;
  comparisonSuffix?: string;
  spark?: { values: number[]; label: string };
}

export function KpiCard({ label, value, definition, comparison, comparisonSuffix, spark }: KpiCardProps) {
  return (
    <Card className="p-4">
      <div className="flex items-center gap-1.5 text-[13px] font-medium text-ink-3">
        {label}
        <InfoTip text={definition} />
      </div>
      <div className="mt-2 flex items-end justify-between gap-2">
        <p className="tnum text-[26px] font-semibold leading-none tracking-tight text-ink">{value}</p>
        {spark ? <Sparkline values={spark.values} label={spark.label} /> : null}
      </div>
      {comparison ? (
        <p
          className={cn(
            "mt-2.5 flex flex-wrap items-center gap-x-1 text-xs font-medium",
            comparison.direction === "flat" ? "text-ink-3" : comparison.good ? "text-ok" : "text-crit",
          )}
        >
          {comparison.direction === "up" ? <ArrowUpRight className="size-3.5 shrink-0" aria-hidden /> : comparison.direction === "down" ? <ArrowDownRight className="size-3.5 shrink-0" aria-hidden /> : <Minus className="size-3.5 shrink-0" aria-hidden />}
          <span>{comparison.text}</span>
          {comparisonSuffix ? <span className="font-normal text-ink-3">{comparisonSuffix}</span> : null}
        </p>
      ) : (
        <p className="mt-2.5 text-xs text-ink-3">No prior period in demo data</p>
      )}
    </Card>
  );
}
