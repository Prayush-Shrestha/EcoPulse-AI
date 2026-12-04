"use client";

/** Insights view: backend-generated insights and recommendations from real analytics. */

import { useMemo } from "react";
import { Info, Lightbulb, Sparkles } from "lucide-react";

import { Badge, type BadgeTone } from "@/components/ui/Badge";
import { Card } from "@/components/ui/Card";
import { ChartSkeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { useInsights, useRecommendations } from "@/hooks/useAdvancedAnalytics";
import { formatCount, formatDate, formatDateTime } from "@/lib/formatters";
import type {
  InsightCategory,
  InsightItem,
  InsightSeverity,
  RecommendationItem,
  RecommendationPriority,
} from "@/types/analytics";

const severityTone: Record<InsightSeverity, BadgeTone> = {
  info: "info",
  positive: "ok",
  warning: "warning",
  critical: "danger",
};

const categoryLabel: Record<InsightCategory, string> = {
  comparison: "Comparison",
  trend: "Trend",
  peak: "Peak demand",
  low: "Low demand",
  pattern: "Pattern",
  anomaly: "Anomaly",
  forecast: "Forecast",
};

const priorityTone: Record<RecommendationPriority, BadgeTone> = {
  high: "danger",
  medium: "warning",
  low: "info",
};

function humanize(key: string): string {
  return key.replaceAll("_", " ");
}

function formatSupportingValue(value: number | string | null): string {
  if (value === null) return "—";
  if (typeof value === "number") {
    return Number.isInteger(value)
      ? value.toLocaleString("en-GB")
      : value.toLocaleString("en-GB", { maximumFractionDigits: 4 });
  }
  return value;
}

export function InsightsView() {
  const insights = useInsights();
  const recommendations = useRecommendations();

  const loading =
    (insights.loading && !insights.data) ||
    (recommendations.loading && !recommendations.data);
  const error = insights.error ?? recommendations.error;

  const items = useMemo(() => insights.data?.insights ?? [], [insights.data]);
  const actions = useMemo(
    () => recommendations.data?.recommendations ?? [],
    [recommendations.data],
  );

  const retry = () => {
    insights.refresh();
    recommendations.refresh();
  };

  return (
    <div className="space-y-4">
      <Card
        title="How these insights are produced"
        subtitle="Deterministic rules over backend analytics — no language model involved"
        action={
          insights.data ? (
            <Badge tone="info" dot>
              generated {formatDateTime(insights.data.generated_at)}
            </Badge>
          ) : (
            <Badge tone="info">explainable rules</Badge>
          )
        }
      >
        <div className="flex items-start gap-3 text-xs leading-5 text-muted">
          <Info className="mt-0.5 size-4 shrink-0 text-muted/70" aria-hidden />
          <div className="space-y-1.5">
            <p>
              Each insight and recommendation states the rule it applied and the exact
              numbers it used. Inputs come from{" "}
              <span className="text-ink">GET /api/v1/analytics/patterns</span>,{" "}
              <span className="text-ink">comparison</span>,{" "}
              <span className="text-ink">forecast-performance</span> and{" "}
              <span className="text-ink">anomaly-summary</span>.
            </p>
            <p>
              Percentages are calculated from stored PostgreSQL records. A missing
              percentage means the comparison was undefined or incomplete; no value,
              monetary saving or reduction is invented.
            </p>
          </div>
        </div>
      </Card>

      {error && !loading ? (
        <ErrorState error={error} onRetry={retry} />
      ) : loading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {[0, 1, 2, 3].map((index) => (
            <div key={index} className="panel p-5">
              <ChartSkeleton height={140} />
            </div>
          ))}
        </div>
      ) : (
        <>
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-medium text-ink">Insights</h2>
                <p className="mt-0.5 text-xs text-muted">
                  {insights.data
                    ? `${formatCount(items.length)} rule${items.length === 1 ? "" : "s"} triggered across ${formatCount(insights.data.window.complete_days)} complete days`
                    : "No insight data"}
                </p>
              </div>
              <Badge tone="neutral">{formatCount(items.length)} insights</Badge>
            </div>

            {items.length === 0 ? (
              <EmptyState
                title="No insight crossed its threshold"
                description="The deterministic rules found no material comparison, trend, peak, pattern or forecast deviation in the stored data."
              />
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                {items.map((insight) => (
                  <InsightCard key={insight.id} insight={insight} />
                ))}
              </div>
            )}
          </section>

          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-medium text-ink">Recommendations</h2>
                <p className="mt-0.5 text-xs text-muted">
                  Each action is tied to a measured condition; priority reflects the size
                  of the observed deviation, not a financial estimate.
                </p>
              </div>
              <Badge tone="neutral">{formatCount(actions.length)} actions</Badge>
            </div>

            {actions.length === 0 ? (
              <EmptyState
                title="No recommendation triggered"
                description="Continue monitoring: every configured rule stayed below its threshold."
              />
            ) : (
              <div className="grid gap-4 lg:grid-cols-2">
                {actions.map((action) => (
                  <RecommendationCard key={action.id} action={action} />
                ))}
              </div>
            )}
          </section>

          {insights.data ? (
            <Card title="Coverage" subtitle="Daily rules cover the full window; hour rules use the most recent 30 days">
              <dl className="grid gap-3 text-xs sm:grid-cols-4">
                <CoverageItem label="Complete days" value={formatCount(insights.data.window.complete_days)} />
                <CoverageItem label="Recent hours profiled" value={formatCount(insights.data.window.evaluated_hours)} />
                <CoverageItem label="Window start" value={formatDate(insights.data.window.start_timestamp)} />
                <CoverageItem label="Window end" value={formatDate(insights.data.window.end_timestamp)} />
              </dl>
              <ul className="mt-4 space-y-1.5 border-t border-line/50 pt-3">
                {insights.data.notes.map((note) => (
                  <li key={note} className="text-[11px] leading-5 text-muted">
                    {note}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}

function InsightCard({ insight }: { insight: InsightItem }) {
  return (
    <article className="panel flex min-w-0 flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-primary/20 bg-primary/10 text-primary">
          <Lightbulb className="size-4" aria-hidden />
        </span>
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <Badge tone={severityTone[insight.severity]}>{insight.severity}</Badge>
          <Badge tone="neutral">{categoryLabel[insight.category]}</Badge>
        </div>
      </div>

      <h3 className="mt-3 text-sm font-medium tracking-[-0.01em] text-ink">
        {insight.title}
      </h3>
      <p className="mt-1.5 text-xs leading-5 text-muted">{insight.description}</p>

      <dl className="mt-3 space-y-1.5 border-t border-line/50 pt-3">
        {insight.evidence.map((item) => (
          <div key={`${insight.id}-${item.label}`} className="flex items-start justify-between gap-3 text-[11px]">
            <dt className="text-muted">{item.label}</dt>
            <dd className="text-right font-mono text-ink/90">{item.value}</dd>
          </div>
        ))}
      </dl>

      <p className="mt-auto pt-3 font-mono text-[9px] uppercase tracking-[0.1em] text-muted/70">
        Period: {insight.period}
      </p>
    </article>
  );
}

function RecommendationCard({ action }: { action: RecommendationItem }) {
  return (
    <article className="panel flex min-w-0 flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-accent/20 bg-accent/10 text-accent">
          <Sparkles className="size-4" aria-hidden />
        </span>
        <div className="flex flex-wrap items-center justify-end gap-1.5">
          <Badge tone={priorityTone[action.priority]}>{action.priority} priority</Badge>
          <Badge tone="neutral">{humanize(action.category)}</Badge>
        </div>
      </div>

      <h3 className="mt-3 text-sm font-medium tracking-[-0.01em] text-ink">
        {action.title}
      </h3>
      <p className="mt-1.5 text-xs leading-5 text-muted">{action.description}</p>

      <div className="mt-3 rounded-lg border border-line/60 bg-canvas/50 px-3 py-2.5">
        <p className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
          Why this action
        </p>
        <p className="mt-1 text-[11px] leading-5 text-ink/90">{action.reason}</p>
      </div>

      <dl className="mt-3 space-y-1.5">
        {action.evidence.map((item) => (
          <div key={`${action.id}-${item.label}`} className="flex items-start justify-between gap-3 text-[11px]">
            <dt className="text-muted">{item.label}</dt>
            <dd className="text-right font-mono text-ink/90">{item.value}</dd>
          </div>
        ))}
      </dl>

      <details className="mt-3 border-t border-line/50 pt-2.5">
        <summary className="cursor-pointer font-mono text-[9px] uppercase tracking-[0.12em] text-muted transition-colors hover:text-ink">
          Supporting data
        </summary>
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5">
          {Object.entries(action.supporting_data).map(([key, value]) => (
            <div key={`${action.id}-${key}`} className="min-w-0 text-[10px]">
              <dt className="truncate text-muted">{humanize(key)}</dt>
              <dd className="truncate font-mono text-ink/90">
                {formatSupportingValue(value)}
              </dd>
            </div>
          ))}
        </dl>
      </details>
    </article>
  );
}

function CoverageItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
        {label}
      </dt>
      <dd className="mt-1 text-sm text-ink">{value}</dd>
    </div>
  );
}
