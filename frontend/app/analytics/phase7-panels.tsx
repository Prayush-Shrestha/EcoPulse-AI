"use client";

/** Phase 7 analytics panels: comparisons, complete-day patterns and trends. */

import { useMemo } from "react";
import {
  ArrowDownRight,
  ArrowUpRight,
  CalendarRange,
  Gauge,
  Minus,
  TrendingUp,
} from "lucide-react";
import { ReferenceLine } from "recharts";

import { BarChart } from "@/components/charts/BarChart";
import { LineChart } from "@/components/charts/LineChart";
import { MetricCard } from "@/components/dashboard/MetricCard";
import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { ChartSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { useAdvancedPatterns, useComparison } from "@/hooks/useAdvancedAnalytics";
import { chartColors } from "@/lib/chart-theme";
import {
  formatDate,
  formatDateTime,
  formatKwh,
  formatSignedPercent,
  formatTick,
} from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type {
  ActualVsPredictedComparison,
  DailyConsumptionPoint,
  PeriodComparison,
} from "@/types/analytics";

/* ------------------------------------------------------------------ */
/* Shared helpers                                                      */
/* ------------------------------------------------------------------ */

const directionTone: Record<PeriodComparison["direction"], BadgeTone> = {
  increase: "warning",
  decrease: "ok",
  unchanged: "neutral",
  unavailable: "neutral",
};

function directionLabel(direction: PeriodComparison["direction"]): string {
  if (direction === "increase") return "higher";
  if (direction === "decrease") return "lower";
  if (direction === "unchanged") return "unchanged";
  return "unavailable";
}

function ChangeBadge({
  direction,
  changePercent,
}: {
  direction: PeriodComparison["direction"];
  changePercent: number | null;
}) {
  if (changePercent === null) {
    return <Badge tone="neutral">change undefined</Badge>;
  }
  return (
    <Badge tone={directionTone[direction]}>
      {directionLabel(direction)} {formatSignedPercent(changePercent)}
    </Badge>
  );
}

/* ------------------------------------------------------------------ */
/* Period comparisons                                                  */
/* ------------------------------------------------------------------ */

function PeriodCard({
  title,
  period,
  unitLabel,
}: {
  title: string;
  period: PeriodComparison;
  unitLabel: string;
}) {
  if (!period.available) {
    return (
      <Card title={title} subtitle="Like-for-like complete periods only">
        <EmptyState
          title="Not enough complete data"
          description={period.reason ?? "A complete current and previous period is required."}
          className="min-h-0 py-6"
        />
      </Card>
    );
  }

  const current = period.current_kwh ?? 0;
  const previous = period.previous_kwh ?? 0;
  const maximum = Math.max(current, previous, 1);

  return (
    <Card
      title={title}
      subtitle={`${formatDate(period.current_period_start)} vs ${formatDate(period.previous_period_start)}`}
      action={<ChangeBadge direction={period.direction} changePercent={period.change_percent} />}
    >
      <div className="grid grid-cols-2 gap-3">
        <div className="min-w-0">
          <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
            Current {unitLabel}
          </p>
          <p className="mt-1 truncate text-xl font-medium tracking-[-0.02em] text-ink">
            {formatKwh(current)}
          </p>
          <p className="mt-0.5 text-[10px] text-muted">kWh</p>
        </div>
        <div className="min-w-0 text-right">
          <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
            Previous {unitLabel}
          </p>
          <p className="mt-1 truncate text-xl font-medium tracking-[-0.02em] text-muted">
            {formatKwh(previous)}
          </p>
          <p className="mt-0.5 text-[10px] text-muted">kWh</p>
        </div>
      </div>

      <div className="mt-4 space-y-1.5" aria-hidden>
        <div className="h-1.5 overflow-hidden rounded-full bg-surface-raised">
          <div
            className="h-full rounded-full bg-primary"
            style={{ width: `${(current / maximum) * 100}%` }}
          />
        </div>
        <div className="h-1.5 overflow-hidden rounded-full bg-surface-raised">
          <div
            className="h-full rounded-full bg-muted/60"
            style={{ width: `${(previous / maximum) * 100}%` }}
          />
        </div>
      </div>

      <p className="mt-3 font-mono text-[10px] text-muted">
        Difference {formatKwh(period.change_kwh ?? 0)} kWh
      </p>
    </Card>
  );
}

export function ComparisonSection() {
  const comparison = useComparison();
  const data = comparison.data;

  if (comparison.loading && !data) {
    return (
      <div className="grid gap-4 lg:grid-cols-3">
        {[0, 1, 2].map((index) => (
          <Card key={index} title="Loading comparison">
            <ChartSkeleton height={140} />
          </Card>
        ))}
      </div>
    );
  }

  if (comparison.error && !data) {
    return (
      <Card title="Comparative analytics">
        <ErrorState error={comparison.error} onRetry={comparison.refresh} />
      </Card>
    );
  }

  if (!data) return null;

  const historical = data.historical_average;
  const actual = data.actual_vs_predicted;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-medium text-ink">Comparative analytics</h2>
          <p className="mt-0.5 text-xs text-muted">
            Complete periods only; a percentage is omitted when the denominator is zero
            or a period is incomplete.
          </p>
        </div>
        <Badge tone="info" dot>
          generated {formatDateTime(data.generated_at)}
        </Badge>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <PeriodCard title="Day comparison" period={data.day} unitLabel="day" />
        <PeriodCard title="Week comparison" period={data.week} unitLabel="week" />
        <PeriodCard title="Month comparison" period={data.month} unitLabel="month" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <HistoricalAverageCard
          available={historical.available}
          current={historical.current_kwh}
          average={historical.historical_average_kwh}
          median={historical.historical_median_kwh}
          changePercent={historical.change_percent}
          direction={historical.direction}
          sampleDays={historical.sample_days}
          reason={historical.reason}
          periodStart={historical.current_period_start}
        />
        <ActualVsPredictedCard actual={actual} />
      </div>
    </div>
  );
}

function HistoricalAverageCard({
  available,
  current,
  average,
  median,
  changePercent,
  direction,
  sampleDays,
  reason,
  periodStart,
}: {
  available: boolean;
  current: number | null;
  average: number | null;
  median: number | null;
  changePercent: number | null;
  direction: PeriodComparison["direction"];
  sampleDays: number;
  reason: string | null;
  periodStart: string | null;
}) {
  if (!available || current === null || average === null) {
    return (
      <Card title="Latest day vs historical average">
        <EmptyState
          title="No historical baseline"
          description={reason ?? "An earlier complete day is required as a baseline."}
          className="min-h-0 py-6"
        />
      </Card>
    );
  }

  const maximum = Math.max(current, average, 1);

  return (
    <Card
      title="Latest day vs historical average"
      subtitle={`${formatDate(periodStart)} against ${sampleDays.toLocaleString("en-GB")} earlier complete days`}
      action={<ChangeBadge direction={direction} changePercent={changePercent} />}
    >
      <div className="space-y-3">
        <ComparisonBar label="Latest day" value={current} maximum={maximum} tone="primary" />
        <ComparisonBar label="Historical average" value={average} maximum={maximum} tone="muted" />
        <ComparisonBar
          label="Historical median"
          value={median ?? average}
          maximum={maximum}
          tone="accent"
        />
      </div>
      <p className="mt-4 text-[11px] leading-5 text-muted">
        The baseline excludes the latest complete day, so the comparison stays
        out-of-sample. No monetary value or saving is inferred.
      </p>
    </Card>
  );
}

function ComparisonBar({
  label,
  value,
  maximum,
  tone,
}: {
  label: string;
  value: number;
  maximum: number;
  tone: "primary" | "muted" | "accent";
}) {
  const colors = {
    primary: "bg-primary",
    muted: "bg-muted/60",
    accent: "bg-accent",
  } as const;

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-xs text-muted">{label}</span>
        <span className="font-mono text-xs text-ink">{formatKwh(value)} kWh</span>
      </div>
      <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-raised">
        <div
          className={cn("h-full rounded-full", colors[tone])}
          style={{ width: `${(value / maximum) * 100}%` }}
        />
      </div>
    </div>
  );
}

function ActualVsPredictedCard({ actual }: { actual: ActualVsPredictedComparison }) {
  const rows = useMemo(() => {
    if (!actual.available) return [];
    return [
      { label: "Actual", kwh: actual.actual_kwh ?? 0 },
      { label: "Predicted", kwh: actual.predicted_kwh ?? 0 },
    ];
  }, [actual]);

  if (!actual.available) {
    return (
      <Card title="Actual vs predicted">
        <EmptyState
          title="Forecast evaluation unavailable"
          description={actual.reason ?? "The saved model could not be evaluated on stored hours."}
          className="min-h-0 py-6"
        />
      </Card>
    );
  }

  return (
    <Card
      title="Actual vs predicted"
      subtitle={`${actual.sample_hours} complete hours · ${actual.model_name ?? "saved model"} ${actual.model_version ?? ""}`}
      action={<ChangeBadge direction={actual.direction} changePercent={actual.change_percent} />}
    >
      <BarChart
        data={rows}
        xKey="label"
        series={[{ dataKey: "kwh", name: "Energy", color: chartColors.primary }]}
        height={140}
        barColor={(row) =>
          row.label === "Actual" ? chartColors.actual : chartColors.primary
        }
        yTickFormatter={(value) => formatKwh(value, 1)}
        tooltipValueFormatter={(value) => `${formatKwh(value)} kWh`}
      />
      <p className="mt-3 font-mono text-[10px] text-muted">
        {formatDateTime(actual.window_start)} – {formatDateTime(actual.window_end)} ·
        difference {formatKwh(actual.difference_kwh ?? 0)} kWh
      </p>
    </Card>
  );
}

/* ------------------------------------------------------------------ */
/* Advanced patterns                                                   */
/* ------------------------------------------------------------------ */

export function AdvancedPatternKpis() {
  const patterns = useAdvancedPatterns();
  const summary = patterns.data?.summary;
  const window = patterns.data?.window;

  const trend = summary?.trend_last_30_days;
  const trendValue =
    trend && trend.change_percent !== null
      ? formatSignedPercent(trend.change_percent)
      : "—";
  const trendIcon =
    trend?.direction === "increase"
      ? ArrowUpRight
      : trend?.direction === "decrease"
        ? ArrowDownRight
        : Minus;

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard
        label="Complete days"
        value={window ? window.complete_days.toLocaleString("en-GB") : "—"}
        unit="days"
        icon={CalendarRange}
        loading={patterns.loading}
        context={
          window
            ? `${formatDate(window.start_timestamp)} – ${formatDate(window.end_timestamp)}`
            : undefined
        }
      />
      <MetricCard
        label="Average daily consumption"
        value={summary ? formatKwh(summary.average_daily_kwh) : "—"}
        unit="kWh/day"
        icon={Gauge}
        loading={patterns.loading}
        context={
          summary
            ? `Median ${formatKwh(summary.median_daily_kwh)} kWh · ${summary.minimum_daily ? `min ${formatKwh(summary.minimum_daily.consumption_kwh)}` : ""}`
            : undefined
        }
      />
      <MetricCard
        label="Daily variability"
        value={
          summary?.coefficient_of_variation_percent !== null &&
          summary?.coefficient_of_variation_percent !== undefined
            ? `${summary.coefficient_of_variation_percent.toFixed(1)}%`
            : "—"
        }
        unit="CV"
        icon={TrendingUp}
        loading={patterns.loading}
        context={
          summary
            ? `Standard deviation ${formatKwh(summary.std_daily_kwh)} kWh/day`
            : undefined
        }
      />
      <MetricCard
        label="30-day trend"
        value={trendValue}
        unit={trend?.direction === "stable" ? "stable" : ""}
        icon={trendIcon}
        tone={trend?.direction === "increase" ? "warning" : "default"}
        loading={patterns.loading}
        context={
          trend && trend.slope_kwh_per_day !== null
            ? `${trend.slope_kwh_per_day >= 0 ? "+" : ""}${trend.slope_kwh_per_day.toFixed(3)} kWh/day fitted over ${trend.sample_days} days`
            : "At least three complete days are required"
        }
      />
    </div>
  );
}

type DailyRow = { label: string; kwh: number; date: string };

export function DailyConsumptionChart() {
  const patterns = useAdvancedPatterns();
  const data = patterns.data;

  const rows = useMemo<DailyRow[]>(
    () =>
      (data?.daily ?? []).map((point: DailyConsumptionPoint) => ({
        label: formatTick(point.date, "day"),
        date: point.date,
        kwh: point.consumption_kwh,
      })),
    [data],
  );

  const average = data?.summary.average_daily_kwh ?? 0;

  return (
    <Card
      title="Daily consumption"
      subtitle="Complete days only · most recent 90 days shown · dashed line is the all-day mean"
      action={
        data ? (
          <Badge tone="info">{data.window.complete_days.toLocaleString("en-GB")} days</Badge>
        ) : null
      }
      footer={
        data ? (
          <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted/70">
            {formatKwh(data.summary.minimum_daily?.consumption_kwh ?? 0)} kWh minimum ·{" "}
            {formatKwh(data.summary.maximum_daily?.consumption_kwh ?? 0)} kWh maximum ·{" "}
            {formatKwh(data.summary.average_daily_kwh)} kWh mean
          </p>
        ) : null
      }
    >
      {patterns.error && !patterns.loading ? (
        <ErrorState error={patterns.error} onRetry={patterns.refresh} />
      ) : (
        <LineChart<DailyRow>
          data={rows}
          xKey="label"
          series={[
            {
              dataKey: "kwh",
              name: "Daily consumption",
              color: chartColors.primary,
              strokeWidth: 1.6,
            },
          ]}
          height={260}
          loading={patterns.loading}
          emptyMessage="No complete 24-hour day is available."
          yTickFormatter={(value) => formatKwh(value, 0)}
          tooltipValueFormatter={(value) => `${formatKwh(value)} kWh`}
        >
          {rows.length > 0 ? (
            <ReferenceLine
              y={average}
              stroke={chartColors.muted}
              strokeDasharray="4 4"
              ifOverflow="extendDomain"
            />
          ) : null}
        </LineChart>
      )}
    </Card>
  );
}

type WeekdayRow = { label: string; kwh: number; difference: number | null };

export function WeekdayConsistencyPanel() {
  const patterns = useAdvancedPatterns();
  const data = patterns.data;

  const rows = useMemo<WeekdayRow[]>(
    () =>
      (data?.weekday_profile ?? []).map((point) => ({
        label: point.day_name.slice(0, 3),
        kwh: point.average_daily_kwh,
        difference: point.difference_from_overall_percent,
      })),
    [data],
  );

  const summary = data?.summary;
  const weekendDifference = summary?.weekend_vs_weekday_percent ?? null;

  return (
    <Card
      title="Weekday consistency"
      subtitle="Average complete-day consumption by day of week"
      action={
        weekendDifference !== null ? (
          <Badge tone={weekendDifference > 0 ? "warning" : "ok"}>
            weekend {formatSignedPercent(weekendDifference)} vs weekday
          </Badge>
        ) : null
      }
      footer={
        summary ? (
          <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted/70">
            weekday {formatKwh(summary.weekday_average_kwh ?? 0)} kWh/day · weekend{" "}
            {formatKwh(summary.weekend_average_kwh ?? 0)} kWh/day
          </p>
        ) : null
      }
    >
      {patterns.error && !patterns.loading ? (
        <ErrorState error={patterns.error} onRetry={patterns.refresh} />
      ) : (
        <BarChart<WeekdayRow>
          data={rows}
          xKey="label"
          series={[{ dataKey: "kwh", name: "Average day", color: chartColors.primary }]}
          height={220}
          loading={patterns.loading}
          emptyMessage="No complete days are available."
          yTickFormatter={(value) => formatKwh(value, 0)}
          tooltipValueFormatter={(value) => `${formatKwh(value)} kWh`}
        />
      )}
    </Card>
  );
}

type MonthRow = { label: string; kwh: number };

export function SeasonalProfilePanel() {
  const patterns = useAdvancedPatterns();
  const data = patterns.data;

  const rows = useMemo<MonthRow[]>(
    () =>
      (data?.calendar_month_profile ?? []).map((point) => ({
        label: point.month_name.slice(0, 3),
        kwh: point.average_daily_kwh,
      })),
    [data],
  );

  const seasonal = data?.seasonal;

  return (
    <Card
      title="Seasonal profile"
      subtitle="Average complete-day consumption grouped by calendar month"
      action={
        seasonal?.highest_month ? (
          <Badge tone="info">peak {seasonal.highest_month.month_name}</Badge>
        ) : null
      }
      footer={
        seasonal?.highest_month && seasonal.lowest_month ? (
          <p className="font-mono text-[9px] uppercase tracking-[0.1em] text-muted/70">
            {seasonal.highest_month.month_name} {formatKwh(seasonal.highest_month.average_daily_kwh)} kWh/day ·{" "}
            {seasonal.lowest_month.month_name} {formatKwh(seasonal.lowest_month.average_daily_kwh)} kWh/day
            {seasonal.spread_percent !== null
              ? ` · spread ${formatSignedPercent(seasonal.spread_percent)}`
              : ""}
          </p>
        ) : null
      }
    >
      {patterns.error && !patterns.loading ? (
        <ErrorState error={patterns.error} onRetry={patterns.refresh} />
      ) : (
        <BarChart<MonthRow>
          data={rows}
          xKey="label"
          series={[{ dataKey: "kwh", name: "Average day", color: chartColors.accent }]}
          height={220}
          loading={patterns.loading}
          emptyMessage="No calendar month has complete daily coverage."
          yTickFormatter={(value) => formatKwh(value, 0)}
          tooltipValueFormatter={(value) => `${formatKwh(value)} kWh`}
        />
      )}
    </Card>
  );
}

export function UnusualIncreasesCard() {
  const patterns = useAdvancedPatterns();
  const data = patterns.data;
  const unusual = data?.unusual_increases ?? [];

  return (
    <Card
      title="Unusual daily increases"
      subtitle="Requires a day-over-day increase of at least 20% and a change z-score of at least 2"
      action={
        data ? <Badge tone={unusual.length > 0 ? "warning" : "ok"}>{unusual.length} flagged</Badge> : null
      }
    >
      {patterns.error && !patterns.loading ? (
        <ErrorState error={patterns.error} onRetry={patterns.refresh} />
      ) : patterns.loading && !data ? (
        <ChartSkeleton height={120} />
      ) : unusual.length === 0 ? (
        <EmptyState
          title="No unusual increases"
          description="Every complete day stayed below the statistical change threshold."
          className="min-h-0 py-6"
        />
      ) : (
        <ul className="divide-y divide-line/60">
          {unusual
            .slice()
            .reverse()
            .map((point) => (
              <li
                key={point.date}
                className="flex flex-wrap items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
              >
                <div className="min-w-0">
                  <p className="text-xs font-medium text-ink">{formatDate(point.date)}</p>
                  <p className="mt-0.5 text-[11px] text-muted">
                    {formatKwh(point.previous_consumption_kwh)} → {formatKwh(point.consumption_kwh)} kWh
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone="warning">
                    {point.change_percent !== null
                      ? formatSignedPercent(point.change_percent)
                      : "change undefined"}
                  </Badge>
                  <span className="font-mono text-[10px] text-muted">
                    z {point.z_score.toFixed(2)}
                  </span>
                </div>
              </li>
            ))}
        </ul>
      )}
    </Card>
  );
}
