import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface SentimentPoint {
  date: string;
  positive: number;
  negative: number;
  neutral: number;
}

export function SentimentBarChart({
  data,
  height = 240,
}: {
  data: SentimentPoint[];
  height?: number;
}) {
  if (!data.length) {
    return (
      <div className="flex h-44 items-center justify-center rounded-xl border border-dashed border-border-strong bg-surface-tint/50 text-xs text-ink-muted">
        No sentiment observations available for charting.
      </div>
    );
  }

  return (
    <div style={{ width: "100%", height }} aria-label="Sentiment distribution over time chart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 10, right: 12, left: -16, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--fn-border-subtle)" />
          <XAxis
            dataKey="date"
            tick={{ fill: "var(--fn-ink-muted)", fontSize: 11 }}
            axisLine={{ stroke: "var(--fn-border-subtle)" }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: "var(--fn-ink-muted)", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: "rgba(138, 141, 147, 0.12)" }}
            contentStyle={{
              backgroundColor: "var(--fn-surface)",
              borderColor: "var(--fn-border-strong)",
              borderRadius: 12,
              boxShadow: "var(--fn-shadow-hover)",
              color: "var(--fn-ink-primary)",
              fontSize: 12,
            }}
          />
          <Legend wrapperStyle={{ fontSize: 11, paddingTop: 8, color: "var(--fn-ink-muted)" }} />
          <Bar dataKey="positive" name="Positive" stackId="s" fill="var(--fn-chart-positive)" />
          <Bar dataKey="neutral" name="Neutral" stackId="s" fill="var(--fn-chart-neutral)" />
          <Bar
            dataKey="negative"
            name="Negative"
            stackId="s"
            fill="var(--fn-chart-negative)"
            radius={[4, 4, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
