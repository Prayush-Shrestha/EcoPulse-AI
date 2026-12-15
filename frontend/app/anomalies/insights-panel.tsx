"use client";

/** Phase 7 anomaly insights: frequency, deviation and label transparency. */

import { useMemo, type ReactNode } from "react";
import { Copy, Radar, ShieldAlert, TrendingUp } from "lucide-react";

import { BarChart } from "@/components/charts/BarChart";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { useAnomalyInsights } from "@/hooks/useAdvancedAnalytics";
import { chartColors } from "@/lib/chart-theme";
import {
  formatCount,
  formatDate,
  formatDateTime,
  formatKwh,
  formatPercent,
  formatScore,
  formatSignedPercent,
  formatTick,
} from "@/lib/formatters";
import type { AnomalyInsightsResponse } from "@/types/analytics";

type HourRow = { label: string; anomalies: number; rate: number };
type WeekdayRow = { label: string; anomalies: number; rate: number };
type DayRow = { label: string; anomalies: number; rate: number };

export function AnomalyInsightsPanel() {
  const insights = useAnomalyInsights();
  const data = insights.data;

  const hourRows = useMemo<HourRow[]>(
    () =>
      (data?.frequency_by_hour ?? [])
        .filter((point) => point.scored > 0)
        .map((point) => ({
          label: `${String(point.hour).padStart(2, "0")}:00`,
          anomalies: point.anomalies,
          rate: point.rate_percent,
        })),
    [data],
  );

  const weekdayRows = useMemo<WeekdayRow[]>(
    () =>
      (data?.frequency_by_weekday ?? [])
        .filter((point) => point.scored > 0)
        .map((point) => ({
          label: point.day_name.slice(0, 3),
          anomalies: point.anomalies,
          rate: point.rate_percent,
        })),
    [data],
  );

  const dayRows = useMemo<DayRow[]>(
    () =>
      (data?.frequency_by_day ?? []).map((point) => ({
        label: formatTick(point.date, "day"),
        anomalies: point.anomalies,
        rate: point.rate_percent,
      })),
    [data],
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-medium text-ink">Anomaly insights</h2>
          <p className="mt-0.5 text-xs text-muted">
            Frequency, consumption deviation and historical comparison from the stored
            Isolation Forest history. Repeated detections are collapsed per observation.
          </p>
        </div>
        {data ? (
          <Badge tone="info" dot>
            generated {formatDateTime(data.generated_at)}
          </Badge>
        ) : null}
      </div>

      {insights.error && !insights.loading ? (
        <Card title="Anomaly insights">
          <ErrorState error={insights.error} onRetry={insights.refresh} />
        </Card>
      ) : insights.loading && !data ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((index) => (
            <MetricCard key={index} label="" value="" icon={Radar} loading />
          ))}
        </div>
      ) : !data ? (
        <Card title="Anomaly insights">
          <EmptyState
            title="No anomaly history"
            description="Run detection to populate the stored history."
          />
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Unique anomalies"
              value={formatCount(data.total_anomalies)}
              unit={data.total_anomalies === 1 ? "observation" : "observations"}
              icon={ShieldAlert}
              tone={data.total_anomalies > 0 ? "warning" : "default"}
              context={`${formatCount(data.unique_observations)} unique scored observations`}
            />
            <MetricCard
              label="Anomaly rate"
              value={formatPercent(data.anomaly_rate_percent, 2)}
              unit="of unique"
              icon={Radar}
              context={`${formatDate(data.window_start)} – ${formatDate(data.window_end)}`}
            />
            <MetricCard
              label="Flagged vs baseline"
              value={
                data.deviation.deviation_from_baseline_percent !== null
                  ? formatSignedPercent(data.deviation.deviation_from_baseline_percent)
                  : "—"
              }
              unit="mean"
              icon={TrendingUp}
              tone={
                (data.deviation.deviation_from_baseline_percent ?? 0) > 0
                  ? "warning"
                  : "default"
              }
              context={
                data.deviation.mean_anomaly_kwh !== null &&
                data.deviation.baseline_average_kwh !== null
                  ? `${formatKwh(data.deviation.mean_anomaly_kwh, 4)} kWh flagged vs ${formatKwh(data.deviation.baseline_average_kwh, 4)} kWh baseline`
                  : "Deviation unavailable"
              }
            />
            <MetricCard
              label="Duplicate runs collapsed"
              value={formatCount(data.duplicate_records)}
              unit="records"
              icon={Copy}
              context={`${formatCount(data.records_total)} stored records → ${formatCount(data.unique_observations)} unique observations`}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card
              title="Flagged observations by hour"
              subtitle="Unique observations only; hours without scored data are omitted"
            >
              <BarChart<HourRow>
                data={hourRows}
                xKey="label"
                series={[
                  { dataKey: "anomalies", name: "Anomalies", color: chartColors.danger },
                ]}
                height={220}
                loading={insights.loading}
                emptyMessage="No scored hours are available."
                yTickFormatter={(value) => formatCount(value)}
                tooltipValueFormatter={(value) => `${formatCount(value)} anomalies`}
              />
            </Card>

            <Card
              title="Flagged observations by weekday"
              subtitle="Distribution across the stored detection window"
            >
              <BarChart<WeekdayRow>
                data={weekdayRows}
                xKey="label"
                series={[
                  { dataKey: "anomalies", name: "Anomalies", color: chartColors.warning },
                ]}
                height={220}
                loading={insights.loading}
                emptyMessage="No scored weekdays are available."
                yTickFormatter={(value) => formatCount(value)}
                tooltipValueFormatter={(value) => `${formatCount(value)} anomalies`}
              />
            </Card>
          </div>

          <Card
            title="Daily anomaly frequency"
            subtitle="Days between the first and last scored observation are shown, including zero-anomaly days"
          >
            <BarChart<DayRow>
              data={dayRows}
              xKey="label"
              series={[
                { dataKey: "anomalies", name: "Anomalies", color: chartColors.danger },
              ]}
              height={220}
              loading={insights.loading}
              emptyMessage="No daily frequency data is available."
              yTickFormatter={(value) => formatCount(value)}
              tooltipValueFormatter={(value) => `${formatCount(value)} anomalies`}
            />
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <DeviationCard data={data} />
            <Card
              title="Historical comparison"
              subtitle={`${data.historical_comparison.recent_days}-day window versus the equally sized previous window`}
              action={
                <Badge
                  tone={
                    data.historical_comparison.direction === "increase"
                      ? "warning"
                      : data.historical_comparison.direction === "decrease"
                        ? "ok"
                        : "neutral"
                  }
                >
                  {data.historical_comparison.change_percent !== null
                    ? formatSignedPercent(data.historical_comparison.change_percent)
                    : "change undefined"}
                </Badge>
              }
            >
              <dl className="space-y-2 text-xs">
                <DetailRow label="Current window">
                  {formatDate(data.historical_comparison.current_window_start)} –{" "}
                  {formatDate(data.historical_comparison.current_window_end)}
                </DetailRow>
                <DetailRow label="Previous window">
                  {formatDate(data.historical_comparison.previous_window_start)} –{" "}
                  {formatDate(data.historical_comparison.previous_window_end)}
                </DetailRow>
                <DetailRow label="Current anomalies">
                  {formatCount(data.historical_comparison.current_anomalies)}
                </DetailRow>
                <DetailRow label="Previous anomalies">
                  {formatCount(data.historical_comparison.previous_anomalies)}
                </DetailRow>
                <DetailRow label="Latest flagged">
                  {data.latest_anomaly
                    ? `${formatDateTime(data.latest_anomaly.observation_timestamp)} · ${formatScore(data.latest_anomaly.anomaly_score)}`
                    : "—"}
                </DetailRow>
              </dl>
              <p className="mt-3 border-t border-line/50 pt-3 text-[11px] leading-5 text-muted">
                A missing percentage means the previous window contained zero anomalies,
                so the change is mathematically undefined.
              </p>
            </Card>
          </div>

          <Card
            title="Label transparency"
            subtitle={
              data.detection_method
                ? `${data.detection_method}${data.model_name ? ` · ${data.model_name} ${data.model_version ?? ""}` : ""}`
                : "Unsupervised detection"
            }
            action={<Badge tone="neutral">not confirmed faults</Badge>}
          >
            <p className="text-[11px] leading-5 text-muted">{data.label_status}</p>
            <ul className="mt-3 space-y-1.5 border-t border-line/50 pt-3">
              {data.notes.map((note) => (
                <li key={note} className="text-[11px] leading-5 text-muted">
                  {note}
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}
    </div>
  );
}

function DeviationCard({ data }: { data: AnomalyInsightsResponse }) {
  const deviation = data.deviation;
  return (
    <Card
      title="Consumption deviation"
      subtitle="Flagged minute consumption compared with the all-reading baseline"
      action={
        <Badge
          tone={
            (deviation.deviation_from_baseline_percent ?? 0) > 0 ? "warning" : "neutral"
          }
        >
          {deviation.deviation_from_baseline_percent !== null
            ? formatSignedPercent(deviation.deviation_from_baseline_percent)
            : "undefined"}
        </Badge>
      }
    >
      <dl className="space-y-2 text-xs">
        <DetailRow label="Baseline average">
          {deviation.baseline_average_kwh !== null
            ? `${formatKwh(deviation.baseline_average_kwh, 4)} kWh/min`
            : "—"}
        </DetailRow>
        <DetailRow label="Mean flagged">
          {deviation.mean_anomaly_kwh !== null
            ? `${formatKwh(deviation.mean_anomaly_kwh, 4)} kWh/min`
            : "—"}
        </DetailRow>
        <DetailRow label="Mean normal">
          {deviation.mean_normal_kwh !== null
            ? `${formatKwh(deviation.mean_normal_kwh, 4)} kWh/min`
            : "—"}
        </DetailRow>
        <DetailRow label="Flagged vs normal">
          {deviation.scored_difference_percent !== null
            ? formatSignedPercent(deviation.scored_difference_percent)
            : "—"}
        </DetailRow>
        <DetailRow label="Samples">
          {formatCount(deviation.sample_anomalies)} flagged ·{" "}
          {formatCount(deviation.sample_normal)} normal
        </DetailRow>
      </dl>
      <p className="mt-3 border-t border-line/50 pt-3 text-[11px] leading-5 text-muted">
        This is a statistical deviation from stored consumption, not evidence of a
        metering fault, outage or confirmed event.
      </p>
    </Card>
  );
}

function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="shrink-0 text-muted">{label}</dt>
      <dd className="min-w-0 text-right font-mono text-ink/90">{children}</dd>
    </div>
  );
}
