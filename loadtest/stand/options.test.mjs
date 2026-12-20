import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { entryOptions, preflightFlags } from '../lib/options.js';
import { plan } from '../lib/plan.js';

const config = JSON.parse(readFileSync(new URL('../tiers.json', import.meta.url), 'utf8'));
const origin = 'https://internal-eb-123.eu-central-1.elb.amazonaws.com';
const summaryTrendStats = ['avg', 'med', 'p(95)', 'p(99)', 'max', 'count'];
const protocolMetrics = [
  'http_req_failed{scenario:protocol}', 'http_req_duration{scenario:protocol}',
  'dropped_iterations', 'session_errors',
];
const browserMetrics = [
  'browser_journey_errors', `browser_web_vital_lcp{url:${origin}/feed}`,
  `browser_web_vital_fcp{url:${origin}/feed}`, `browser_web_vital_inp{url:${origin}/feed}`,
];

test('protocol entry uses its shard and only protocol thresholds', () => {
  const load = plan(config, { ROLE: 'protocol', SHARD: '2/3', BASE_URL: origin, TLS_INSECURE: '1' });
  const options = entryOptions(load, origin, summaryTrendStats);
  assert.deepEqual(Object.keys(options.scenarios), ['protocol']);
  assert.deepEqual(Object.keys(options.thresholds), protocolMetrics);
  assert.equal(options.insecureSkipTLSVerify, true);
  assert.deepEqual(options.summaryTrendStats, summaryTrendStats);
  assert.deepEqual(options.scenarios.protocol, {
    exec: 'protocol', executor: 'ramping-arrival-rate', startRate: 0, timeUnit: '1m',
    preAllocatedVUs: 42, maxVUs: 42,
    stages: [{ target: 33, duration: '120s' }, { target: 33, duration: '300s' }, { target: 0, duration: '30s' }],
    gracefulStop: '100s', tags: { shard: '2' },
  });
  assert.deepEqual(preflightFlags(load.role), { protocol: true, browser: false });
});

test('browser entry uses only the Chromium scenario and browser thresholds', () => {
  const load = plan(config, { ROLE: 'browser', TIER: '25K' });
  const options = entryOptions(load, origin, summaryTrendStats);
  assert.deepEqual(options.scenarios, {
    browser: {
      exec: 'journey', executor: 'constant-vus', vus: 2, duration: '210s', gracefulStop: '45s',
      options: { browser: { type: 'chromium' } },
    },
  });
  assert.deepEqual(Object.keys(options.thresholds), browserMetrics);
  assert.equal(options.insecureSkipTLSVerify, false);
  assert.deepEqual(preflightFlags(load.role), { protocol: false, browser: true });
});

test('hybrid entry runs both scenarios and preflights both fixture types', () => {
  const load = plan(config, {});
  const options = entryOptions(load, origin, summaryTrendStats);
  assert.deepEqual(Object.keys(options.scenarios), ['protocol', 'browser']);
  assert.deepEqual(Object.keys(options.thresholds), [...protocolMetrics, ...browserMetrics]);
  assert.deepEqual(preflightFlags(load.role), { protocol: true, browser: true });
});

test('EARLY_ABORT only changes abort behavior on the protocol failure threshold', () => {
  for (const [env, abortOnFail] of [[{}, true], [{ EARLY_ABORT: '0' }, false], [{ EARLY_ABORT: '1' }, true]]) {
    const options = entryOptions(plan(config, env), origin, summaryTrendStats);
    assert.deepEqual(options.thresholds[protocolMetrics[0]], [
      { threshold: 'rate<0.05', abortOnFail, delayAbortEval: '15s' },
    ]);
  }
});
