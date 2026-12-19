import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdtemp, readFile, readdir, rmdir, unlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { publish, render } from './report.mjs';
import tiersConfig from '../tiers.json' with { type: 'json' };

const nginxSha256 = 'a'.repeat(64);
const proxyDigest = `sha256:${'b'.repeat(64)}`;
const indexInventory = { indexes: [{ indexname: 'feed_pkey', indexdef: 'primary key' }] };
const afterInventory = { indexes: [
  ...indexInventory.indexes, { indexname: 'feed_recent_idx', indexdef: 'recent rows' },
] };

function measuredTier(config) {
  const after = config === 'after';
  return {
    tier: '1K', status: after ? 'ok' : 'breach',
    summary: {
      protocol: {
        samples: 360, rps: after ? 12 : 10.5, p50: 20, p95: 45, p99: 90,
        errorPct: after ? 0 : 7, dropped: after ? 0 : 10, coverage: after ? 1 : 0.9,
      },
      vitals: { lcp: { p95: 1030, n: 8 }, fcp: { p95: 700, n: 8 }, inp: { p95: null, n: 0 } },
      shardsComplete: true,
    },
    infra: { dbCpuPeak: 77, dbConnPeak: 19, ecsTasksPeak: 3 },
    configSnapshot: {
      commit: 'a123b45', digests: { app: 'sha256:app', proxy: 'unused-build-value' },
      sizes: { appTaskCpu: 512, appTaskMemory: 1024, protocolCpu: 4096, protocolMemory: 8192 },
      appMinTasks: 2, appMaxTasks: 8, appTasksPeak: 4, dbInstanceClass: 'db.t4g.micro',
      seedCount: 13_200, indexInventory: after ? afterInventory : indexInventory,
      effective: {
        config, verified: true, proxyDigest, nginxSha256,
        tasks: [{ taskId: 'app-1' }, { taskId: 'app-2' }],
        nginx: { app_rate: after ? '50r/s' : '10r/s', app_burst: after ? 200 : 60, worker_connections: 1024 },
        pool: { default_pool_size: after ? 20 : 8, min_pool_size: 0 },
      },
      shards: [{ definition: { cpu: '4096', memory: '8192' } }, { definition: { cpu: '2048', memory: '8192' } }],
      overrides: [{ taskId: 'generator-1', overrides: [{ name: 'generator', environment: [
        { name: 'ARRIVAL_RATE', value: '2' },
      ] }] }],
    },
  };
}

function fixture() {
  return {
    results: [measuredTier('before'), ...Object.keys(tiersConfig.tiers).slice(1)
      .map((tier) => ({ tier, status: 'not_run' })), measuredTier('after')],
    options: {
      tiersConfig, inventories: { 'after-indexes': afterInventory },
      run: {
        id: 'offline-fixture', reconciledTotalUsd: 17.86, attempts: [
          { id: 'migrate-1', kind: 'migrate', attempt: 1, status: 'done', measuredUsd: 0.1 },
          { id: 'before-1', kind: 'tier', tier: '1K', config: 'before', attempt: 1,
            status: 'interrupted', measuredUsd: 0.4 },
          { id: 'before-2', kind: 'tier', tier: '1K', config: 'before', attempt: 2,
            status: 'breach', measuredUsd: 1.06 },
          { id: 'after-1', kind: 'tier', tier: '1K', config: 'after', attempt: 1,
            status: 'done', measuredUsd: 1.6 },
        ],
      },
    },
  };
}

test('renders measured values, zero vital samples and linked budget refusals in the seven-tier table', () => {
  const { results, options } = fixture();
  const { table, configTable, cost, limitations, ...rest } = render(results, options);
  const rows = table.split('\n');
  assert.equal(rows.length, 9);
  assert.match(rows[0], /Browser \+ protocol VUs \(allocated\).*API p50 \/ p95 \/ p99 \(ms\).*Measured cost/);
  assert.equal(rows[2], '| <a id="tier-1k"></a>1,000 | 100 | 1 + 125 | 12.25 | 10.5 | 20 / 45 / 90 | ' +
    '1,030 (8) / 700 (8) / no samples (0) | 7 | 77 / 19 | 3 | $1.46 |');
  for (const row of rows.slice(3)) {
    assert.equal(row.match(/\[Not run: budget cap reached after 1K\]\(#tier-1k\)/g).length, 7);
  }
  assert.match(configTable, /app_rate=10r\/s, app_burst=60, worker_connections=1024/);
  assert.match(configTable, /app_rate=50r\/s, app_burst=200, worker_connections=1024/);
  assert.ok(configTable.includes(nginxSha256));
  assert.ok(configTable.includes(proxyDigest));
  assert.doesNotMatch(configTable, /unused-build-value/);
  assert.match(configTable, /default_pool_size=8, min_pool_size=0 \| 2 \| feed_pkey \| 13200/);
  assert.match(configTable, /2 \(4096 \/ 8192, 2048 \/ 8192\).*ARRIVAL_RATE.*1 \(interrupted\), 2 \(breach\)/);
  assert.match(cost, /migrate-1.*\$0\.10/);
  assert.match(cost, /before-1.*interrupted.*\$0\.40/);
  assert.match(cost, /Reconciled total stand cost \*\*\$17\.86 USD\*\*/);
  assert.match(limitations, /90% of planned hold starts, 10 dropped iterations/);
  assert.doesNotMatch(Object.values({ table, configTable, cost, limitations, ...rest }).join('\n'), /Pending/);
});

test('compares the tuning target metrics and reports only changed effective settings and indexes', () => {
  const { results, options } = fixture();
  const { beforeAfterTable } = render(results, options);
  assert.match(beforeAfterTable, /Before\/After at 1K/);
  assert.match(beforeAfterTable, /\| Achieved RPS \| 10\.5 \| 12 \|/);
  assert.match(beforeAfterTable, /\| Dropped iterations \| 10 \| 0 \|/);
  const recommendations = beforeAfterTable.split('\n').filter((line) => line.startsWith('- '));
  assert.deepEqual(recommendations.map((line) => line.split(' (stand only)')[0]), [
    '- app_rate: 10r/s → 50r/s', '- app_burst: 60 → 200', '- default_pool_size: 8 → 20',
    '- Index added: feed_recent_idx',
  ]);
  assert.ok(recommendations.every((line) => line.endsWith(
    '(stand only). Evaluate this change in a separate production Issue.')));
});

test('refuses incomplete measurements and configuration on either side', () => {
  const cases = [
    [(result) => { delete result.summary; }, 'metrics'],
    [(result) => { result.summary.shardsComplete = false; }, 'metrics'],
    [(result) => { result.infra.dbCpuPeak = null; }, 'metrics'],
    [(result) => { delete result.configSnapshot.indexInventory; }, 'configSnapshot.indexInventory'],
    [(result) => { delete result.configSnapshot.effective; }, 'configSnapshot.effective'],
    [(result) => { result.configSnapshot.effective.verified = 'true'; }, 'configSnapshot.effective'],
    ...['nginx', 'nginxSha256', 'pool', 'proxyDigest'].map((field) => [
      (result) => { delete result.configSnapshot.effective[field]; }, `configSnapshot.effective.${field}`,
    ]),
  ];
  for (const [breakArtifact, field] of cases) {
    for (const side of [0, -1]) {
      const { results, options } = fixture();
      breakArtifact(results.at(side));
      assert.throws(() => render(results, options), { message: `Incomplete artifacts for 1K: ${field}` });
    }
  }
  const { results, options } = fixture();
  delete options.inventories['after-indexes'];
  assert.throws(() => render(results, options), { message: 'Incomplete artifacts for 1K: after-indexes' });
  assert.throws(() => render(results.filter(({ tier }) => tier !== '100K'), {
    ...options, inventories: { 'after-indexes': afterInventory },
  }), { message: 'Incomplete artifacts for 100K: metrics or budget refusal' });
});

test('requires measured attempts and a reconciled total no greater than the cap', () => {
  const { results, options } = fixture();
  options.run.reconciledTotalUsd = 60;
  assert.match(render(results, options).cost, /\$60\.00/);
  options.run.reconciledTotalUsd = 60.001;
  assert.throws(() => render(results, options), /exceeds the \$60 budget cap/);
  options.run.reconciledTotalUsd = 60;
  options.run.attempts[1].estimateUsd = 0.4;
  delete options.run.attempts[1].measuredUsd;
  assert.throws(() => render(results, options), /Incomplete artifacts for 1K: attempt before-1 measuredUsd/);
});

test('publishes only PNG evidence and returns document-relative links for both configurations', async (t) => {
  const folder = await mkdtemp(join(tmpdir(), 'eb-report-'));
  const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/CSsAAAAASUVORK5CYII=', 'base64');
  const source = join(folder, 'cloud watch.png');
  const raw = join(folder, 'trace.json');
  const invalid = join(folder, 'invalid.png');
  const run = `report-test-${randomUUID()}`;
  const runDir = new URL(`../evidence/${run}/`, import.meta.url);
  const tierDir = new URL('1K/', runDir);
  t.after(async () => {
    for (const file of ['cloud watch.png', 'after-cloud watch.png']) {
      await unlink(new URL(file, tierDir)).catch((error) => { if (error.code !== 'ENOENT') throw error; });
    }
    for (const dir of [tierDir, runDir]) {
      await rmdir(dir).catch((error) => { if (error.code !== 'ENOENT') throw error; });
    }
    await unlink(raw);
    await unlink(source);
    await unlink(invalid);
    await rmdir(folder);
  });
  await Promise.all([writeFile(source, png), writeFile(raw, '{}'), writeFile(invalid, '{}')]);
  const results = [
    { ...measuredTier('before'), images: [source, raw] },
    { ...measuredTier('after'), images: [source] },
    { tier: '5K', status: 'not_run', images: [source] },
  ];
  await assert.rejects(publish(results, '../escape'), /Invalid evidence run/);
  await assert.rejects(publish([{ ...results[0], tier: '../escape' }], run), /Invalid evidence tier/);
  const links = [
    `../../loadtest/evidence/${run}/1K/cloud%20watch.png`,
    `../../loadtest/evidence/${run}/1K/after-cloud%20watch.png`,
  ];
  assert.deepEqual(await publish(results, run), links);
  assert.deepEqual(await publish(results, run), links);
  await assert.rejects(publish([{ ...results[0], images: [invalid] }], run), /Invalid PNG evidence/);
  assert.deepEqual(await readdir(runDir), ['1K']);
  assert.deepEqual((await readdir(tierDir)).sort(), ['after-cloud watch.png', 'cloud watch.png']);
  const reportUrl = new URL('../../docs/load-testing/REPORT.md', import.meta.url);
  for (const link of links) assert.deepEqual(await readFile(new URL(link, reportUrl)), png);
});
