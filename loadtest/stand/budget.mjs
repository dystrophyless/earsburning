import { randomUUID } from 'node:crypto';
import {
  closeSync, existsSync, mkdirSync, openSync, readFileSync, renameSync, rmSync, writeFileSync,
} from 'node:fs';
import { dirname } from 'node:path';

const pricingFile = new URL('../../infra/loadtest/pricing.json', import.meta.url);
const CAP_USD = 60;
const KILL_AFTER_SECONDS = 30;
const BACKUP_CLEANUP_HOURS = 12;
const SECONDS_PER_HOUR = 3600;
const HOURS_PER_MONTH = 28 * 24; // Use the shortest billing month when prorating storage.
const BYTES_PER_GB = 1e9;
const NEW_CONNECTIONS_PER_LCU_HOUR = 25 * SECONDS_PER_HOUR;
const ONEOFF_KINDS = new Set(['migrate', 'seed', 'indexes', 'inventory']);
const SETTLED_STATUSES = new Set(['done', 'breach', 'interrupted', 'crashed', 'failed']);

function amount(value, name) {
  if (!Number.isFinite(value) || value < 0) {
    throw new TypeError(`${name} must be a non-negative finite number`);
  }
  return value;
}

function count(value, name, min = 0) {
  if (!Number.isSafeInteger(value) || value < min) {
    throw new TypeError(`${name} must be an integer of at least ${min}`);
  }
  return value;
}

function verifyPricing(pricing) {
  if (pricing?.verifiedAt == null) throw new Error('Verify pricing.json first');
  if (typeof pricing.verifiedAt !== 'string' || !Number.isFinite(Date.parse(pricing.verifiedAt))) {
    throw new TypeError('verifiedAt must be a date');
  }
  if (pricing.region !== 'eu-central-1' || pricing.currency !== 'USD') {
    throw new TypeError('Pricing must be in USD for eu-central-1');
  }
}

function rate(table, name) {
  return amount(table?.[name]?.value, name);
}

function computeHour(cpu, memory, pricing, market) {
  // ECS task definitions use 1024 CPU units per vCPU and memory in MiB.
  // The stand uses the included 20 GB of Fargate ephemeral storage.
  return count(cpu, 'task CPU units', 1) / 1024 * rate(pricing, `fargate${market}VcpuHour`) +
    count(memory, 'task memory MiB', 1) / 1024 * rate(pricing, `fargate${market}GbHour`);
}

export function fixedReservation(stand, pricing) {
  verifyPricing(pricing);
  const lifetime = amount(stand?.lifetimeHours, 'lifetimeHours');
  const retainedHours = amount(stand?.finalCleanupHours, 'finalCleanupHours') + BACKUP_CLEANUP_HOURS;
  const endpoints = count(stand.endpointCount, 'endpointCount') * count(stand.azCount, 'azCount');
  const appHour = computeHour(stand.sizes?.appTaskCpu, stand.sizes?.appTaskMemory, pricing, 'OnDemand') +
    rate(pricing, 'containerInsightsTaskHour');
  const hourly = rate(pricing.rdsClassHour, stand.dbInstanceClass) + rate(pricing, 'albHour') +
    rate(pricing, 'albLcuAllowancePerHour') * rate(pricing, 'albLcuHour') +
    endpoints * rate(pricing, 'endpointAzHour') + rate(pricing, 'dnsFirewallHour') +
    count(stand.appMaxTasks, 'appMaxTasks') * appHour;
  const retainedMonth = rate(pricing.usage, 'rdsStorageGb') * rate(pricing, 'rdsGp3GbMonth') +
    rate(pricing.usage, 's3StorageGb') * rate(pricing, 's3GbMonth') +
    rate(pricing.usage, 'ecrStorageGb') * rate(pricing, 'ecrGbMonth') +
    rate(pricing.usage, 'logStorageGb') * rate(pricing, 'logsStorageGbMonth') +
    rate(pricing, 'secretMonth');
  const retainedHour = retainedMonth / HOURS_PER_MONTH + rate(pricing, 'budgetDay') / 24;
  return amount(hourly * lifetime + retainedHours * retainedHour +
    rate(pricing, 'postFinalAllowanceUsd') + rate(pricing, 'teardownAllowanceUsd'), 'fixed reservation');
}

function tierTrafficCost(plan, shards, maxSeconds, pricing) {
  const starts = Math.ceil(amount(plan?.arrival, 'plan.arrival') * amount(plan?.duration, 'plan.duration'));
  // Assume peak arrival throughout the run and the most expensive enabled persona.
  // Reserve an extra request per protocol shard for the stand marker.
  const protocolRequests = starts * count(plan?.maxRequests, 'plan.maxRequests') + shards;
  const browserRequests = Math.ceil(count(plan?.browserVus, 'plan.browserVus') *
    (maxSeconds + KILL_AFTER_SECONDS) * rate(pricing.usage, 'browserRequestsPerVuSecond')) + 1;
  const requests = protocolRequests + browserRequests;
  const transferredGb = (protocolRequests * rate(pricing.usage, 'protocolBytesPerRequest') +
    browserRequests * rate(pricing.usage, 'browserBytesPerRequest')) / BYTES_PER_GB;
  // Allow one new connection per request. The stand has no mTLS and fewer than ten listener rules.
  const lcuHours = Math.max(requests / NEW_CONNECTIONS_PER_LCU_HOUR, transferredGb);
  return lcuHours * rate(pricing, 'albLcuHour') +
    requests * rate(pricing.usage, 'tierLogBytesPerRequest') / BYTES_PER_GB * rate(pricing, 'logsIngestGb') +
    requests * (rate(pricing, 'dnsFirewallQuery') + rate(pricing, 'xrayPerTraceRecorded')) +
    rate(pricing.usage, 'metricQueriesPerTier') * rate(pricing, 'getMetricDataPerMetric') +
    rate(pricing.usage, 'widgetImagesPerTier') * rate(pricing, 'getMetricWidgetImagePerRequest') +
    rate(pricing.usage, 'xrayReadsPerTier') * rate(pricing, 'xrayPerTraceScannedOrRetrieved');
}

export function estimateAttempt(kind, params, stand, pricing) {
  verifyPricing(pricing);
  if (kind !== 'tier' && !ONEOFF_KINDS.has(kind)) throw new TypeError(`Unknown attempt kind: ${kind}`);
  const maxSeconds = count(params?.maxSeconds, 'maxSeconds', 1);
  const billedSeconds = maxSeconds + KILL_AFTER_SECONDS + rate(pricing, 'startupSeconds');
  const sizes = stand?.sizes;
  const insightsHour = rate(pricing, 'containerInsightsTaskHour');
  if (ONEOFF_KINDS.has(kind)) {
    const tasks = count(params?.tasks, 'tasks', 1);
    const taskHour = computeHour(sizes?.oneoffCpu, sizes?.oneoffMemory, pricing, 'OnDemand') + insightsHour;
    const logHour = rate(pricing.usage, 'oneoffLogGbPerTaskHour') * rate(pricing, 'logsIngestGb');
    return amount(tasks * (taskHour + logHour) * billedSeconds / SECONDS_PER_HOUR, 'attempt estimate');
  }
  const shards = count(params?.shards, 'shards', 1);
  const billedHours = (billedSeconds + count(params?.startDelaySeconds, 'startDelaySeconds')) / SECONDS_PER_HOUR;
  const protocolHour = computeHour(sizes?.protocolCpu, sizes?.protocolMemory, pricing, 'Spot') + insightsHour;
  const browserHour = computeHour(sizes?.browserCpu, sizes?.browserMemory, pricing, 'Spot') + insightsHour;
  return amount((shards * protocolHour + browserHour) * billedHours +
    tierTrafficCost(params.plan, shards, maxSeconds, pricing), 'attempt estimate');
}

function validateEntry(entry) {
  if (typeof entry?.id !== 'string' || entry.id.trim() === '') throw new TypeError('Entry must have an id');
  if (entry.kind !== 'tier' && !ONEOFF_KINDS.has(entry.kind)) throw new TypeError('Invalid entry kind');
  count(entry.attempt, 'attempt', 1);
  amount(entry.estimateUsd, 'estimateUsd');
  if (typeof entry.startedAt !== 'string' || !Number.isFinite(Date.parse(entry.startedAt))) {
    throw new TypeError('startedAt must be a date');
  }
}

export function readLedger(path) {
  const ledger = JSON.parse(readFileSync(path, 'utf8'));
  if (!ledger?.stand || !Array.isArray(ledger.entries)) throw new TypeError('Invalid budget ledger');
  for (const entry of ledger.entries) {
    validateEntry(entry);
    if (entry.status !== 'reserved' && !SETTLED_STATUSES.has(entry.status)) {
      throw new TypeError('Invalid entry status');
    }
    if (entry.measuredUsd !== undefined) {
      amount(entry.measuredUsd, 'measuredUsd');
      if (entry.status === 'reserved') throw new TypeError('A reserved entry cannot have measured spend');
    }
  }
  return ledger;
}

function updateLedger(path, update) {
  // Serialize read-modify-write across invocations. A stale lock fails closed.
  const lockPath = `${path}.lock`;
  const lock = openSync(lockPath, 'wx', 0o600);
  try {
    return update();
  } finally {
    closeSync(lock);
    rmSync(lockPath);
  }
}

function writeLedger(path, ledger) {
  const temp = `${path}.${randomUUID()}.tmp`;
  try {
    writeFileSync(temp, `${JSON.stringify(ledger, null, 2)}\n`, { mode: 0o600, flag: 'wx', flush: true });
    renameSync(temp, path);
  } finally {
    rmSync(temp, { force: true });
  }
}

function ceilCents(usd) {
  const cents = amount(usd * 100, 'reservation in cents');
  // Ignore binary floating-point noise at an exact cent boundary.
  return Math.ceil(cents - 2 * Number.EPSILON * cents);
}

export function initLedger(path, stand, pricing = JSON.parse(readFileSync(pricingFile, 'utf8'))) {
  if (ceilCents(fixedReservation(stand, pricing)) > CAP_USD * 100) {
    throw new RangeError(`Fixed reservation exceeds the $${CAP_USD} budget cap`);
  }
  mkdirSync(dirname(path), { mode: 0o700, recursive: true });
  return updateLedger(path, () => {
    if (existsSync(path)) throw new Error('Budget ledger already exists');
    const ledger = { stand, entries: [] };
    writeLedger(path, ledger);
    return ledger;
  });
}

export function reserveWithinCap(path, pricing, entry, capUsd = CAP_USD) {
  verifyPricing(pricing);
  validateEntry(entry);
  const cap = amount(capUsd, 'capUsd');
  if (cap > CAP_USD) throw new TypeError(`capUsd must be at most ${CAP_USD}`);
  const capCents = Math.floor(cap * 100 * (1 + Number.EPSILON));
  return updateLedger(path, () => {
    const ledger = readLedger(path);
    if (ledger.entries.some(({ id }) => id === entry.id)) throw new Error('Budget entry id already exists');
    // Keep the rounding error of each addition from accumulating across the ledger.
    let prior = fixedReservation(ledger.stand, pricing);
    let roundingError = 0;
    for (const saved of ledger.entries) {
      const cost = (saved.measuredUsd ?? saved.estimateUsd) - roundingError;
      const total = prior + cost;
      roundingError = (total - prior) - cost;
      prior = total;
    }
    const projectedCents = ceilCents(prior + (entry.estimateUsd - roundingError));
    const allowed = projectedCents <= capCents;
    if (allowed) {
      const { id, kind, tier, config, attempt, estimateUsd, startedAt } = entry;
      ledger.entries.push({ id, kind, tier, config, attempt, estimateUsd, startedAt, status: 'reserved' });
      writeLedger(path, ledger);
    }
    const reservedCents = allowed ? projectedCents : ceilCents(prior);
    return { allowed, reservedUsd: reservedCents / 100, remainingUsd: Math.max(0, capCents - reservedCents) / 100 };
  });
}

export function settle(path, id, { status, measuredUsd } = {}) {
  if (!SETTLED_STATUSES.has(status)) throw new TypeError('Invalid settlement status');
  if (measuredUsd !== undefined) amount(measuredUsd, 'measuredUsd');
  return updateLedger(path, () => {
    const ledger = readLedger(path);
    const entry = ledger.entries.find((saved) => saved.id === id);
    if (!entry) throw new Error('Budget entry id not found');
    entry.status = status;
    entry.endedAt ??= new Date().toISOString();
    if (measuredUsd !== undefined) entry.measuredUsd = measuredUsd;
    writeLedger(path, ledger);
    return entry;
  });
}

export function notRunReason(tier) {
  return `Not run: budget cap reached after ${tier}`;
}
