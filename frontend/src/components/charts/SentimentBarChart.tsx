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
      <div className="flex h-44 items-center justify-center rounded-lg border border-dashed border-border-subtle text-xs text-ink-muted">
        No sentiment observations available for charting.
      </div>
    );
  }

  return (
    <div style={{ width: "100%", height }} aria-label="Sentiment distribution over time chart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--fn-border-subtle)" />
          <XAxis
            dataKey="date"
            tick={{ fill: "var(--fn-ink-muted)", fontSize: 11 }}
            stroke="var(--fn-border-subtle)"
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: "var(--fn-ink-muted)", fontSize: 11 }}
            stroke="var(--fn-border-subtle)"
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--fn-surface)",
              borderColor: "var(--fn-border-strong)",
              borderRadius: 8,
              color: "var(--fn-ink-primary)",
              fontSize: 12,
            }}
          />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          <Bar dataKey="positive" name="Positive" stackId="s" fill="#10b981" />
          <Bar dataKey="neutral" name="Neutral" stackId="s" fill="#64748b" />
          <Bar dataKey="negative" name="Negative" stackId="s" fill="#f43f5e" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
