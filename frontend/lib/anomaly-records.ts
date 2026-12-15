/**
 * Anomaly history stores one row per detection call. Re-running detection on
 * the same minute therefore produces duplicate observations with different
 * `detected_at` values. Counts, tables and charts should describe unique
 * observations, using the newest stored result for each minute.
 */

import type { AnomalyRecord } from "@/types/anomaly";

/**
 * Keep the latest detection for every observation timestamp (newest first).
 * This collapses repeated detection runs without discarding the most recent
 * score, method or severity for the observation.
 */
export function latestDetectionPerObservation(
  records: readonly AnomalyRecord[],
): AnomalyRecord[] {
  const latest = new Map<string, AnomalyRecord>();

  for (const record of records) {
    const current = latest.get(record.observation_timestamp);
    if (!current || record.detected_at > current.detected_at) {
      latest.set(record.observation_timestamp, record);
    }
  }

  return [...latest.values()].sort((a, b) =>
    b.observation_timestamp.localeCompare(a.observation_timestamp),
  );
}

export interface AnomalyObservationStats {
  /** Latest stored result for each unique observation. */
  observations: AnomalyRecord[];
  /** Unique observations whose newest result is flagged. */
  flagged: AnomalyRecord[];
  /** Total stored detection rows (including repeated runs). */
  recordCount: number;
  /** Stored detection rows that are flagged. */
  flaggedRecordCount: number;
  /** Unique flagged observations / unique observations, as a percentage. */
  flaggedPercentage: number;
  /** Most recent flagged observation (by observation timestamp). */
  latestFlagged: AnomalyRecord | null;
}

/** Derive observation-based anomaly statistics from stored detection rows. */
export function summariseAnomalyObservations(
  records: readonly AnomalyRecord[],
): AnomalyObservationStats {
  const observations = latestDetectionPerObservation(records);
  const flagged = observations.filter((record) => record.is_anomaly);

  return {
    observations,
    flagged,
    recordCount: records.length,
    flaggedRecordCount: records.filter((record) => record.is_anomaly).length,
    flaggedPercentage:
      observations.length > 0 ? (flagged.length / observations.length) * 100 : 0,
    latestFlagged:
      flagged.length > 0
        ? flagged.reduce((latest, record) =>
            record.observation_timestamp > latest.observation_timestamp ? record : latest,
          )
        : null,
  };
}
