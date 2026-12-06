"use client";

import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
type DayBucket = {
  label: string;
  passed: number;
  needs_review: number;
  violation: number;
  error: number;
  p50: number;
  p95: number;
  p99: number;
};
import { formatMs } from "@/lib/utils";

export const COLORS = {
  passed: "#2f9e6b",
  violation: "#d6403f",
  review: "#e2a336",
  error: "#9aa0ad",
  accent: "#5b45e0",
  p50: "#2f9e6b",
  p95: "#5b45e0",
  p99: "#c2410c",
};

const axis = { fontSize: 11, fill: "#6a7186" };
const tooltipStyle = { fontSize: 12, borderRadius: 8, border: "1px solid #e4e3de", boxShadow: "0 4px 14px rgba(20,25,43,.08)" };

export function VolumeTrendChart({ data }: { data: DayBucket[] }) {
  return (
    <div role="img" aria-label="Stacked bar chart of evaluation volume by outcome over time" className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid stroke="#eceae4" vertical={false} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={{ stroke: "#e4e3de" }} interval="preserveStartEnd" />
          <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(91,69,224,0.06)" }} />
          <Legend iconType="square" wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="passed" name="Passed" stackId="a" fill={COLORS.passed} />
          <Bar dataKey="needs_review" name="Needs review" stackId="a" fill={COLORS.review} />
          <Bar dataKey="violation" name="Violation" stackId="a" fill={COLORS.violation} />
          <Bar dataKey="error" name="Error" stackId="a" fill={COLORS.error} radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function PolicyBreakdownChart({ data }: { data: { category: string; violation: number; needs_review: number }[] }) {
  return (
    <div role="img" aria-label="Horizontal bar chart of findings by policy category" className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 12, left: 8, bottom: 0 }}>
          <CartesianGrid stroke="#eceae4" horizontal={false} />
          <XAxis type="number" tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
          <YAxis type="category" dataKey="category" tick={{ ...axis, fill: "#3c4358" }} tickLine={false} axisLine={false} width={120} />
          <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(91,69,224,0.06)" }} />
          <Legend iconType="square" wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="violation" name="Violation" stackId="a" fill={COLORS.violation} />
          <Bar dataKey="needs_review" name="Needs review" stackId="a" fill={COLORS.review} radius={[0, 3, 3, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function LatencyChart({ data }: { data: DayBucket[] }) {
  return (
    <div role="img" aria-label="Line chart of p50, p95 and p99 evaluation latency over time" className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <LineChart data={data} margin={{ top: 8, right: 8, left: -4, bottom: 0 }}>
          <CartesianGrid stroke="#eceae4" vertical={false} />
          <XAxis dataKey="label" tick={axis} tickLine={false} axisLine={{ stroke: "#e4e3de" }} interval="preserveStartEnd" />
          <YAxis tick={axis} tickLine={false} axisLine={false} tickFormatter={(v: number) => formatMs(v)} width={52} />
          <Tooltip contentStyle={tooltipStyle} formatter={(v) => formatMs(Number(v))} />
          <Legend iconType="plainline" wrapperStyle={{ fontSize: 12 }} />
          <Line type="monotone" dataKey="p50" name="p50" stroke={COLORS.p50} strokeWidth={2} dot={false} />
          <Line type="monotone" dataKey="p95" name="p95" stroke={COLORS.p95} strokeWidth={2} dot={false} />
          <Line type="monotone" dataKey="p99" name="p99" stroke={COLORS.p99} strokeWidth={2} dot={false} strokeDasharray="4 3" />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Sparkline({ values, label }: { values: number[]; label: string }) {
  if (values.length < 2) return null;
  const w = 88;
  const h = 26;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * w).toFixed(1)},${(h - 2 - ((v - min) / span) * (h - 4)).toFixed(1)}`).join(" ");
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} className="shrink-0">
      <polyline points={pts} fill="none" stroke={COLORS.accent} strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
