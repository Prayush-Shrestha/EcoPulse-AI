"use client";

import { useMemo } from "react";
import { Activity, Gauge, TriangleAlert, Zap } from "lucide-react";

import { MetricCard } from "@/components/dashboard/MetricCard";
import { useAnomalyHistory } from "@/hooks/useAnomalies";
import { useEnergySummary } from "@/hooks/useEnergyData";
import { summariseAnomalyObservations } from "@/lib/anomaly-records";
import { formatCount, formatDate, formatKw, formatPercent, perMinuteKwhToKw } from "@/lib/formatters";

/**
 * Four overview KPIs. Consumption metrics follow the header date range; the
 * anomaly KPI counts unique observations, not repeated detection rows.
 */
export function OverviewKpis() {
  const summary = useEnergySummary();
  const anomalyHistory = useAnomalyHistory({ limit: 1000 });

  const s = summary.data;
  const anomalies = useMemo(
    () => summariseAnomalyObservations(anomalyHistory.data?.items ?? []),
    [anomalyHistory.data],
  );
  const latestFlagged = anomalies.latestFlagged;

  const windowLabel = s?.start_timestamp
    ? `${formatDate(s.start_timestamp)} – ${s.end_timestamp ? formatDate(s.end_timestamp) : "now"}`
    : "All recorded data";

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard
        label="Total consumption"
        value={s ? s.total_consumption_kwh.toLocaleString("en-GB", { maximumFractionDigits: 1 }) : "—"}
        unit="kWh"
        icon={Zap}
        loading={summary.loading}
        context={
          s
            ? `${windowLabel} · ${formatCount(s.total_observations)} observations`
            : undefined
        }
      />
      <MetricCard
        label="Average power"
        value={s ? formatKw(perMinuteKwhToKw(s.average_consumption_kwh)) : "—"}
        unit="kW"
        icon={Activity}
        loading={summary.loading}
        context={
          s
            ? `Mean of ${formatCount(s.total_observations)} minute readings in range`
            : undefined
        }
      />
      <MetricCard
        label="Peak consumption"
        value={s ? formatKw(perMinuteKwhToKw(s.maximum_consumption_kwh)) : "—"}
        unit="kW"
        icon={Gauge}
        loading={summary.loading}
        context={
          s
            ? `Highest single minute (${s.maximum_consumption_kwh.toFixed(3)} kWh/min)`
            : undefined
        }
      />
      <MetricCard
        label="Flagged anomalies"
        value={anomalyHistory.data ? formatCount(anomalies.flagged.length) : "—"}
        unit={anomalies.flagged.length === 1 ? "observation" : "observations"}
        icon={TriangleAlert}
        tone={anomalies.flagged.length > 0 ? "warning" : "default"}
        loading={anomalyHistory.loading}
        context={
          anomalyHistory.data
            ? anomalies.flagged.length > 0
              ? `${formatPercent(anomalies.flaggedPercentage)} of ${formatCount(anomalies.observations.length)} unique observations · latest ${latestFlagged ? formatDate(latestFlagged.observation_timestamp) : "—"}`
              : `0 of ${formatCount(anomalies.observations.length)} unique observations`
            : undefined
        }
      />
    </div>
  );
}
