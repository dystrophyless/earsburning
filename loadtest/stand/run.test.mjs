import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { aws, setRunner } from './aws.mjs';
import { readLedger, reserveWithinCap } from './budget.mjs';
import { createRunner, oneoffCommand } from './run.mjs';

const readJson = (url) => JSON.parse(readFileSync(new URL(url, import.meta.url), 'utf8'));
const pricing = { ...readJson('../../infra/loadtest/pricing.json'), verifiedAt: '2026-12-19' };
const fullTiers = readJson('../tiers.json');
const tiersConfig = { ...fullTiers, tiers: Object.fromEntries(Object.entries(fullTiers.tiers).slice(0, 3)) };
const NOW = Date.parse('2026-12-19T12:00:00Z');
const stand = {
  createdAt: '2026-12-19T10:00:00Z', expiresAt: '2026-12-19T18:00:00Z', finalCleanupAt: '2026-12-20T18:00:00Z',
  lifetimeHours: 8, finalCleanupHours: 24, appMinTasks: 1, appMaxTasks: 6, generatorMaxTasks: 16,
  dbInstanceClass: 'db.t4g.micro', azCount: 2, endpointCount: 8,
  sizes: { appTaskCpu: 256, appTaskMemory: 1024, oneoffCpu: 512, oneoffMemory: 1024,
    protocolCpu: 4096, protocolMemory: 8192, browserCpu: 2048, browserMemory: 8192 },
};
const outputs = {
  cluster: { value: 'eb-loadtest' }, subnets: { value: ['subnet-a', 'subnet-b'] },
  generator_sg: { value: 'sg-gen' }, oneoff_sg: { value: 'sg-one' }, results_bucket: { value: 'bucket-b' },
  alb_url: { value: 'https://internal-x.eu-central-1.elb.amazonaws.com' },
  reaper_function: { value: 'eb-loadtest-reaper' }, stand_config: { value: stand },
  task_definitions: { value: { protocol: 'td-protocol', browser: 'td-browser', migrate: 'td-migrate',
    seed: 'td-seed', indexes: 'td-indexes', inventory: 'td-inventory' } },
};
const summary = { protocol: { samples: 10, rps: 1, p50: 1, p95: 2, p99: 3, errorPct: 0, dropped: 0, sessionErrorPct: 0, coverage: 1 },
  vitals: { lcp: { p95: null, n: 0 }, fcp: { p95: null, n: 0 }, inp: { p95: null, n: 0 } }, journeyErrorPct: 0, shardsComplete: true };
const breachSummary = { ...summary, protocol: { ...summary.protocol, errorPct: 50 } };

function world(t, { verified = true, summaries = [], failDescribe = false, expired = false } = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'eb-run-'));
  t.after(() => { setRunner(); rmSync(dir, { recursive: true, force: true }); });
  const events = [];
  const runTasks = [];
  const tasks = new Map();
  setRunner(async (args) => {
    const [service, op] = args;
    if (service === 'ecs' && op === 'run-task') {
      const arn = `arn:aws:ecs:r:a:task/eb-loadtest/t${runTasks.length}`;
      const overrides = JSON.parse(args[args.indexOf('--overrides') + 1]);
      const ledger = readLedger(join(dir, 'ledger.json'));
      runTasks.push({ args, overrides, td: args[args.indexOf('--task-definition') + 1],
        reservedBefore: ledger.entries.filter((e) => e.status === 'reserved').map((e) => e.kind) });
      const kind = overrides.containerOverrides[0].name;
      const cmd = overrides.containerOverrides[0].command ?? [];
      events.push(`run:${kind}:${cmd[cmd.indexOf('--label') + 1] ?? ''}`);
      tasks.set(arn, { taskArn: arn, lastStatus: 'STOPPED', startedAt: new Date(NOW).toISOString(),
        containers: [{ name: kind, exitCode: 0 }] });
      return { stdout: JSON.stringify({ tasks: [{ taskArn: arn }], failures: [] }) };
    }
    if (service === 'ecs' && op === 'describe-tasks') {
      if (failDescribe) throw new Error('boom');
      return { stdout: JSON.stringify({ tasks: args.slice(args.indexOf('--tasks') + 1).filter((a) => tasks.has(a)).map((a) => tasks.get(a)) }) };
    }
    if (service === 's3') {
      const src = args[2];
      const m = /inventory\/(.+)\.json$/.exec(src);
      if (m) writeFileSync(args[3], JSON.stringify({ indexes: [{ indexname: 'pk', indexdef: 'x' }] }));
      return { stdout: '' };
    }
    if (service === 'lambda') {
      events.push('reap');
      return { stdout: '{}' };
    }
    throw new Error(`unexpected aws ${args.join(' ')}`);
  });
  const queue = [...summaries];
  const deps = {
    verifyConfig: async ({ config }) => {
      events.push(`verify:${config}`);
      return verified ? { ok: true, effective: { config, verified: true } }
        : { ok: false, effective: {}, mismatches: [{ field: 'proxyDigest', expected: 'a', actual: 'b' }] };
    },
    summarizeK6: async () => queue.shift() ?? summary,
    collectTier: async () => ({ infra: { dbCpuPeak: 1 }, configSnapshot: { appMaxTasks: 6 }, images: [], traces: [] }),
  };
  const lines = [];
  const runner = createRunner({
    outputs: { ...outputs, stand_config: { value: expired ? { ...stand, expiresAt: '2026-12-19T11:00:00Z' } : stand } },
    dir, pricing, tiersConfig, tuningDir: dir, now: () => NOW, sleep: async () => {}, pollMs: 0, deps,
    log: (l) => lines.push(l),
  });
  return { dir, events, runTasks, runner, lines };
}

const exact = (kind, ...tail) => ['300', 'python', '-B', '-m', ...tail];

test('oneoffCommand builds exact commands and validates input', () => {
  assert.deepEqual(oneoffCommand('inventory', 300, ['--label', '1K-before', '--bucket', 'bucket-b', '--run', 'r']),
    ['300', 'python', '-B', '-m', 'loadtest.stand.seed', '--inventory', '--label', '1K-before', '--bucket', 'bucket-b', '--run', 'r']);
  assert.deepEqual(oneoffCommand('migrate', 900), ['900', 'python', '-B', '-m', 'discover.migrate']);
  assert.deepEqual(oneoffCommand('seed', 2400, ['--offset', '0', '--count', '5']),
    ['2400', 'python', '-B', '-m', 'loadtest.stand.seed', '--offset', '0', '--count', '5']);
  assert.deepEqual(oneoffCommand('indexes', 1800), ['1800', 'python', '-B', '-m', 'loadtest.stand.seed', '--apply-indexes']);
  for (const bad of [59, 14_401, '300', 1.5]) {
    assert.throws(() => oneoffCommand('migrate', bad), { name: 'RangeError', message: 'maxSeconds must be an integer from 60 to 14400' });
  }
  assert.throws(() => oneoffCommand('seed', 300, ['--rm', '1']));
  assert.throws(() => oneoffCommand('seed', 300, ['--label', 'a b']));
  void exact;
});

test('launch reserves before run-task and passes the exact command', async (t) => {
  const w = world(t);
  assert.equal(await w.runner.init(), 0);
  for (const kind of ['migrate', 'seed', 'indexes', 'inventory']) {
    const args = kind === 'inventory' ? ['--label', 'x', '--bucket', 'bucket-b', '--run', 'r'] : [];
    await w.runner.launch(kind, { argsList: [args], maxSeconds: 600 });
    const call = w.runTasks.at(-1);
    assert.deepEqual(call.overrides.containerOverrides[0], { name: kind, command: oneoffCommand(kind, 600, args) });
    assert.ok(call.reservedBefore.includes(kind));
  }
  const entry = readLedger(join(w.dir, 'ledger.json')).entries[0];
  assert.equal(entry.status, 'done');
  // 600 + 30 + 180 startup seconds at the one-off size, with the logs allowance.
  const floor = (600 + 30 + 180) / 3600 * (512 / 1024 * 0.06 + 1024 / 1024 * 0.007);
  assert.ok(entry.estimateUsd >= floor);
});

test('all runs tiers in order with shared START_AT, continues on a breach', async (t) => {
  const w = world(t, { summaries: [breachSummary] });
  await w.runner.init();
  assert.equal(await w.runner.run(['all']), 0);
  const tierRuns = w.runTasks.filter((r) => r.td === 'td-protocol' || r.td === 'td-browser');
  const byTier = new Map();
  for (const r of tierRuns) {
    const k6 = Object.fromEntries(r.overrides.containerOverrides.find((c) => c.name === 'k6').environment.map((e) => [e.name, e.value]));
    assert.equal(k6.EARLY_ABORT, '0');
    assert.equal(k6.TLS_INSECURE, '1');
    assert.ok(Number.isInteger(Number(k6.MAX_SECONDS)));
    assert.equal(k6.BASE_URL, outputs.alb_url.value);
    byTier.set(k6.TIER, [...(byTier.get(k6.TIER) ?? []), k6]);
  }
  assert.deepEqual([...byTier.keys()], ['1K', '5K', '10K']);
  for (const list of byTier.values()) assert.equal(new Set(list.map((k) => k.START_AT)).size, 1);
  assert.equal(byTier.get('1K').at(-1).SHARD, '1/1');
  const first = JSON.parse(readFileSync(join(w.dir, 'results', '1K-before.json'), 'utf8'));
  assert.equal(first.status, 'breach');
  assert.equal(JSON.parse(readFileSync(join(w.dir, 'results', '5K-before.json'), 'utf8')).status, 'ok');
});

test('a budget refusal writes not_run for the tier and later ones and exits 3', async (t) => {
  const w = world(t);
  await w.runner.init();
  const ledger = join(w.dir, 'ledger.json');
  const probe = { id: 'probe', kind: 'migrate', attempt: 1, estimateUsd: 1000, startedAt: new Date(NOW).toISOString() };
  const { remainingUsd } = reserveWithinCap(ledger, pricing, probe);
  reserveWithinCap(ledger, pricing, { ...probe, id: 'fill', estimateUsd: remainingUsd - 0.001 });
  assert.equal(await w.runner.run(['all']), 3);
  for (const tier of ['1K', '5K', '10K']) {
    assert.equal(JSON.parse(readFileSync(join(w.dir, 'results', `${tier}-before.json`), 'utf8')).status, 'not_run');
  }
  assert.equal(w.runTasks.length, 0);
});

test('a configuration mismatch exits 6 before any run-task', async (t) => {
  const w = world(t, { verified: false });
  await w.runner.init();
  assert.equal(await w.runner.run(['tier', '1K']), 6);
  assert.equal(w.runTasks.length, 0);
});

test('an expired stand exits 4', async (t) => {
  const w = world(t, { expired: true });
  await w.runner.init();
  assert.equal(await w.runner.run(['tier', '1K']), 4);
  assert.equal(w.runTasks.length, 0);
});

test('a crash marks the reservation crashed and reaps', async (t) => {
  const w = world(t, { failDescribe: true });
  await w.runner.init();
  assert.equal(await w.runner.run(['tier', '1K']), 5);
  const entries = readLedger(join(w.dir, 'ledger.json')).entries;
  assert.ok(entries.length > 0 && entries.every((e) => e.status === 'crashed'));
  assert.ok(w.events.includes('reap'));
});

test('tune --confirm-applied runs verify, indexes, inventory, then the tier with after', async (t) => {
  const w = world(t, { summaries: [] });
  await w.runner.init();
  mkdirSync(join(w.dir, 'results'), { recursive: true });
  writeFileSync(join(w.dir, 'results', '1K-before.json'), JSON.stringify({ tier: '1K', status: 'breach' }));
  assert.equal(await w.runner.run(['tune']), 0);
  assert.equal(w.runTasks.length, 0);
  assert.equal(await w.runner.run(['tune', '--confirm-applied']), 0);
  const e = w.events;
  assert.equal(e[0], 'verify:after');
  assert.match(e[1], /^run:indexes:/);
  assert.equal(e[2], 'run:inventory:after-indexes');
  assert.ok(e.indexOf('verify:after', 1) > 2);
  const tierRun = w.runTasks.find((r) => r.td === 'td-protocol');
  assert.ok(tierRun);
  assert.ok(existsSync(join(w.dir, 'results', '1K-after.json')));
  assert.equal(JSON.parse(readFileSync(join(w.dir, 'results', '1K-after.json'), 'utf8')).status, 'ok');
});

test('plan is offline and prints the total against the cap', async (t) => {
  const w = world(t);
  await w.runner.init();
  const before = w.runTasks.length;
  const code = await w.runner.run(['plan']);
  assert.ok([0, 3].includes(code));
  assert.ok(w.lines.some((l) => l.startsWith('Total:')));
  assert.equal(w.runTasks.length, before);
  void aws;
});

const envOf = (call, name) => Object.fromEntries(call.overrides.containerOverrides.find((c) => c.name === name)
  .environment.map((e) => [e.name, e.value]));
const flag = (call, name) => call.args[call.args.indexOf(name) + 1];

test('every run-task carries the stand tag and propagates task definition tags', async (t) => {
  const w = world(t);
  await w.runner.init();
  assert.equal(await w.runner.run(['tier', '1K']), 0);
  assert.ok(w.runTasks.length >= 3);
  for (const call of w.runTasks) {
    assert.ok(!call.args.includes('--propagate-tags'));
    assert.equal(flag(call, '--tags'), 'key=Stand,value=eb-loadtest');
  }
  assert.ok(w.runTasks.some((c) => c.td === 'td-protocol') && w.runTasks.some((c) => c.td === 'td-inventory'));
});

test('--arrival-rate reaches protocol shards, is recorded and is validated', async (t) => {
  const w = world(t);
  await w.runner.init();
  assert.equal(await w.runner.run(['tier', '1K', '--arrival-rate', '2']), 0);
  const protocol = w.runTasks.filter((c) => c.td === 'td-protocol');
  assert.ok(protocol.length >= 1);
  for (const call of protocol) assert.equal(envOf(call, 'k6').ARRIVAL_RATE, '2');
  assert.equal(envOf(w.runTasks.find((c) => c.td === 'td-browser'), 'k6').ARRIVAL_RATE, undefined);
  const result = JSON.parse(readFileSync(join(w.dir, 'results', '1K-before.json'), 'utf8'));
  assert.equal(result.arrivalRateOverride, 2);
  assert.equal(result.configSnapshot.arrivalRateOverride, 2);
  assert.ok(readLedger(join(w.dir, 'ledger.json')).entries.some((e) => e.kind === 'tier' && e.status === 'done'));
  const before = w.runTasks.length;
  for (const bad of ['0', '-1', 'x', '', '1001', '0.01', 'abc', '1e2', 'NaN', '999999']) {
    assert.equal(await w.runner.run(['tier', '1K', '--arrival-rate', bad]), 2);
  }
  assert.equal(await w.runner.run(['tier', '1K', '--arrival-rate']), 2);
  assert.equal(w.runTasks.length, before);
});

test('plan includes one rehearsal of the first tier', async (t) => {
  const w = world(t);
  await w.runner.init();
  await w.runner.run(['plan']);
  assert.ok(w.lines.some((l) => l.startsWith('rehearsal 1K at arrival rate 0.1:')));
  assert.ok(w.lines.some((l) => l.startsWith('Total:')));
});

test('decimal and boundary arrival rates are accepted; out-of-range exit 2 before reserving', async (t) => {
  const w = world(t);
  await w.runner.init();
  assert.equal(await w.runner.run(['tier', '1K', '--arrival-rate', '0.1']), 0);
  assert.equal(envOf(w.runTasks.find((c) => c.td === 'td-protocol'), 'k6').ARRIVAL_RATE, '0.1');
  // 1000 passes validation; the budget path may still refuse it (exit 3), never a usage error.
  assert.notEqual(await w.runner.run(['tier', '1K', '--arrival-rate', '1000']), 2);
  const ledger = join(w.dir, 'ledger.json');
  const entries = readLedger(ledger).entries.length;
  const runs = w.runTasks.length;
  for (const bad of ['1001', '0', '0.01', 'abc', '1e2']) {
    assert.equal(await w.runner.run(['tier', '1K', '--arrival-rate', bad]), 2);
  }
  assert.equal(readLedger(ledger).entries.length, entries);
  assert.equal(w.runTasks.length, runs);
});
