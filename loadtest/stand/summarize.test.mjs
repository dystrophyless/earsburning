import assert from 'node:assert/strict';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { gzipSync } from 'node:zlib';
import {
  classify, DB_CPU_SATURATION_PCT, PGBOUNCER_WAIT_SATURATION_US, saturated, summarizeK6, tuningTarget,
} from './summarize.mjs';

const origin = 'https://fixture.example';
const holdStart = Date.parse('2026-12-19T10:01:00Z');
const holdEnd = holdStart + 10_000;
const window = { holdStart: new Date(holdStart).toISOString(), holdEnd, plannedStarts: 10 };

function point(metric, milliseconds, value, tags = { scenario: 'protocol' }) {
  return { type: 'Point', metric, data: { time: new Date(holdStart + milliseconds).toISOString(), value, tags } };
}

async function fixtureDir(t) {
  const dir = await mkdtemp(join(tmpdir(), 'eb-k6-'));
  t.after(() => rm(dir, { force: true, recursive: true }));
  return dir;
}

async function shard(dir, name, points) {
  const path = join(dir, `${name}.json.gz`);
  const ndjson = points.map((record) => JSON.stringify(record)).join('\r\n');
  await writeFile(path, gzipSync(ndjson));
  return path;
}

test('40% HTTP 429s across the full hold give complete metrics and a breach', async (t) => {
  const dir = await fixtureDir(t);
  const protocolShards = [[{ type: 'Metric', metric: 'http_req_duration' }], []];
  const throttled = new Set([1, 3, 6, 8]);
  for (let second = 0; second < 10; second++) {
    const time = second * 1000;
    const duration = (second + 1) * 100;
    const status = throttled.has(second) ? 429 : 200;
    const tags = { scenario: 'protocol', status: String(status) };
    protocolShards[second % 2].push(
      point('http_req_duration', time, duration, tags),
      point('http_req_failed', time, Number(status === 429), tags),
      point('session_errors', time, Number(status === 429), tags),
      point('iteration_duration', time + duration, duration, tags),
    );
  }
  const browserTags = { scenario: 'browser', url: `${origin}/feed` };
  const files = await Promise.all([
    ...protocolShards.map((points, i) => shard(dir, `protocol-${i}`, points)),
    shard(dir, 'browser', [
      point('browser_web_vital_lcp', 50, 900, browserTags),
      point('browser_web_vital_lcp', 9950, 1100, browserTags),
      point('browser_web_vital_fcp', 50, 300, browserTags),
      point('browser_web_vital_inp', 9950, 100, browserTags),
      point('browser_journey_errors', 9950, 0, browserTags),
    ]),
  ]);
  const summary = await summarizeK6(files, { ...window, expectedShards: 3 }, origin);
  assert.deepEqual(summary, {
    protocol: { samples: 10, rps: 1, p50: 550, p95: 955, p99: 991, errorPct: 40,
      dropped: 0, sessionErrorPct: 40, coverage: 1 },
    vitals: { lcp: { p95: 1090, n: 2 }, fcp: { p95: 300, n: 1 }, inp: { p95: 100, n: 1 } },
    journeyErrorPct: 0,
    shardsComplete: true,
  });
  assert.equal(classify({ ...summary, exitCode: 0 }), 'breach');
});

test('uses protocol hold completions, counts starts by their own timestamps and interpolates inclusive percentiles', async (t) => {
  const dir = await fixtureDir(t);
  const unrelatedTags = { scenario: 'browser', url: `${origin}/other` };
  const files = [await shard(dir, 'mixed', [
    point('http_req_duration', -1, 1000),
    point('http_req_duration', 0, 40),
    point('http_req_duration', 9999, 20),
    point('http_req_duration', 10000, 1000),
    point('http_req_duration', 100, 1000, unrelatedTags),
    point('http_req_failed', -1, 1),
    point('http_req_failed', 0, 0),
    point('http_req_failed', 10000, 1),
    point('dropped_iterations', 0, 2),
    point('dropped_iterations', 9999, 3),
    point('dropped_iterations', 10000, 999),
    point('dropped_iterations', 0, 999, unrelatedTags),
    point('session_errors', 9999, 1),
    point('session_errors', 10000, 0),
    point('iteration_duration', 1, 2),
    point('iteration_duration', 20, 20),
    point('iteration_duration', 11000, 1001),
    point('iteration_duration', 11000, 1000),
    point('browser_web_vital_lcp', 0, 9999, unrelatedTags),
    point('browser_web_vital_fcp', -50, 200, { url: `${origin}/feed` }),
    point('browser_journey_errors', 10100, 1, unrelatedTags),
  ])];
  const summary = await summarizeK6(files, window, origin);
  assert.deepEqual(summary.protocol, {
    samples: 2, rps: 0.2, p50: 30, p95: 39, p99: 39.8,
    errorPct: 0, dropped: 5, sessionErrorPct: 100, coverage: 0.2,
  });
  assert.deepEqual(summary.vitals, {
    lcp: { p95: null, n: 0 }, fcp: { p95: 200, n: 1 }, inp: { p95: null, n: 0 },
  });
  assert.equal(summary.journeyErrorPct, 100);
});

test('reports no samples without filling in latency, error rates, vitals or coverage', async (t) => {
  const dir = await fixtureDir(t);
  const file = await shard(dir, 'outside-hold', [point('http_req_duration', -1, 30)]);
  const summary = await summarizeK6([file], { ...window, plannedStarts: undefined }, origin);
  assert.deepEqual(summary, {
    protocol: { samples: 0, rps: 0, p50: null, p95: null, p99: null,
      errorPct: null, dropped: 0, sessionErrorPct: null, coverage: null },
    vitals: { lcp: { p95: null, n: 0 }, fcp: { p95: null, n: 0 }, inp: { p95: null, n: 0 } },
    journeyErrorPct: null,
    shardsComplete: true,
  });
  await assert.rejects(summarizeK6([file], { holdStart, holdEnd: holdStart }, origin), /Invalid k6 hold window/);
});

test('flags missing, empty, malformed and truncated shards without including their points', async (t) => {
  const dir = await fixtureDir(t);
  const valid = await shard(dir, 'valid', [point('http_req_duration', 0, 20)]);
  const empty = await shard(dir, 'empty', [{ type: 'Metric', metric: 'http_req_duration' }]);
  const malformed = join(dir, 'malformed.json.gz');
  const truncated = join(dir, 'truncated.json.gz');
  const line = JSON.stringify(point('http_req_duration', 0, 1000));
  await Promise.all([
    writeFile(malformed, gzipSync(`${line}\n{`)),
    writeFile(truncated, gzipSync(line).subarray(0, -8)),
  ]);
  for (const bad of [join(dir, 'missing.json.gz'), empty, malformed, truncated]) {
    const summary = await summarizeK6([valid, bad], window, origin);
    assert.equal(summary.shardsComplete, false, bad);
    assert.equal(summary.protocol.samples, 1, bad);
    assert.equal(summary.protocol.p95, 20, bad);
  }
  assert.equal((await summarizeK6([valid], { ...window, expectedShards: 2 }, origin)).shardsComplete, false);
  assert.equal((await summarizeK6([], window, origin)).shardsComplete, false);
});

test('classifies every rule independently at its boundary and ignores the exit code', () => {
  const passing = {
    protocol: { errorPct: 4.99, p95: 1999, dropped: 0, sessionErrorPct: 4.99 },
    journeyErrorPct: 4.99,
    vitals: { lcp: { n: 1, p95: 3999 }, fcp: { n: 1, p95: 2999 }, inp: { n: 1, p95: 499 } },
    exitCode: 99,
  };
  assert.equal(classify(passing), 'ok');
  for (const [name, threshold] of Object.entries({ errorPct: 5, p95: 2000, dropped: 1, sessionErrorPct: 5 })) {
    assert.equal(classify({ ...passing, protocol: { ...passing.protocol, [name]: threshold } }), 'breach', name);
  }
  assert.equal(classify({ ...passing, journeyErrorPct: 5 }), 'breach');
  for (const [name, p95] of Object.entries({ lcp: 4000, fcp: 3000, inp: 500 })) {
    assert.equal(classify({ ...passing, vitals: { ...passing.vitals, [name]: { n: 1, p95 } } }), 'breach', name);
    assert.equal(classify({ ...passing, vitals: { ...passing.vitals, [name]: { n: 0, p95 } } }), 'ok', name);
  }
});

test('detects each independent saturation boundary', () => {
  assert.equal(DB_CPU_SATURATION_PCT, 90);
  assert.equal(PGBOUNCER_WAIT_SATURATION_US, 100_000);
  const infra = { dbCpuPeak: 89.99, ecsTasksPeak: 4, pgbouncerWaitUsPeak: 100_000 };
  assert.equal(saturated(infra, 5), false);
  assert.equal(saturated({ ...infra, dbCpuPeak: 90 }, 5), true);
  assert.equal(saturated({ ...infra, ecsTasksPeak: 5 }, 5), true);
  assert.equal(saturated({ ...infra, pgbouncerWaitUsPeak: 100_001 }, 5), true);
  assert.equal(saturated({ dbCpuPeak: null, ecsTasksPeak: null, pgbouncerWaitUsPeak: null }, 5), false);
  assert.equal(saturated(undefined, 5), false);
});

test('selects the first breach or saturated tier in input order', () => {
  const passing = { tier: '1K', status: 'ok', infra: { ecsTasksPeak: 2 }, configSnapshot: { appMaxTasks: 5 } };
  const atCeiling = { tier: '5K', status: 'ok', infra: { ecsTasksPeak: 5 }, configSnapshot: { appMaxTasks: 5 } };
  const breach = { tier: '10K', status: 'breach' };
  assert.equal(tuningTarget([passing, atCeiling, breach]), '5K');
  assert.equal(tuningTarget([passing, breach, { tier: '25K', status: 'ok', saturated: true }]), '10K');
  assert.equal(tuningTarget([passing, { tier: '50K', status: 'ok', saturated: true }]), '50K');
  assert.equal(tuningTarget([passing, { tier: '75K', status: 'not_run' }]), null);
  assert.equal(tuningTarget([]), null);
});
