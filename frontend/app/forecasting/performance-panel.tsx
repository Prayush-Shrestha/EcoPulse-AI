"use client";

/** Phase 7 forecast-performance panel: live backtest of the saved model. */

import { useMemo, useState, type ReactNode } from "react";
import { Activity, Gauge, Percent, Target } from "lucide-react";

import { LineChart } from "@/components/charts/LineChart";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Badge } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { useForecastPerformance } from "@/hooks/useAdvancedAnalytics";
import { chartColors } from "@/lib/chart-theme";
import {
  formatCount,
  formatDateTime,
  formatKwh,
  formatPercent,
  formatTick,
} from "@/lib/formatters";
import type {
  ForecastSeriesPoint,
  PersistedForecastEvaluation,
} from "@/types/analytics";

const WINDOWS = [24, 48, 72, 168] as const;

type WindowHours = (typeof WINDOWS)[number];

type SeriesRow = {
  label: string;
  timestamp: string;
  actual: number;
  predicted: number;
};

function metric(
  value: number | null,
  digits: number,
  suffix = "",
): string {
  if (value === null || !Number.isFinite(value)) return "—";
  return `${value.toFixed(digits)}${suffix}`;
}

export function ForecastPerformancePanel() {
  const [hours, setHours] = useState<WindowHours>(48);
  const performance = useForecastPerformance(hours);
  const data = performance.data;

  const rows = useMemo<SeriesRow[]>(
    () =>
      (data?.series ?? []).map((point: ForecastSeriesPoint) => ({
        label: formatTick(point.timestamp, "hour"),
        timestamp: point.timestamp,
        actual: point.actual_kwh,
        predicted: point.predicted_kwh,
      })),
    [data],
  );

  const metrics = data?.metrics;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-medium text-ink">Forecast performance</h2>
          <p className="mt-0.5 text-xs text-muted">
            Live one-step-ahead backtest of the saved model over complete actual hours
            in PostgreSQL. No new model is trained.
          </p>
        </div>
        <SegmentedControl
          options={WINDOWS.map((value) => ({ value, label: `${value} h` }))}
          value={hours}
          onChange={setHours}
          ariaLabel="Forecast evaluation window"
          disabled={performance.loading}
        />
      </div>

      {performance.error && !performance.loading ? (
        <Card title="Forecast evaluation">
          <ErrorState error={performance.error} onRetry={performance.refresh} />
        </Card>
      ) : performance.loading && !data ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((index) => (
            <MetricCard key={index} label="" value="" icon={Target} loading />
          ))}
        </div>
      ) : !data || !metrics ? (
        <Card title="Forecast evaluation">
          <EmptyState
            title="Evaluation unavailable"
            description="The saved forecasting model could not be evaluated over the stored hours."
          />
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Mean absolute error"
              value={metric(metrics.mae_kwh, 3)}
              unit="kWh"
              icon={Target}
              context={`Across ${formatCount(metrics.n)} complete hours`}
            />
            <MetricCard
              label="Root mean squared error"
              value={metric(metrics.rmse_kwh, 3)}
              unit="kWh"
              icon={Activity}
              context={
                metrics.within_10_percent_percent !== null
                  ? `${formatPercent(metrics.within_10_percent_percent, 1)} of hours within 10%`
                  : "Tolerance share unavailable"
              }
            />
            <MetricCard
              label="Mean absolute percentage error"
              value={metric(metrics.mape_percent, 1, "%")}
              unit="MAPE"
              icon={Percent}
              context="Zero actual values are excluded where a percentage is undefined"
            />
            <MetricCard
              label="Coefficient of determination"
              value={metric(metrics.r2, 3)}
              unit="R²"
              icon={Gauge}
              context={
                metrics.bias_kwh !== null
                  ? `Mean bias ${metrics.bias_kwh >= 0 ? "+" : ""}${metrics.bias_kwh.toFixed(3)} kWh`
                  : "Bias unavailable"
              }
              tone={metrics.r2 !== null && metrics.r2 < 0 ? "warning" : "default"}
            />
          </div>

          <Card
            title="Actual vs predicted"
            subtitle={`${formatDateTime(data.evaluation.window_start)} – ${formatDateTime(data.evaluation.window_end)}`}
            action={
              <Badge tone={data.evaluation.skipped_hours > 0 ? "warning" : "ok"}>
                {formatCount(data.evaluation.evaluated_hours)} / {formatCount(data.evaluation.requested_hours)} hours evaluated
              </Badge>
            }
            footer={
              <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted/70">
                {formatKwh(data.actual_total_kwh)} kWh actual ·{" "}
                {formatKwh(data.predicted_total_kwh)} kWh predicted ·{" "}
                {data.difference_percent !== null
                  ? `${data.difference_percent >= 0 ? "+" : ""}${data.difference_percent.toFixed(2)}% total difference`
                  : "total difference undefined"}{" "}
                · {data.model.name} {data.model.version}
              </p>
            }
          >
            <LineChart<SeriesRow>
              data={rows}
              xKey="label"
              series={[
                {
                  dataKey: "actual",
                  name: "Actual",
                  color: chartColors.actual,
                  strokeWidth: 1.6,
                },
                {
                  dataKey: "predicted",
                  name: "Predicted",
                  color: chartColors.primary,
                  strokeWidth: 1.6,
                  dashed: true,
                },
              ]}
              height={300}
              loading={performance.loading}
              emptyMessage="No complete hour could be evaluated in this window."
              yTickFormatter={(value) => formatKwh(value, 1)}
              tooltipValueFormatter={(value) => `${formatKwh(value)} kWh`}
            />
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card
              title="Evaluation detail"
              subtitle="The backtest uses only hours that precede each target"
            >
              <dl className="space-y-2 text-xs">
                <DetailRow label="Requested window">
                  {formatCount(data.evaluation.requested_hours)} hours
                </DetailRow>
                <DetailRow label="Evaluated hours">
                  {formatCount(data.evaluation.evaluated_hours)}
                </DetailRow>
                <DetailRow label="Skipped hours">
                  {formatCount(data.evaluation.skipped_hours)}
                </DetailRow>
                <DetailRow label="History used">
                  {formatCount(data.evaluation.history_hours_used)} complete hours
                </DetailRow>
                <DetailRow label="Maximum absolute error">
                  {metrics.max_absolute_error_kwh !== null
                    ? `${formatKwh(metrics.max_absolute_error_kwh, 3)} kWh`
                    : "—"}
                </DetailRow>
                <DetailRow label="Model">
                  {data.model.name} {data.model.version} · {data.model.model_type}
                </DetailRow>
                <DetailRow label="Features">
                  {formatCount(data.model.feature_count)}
                </DetailRow>
                <DetailRow label="Saved test MAE">
                  {typeof data.model.saved_test_metrics.mae === "number"
                    ? `${formatKwh(data.model.saved_test_metrics.mae, 3)} kWh`
                    : "—"}
                </DetailRow>
              </dl>
            </Card>

            <PersistedForecastCard data={data.persisted_forecast} />
          </div>

          <Card title="Method notes">
            <ul className="space-y-1.5">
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

function PersistedForecastCard({
  data,
}: {
  data: PersistedForecastEvaluation;
}) {
  return (
    <Card
      title="Persisted forecast records"
      subtitle="Stored predictions that overlap a complete actual clock-hour"
      action={
        <Badge tone={data.available ? "ok" : "neutral"}>
          {data.available ? "evaluated" : "unavailable"}
        </Badge>
      }
    >
      <dl className="space-y-2 text-xs">
        <DetailRow label="Stored records">{formatCount(data.total_records)}</DetailRow>
        <DetailRow label="Evaluated records">{formatCount(data.evaluated_records)}</DetailRow>
        <DetailRow label="Horizons">
          {data.horizons.length > 0 ? data.horizons.map((value) => `${value} h`).join(", ") : "—"}
        </DetailRow>
        <DetailRow label="Latest generation">
          {formatDateTime(data.latest_generated_at)}
        </DetailRow>
        <DetailRow label="MAE">
          {data.metrics.mae_kwh !== null
            ? `${formatKwh(data.metrics.mae_kwh, 3)} kWh`
            : "—"}
        </DetailRow>
        <DetailRow label="MAPE">
          {data.metrics.mape_percent !== null
            ? formatPercent(data.metrics.mape_percent, 1)
            : "—"}
        </DetailRow>
      </dl>
      <p className="mt-3 border-t border-line/50 pt-3 text-[11px] leading-5 text-muted">
        {data.available
          ? "Repeated runs are de-duplicated by target timestamp, model and version before scoring."
          : (data.reason ?? "No persisted forecast overlaps a complete actual hour.")}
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
