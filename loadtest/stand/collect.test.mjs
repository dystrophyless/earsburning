import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { aws, setRunner } from './aws.mjs';
import { collectTier, verifyConfig } from './collect.mjs';

const outputs = { cluster: { value: 'eb-loadtest' }, service: { value: 'eb-app' },
  stand_config: { value: { appMinTasks: 1, appMaxTasks: 5, sizes: { appTaskCpu: 512 } } } };
const pool = { max_client_conn: 100, default_pool_size: 20, reserve_pool_size: 3, min_pool_size: 1 };
const nginx = { app_rate: '10r/s', marker: true };
const proxyDigest = `sha256:${'a'.repeat(64)}`;
const nginxSha256 = 'b'.repeat(64);
const text = JSON.stringify({ nginx, pool });
const imagesJson = { commit: 'test-commit', configs: { before: { proxyDigest, nginx, nginxSha256, pool,
  digests: { proxy: proxyDigest }, tuningSha256: createHash('sha256').update(text).digest('hex') } } };
const taskArns = ['t1', 't2', 't3'].map((id) => `arn:aws:ecs:region:account:task/eb-loadtest/${id}`);
const oldDefinition = 'arn:aws:ecs:region:account:task-definition/eb-app:1';
const appDefinition = 'arn:aws:ecs:region:account:task-definition/eb-app:2';
const generatorDefinition = 'arn:aws:ecs:region:account:task-definition/eb-protocol:1';
const generatorArn = 'arn:aws:ecs:region:account:task/eb-loadtest/g1';
const deployment = { rolloutState: 'COMPLETED', taskDefinition: appDefinition,
  runningCount: 3, desiredCount: 3, pendingCount: 0 };
const startup = `eb-loadtest pool config=before ${Object.entries(pool).map(([key, value]) => `${key}=${value}`).join(' ')}`;
const arg = (args, flag) => args[args.indexOf(flag) + 1];

async function fixture(t, runner) {
  const dir = await mkdtemp(join(tmpdir(), 'eb-collect-'));
  t.after(async () => {
    setRunner();
    await rm(dir, { force: true, recursive: true });
  });
  const tuningFile = join(dir, 'before.json');
  await writeFile(tuningFile, text);
  setRunner(runner);
  return { outputs, imagesJson, tuningFile, config: 'before', timeoutSeconds: 0, pollSeconds: 0, dir };
}

function verificationRunner({ deployments = [deployment], oldDigest, oldTask, missingLog, wrongLog,
  missingTask, wrongEnv, wrongConfig, missingStream, pagedLog } = {}) {
  const calls = [];
  function runner(args) {
    calls.push(args);
    switch (args[1]) {
      case 'describe-services': return { services: [{ deployments }] };
      case 'list-tasks':
        assert.equal(arg(args, '--service-name'), 'eb-app');
        assert.equal(arg(args, '--desired-status'), 'RUNNING');
        if (!args.includes('--cli-input-json')) return { taskArns: taskArns.slice(0, 2), nextToken: 'next' };
        assert.deepEqual(JSON.parse(arg(args, '--cli-input-json')), { nextToken: 'next' });
        return { taskArns: taskArns.slice(2) };
      case 'describe-tasks': return { tasks: taskArns.filter((arn) => !arn.endsWith(missingTask ?? '-')).map((taskArn) => ({
        taskArn, taskDefinitionArn: taskArn.endsWith(oldTask ?? '-') ? oldDefinition : appDefinition,
        lastStatus: 'RUNNING', containers: [{ name: 'proxy', imageDigest: taskArn.endsWith(oldDigest ?? '-') ? 'sha256:old' : proxyDigest }],
      })) };
      case 'describe-task-definition': return { taskDefinition: { containerDefinitions: [{ name: 'pgbouncer', environment: [
        { name: 'EB_TUNING_CONFIG', value: wrongConfig ? 'after' : 'before' },
        ...Object.entries({ ...pool, ...(wrongEnv ? { default_pool_size: 21 } : {}) }).map(([key, value]) => ({
          name: `POOL_${key.toUpperCase()}`, value: String(value),
        })),
      ] }] } };
      case 'get-log-events': {
        assert.equal(arg(args, '--log-group-name'), '/eb-loadtest/app');
        assert.ok(args.includes('--start-from-head'));
        const stream = arg(args, '--log-stream-name');
        if (stream.endsWith(missingStream ?? '-')) throw new Error('AWS rejected (ResourceNotFoundException)');
        if (stream.endsWith(missingLog ?? '-')) return { events: [{ message: 'pooler started' }] };
        if (stream.endsWith(pagedLog ?? '-') && !args.includes('--cli-input-json')) {
          return { events: [], nextForwardToken: 'forward' };
        }
        const message = stream.endsWith(wrongLog ?? '-') ? startup.replace('reserve_pool_size=3', 'reserve_pool_size=4') : startup;
        return { events: [{ message: 'pooler starting' }, { message }, { message: startup }] };
      }
      default: throw new Error(`Unexpected AWS call ${args.slice(0, 2).join(' ')}`);
    }
  }
  return { runner, calls };
}

test('verifies every task across pages, caches task definitions and binds nginx to the build record', async (t) => {
  const { runner, calls } = verificationRunner({ pagedLog: 't2' });
  const result = await verifyConfig(await fixture(t, runner));
  assert.deepEqual(result, { ok: true, effective: { config: 'before', proxyDigest, nginx, nginxSha256, pool,
    tasks: ['t1', 't2', 't3'].map((taskId) => ({ taskId, proxyDigest, pool, loggedPool: pool })), verified: true },
  mismatches: [] });
  assert.equal(calls.filter((args) => args[1] === 'describe-task-definition').length, 1);
  assert.equal(calls.filter((args) => args[1] === 'get-log-events').length, 4);
});

for (const [title, options, field, taskId] of [
  ['two deployments', { deployments: [deployment, { ...deployment, taskDefinition: oldDefinition }] }, 'convergence'],
  ['a task with an old proxy digest', { oldDigest: 't2' }, 'proxyDigest', 't2'],
  ['a task with a different task definition', { oldTask: 't3' }, 'taskDefinitionArn', 't3'],
  ['a task missing from describe-tasks', { missingTask: 't2' }, 'task', 't2'],
  ['a task with no startup line', { missingLog: 't2' }, 'loggedPool', 't2'],
  ['a task with no startup log stream', { missingStream: 't2' }, 'loggedPool', 't2'],
  ['a task whose first startup line shows a wrong pool value', { wrongLog: 't3' }, 'loggedPool', 't3'],
  ['a task definition with a wrong pool value', { wrongEnv: true }, 'pool', 't1'],
  ['a task definition with a wrong tuning config', { wrongConfig: true }, 'config', 't1'],
]) {
  test(`rejects ${title}`, async (t) => {
    const { runner } = verificationRunner(options);
    const result = await verifyConfig(await fixture(t, runner));
    assert.equal(result.ok, false);
    assert.equal(result.effective.verified, false);
    assert.ok(result.mismatches.some((item) => item.field === field && item.taskId === taskId));
  });
}

test('polls an in-progress rollout until timeout without listing tasks', async (t) => {
  const { runner, calls } = verificationRunner({ deployments: [{ ...deployment, rolloutState: 'IN_PROGRESS' }] });
  const args = await fixture(t, runner);
  const result = await verifyConfig({ ...args, timeoutSeconds: 0.06, pollSeconds: 0.003 });
  assert.equal(result.ok, false);
  assert.equal(result.mismatches[0].field, 'convergence');
  assert.ok(calls.length > 1);
  assert.ok(calls.every((call) => call[1] === 'describe-services'));
});

test('rejects unknown configs and changes to the tuning bytes before any AWS call', async (t) => {
  const { runner, calls } = verificationRunner();
  const args = await fixture(t, runner);
  const unknown = await verifyConfig({ ...args, config: 'after' });
  assert.equal(unknown.mismatches[0].field, 'imagesJson');
  await writeFile(args.tuningFile, `${text}\n`);
  const changed = await verifyConfig(args);
  assert.equal(changed.ok, false);
  assert.equal(changed.mismatches[0].field, 'tuning');
  assert.deepEqual(calls, []);
});

const window = { start: '2026-12-19T10:00:00.000Z', holdStart: '2026-12-19T10:01:00.000Z',
  holdEnd: '2026-12-19T10:03:00.000Z', end: '2026-12-19T10:04:00.000Z' };
const effective = { config: 'before', proxyDigest, nginx, nginxSha256, pool, verified: true, tasks: [] };
const inventory = { indexes: [{ indexname: 'posts_pkey' }] };
const png = Buffer.from('89504e470d0a1a0a', 'hex');
const traceId = 'a1234567b2345678c3456789d4567890';

function collectionRunner({ basicInsights = false } = {}) {
  const calls = [];
  function runner(args) {
    calls.push(args);
    switch (args[1]) {
      case 'describe-services': return { services: [{ deployments: [deployment], serviceName: 'eb-app',
        desiredCount: 3, taskDefinition: appDefinition, loadBalancers: [{ targetGroupArn: 'target' }] }] };
      case 'describe-tasks': return { tasks: [{ taskArn: generatorArn, taskDefinitionArn: generatorDefinition,
        overrides: { containerOverrides: [{ name: 'k6', environment: [{ name: 'MAX_SECONDS', value: '360' },
          { name: 'API_TOKEN', value: 'private-test-token' }] }] } }] };
      case 'describe-db-instances': return { DBInstances: [{ DBInstanceClass: 'db.t4g.micro' }] };
      case 'describe-target-groups': return { TargetGroups: [{ LoadBalancerArns: ['arn:aws:elasticloadbalancing:region:account:loadbalancer/app/eb-alb/id'] }] };
      case 'describe-task-definition': {
        const taskDefinitionArn = arg(args, '--task-definition');
        return { taskDefinition: { taskDefinitionArn, cpu: '512', memory: '1024',
          containerDefinitions: [{ name: 'app', image: 'app@sha256:image' }] } };
      }
      case 'get-metric-data': {
        const isHold = arg(args, '--start-time') === window.holdStart;
        assert.equal(arg(args, '--end-time'), isHold ? window.holdEnd : window.end);
        const queries = JSON.parse(arg(args, '--metric-data-queries'));
        assert.ok(queries.every(({ MetricStat }) => MetricStat.Period === 60));
        const values = { db_cpu: 87, db_connections: 31, ecs_tasks: 4, shard_0_cpu: 91 };
        return { MetricDataResults: queries.filter(({ Id }) => !(basicInsights && Id.startsWith('shard_')))
          .map(({ Id }) => ({ Id, Timestamps: [window.start, window.holdStart, window.holdEnd, window.end],
            Values: [98, values[Id] ?? 5, 101, 200] })) };
      }
      case 'filter-log-events': {
        if (arg(args, '--filter-pattern').includes('$.trace_id')) {
          assert.equal(arg(args, '--log-group-name'), '/eb-loadtest/app');
          assert.equal(arg(args, '--start-time'), String(Date.parse(window.holdStart)));
          assert.equal(arg(args, '--end-time'), String(Date.parse(window.holdEnd)));
          return { events: [{ timestamp: Date.parse(window.holdStart), message: JSON.stringify({ trace_id: traceId }) }] };
        }
        assert.equal(arg(args, '--start-time'), String(Date.parse(window.start)));
        assert.equal(arg(args, '--end-time'), String(Date.parse(window.end)));
        if (arg(args, '--log-group-name').endsWith('/performance')) {
          assert.match(arg(args, '--filter-pattern'), /TaskId = "g1"/);
          return { events: [{ timestamp: Date.parse(window.holdStart),
            message: JSON.stringify({ CpuUtilized: 12, MemoryUtilized: 14, NetworkRxBytes: 16, NetworkTxBytes: 18 }) }] };
        }
        return { events: [[window.start, 333, 999], [window.holdStart, 44, 37], [window.holdEnd, 999, 777]]
          .map(([time, xacts, wait]) => ({ logStreamName: 'pgbouncer/pgbouncer/t4', timestamp: Date.parse(time),
            message: `LOG stats: ${xacts} xacts/s, 200 queries/s, xact 11 us, query 8 us, wait ${wait} us` })) };
      }
      case 'get-metric-widget-image': {
        const { start, end, period, metrics } = JSON.parse(arg(args, '--metric-widget'));
        assert.deepEqual([start, end, period], [window.holdStart, window.holdEnd, 60]);
        assert.ok(metrics.length > 0);
        return { MetricWidgetImage: png.toString('base64') };
      }
      case 'batch-get-traces': return { Traces: [{ Id: arg(args, '--trace-ids'), Segments: [] }] };
      default: throw new Error(`Unexpected AWS call ${args.slice(0, 2).join(' ')}`);
    }
  }
  return { runner, calls };
}

test('collects hold and full windows, saves evidence and snapshots the applied configuration', async (t) => {
  const { runner, calls } = collectionRunner();
  const { dir } = await fixture(t, runner);
  const result = await collectTier({ outputs, window, dir, shardTaskArns: [generatorArn], effective,
    indexInventory: inventory, imagesJson, seedCount: 13200 });
  assert.deepEqual(result.infra, { dbCpuPeak: 87, dbConnPeak: 31, ecsTasksPeak: 4, pgbouncerWaitUsPeak: 37,
    pgbouncerTransactionsPerSecondPeak: 44, generator: [{ taskId: 'g1', cpuPeak: 91, memoryPeak: 5,
      networkRxPeak: 5, networkTxPeak: 5 }], intervalSeconds: 60 });
  const { configSnapshot } = result;
  assert.deepEqual(configSnapshot.effective, effective);
  assert.deepEqual(configSnapshot.indexInventory, inventory);
  assert.deepEqual(configSnapshot.imagesJson, imagesJson);
  assert.equal(configSnapshot.seedCount, 13200);
  assert.equal(configSnapshot.dbInstanceClass, 'db.t4g.micro');
  assert.equal(configSnapshot.appTasksPeak, 101);
  assert.equal(configSnapshot.appMaxTasks, 5);
  assert.equal(configSnapshot.shards[0].definition.cpu, '512');
  assert.match(JSON.stringify(configSnapshot.overrides), /MAX_SECONDS.*360.*API_TOKEN.*\[redacted\]/);
  assert.doesNotMatch(JSON.stringify(configSnapshot), /private-test-token/);
  const evidence = JSON.parse(await readFile(join(dir, 'metrics.json'), 'utf8'));
  assert.deepEqual(evidence.window, window);
  assert.equal(evidence.full.db_cpu.length, 3);
  assert.equal(evidence.hold.db_cpu.length, 1);
  assert.equal(evidence.pgbouncer.length, 3);
  const metrics = new Set(evidence.queries.map(({ MetricStat: { Metric } }) => Metric.MetricName));
  for (const name of ['RunningTaskCount', 'CPUUtilization', 'MemoryUtilization', 'RequestCount',
    'HTTPCode_ELB_4XX_Count', 'HTTPCode_Target_5XX_Count', 'TargetResponseTime', 'NumberOfMessagesSent']) {
    assert.ok(metrics.has(name), name);
  }
  assert.equal(calls.filter((call) => call[1] === 'get-metric-data').length, 2);
  assert.equal(result.images.length, 5);
  for (const path of result.images) assert.deepEqual(await readFile(path), png);
  assert.equal(result.traces.length, 1);
  assert.equal(JSON.parse(await readFile(result.traces[0], 'utf8')).Traces[0].Id, `1-${traceId.slice(0, 8)}-${traceId.slice(8)}`);
});

test('uses per-task performance logs when standard Container Insights omits TaskId metrics', async (t) => {
  const { runner } = collectionRunner({ basicInsights: true });
  const { dir } = await fixture(t, runner);
  const result = await collectTier({ outputs, window, dir, shardTaskArns: [generatorArn], effective,
    indexInventory: inventory, imagesJson });
  assert.deepEqual(result.infra.generator, [{ taskId: 'g1', cpuPeak: 12, memoryPeak: 14,
    networkRxPeak: 16, networkTxPeak: 18 }]);
});

test('validates the inventory and all effective fields before calling AWS', async (t) => {
  const { runner, calls } = collectionRunner();
  const { dir } = await fixture(t, runner);
  const args = { outputs, window, dir, imagesJson, shardTaskArns: [], indexInventory: inventory, effective };
  await assert.rejects(collectTier({ ...args, indexInventory: undefined }), /indexInventory/);
  await assert.rejects(collectTier({ ...args, effective: { ...effective, verified: false } }), /verified/);
  for (const key of ['nginx', 'nginxSha256', 'pool', 'proxyDigest']) {
    await assert.rejects(collectTier({ ...args, effective: { ...effective, [key]: undefined } }), /verified/);
  }
  await assert.rejects(collectTier({ ...args, effective: { ...effective, nginxSha256: 'other' } }), /images\.json/);
  assert.deepEqual(calls, []);
});

test('AWS wrapper decodes JSON and returns text on request', async (t) => {
  await fixture(t, (_args, { json }) => ({ stdout: json ? '{"value":42}' : 'some text\n' }));
  assert.deepEqual(await aws(['ecs', 'describe-services']), { value: 42 });
  assert.equal(await aws(['ecs', 'describe-services'], { json: false }), 'some text\n');
});

test('AWS failures are single-line and redact literal and JSON-escaped secrets', async (t) => {
  const secret = 'private\nvalue';
  await fixture(t, () => {
    const error = new Error('raw command containing private data');
    error.stderr = `first\r\n${secret}\nsecond\u2028${JSON.stringify(secret)}`;
    throw error;
  });
  await assert.rejects(aws(['ecs', 'describe-services'], { secret: [secret] }), (error) => {
    assert.equal(error.message, 'AWS CLI failed: first [redacted] second "[redacted]"');
    assert.equal(error.cause, undefined);
    return true;
  });
});
