import { lstat, mkdir, readFile, writeFile } from 'node:fs/promises';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isDeepStrictEqual } from 'node:util';
import { plan } from '../lib/plan.js';
import { notRunReason } from './budget.mjs';
import { tuningTarget } from './summarize.mjs';

const evidenceRoot = fileURLToPath(new URL('../evidence', import.meta.url));
const pngSignature = Buffer.from('89504e470d0a1a0a', 'hex');
const vitalNames = ['lcp', 'fcp', 'inp'];
const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const costFormat = new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD', maximumFractionDigits: 6,
});
const noSamples = 'no samples (0)';
const measured = (value) => Number.isFinite(value) && value >= 0;
const nonempty = (value) => typeof value === 'string' && Boolean(value.trim());
const record = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const settings = (value) => record(value) && Object.keys(value).length > 0;
const tierAnchor = (tier) => `tier-${tier.toLowerCase()}`;

const measuredColumns = [
  'Achieved RPS', 'API p50 / p95 / p99 (ms)', 'LCP / FCP / INP p95 (ms)', 'API errors %',
  'DB CPU % / connections', 'ECS running task count', 'Measured cost',
];

function requireArtifact(tier, field, valid) {
  if (!valid) throw new Error(`Incomplete artifacts for ${tier}: ${field}`);
}

function markdown(value) {
  return String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replace(/[\r\n]+/g, ' ').replace(/[\\|`*[\]]/g, '\\$&');
}

function markdownTable(headers, rows, alignment = headers.map(() => '---')) {
  return [headers, alignment, ...rows].map((row) => `| ${row.join(' | ')} |`).join('\n');
}

function indexes(tier, field, inventory) {
  requireArtifact(tier, field, Array.isArray(inventory?.indexes) &&
    inventory.indexes.every((index) => nonempty(index?.indexname)));
  return new Map(inventory.indexes.map((index) => [index.indexname, index.indexdef]));
}

function verifyResult(result) {
  const { tier, summary, infra, configSnapshot: config } = result;
  const { protocol, vitals } = summary ?? {};
  requireArtifact(tier, 'metrics', summary?.shardsComplete === true
    && [protocol?.rps, protocol?.dropped, protocol?.coverage, protocol?.samples,
      infra?.dbCpuPeak, infra?.dbConnPeak, infra?.ecsTasksPeak].every(measured)
    && ['p50', 'p95', 'p99', 'errorPct'].every((key) =>
      measured(protocol[key]) || (protocol.samples === 0 && protocol[key] === null))
    && vitalNames.every((name) => {
      const { n, p95 } = vitals?.[name] ?? {};
      return Number.isInteger(n) && n >= 0 && (n === 0 ? p95 === null : measured(p95));
    }));
  indexes(tier, 'configSnapshot.indexInventory', config?.indexInventory);
  const effective = config.effective;
  requireArtifact(tier, 'configSnapshot.effective', effective?.verified === true);
  for (const [field, valid] of Object.entries({
    nginx: settings(effective.nginx), nginxSha256: nonempty(effective.nginxSha256),
    pool: settings(effective.pool), proxyDigest: nonempty(effective.proxyDigest),
    tasks: Array.isArray(effective.tasks) && effective.tasks.length > 0,
  })) requireArtifact(tier, `configSnapshot.effective.${field}`, valid);
  requireArtifact(tier, 'configSnapshot.effective.config', ['before', 'after'].includes(effective.config));
}

function attemptCosts(run) {
  const label = run?.id ?? 'run';
  const { attempts, reconciledTotalUsd } = run ?? {};
  requireArtifact(label, 'reconciledTotalUsd', measured(reconciledTotalUsd));
  if (reconciledTotalUsd > 60) throw new RangeError('Reconciled stand cost exceeds the $60 budget cap');
  requireArtifact(label, 'attempts', Array.isArray(attempts));
  for (const attempt of attempts) {
    requireArtifact(attempt.tier ?? label, `attempt ${attempt.id} measuredUsd`, measured(attempt.measuredUsd));
  }
  const total = attempts.reduce((sum, { measuredUsd }) => sum + measuredUsd, 0);
  if (total - reconciledTotalUsd > Number.EPSILON * Math.max(1, total) * attempts.length) {
    throw new RangeError('Measured attempt costs exceed the reconciled stand cost');
  }
  return markdownTable(['Activity', 'Attempt', 'Status', 'Measured cost'], attempts.map((attempt) => [
    markdown(attempt.kind === 'tier' ? `${attempt.tier} (${attempt.config})` : attempt.kind),
    markdown(attempt.id), markdown(attempt.status), costFormat.format(attempt.measuredUsd),
  ])) + `\n\nReconciled total stand cost **${costFormat.format(reconciledTotalUsd)} USD**.`;
}

function tierAttempts(result, run) {
  const attempts = run.attempts.filter((attempt) => attempt.kind === 'tier' &&
    attempt.tier === result.tier && attempt.config === result.configSnapshot.effective.config);
  requireArtifact(result.tier, 'measured tier attempts', attempts.length > 0);
  return attempts;
}

function measurementCells(result, attempts) {
  const { summary: { protocol, vitals }, infra } = result;
  const number = (value) => value === null ? noSamples : numberFormat.format(value);
  return [
    number(protocol.rps), [protocol.p50, protocol.p95, protocol.p99].map(number).join(' / '),
    vitalNames.map((name) => {
      const { p95, n } = vitals[name];
      return n === 0 ? noSamples : `${number(p95)} (${number(n)})`;
    }).join(' / '),
    number(protocol.errorPct), `${number(infra.dbCpuPeak)} / ${number(infra.dbConnPeak)}`,
    number(infra.ecsTasksPeak), costFormat.format(attempts.reduce((sum, entry) => sum + entry.measuredUsd, 0)),
  ];
}

const entries = (values) => Object.entries(values).map(([key, value]) => `${key}=${value}`).join(', ');

function configurationRow(result, attempts) {
  const { tier, configSnapshot: config } = result;
  const { effective, commit, digests, sizes, appMinTasks, appMaxTasks, appTasksPeak,
    dbInstanceClass, seedCount, shards, overrides } = config;
  for (const [field, valid] of Object.entries({
    commit: nonempty(commit), digests: settings(digests), sizes: settings(sizes),
    appMinTasks: measured(appMinTasks), appMaxTasks: measured(appMaxTasks), appTasksPeak: measured(appTasksPeak),
    dbInstanceClass: nonempty(dbInstanceClass), seedCount: measured(seedCount),
    shards: Array.isArray(shards) && shards.length > 0,
    overrides: Array.isArray(overrides),
  })) requireArtifact(tier, `configSnapshot.${field}`, valid);
  const imageDigests = { ...digests, proxy: effective.proxyDigest };
  const shardSizes = shards.map(({ definition }) => {
    requireArtifact(tier, 'configSnapshot.shards.definition',
      ['cpu', 'memory'].every((key) => nonempty(definition?.[key]) || measured(definition?.[key])));
    return `${definition.cpu} / ${definition.memory}`;
  });
  return [
    `${tier} (${effective.config})`, commit, entries(imageDigests), entries(sizes),
    `${appMinTasks} / ${appMaxTasks} / ${appTasksPeak}`, dbInstanceClass, entries(effective.nginx),
    effective.nginxSha256, entries(effective.pool), effective.tasks.length,
    config.indexInventory.indexes.map(({ indexname }) => indexname).join(', ') || 'None',
    seedCount, `${shards.length} (${shardSizes.join(', ')})`,
    overrides.length ? JSON.stringify(overrides) : 'None',
    attempts.map(({ attempt, status }) => `${attempt} (${status})`).join(', '),
  ].map(markdown);
}

function settingChanges(before, after) {
  const changes = [];
  for (const key of new Set([...Object.keys(before), ...Object.keys(after)])) {
    if (!isDeepStrictEqual(before[key], after[key])) {
      changes.push(`${key}: ${before[key] ?? 'absent'} → ${after[key] ?? 'absent'} (stand only)`);
    }
  }
  return changes;
}

function beforeAfter(before, after, inventory, cells) {
  const baseline = indexes(before.tier, 'configSnapshot.indexInventory', before.configSnapshot.indexInventory);
  const tuned = indexes(before.tier, 'after-indexes', inventory);
  const beforeEffective = before.configSnapshot.effective;
  const afterEffective = after.configSnapshot.effective;
  const indexChanges = [...new Set([...baseline.keys(), ...tuned.keys()])].flatMap((name) => {
    if (!baseline.has(name)) return [`Index added: ${name} (stand only)`];
    if (!tuned.has(name)) return [`Index removed: ${name} (stand only)`];
    return baseline.get(name) === tuned.get(name) ? [] : [`Index changed: ${name} (stand only)`];
  });
  const changes = [
    ...settingChanges(beforeEffective.nginx, afterEffective.nginx),
    ...settingChanges(beforeEffective.pool, afterEffective.pool),
    ...indexChanges,
  ];
  const rows = measuredColumns.map((name, i) => [name, cells.get(before)[i], cells.get(after)[i]]);
  for (const [label, value] of Object.entries({
    'Protocol samples': ({ protocol }) => protocol.samples,
    'Dropped iterations': ({ protocol }) => protocol.dropped,
    'Protocol hold coverage %': ({ protocol }) => protocol.coverage * 100,
  })) {
    rows.push([label, numberFormat.format(value(before.summary)), numberFormat.format(value(after.summary))]);
  }
  return [
    `### Before/After at ${before.tier}`, markdownTable(['Metric', 'Before', 'After'], rows),
    ...changes.map((change) => `- ${markdown(change)}. Evaluate this change in a separate production Issue.`),
  ].join('\n\n');
}

// Each result joins the k6 summary to collectTier's artifact. The run metadata
// carries the reconciled stand total and the corresponding budget ledger entries.
export function render(results, { tiersConfig, run, inventories = {} }) {
  const tiers = Object.keys(tiersConfig.tiers);
  const before = new Map();
  let after;
  for (const result of results) {
    const { tier, status } = result;
    requireArtifact(tier, 'known tier', tiers.includes(tier));
    if (status !== 'not_run') verifyResult(result);
    if (result.configSnapshot?.effective?.config === 'after') {
      requireArtifact(tier, 'single Before/After result', !after);
      after = result;
    } else {
      requireArtifact(tier, 'single baseline result', !before.has(tier));
      before.set(tier, result);
    }
  }
  if (after) {
    requireArtifact(after.tier, 'Before/After baseline', before.has(after.tier)
      && before.get(after.tier).status !== 'not_run');
    requireArtifact(after.tier, 'tuning target', tuningTarget(tiers.map((tier) => before.get(tier))
      .filter(Boolean)) === after.tier);
    indexes(after.tier, 'after-indexes', inventories['after-indexes']);
  }

  const cost = attemptCosts(run);
  const cells = new Map();
  const configurations = [];
  const coverage = [];
  let lastTier;
  let budgetReached = false;
  function recordTier(result) {
    const attempts = tierAttempts(result, run);
    configurations.push(configurationRow(result, attempts));
    const { coverage: ratio, dropped } = result.summary.protocol;
    if (ratio < 1 || dropped > 0) {
      const percent = ratio < 1 && ratio >= 0.99995 ? '&lt;100' : numberFormat.format(ratio * 100);
      coverage.push(`- ${result.tier} (${result.configSnapshot.effective.config}): ${percent}% of planned hold starts, ${numberFormat.format(dropped)} dropped iterations.`);
    }
    const values = measurementCells(result, attempts);
    cells.set(result, values);
    return values;
  }
  const rows = tiers.map((tier) => {
    const result = before.get(tier);
    requireArtifact(tier, 'metrics or budget refusal', Boolean(result));
    const model = plan(tiersConfig, { TIER: tier });
    const row = [numberFormat.format(model.users), numberFormat.format(model.concurrent),
      `${model.browserVus} + ${numberFormat.format(model.protocolVus)}`, model.targetRps.toFixed(2)];
    if (result.status === 'not_run') {
      requireArtifact(tier, 'last measured tier for budget refusal', Boolean(lastTier));
      budgetReached = true;
      const note = `[${notRunReason(lastTier)}](#${tierAnchor(lastTier)})`;
      return [...row, ...measuredColumns.map(() => note)];
    }
    requireArtifact(tier, 'measured tiers before budget refusal', !budgetReached);
    lastTier = tier;
    row[0] = `<a id="${tierAnchor(tier)}"></a>${row[0]}`;
    return [...row, ...recordTier(result)];
  });
  if (after) recordTier(after);

  return {
    table: markdownTable([
      'Target users', 'Concurrent sessions', 'Browser + protocol VUs (allocated)', 'Target protocol RPS',
      ...measuredColumns,
    ], rows, ['---:', '---:', '---:', '---:', ...measuredColumns.map(() => '---')]),
    configTable: markdownTable([
      'Tier', 'Commit', 'Digests', 'Task sizes (CPU units / MiB)', 'Min / max / peak tasks', 'DB class',
      'Effective nginx', 'nginxSha256', 'Effective pool', 'Verified tasks', 'Indexes', 'Seed count',
      'Generator shards (CPU units / MiB each)', 'Environment overrides', 'Attempts',
    ], configurations),
    beforeAfterTable: after ? beforeAfter(before.get(after.tier), after, inventories['after-indexes'], cells) : '',
    limitations: [
      '- The stand makes no third-party calls and has no internet egress. Collection fails fast.',
      '- Proxy, pool and index tuning applies to the stand only.',
      '- Use the recorded stand DB class when interpreting results. The production DB class can differ.',
      '- ECS autoscaling lags demand, so the hold window can include time before new tasks are ready.',
      '- Coverage below 100% measures only the share of the planned load delivered.',
      ...coverage,
      '- Spot interruptions can reduce coverage and trigger one separately measured rerun.',
      '- Final cleanup deletes the stand data.',
    ].join('\n'),
    cost,
  };
}

async function evidenceDirectory(path) {
  await mkdir(path).catch((error) => {
    if (error.code !== 'EEXIST') throw error;
  });
  if (!(await lstat(path)).isDirectory()) throw new Error('Evidence path must be a directory without symlinks');
}

export async function publish(results, run) {
  if (typeof run !== 'string' || !/^[A-Za-z0-9_-]+$/.test(run)) throw new Error('Invalid evidence run');
  const images = [];
  for (const result of results) {
    if (result.status === 'not_run') continue;
    const { tier } = result;
    if (typeof tier !== 'string' || !/^[1-9][0-9]*K$/.test(tier)) throw new Error('Invalid evidence tier');
    for (const source of result.images ?? []) {
      const file = basename(source);
      if (!/\.png$/i.test(file)) continue;
      if (!/^[A-Za-z0-9][A-Za-z0-9_. -]*$/.test(file)) throw new Error('Invalid evidence filename');
      const name = result.configSnapshot?.effective?.config === 'after' ? `after-${file}` : file;
      images.push({ tier, source, name });
    }
  }
  if (!images.length) return [];
  const runDirectory = join(evidenceRoot, run);
  await evidenceDirectory(evidenceRoot);
  await evidenceDirectory(runDirectory);
  const links = new Set();
  for (const { tier, source, name } of images) {
    const contents = await readFile(source);
    if (!contents.subarray(0, pngSignature.length).equals(pngSignature)) {
      throw new Error(`Invalid PNG evidence for ${tier}: ${name}`);
    }
    const directory = join(runDirectory, tier);
    await evidenceDirectory(directory);
    const destination = join(directory, name);
    await writeFile(destination, contents, { flag: 'wx' }).catch(async (error) => {
      // A retry or an explicitly listed manual capture can refer to an existing image.
      if (error.code !== 'EEXIST' || !(await lstat(destination)).isFile() ||
          !(await readFile(destination)).equals(contents)) throw error;
    });
    links.add(`../../loadtest/evidence/${run}/${tier}/${encodeURIComponent(name)}`);
  }
  return [...links];
}
