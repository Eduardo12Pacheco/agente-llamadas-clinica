import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as ChartTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { t } from "../i18n/t";

export interface HistoryPoint {
  label: string;
  success_rate: number | null;
  latency_p95_ms: number | null;
}

export function HistoryChart({ points }: { points: HistoryPoint[] }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="h-56 w-full" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points}>
            <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
            <XAxis dataKey="label" tick={{ fill: "var(--text-muted)", fontSize: 12 }} />
            <YAxis yAxisId="left" domain={[0, 100]} tick={{ fill: "var(--text-muted)", fontSize: 12 }} />
            <YAxis
              yAxisId="right"
              orientation="right"
              tick={{ fill: "var(--text-muted)", fontSize: 12 }}
            />
            <ChartTooltip
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 6,
                fontSize: 12,
              }}
            />
            <Legend />
            <Line
              yAxisId="left"
              type="monotone"
              dataKey="success_rate"
              name={t("evaluation.historySuccess")}
              stroke="var(--accent)"
              strokeWidth={2}
              dot={false}
            />
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="latency_p95_ms"
              name={t("evaluation.historyP95")}
              stroke="var(--info)"
              strokeWidth={2}
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>{t("evaluation.historyTable")}</caption>
        <thead>
          <tr>
            <th scope="col">{t("evaluation.historyTitle")}</th>
            <th scope="col">{t("evaluation.historySuccess")}</th>
            <th scope="col">{t("evaluation.historyP95")}</th>
          </tr>
        </thead>
        <tbody>
          {points.map((point) => (
            <tr key={point.label}>
              <td>{point.label}</td>
              <td>{point.success_rate ?? t("evaluation.missing")}</td>
              <td>{point.latency_p95_ms ?? t("evaluation.missing")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
