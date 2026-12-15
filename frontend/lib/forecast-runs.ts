/**
 * Stored forecast history is a log of every prediction run ever generated.
 * Runs routinely overlap in forecast timestamps, so treating the raw history
 * as one series double-counts the same hours and mixes model versions.
 *
 * Every point persisted by one POST /api/forecast call shares its `created_at`
 * value, which makes that timestamp the run identifier used here.
 */

import type { ForecastRecord } from "@/types/forecast";

/**
 * Return the points from the most recent stored run, ordered oldest → newest.
 * Returns an empty array when no history has been persisted yet.
 */
export function latestForecastRun(records: readonly ForecastRecord[]): ForecastRecord[] {
  if (records.length === 0) return [];

  const latestCreatedAt = records.reduce(
    (newest, record) => (record.created_at > newest ? record.created_at : newest),
    records[0].created_at,
  );

  return records
    .filter((record) => record.created_at === latestCreatedAt)
    .sort((a, b) => a.forecast_timestamp.localeCompare(b.forecast_timestamp));
}
