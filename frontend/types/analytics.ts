/** Analytics endpoints: overview and consumption patterns. */

import type { EnergyAggregatePoint } from "@/types/energy";

export interface EnergyOverview {
  start_timestamp: string | null;
  end_timestamp: string | null;
  total_observations: number;
  total_consumption_kwh: number;
  average_consumption_kwh: number;
  peak_consumption_kwh: number;
}

export interface ForecastOverview {
  total_predictions: number;
  models: string[];
  latest_forecast_timestamp: string | null;
  latest_generated_at: string | null;
}

export interface AnomalyOverview {
  total_observations: number;
  total_anomalies: number;
  anomaly_percentage: number;
  latest_detected_at: string | null;
}

export interface AnalyticsOverviewResponse {
  energy: EnergyOverview;
  forecast: ForecastOverview;
  anomaly: AnomalyOverview;
  hourly_trend: EnergyAggregatePoint[];
  daily_trend: EnergyAggregatePoint[];
}

export interface HourlyPatternPoint {
  hour: number;
  average_consumption_kwh: number;
  observation_count: number;
}

export interface WeekdayPatternPoint {
  day_of_week: number;
  day_name: string;
  average_consumption_kwh: number;
  observation_count: number;
}

export interface MonthlyPatternPoint {
  month: number;
  month_name: string;
  average_consumption_kwh: number;
  observation_count: number;
}

export interface ConsumptionPatternsResponse {
  hourly: HourlyPatternPoint[];
  weekday: WeekdayPatternPoint[];
  monthly: MonthlyPatternPoint[];
}

/* ------------------------------------------------------------------ */
/* Phase 7 advanced analytics                                          */
/* ------------------------------------------------------------------ */

export type ChangeDirection = "increase" | "decrease" | "unchanged" | "unavailable";
export type TrendDirection = "increase" | "decrease" | "stable" | "unavailable";
export type InsightSeverity = "info" | "positive" | "warning" | "critical";
export type InsightCategory =
  | "comparison"
  | "trend"
  | "peak"
  | "low"
  | "pattern"
  | "anomaly"
  | "forecast";
export type RecommendationPriority = "high" | "medium" | "low";
export type RecommendationCategory =
  | "peak"
  | "high_usage"
  | "anomaly"
  | "forecast"
  | "pattern"
  | "monitoring";

export interface AnalyticsWindow {
  start_timestamp: string | null;
  end_timestamp: string | null;
  complete_days: number;
  evaluated_hours: number;
}

export interface DailyConsumptionPoint {
  date: string;
  consumption_kwh: number;
  deviation_from_mean_percent: number | null;
  z_score: number | null;
}

export interface WeeklyConsumptionPoint {
  week_start: string;
  week_end: string;
  consumption_kwh: number;
  average_daily_kwh: number;
  days_count: number;
}

export interface MonthlyConsumptionPoint {
  month_start: string;
  consumption_kwh: number;
  average_daily_kwh: number;
  days_count: number;
}

export interface HourProfilePoint {
  hour: number;
  average_consumption_kwh: number;
  share_percent: number;
  sample_count: number;
}

export interface WeekdayProfilePoint {
  day_of_week: number;
  day_name: string;
  average_daily_kwh: number;
  sample_count: number;
  difference_from_overall_percent: number | null;
}

export interface CalendarMonthProfilePoint {
  month: number;
  month_name: string;
  average_daily_kwh: number;
  sample_days: number;
  difference_from_overall_percent: number | null;
}

export interface DailyPeriodPoint {
  period_start: string;
  consumption_kwh: number;
  deviation_from_mean_percent: number | null;
  z_score: number | null;
}

export interface UnusualIncreasePoint {
  date: string;
  previous_date: string;
  consumption_kwh: number;
  previous_consumption_kwh: number;
  change_kwh: number;
  change_percent: number | null;
  z_score: number;
}

export interface WeekdayConsistencyPoint {
  day_of_week: number;
  day_name: string;
  average_daily_kwh: number;
  occurrences: number;
  above_average_share_percent: number;
  difference_from_overall_percent: number | null;
}

export interface TrendSummary {
  slope_kwh_per_day: number | null;
  change_percent: number | null;
  direction: TrendDirection;
  sample_days: number;
}

export interface PatternSummary {
  average_daily_kwh: number;
  median_daily_kwh: number;
  std_daily_kwh: number;
  coefficient_of_variation_percent: number | null;
  minimum_daily: DailyPeriodPoint | null;
  maximum_daily: DailyPeriodPoint | null;
  average_hourly_kwh: number | null;
  peak_hour: HourProfilePoint | null;
  low_hour: HourProfilePoint | null;
  weekday_average_kwh: number | null;
  weekend_average_kwh: number | null;
  weekend_vs_weekday_percent: number | null;
  trend_last_30_days: TrendSummary;
  trend_all_days: TrendSummary;
}

export interface SeasonalSummary {
  highest_month: CalendarMonthProfilePoint | null;
  lowest_month: CalendarMonthProfilePoint | null;
  spread_percent: number | null;
}

export interface AdvancedPatternsResponse {
  generated_at: string;
  window: AnalyticsWindow;
  summary: PatternSummary;
  daily: DailyConsumptionPoint[];
  weekly: WeeklyConsumptionPoint[];
  monthly: MonthlyConsumptionPoint[];
  hourly_profile: HourProfilePoint[];
  weekday_profile: WeekdayProfilePoint[];
  calendar_month_profile: CalendarMonthProfilePoint[];
  peak_periods: DailyPeriodPoint[];
  low_periods: DailyPeriodPoint[];
  unusual_increases: UnusualIncreasePoint[];
  weekday_consistency: WeekdayConsistencyPoint[];
  seasonal: SeasonalSummary;
  notes: string[];
}

export interface PeriodComparison {
  available: boolean;
  current_period_start: string | null;
  current_period_end: string | null;
  previous_period_start: string | null;
  previous_period_end: string | null;
  current_kwh: number | null;
  previous_kwh: number | null;
  change_kwh: number | null;
  change_percent: number | null;
  direction: ChangeDirection;
  reason: string | null;
}

export interface HistoricalAverageComparison {
  available: boolean;
  current_period_start: string | null;
  current_period_end: string | null;
  current_kwh: number | null;
  historical_average_kwh: number | null;
  historical_median_kwh: number | null;
  difference_kwh: number | null;
  change_percent: number | null;
  direction: ChangeDirection;
  sample_days: number;
  reason: string | null;
}

export interface ActualVsPredictedComparison {
  available: boolean;
  actual_kwh: number | null;
  predicted_kwh: number | null;
  difference_kwh: number | null;
  change_percent: number | null;
  direction: ChangeDirection;
  sample_hours: number;
  window_start: string | null;
  window_end: string | null;
  model_name: string | null;
  model_version: string | null;
  reason: string | null;
}

export interface ComparisonResponse {
  generated_at: string;
  day: PeriodComparison;
  week: PeriodComparison;
  month: PeriodComparison;
  historical_average: HistoricalAverageComparison;
  actual_vs_predicted: ActualVsPredictedComparison;
  notes: string[];
}

export interface InsightEvidence {
  label: string;
  value: string;
}

export interface InsightItem {
  id: string;
  category: InsightCategory;
  severity: InsightSeverity;
  title: string;
  description: string;
  evidence: InsightEvidence[];
  period: string;
  metric_value: number | null;
}

export interface InsightsResponse {
  generated_at: string;
  window: AnalyticsWindow;
  insights: InsightItem[];
  notes: string[];
}

export interface RecommendationItem {
  id: string;
  category: RecommendationCategory;
  priority: RecommendationPriority;
  title: string;
  description: string;
  reason: string;
  evidence: InsightEvidence[];
  supporting_data: Record<string, number | string | null>;
}

export interface RecommendationsResponse {
  generated_at: string;
  recommendations: RecommendationItem[];
  notes: string[];
}

export interface AnomalyDayFrequencyPoint {
  date: string;
  anomalies: number;
  scored: number;
  rate_percent: number;
}

export interface AnomalyHourFrequencyPoint {
  hour: number;
  anomalies: number;
  scored: number;
  rate_percent: number;
}

export interface AnomalyWeekdayFrequencyPoint {
  day_of_week: number;
  day_name: string;
  anomalies: number;
  scored: number;
  rate_percent: number;
}

export interface AnomalyMonthFrequencyPoint {
  month: string;
  anomalies: number;
  scored: number;
  rate_percent: number;
}

export interface AnomalyDetailPoint {
  observation_timestamp: string;
  energy_consumption_kwh: number;
  anomaly_score: number;
  severity: string;
  deviation_from_baseline_percent: number | null;
}

export interface AnomalyDeviationSummary {
  baseline_average_kwh: number | null;
  mean_anomaly_kwh: number | null;
  mean_normal_kwh: number | null;
  deviation_from_baseline_kwh: number | null;
  deviation_from_baseline_percent: number | null;
  scored_difference_percent: number | null;
  sample_anomalies: number;
  sample_normal: number;
}

export interface AnomalyHistoricalComparison {
  recent_days: number;
  current_window_start: string | null;
  current_window_end: string | null;
  previous_window_start: string | null;
  previous_window_end: string | null;
  current_anomalies: number;
  previous_anomalies: number;
  change_percent: number | null;
  direction: ChangeDirection;
}

export interface AnomalyInsightsResponse {
  generated_at: string;
  detection_method: string | null;
  model_name: string | null;
  model_version: string | null;
  model_type: string | null;
  records_total: number;
  unique_observations: number;
  duplicate_records: number;
  total_anomalies: number;
  anomaly_rate_percent: number;
  window_start: string | null;
  window_end: string | null;
  severity_counts: Record<string, number>;
  latest_anomaly: AnomalyDetailPoint | null;
  frequency_by_day: AnomalyDayFrequencyPoint[];
  frequency_by_hour: AnomalyHourFrequencyPoint[];
  frequency_by_weekday: AnomalyWeekdayFrequencyPoint[];
  frequency_by_month: AnomalyMonthFrequencyPoint[];
  deviation: AnomalyDeviationSummary;
  historical_comparison: AnomalyHistoricalComparison;
  anomalies: AnomalyDetailPoint[];
  label_status: string;
  notes: string[];
}

export interface ForecastMetricSet {
  n: number;
  mae_kwh: number | null;
  rmse_kwh: number | null;
  mape_percent: number | null;
  r2: number | null;
  bias_kwh: number | null;
  max_absolute_error_kwh: number | null;
  within_10_percent_percent: number | null;
}

export interface ForecastEvaluationWindow {
  window_start: string | null;
  window_end: string | null;
  requested_hours: number;
  evaluated_hours: number;
  skipped_hours: number;
  history_hours_used: number;
}

export interface ForecastSeriesPoint {
  timestamp: string;
  actual_kwh: number;
  predicted_kwh: number;
  error_kwh: number;
  absolute_error_kwh: number;
  percentage_error: number | null;
}

export interface ForecastModelInfo {
  name: string;
  version: string;
  model_type: string;
  feature_count: number;
  saved_test_metrics: Record<string, number | string>;
}

export interface PersistedForecastEvaluation {
  available: boolean;
  total_records: number;
  evaluated_records: number;
  horizons: number[];
  latest_generated_at: string | null;
  metrics: ForecastMetricSet;
  reason: string | null;
}

export interface ForecastPerformanceResponse {
  generated_at: string;
  model: ForecastModelInfo;
  method: string;
  evaluation: ForecastEvaluationWindow;
  metrics: ForecastMetricSet;
  actual_total_kwh: number;
  predicted_total_kwh: number;
  difference_percent: number | null;
  series: ForecastSeriesPoint[];
  persisted_forecast: PersistedForecastEvaluation;
  notes: string[];
}
