import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface MacroChartPoint {
  date: string;
  value: number | null;
}

export function MacroTrendChart({
  data,
  unit,
  label,
  height = 280,
}: {
  data: MacroChartPoint[];
  unit?: string | null;
  label: string;
  height?: number;
}) {
  const hasAnyValue = data.some((d) => d.value !== null && !Number.isNaN(d.value));
  if (!data.length || !hasAnyValue) {
    return (
      <div className="flex h-48 items-center justify-center rounded-lg border border-dashed border-border-strong bg-surface-tint/50 text-xs text-ink-muted">
        No non-null observations available to plot for this series.
      </div>
    );
  }

  return (
    <div style={{ width: "100%", height }} aria-label={`${label} trend chart`}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 12, right: 16, left: -4, bottom: 4 }}>
          <defs>
            <linearGradient id="fnMacroArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--fn-accent)" stopOpacity={0.34} />
              <stop offset="65%" stopColor="var(--fn-accent)" stopOpacity={0.08} />
              <stop offset="100%" stopColor="var(--fn-accent)" stopOpacity={0.0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--fn-chart-grid)" />
          <XAxis
            dataKey="date"
            tick={{ fill: "var(--fn-ink-muted)", fontSize: 11 }}
            axisLine={{ stroke: "var(--fn-border-subtle)" }}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: "var(--fn-ink-muted)", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            domain={["auto", "auto"]}
          />
          <Tooltip
            cursor={{ stroke: "var(--fn-accent-soft)", strokeOpacity: 0.35, strokeWidth: 1 }}
            formatter={(val: unknown) => {
              if (val === null || val === undefined) return ["Missing (null)", label];
              const suffix = unit ? ` ${unit}` : "";
              return [`${String(val)}${suffix}`, label];
            }}
            contentStyle={{
              backgroundColor: "var(--fn-chrome-surface)",
              borderColor: "var(--fn-accent-border)",
              borderRadius: 10,
              boxShadow: "var(--fn-shadow-modal)",
              color: "#F2F6F6",
              fontSize: 12,
            }}
            itemStyle={{ color: "#3FF3F5" }}
            labelStyle={{ color: "#8CA3A1", marginBottom: 4 }}
          />
          <Area
            type="monotone"
            dataKey="value"
            name={unit ? `${label} (${unit})` : label}
            stroke="var(--fn-chart-line)"
            strokeWidth={2}
            fill="url(#fnMacroArea)"
            dot={{
              r: 2.5,
              fill: "var(--fn-surface)",
              stroke: "var(--fn-chart-line)",
              strokeWidth: 1.5,
            }}
            activeDot={{
              r: 5,
              fill: "var(--fn-chart-line)",
              stroke: "var(--fn-canvas)",
              strokeWidth: 2,
            }}
            connectNulls={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
