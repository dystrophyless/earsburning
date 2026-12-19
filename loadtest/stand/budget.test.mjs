import assert from 'node:assert/strict';
import {
  existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { plan } from '../lib/plan.js';
import {
  estimateAttempt, fixedReservation, initLedger, notRunReason, readLedger, reserveWithinCap, settle,
} from './budget.mjs';

const readJson = (url) => JSON.parse(readFileSync(new URL(url, import.meta.url), 'utf8'));
const catalog = readJson('../../infra/loadtest/pricing.json');
const pricing = { ...catalog, verifiedAt: '2026-12-19' };
const tiers = readJson('../tiers.json');
const stand = {
  lifetimeHours: 8,
  finalCleanupHours: 24,
  appMaxTasks: 6,
  generatorMaxTasks: 16,
  azCount: 2,
  endpointCount: 8,
  dbInstanceClass: 'db.t4g.micro',
  sizes: {
    appTaskCpu: 256, appTaskMemory: 1024, oneoffCpu: 512, oneoffMemory: 1024,
    protocolCpu: 4096, protocolMemory: 8192, browserCpu: 2048, browserMemory: 8192,
  },
};
const start = '2026-12-19T12:00:00Z';
const value = (key) => pricing[key].value;
const appTaskHour = 0.25 * value('fargateOnDemandVcpuHour') +
  value('fargateOnDemandGbHour') + value('containerInsightsTaskHour');
const allowances = value('postFinalAllowanceUsd') + value('teardownAllowanceUsd');

function near(actual, expected) {
  assert.ok(Math.abs(actual - expected) < 1e-10, `expected ${expected}, got ${actual}`);
}

function ledgerPath(t) {
  const dir = mkdtempSync(join(tmpdir(), 'stand-budget-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return join(dir, 'ledger.json');
}

function entry(id, estimateUsd) {
  return { id, estimateUsd, kind: 'tier', tier: '1K', config: 'before', attempt: 1, startedAt: start };
}

test('fixed reservation scales with maximum app task-hours across both stand inputs', () => {
  for (const lifetimeHours of [1, 8, 24]) {
    const fewer = fixedReservation({ ...stand, lifetimeHours, appMaxTasks: 2 }, pricing);
    const more = fixedReservation({ ...stand, lifetimeHours, appMaxTasks: 12 }, pricing);
    near(more - fewer, 10 * lifetimeHours * appTaskHour);
  }
});

test('missed teardown covers maximum app capacity through expiry and storage through backup cleanup', () => {
  const maximum = { ...stand, lifetimeHours: 24, finalCleanupHours: 48, appMaxTasks: 60 };
  const beforeExpiry = 24 * (60 * appTaskHour + 16 * value('endpointAzHour') +
    pricing.rdsClassHour['db.t4g.micro'].value + value('dnsFirewallHour') +
    value('albHour') + 2 * value('albLcuHour'));
  const monthlyRetainedStorage = 20 * value('rdsGp3GbMonth') + 25 * value('s3GbMonth') +
    25 * value('ecrGbMonth') + 10 * value('logsStorageGbMonth') + value('secretMonth');
  const storageAfterExpiry = (48 + 12) * monthlyRetainedStorage / (28 * 24);
  const retainedBudget = (48 + 12) / 24 * value('budgetDay');
  near(fixedReservation(maximum, pricing), beforeExpiry + storageAfterExpiry + retainedBudget + allowances);
});

test('initialization refuses above the cap, creates a private ledger, and preserves existing entries', (t) => {
  const path = ledgerPath(t);
  assert.throws(() => initLedger(path, { ...stand, lifetimeHours: 24, appMaxTasks: 60 }, pricing),
    /Fixed reservation exceeds/);
  assert.equal(existsSync(path), false);
  assert.deepEqual(initLedger(path, stand, pricing), { stand, entries: [] });
  reserveWithinCap(path, pricing, entry('existing', 1));
  assert.throws(() => initLedger(path, stand, pricing), /already exists/);
  assert.equal(readLedger(path).entries[0].id, 'existing');
  if (process.platform !== 'win32') assert.equal(statSync(path).mode & 0o777, 0o600);
  assert.deepEqual(readdirSync(dirname(path)), ['ledger.json']);
});

test('exactly $60 is written before returning and $60.01 leaves the file byte-for-byte unchanged', (t) => {
  const path = ledgerPath(t);
  initLedger(path, stand, pricing);
  const fixed = fixedReservation(stand, pricing);
  const before = readFileSync(path, 'utf8');
  const refused = reserveWithinCap(path, pricing, entry('over-cap', 60.01 - fixed));
  assert.equal(refused.allowed, false);
  assert.equal(readFileSync(path, 'utf8'), before);
  assert.deepEqual(reserveWithinCap(path, pricing, entry('fits', 60 - fixed)),
    { allowed: true, reservedUsd: 60, remainingUsd: 0 });
  assert.deepEqual(readLedger(path).entries, [{ ...entry('fits', 60 - fixed), status: 'reserved' }]);
  assert.equal(reserveWithinCap(path, pricing, entry('extra', 0.001)).allowed, false);
  assert.equal(readLedger(path).entries.length, 1);
});

test('subcent attempts are rounded once after summing spend', (t) => {
  const path = ledgerPath(t);
  const ledger = initLedger(path, stand, pricing);
  ledger.entries = Array.from({ length: 100 }, (_, index) => ({
    ...entry(`prior-${index}`, 0.003), status: 'reserved',
  }));
  writeFileSync(path, JSON.stringify(ledger));
  const fixed = fixedReservation(stand, pricing);
  assert.deepEqual(reserveWithinCap(path, pricing, entry('fits', 60 - fixed - 0.3)),
    { allowed: true, reservedUsd: 60, remainingUsd: 0 });
});

test('each one-off estimate includes startup, kill-after, monitoring, and logs for every task', () => {
  const taskHour = 0.5 * value('fargateOnDemandVcpuHour') + value('fargateOnDemandGbHour') +
    value('containerInsightsTaskHour') + pricing.usage.oneoffLogGbPerTaskHour.value * value('logsIngestGb');
  for (const kind of ['migrate', 'seed', 'indexes', 'inventory']) {
    const estimate = estimateAttempt(kind, { tasks: 2, maxSeconds: 120 }, stand, pricing);
    assert.ok(estimate > 0);
    near(estimate, 2 * taskHour * (120 + 30 + value('startupSeconds')) / 3600);
  }
});

test('a tier has protocol and browser task costs, includes launch overhead, and omits app capacity', () => {
  const params = { plan: plan(tiers, { TIER: '25K' }), shards: 3, startDelaySeconds: 180, maxSeconds: 330 };
  const estimate = estimateAttempt('tier', params, stand, pricing);
  assert.equal(estimateAttempt('tier', params, { ...stand, appMaxTasks: 60 }, pricing), estimate);
  const protocolHour = 4 * value('fargateSpotVcpuHour') + 8 * value('fargateSpotGbHour');
  const browserHour = 2 * value('fargateSpotVcpuHour') + 8 * value('fargateSpotGbHour');
  const monitoringHour = 4 * value('containerInsightsTaskHour');
  const compute = (3 * protocolHour + browserHour + monitoringHour) *
    (180 + 330 + 30 + value('startupSeconds')) / 3600;
  const requests = Math.ceil(params.plan.arrival * params.plan.duration) * params.plan.maxRequests + 3;
  const browserRequests = 2 * (330 + 30) * pricing.usage.browserRequestsPerVuSecond.value + 1;
  const trafficGb = (requests * pricing.usage.protocolBytesPerRequest.value +
    browserRequests * pricing.usage.browserBytesPerRequest.value) / 1e9;
  const logGb = (requests + browserRequests) * pricing.usage.tierLogBytesPerRequest.value / 1e9;
  const trafficCost = trafficGb * value('albLcuHour') + logGb * value('logsIngestGb') +
    (requests + browserRequests) * (value('dnsFirewallQuery') + value('xrayPerTraceRecorded'));
  const apiCost = pricing.usage.metricQueriesPerTier.value * value('getMetricDataPerMetric') +
    pricing.usage.widgetImagesPerTier.value * value('getMetricWidgetImagePerRequest') +
    pricing.usage.xrayReadsPerTier.value * value('xrayPerTraceScannedOrRetrieved');
  near(estimate, compute + trafficCost + apiCost);
});

test('crashed and open reservations count, and a measured zero replaces an estimate', (t) => {
  const path = ledgerPath(t);
  initLedger(path, stand, pricing);
  const fixed = fixedReservation(stand, pricing);
  reserveWithinCap(path, pricing, entry('first', 60 - fixed));
  assert.equal(reserveWithinCap(path, pricing, entry('second', 0.01)).allowed, false);
  settle(path, 'first', { status: 'crashed' });
  assert.equal(reserveWithinCap(path, pricing, entry('second', 0.01)).allowed, false);
  const [first] = readLedger(path).entries;
  assert.equal(first.status, 'crashed');
  assert.ok(Number.isFinite(Date.parse(first.endedAt)));
  settle(path, 'first', { status: 'crashed', measuredUsd: 0 });
  assert.equal(reserveWithinCap(path, pricing, entry('second', 60 - fixed)).allowed, true);
  assert.equal(notRunReason('1K'), 'Not run: budget cap reached after 1K');
});

test('bad numbers, missing estimates, and unverified pricing fail before changing the ledger', (t) => {
  const path = ledgerPath(t);
  const unverified = { ...pricing, verifiedAt: null };
  assert.throws(() => initLedger(path, stand, unverified), /^Error: Verify pricing\.json first$/);
  assert.throws(() => estimateAttempt('migrate', { tasks: 1, maxSeconds: 120 }, stand, unverified),
    /Verify pricing\.json first/);
  assert.throws(() => fixedReservation({ ...stand, appMaxTasks: -1 }, pricing), TypeError);
  assert.throws(() => fixedReservation({ ...stand, dbInstanceClass: 'db.unknown' }, pricing), TypeError);
  initLedger(path, stand, pricing);
  reserveWithinCap(path, pricing, entry('prior', 1));
  const before = readFileSync(path, 'utf8');
  for (const bad of [-1, undefined, null, '1', NaN, Infinity]) {
    assert.throws(() => reserveWithinCap(path, pricing, entry('new', bad)), TypeError);
    assert.throws(() => estimateAttempt('migrate', { tasks: 1, maxSeconds: bad }, stand, pricing), TypeError);
  }
  assert.throws(() => reserveWithinCap(path, unverified, entry('new', 1)), /Verify pricing\.json first/);
  assert.throws(() => settle(path, 'prior', { status: 'done', measuredUsd: -1 }), TypeError);
  assert.throws(() => reserveWithinCap(path, pricing, entry('new', 1), 61), TypeError);
  assert.throws(() => reserveWithinCap(path, pricing, entry('prior', 1)), /already exists/);
  assert.equal(readFileSync(path, 'utf8'), before);
  const ledger = readLedger(path);
  for (const bad of [-1, undefined, null, '1']) {
    ledger.entries[0].estimateUsd = bad;
    writeFileSync(path, JSON.stringify(ledger));
    assert.throws(() => reserveWithinCap(path, pricing, entry('new', 1)), TypeError);
  }
});

test('a concurrent writer cannot replace a ledger while the write lock is held', (t) => {
  const path = ledgerPath(t);
  initLedger(path, stand, pricing);
  const before = readFileSync(path, 'utf8');
  writeFileSync(`${path}.lock`, '');
  assert.throws(() => reserveWithinCap(path, pricing, entry('new', 1)), { code: 'EEXIST' });
  assert.equal(readFileSync(path, 'utf8'), before);
});
