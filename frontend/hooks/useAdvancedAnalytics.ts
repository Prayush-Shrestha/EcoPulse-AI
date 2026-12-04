"use client";

/** Phase 7 advanced analytics hooks: patterns, comparisons, insights and performance. */

import { api } from "@/lib/api";
import { useApp } from "@/lib/app-context";
import type {
  AdvancedPatternsResponse,
  AnomalyInsightsResponse,
  ComparisonResponse,
  ForecastPerformanceResponse,
  InsightsResponse,
  RecommendationsResponse,
} from "@/types/analytics";

import { useApi } from "@/hooks/useApi";

export function useAdvancedPatterns(): ReturnType<
  typeof useApi<AdvancedPatternsResponse>
> {
  const { refreshKey } = useApp();

  return useApi<AdvancedPatternsResponse>(
    (signal) => api.analytics.advancedPatterns(signal),
    [refreshKey],
  );
}

export function useComparison(): ReturnType<typeof useApi<ComparisonResponse>> {
  const { refreshKey } = useApp();

  return useApi<ComparisonResponse>(
    (signal) => api.analytics.comparison(signal),
    [refreshKey],
  );
}

export function useInsights(): ReturnType<typeof useApi<InsightsResponse>> {
  const { refreshKey } = useApp();

  return useApi<InsightsResponse>(
    (signal) => api.analytics.insights(signal),
    [refreshKey],
  );
}

export function useRecommendations(): ReturnType<
  typeof useApi<RecommendationsResponse>
> {
  const { refreshKey } = useApp();

  return useApi<RecommendationsResponse>(
    (signal) => api.analytics.recommendations(signal),
    [refreshKey],
  );
}

export function useForecastPerformance(
  hours: number,
): ReturnType<typeof useApi<ForecastPerformanceResponse>> {
  const { refreshKey } = useApp();

  return useApi<ForecastPerformanceResponse>(
    (signal) => api.analytics.forecastPerformance(hours, signal),
    [hours, refreshKey],
  );
}

export function useAnomalyInsights(): ReturnType<
  typeof useApi<AnomalyInsightsResponse>
> {
  const { refreshKey } = useApp();

  return useApi<AnomalyInsightsResponse>(
    (signal) => api.analytics.anomalyInsights(signal),
    [refreshKey],
  );
}
