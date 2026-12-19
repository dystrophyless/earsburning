import { createReadStream } from 'node:fs';
import { createInterface } from 'node:readline';
import { pipeline } from 'node:stream/promises';
import { createGunzip } from 'node:zlib';

export const DB_CPU_SATURATION_PCT = 90;
export const PGBOUNCER_WAIT_SATURATION_US = 100_000;

const ERROR_THRESHOLD_PCT = 5;
const PROTOCOL_P95_THRESHOLD_MS = 2_000;
const VITAL_THRESHOLDS_MS = { lcp: 4_000, fcp: 3_000, inp: 500 };
const VITAL_METRICS = new Map(
  Object.keys(VITAL_THRESHOLDS_MS).map((name) => [`browser_web_vital_${name}`, name]),
);

function timestamp(value) {
  if (typeof value === 'string') {
    const milliseconds = Date.parse(value);
    const subMilliseconds = /\.\d{3}(\d+)(?:Z|[+-]\d{2}:\d{2})$/.exec(value);
    return milliseconds + (subMilliseconds ? Number(`0.${subMilliseconds[1]}`) : 0);
  }
  if (value instanceof Date) return value.getTime();
  return Number.isFinite(value) ? value : NaN;
}

function percentile(sorted, percent) {
  if (!sorted.length) return null;
  // Inclusive rank matches k6's interpolation over the full sample range.
  const scaledRank = (sorted.length - 1) * percent;
  const lower = Math.floor(scaledRank / 100);
  const upper = Math.ceil(scaledRank / 100);
  return sorted[lower] + (sorted[upper] - sorted[lower]) * (scaledRank % 100) / 100;
}

function totals() {
  return {
    durations: [], lcp: [], fcp: [], inp: [], dropped: 0, starts: 0,
    errors: { count: 0, total: 0 }, sessions: { count: 0, total: 0 }, journeys: { count: 0, total: 0 },
  };
}

function recordRate(rate, value) {
  rate.count += Number(value !== 0);
  rate.total++;
}

function percent({ count, total }) {
  return total ? (count / total) * 100 : null;
}

async function readShard(file, inHold, feedUrl) {
  const shard = totals();
  let hasPoints = false;
  await pipeline(createReadStream(file), createGunzip(), async (input) => {
    const lines = createInterface({ input, crlfDelay: Infinity });
    for await (const line of lines) {
      if (!line.trim()) continue;
      const record = JSON.parse(line);
      if (!record || typeof record.metric !== 'string' || !['Point', 'Metric'].includes(record.type)) {
        throw new SyntaxError('Invalid k6 JSON record');
      }
      const { type, metric, data } = record;
      if (type !== 'Point') continue;
      const time = timestamp(data?.time);
      if (!Number.isFinite(time) || !Number.isFinite(data?.value)) {
        throw new SyntaxError('Invalid k6 metric point');
      }
      const { value, tags } = data;
      hasPoints = true;

      const vital = VITAL_METRICS.get(metric);
      if (vital && tags?.url === feedUrl) shard[vital].push(value);
      if (metric === 'browser_journey_errors') recordRate(shard.journeys, value);
      if (tags?.scenario !== 'protocol') continue;

      // k6 emits iteration_duration at completion. Recover the start timestamp,
      // including for hold arrivals that complete during ramp-down or graceful stop.
      if (metric === 'iteration_duration' && inHold(time - value)) shard.starts++;
      if (!inHold(time)) continue;
      switch (metric) {
        case 'http_req_duration': shard.durations.push(value); break;
        case 'http_req_failed': recordRate(shard.errors, value); break;
        case 'dropped_iterations': shard.dropped += value; break;
        case 'session_errors': recordRate(shard.sessions, value); break;
      }
    }
  });
  return hasPoints ? shard : null;
}

// `files` contains one gzip NDJSON path per shard. `window.plannedStarts` is
// the planned hold arrivals across all protocol shards. If supplied,
// `window.expectedShards` includes both the browser and protocol shards.
export async function summarizeK6(files, window, origin) {
  const holdStart = timestamp(window.holdStart);
  const holdEnd = timestamp(window.holdEnd);
  if (!Number.isFinite(holdStart) || !Number.isFinite(holdEnd) || holdStart >= holdEnd) {
    throw new RangeError('Invalid k6 hold window');
  }
  const inHold = (time) => time >= holdStart && time < holdEnd;
  const holdSeconds = (holdEnd - holdStart) / 1000;
  const feedUrl = `${origin.replace(/\/$/, '')}/feed`;
  const aggregate = totals();
  let complete = 0;
  for (const file of new Set(files)) {
    let shard;
    try {
      shard = await readShard(file, inHold, feedUrl);
    } catch (error) {
      if (!(error instanceof SyntaxError) && !['ENOENT', 'Z_BUF_ERROR', 'Z_DATA_ERROR'].includes(error.code)) {
        throw error;
      }
      continue;
    }
    if (!shard) continue;
    complete++;
    for (const name of ['durations', 'lcp', 'fcp', 'inp']) {
      for (const value of shard[name]) aggregate[name].push(value);
    }
    for (const name of ['errors', 'sessions', 'journeys']) {
      aggregate[name].count += shard[name].count;
      aggregate[name].total += shard[name].total;
    }
    aggregate.dropped += shard.dropped;
    aggregate.starts += shard.starts;
  }

  const { durations, errors, sessions, journeys, dropped, starts } = aggregate;
  durations.sort((a, b) => a - b);
  const vitals = Object.fromEntries(Object.keys(VITAL_THRESHOLDS_MS).map((name) => {
    const samples = aggregate[name].sort((a, b) => a - b);
    return [name, { p95: percentile(samples, 95), n: samples.length }];
  }));
  const { plannedStarts, expectedShards = files.length } = window;
  return {
    protocol: {
      samples: durations.length, rps: durations.length / holdSeconds,
      p50: percentile(durations, 50), p95: percentile(durations, 95), p99: percentile(durations, 99),
      errorPct: percent(errors), dropped, sessionErrorPct: percent(sessions),
      coverage: Number.isFinite(plannedStarts) && plannedStarts > 0 ? starts / plannedStarts : null,
    },
    vitals,
    journeyErrorPct: percent(journeys),
    shardsComplete: complete > 0 && complete === files.length && complete === expectedShards,
  };
}

export function classify({ protocol, vitals, journeyErrorPct }) {
  const breach = protocol.errorPct >= ERROR_THRESHOLD_PCT || protocol.p95 >= PROTOCOL_P95_THRESHOLD_MS ||
    protocol.dropped > 0 || protocol.sessionErrorPct >= ERROR_THRESHOLD_PCT ||
    journeyErrorPct >= ERROR_THRESHOLD_PCT || Object.entries(VITAL_THRESHOLDS_MS).some(([name, threshold]) =>
      vitals[name]?.n > 0 && vitals[name].p95 >= threshold);
  return breach ? 'breach' : 'ok';
}

export function saturated(infra, appMaxTasks) {
  return infra?.dbCpuPeak >= DB_CPU_SATURATION_PCT ||
    (Number.isFinite(appMaxTasks) && appMaxTasks > 0 && infra?.ecsTasksPeak >= appMaxTasks) ||
    infra?.pgbouncerWaitUsPeak > PGBOUNCER_WAIT_SATURATION_US;
}

// Results are supplied in tier order. The runner may persist the saturation
// flag, or provide the collected infrastructure metrics and task ceiling.
export function tuningTarget(results) {
  return results.find((result) => result.status === 'breach' || result.saturated === true ||
    saturated(result.infra, result.configSnapshot?.appMaxTasks))?.tier ?? null;
}
