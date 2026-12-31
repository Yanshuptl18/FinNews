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
      <div className="flex h-44 items-center justify-center rounded-lg border border-dashed border-border-strong bg-surface-tint/50 text-xs text-ink-muted">
        No sentiment observations available for charting.
      </div>
    );
  }

  return (
    <div style={{ width: "100%", height }} aria-label="Sentiment distribution over time chart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 10, right: 8, left: -18, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--fn-chart-grid)" />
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
            cursor={{ fill: "rgba(39, 127, 120, 0.14)" }}
            contentStyle={{
              backgroundColor: "var(--fn-chrome-surface)",
              borderColor: "var(--fn-accent-border)",
              borderRadius: 10,
              boxShadow: "var(--fn-shadow-modal)",
              color: "#F2F6F6",
              fontSize: 12,
            }}
            labelStyle={{ color: "#8CA3A1", marginBottom: 4 }}
          />
          <Legend wrapperStyle={{ fontSize: 11, paddingTop: 8, color: "var(--fn-ink-muted)" }} />
          <Bar dataKey="positive" name="Positive" stackId="s" fill="var(--fn-chart-positive)" />
          <Bar dataKey="neutral" name="Neutral" stackId="s" fill="var(--fn-chart-neutral)" />
          <Bar
            dataKey="negative"
            name="Negative"
            stackId="s"
            fill="var(--fn-chart-negative)"
            radius={[3, 3, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
