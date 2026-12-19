import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { isDeepStrictEqual } from 'node:util';
import { aws } from './aws.mjs';

const intervalSeconds = 60;
const insights = 'ECS/ContainerInsights';
const appLogs = '/eb-loadtest/app';
const poolPrefix = 'eb-loadtest pool config=';
const imageManifest = new URL('../private/stand/images.json', import.meta.url);
const poolKeys = ['max_client_conn', 'default_pool_size', 'reserve_pool_size', 'min_pool_size'];

const shortName = (value) => value.split('/').at(-1);
const isRecord = (value) => value && typeof value === 'object' && !Array.isArray(value);

function output(outputs, key) {
  const value = outputs[key];
  return isRecord(value) && Object.hasOwn(value, 'value') ? value.value : value;
}

async function manifest(source) {
  return isRecord(source) && !(source instanceof URL)
    ? source
    : JSON.parse(await readFile(source, 'utf8'));
}

function hasEffectiveSettings(settings) {
  return Boolean(settings?.proxyDigest && settings?.nginxSha256
    && isRecord(settings.nginx) && Object.keys(settings.nginx).length
    && isRecord(settings.pool) && Object.keys(settings.pool).length);
}

async function* pages(args, tokenKey, responseKey = tokenKey) {
  let token;
  const seen = new Set();
  do {
    // With auto-pagination disabled, this passes the native API token, even
    // for operations where the CLI exposes only its own --starting-token.
    const pagination = token ? ['--cli-input-json', JSON.stringify({ [tokenKey]: token })] : [];
    const page = await aws([...args, '--no-paginate', ...pagination]);
    yield page;
    token = page[responseKey];
    if (seen.has(token)) break;
    seen.add(token);
  } while (token);
}

async function describeService(outputs) {
  const response = await aws(['ecs', 'describe-services', '--cluster', output(outputs, 'cluster'),
    '--services', output(outputs, 'service')]);
  return response.services?.[0];
}

function deploymentState(service) {
  const deployments = service?.deployments ?? [];
  const [deployment] = deployments;
  return {
    deployments: deployments.length,
    rolloutState: deployment?.rolloutState ?? null,
    runningCount: deployment?.runningCount ?? service?.runningCount ?? null,
    desiredCount: deployment?.desiredCount ?? service?.desiredCount ?? null,
    pendingCount: deployment?.pendingCount ?? service?.pendingCount ?? null,
  };
}

async function describeTasks(cluster, arns) {
  const tasks = [];
  for (let offset = 0; offset < arns.length; offset += 100) {
    const response = await aws(['ecs', 'describe-tasks', '--cluster', cluster,
      '--tasks', ...arns.slice(offset, offset + 100)]);
    tasks.push(...(response.tasks ?? []));
  }
  return new Map(tasks.map((task) => [task.taskArn, task]));
}

async function taskDefinition(arn, cache) {
  if (!arn) return null;
  if (!cache.has(arn)) {
    const response = await aws(['ecs', 'describe-task-definition', '--task-definition', arn]);
    cache.set(arn, response.taskDefinition);
  }
  return cache.get(arn);
}

function poolSettings(entries) {
  const config = entries.find(([key]) => key === 'config')?.[1] ?? null;
  const poolEntries = entries.filter(([key]) => key !== 'config');
  const values = Object.fromEntries(poolEntries.map(([key, value]) => [key,
    /^\d+$/.test(value) && Number.isSafeInteger(Number(value)) ? Number(value) : null]));
  const unique = new Set(entries.map(([key]) => key)).size === entries.length;
  return { config, pool: unique ? values : null };
}

async function loggedSettings(taskId) {
  const args = ['logs', 'get-log-events', '--log-group-name', appLogs,
    '--log-stream-name', `pgbouncer/pgbouncer/${taskId}`, '--start-from-head'];
  try {
    for await (const page of pages(args, 'nextToken', 'nextForwardToken')) {
      for (const event of page.events ?? []) {
        const line = event.message.split(/\r?\n/).find((value) => value.startsWith(poolPrefix));
        if (line === undefined) continue;
        const fields = line.slice('eb-loadtest pool '.length).trim().split(/\s+/);
        if (!fields.every((field) => /^[a-z_]+=[^=]+$/.test(field))) return null;
        return poolSettings(fields.map((field) => field.split('=')));
      }
    }
  } catch (error) {
    if (!/\bResourceNotFoundException\b/.test(error.message)) throw error;
  }
  return null;
}

export async function verifyConfig({ outputs, imagesJson, tuningFile, config,
  timeoutSeconds = 900, pollSeconds = 15 }) {
  const { configs } = await manifest(imagesJson);
  const expected = configs && Object.hasOwn(configs, config) ? configs[config] : null;
  const { proxyDigest = null, nginx = null, nginxSha256 = null, pool = null } = expected ?? {};
  const tasks = [];
  const mismatches = [];
  const effective = { config, proxyDigest, nginx, nginxSha256, pool, tasks, verified: false };
  const result = { ok: false, effective, mismatches };
  function check(field, expectedValue, actualValue, taskId) {
    if (!isDeepStrictEqual(expectedValue, actualValue)) {
      mismatches.push({ ...(taskId ? { taskId } : {}), field, expected: expectedValue, actual: actualValue });
    }
  }
  if (!hasEffectiveSettings(expected) || !poolKeys.every((key) => Number.isSafeInteger(pool?.[key]))) {
    check('imagesJson', `complete build record for ${config}`, null);
    return result;
  }
  const tuning = await readFile(tuningFile).catch((error) => {
    if (error.code === 'ENOENT') return null;
    throw error;
  });
  const tuningSha256 = tuning && createHash('sha256').update(tuning).digest('hex');
  check('tuning', expected.tuningSha256, tuningSha256);
  if (mismatches.length) return result;

  if (![timeoutSeconds, pollSeconds].every((n) => Number.isFinite(n) && n >= 0)) {
    throw new RangeError('Convergence timeout and poll interval must be non-negative finite numbers');
  }
  const deadline = performance.now() + timeoutSeconds * 1000;
  let service;
  let state;
  for (;;) {
    service = await describeService(outputs);
    state = deploymentState(service);
    if (state.deployments === 1 && state.rolloutState === 'COMPLETED'
      && Number.isInteger(state.desiredCount) && state.runningCount === state.desiredCount
      && state.pendingCount === 0 && (service.pendingCount ?? 0) === 0
      && (service.runningCount ?? state.runningCount) === (service.desiredCount ?? state.desiredCount)) break;
    const remaining = deadline - performance.now();
    if (remaining <= 0) {
      check('convergence', 'one COMPLETED deployment with all desired tasks running and none pending', state);
      return result;
    }
    await delay(Math.min(pollSeconds * 1000, remaining));
  }

  const cluster = output(outputs, 'cluster');
  const arns = new Set();
  for await (const page of pages(['ecs', 'list-tasks', '--cluster', cluster,
    '--service-name', shortName(output(outputs, 'service')), '--desired-status', 'RUNNING'], 'nextToken')) {
    for (const arn of page.taskArns ?? []) arns.add(arn);
  }
  const expectedDefinition = service.deployments[0].taskDefinition ?? service.taskDefinition ?? null;
  if (!expectedDefinition) check('taskDefinitionArn', 'deployment task definition ARN', null);
  check('servingTaskCount', Math.max(1, state.desiredCount), arns.size);
  const described = await describeTasks(cluster, [...arns]);
  const definitions = new Map();
  for (const arn of arns) {
    const taskId = shortName(arn);
    const task = described.get(arn);
    if (!task) {
      check('task', 'described RUNNING task', null, taskId);
      continue;
    }
    if (task.lastStatus !== undefined) check('lastStatus', 'RUNNING', task.lastStatus, taskId);
    check('taskDefinitionArn', expectedDefinition, task.taskDefinitionArn ?? null, taskId);
    const runningDigest = task.containers?.find(({ name }) => name === 'proxy')?.imageDigest ?? null;
    check('proxyDigest', proxyDigest, runningDigest, taskId);
    const definition = await taskDefinition(task.taskDefinitionArn, definitions);
    const env = definition?.containerDefinitions?.find(({ name }) => name === 'pgbouncer')?.environment ?? [];
    const entries = env.filter(({ name }) => name === 'EB_TUNING_CONFIG' || name.startsWith('POOL_'));
    const settings = poolSettings(entries.map(({ name, value }) => [
      name === 'EB_TUNING_CONFIG' ? 'config' : name.slice(5).toLowerCase(), value,
    ]));
    check('config', config, settings.config, taskId);
    check('pool', pool, settings.pool, taskId);
    const logged = await loggedSettings(taskId);
    check('loggedPool', pool, logged?.pool ?? null, taskId);
    if (logged) check('loggedConfig', config, logged.config, taskId);
    tasks.push({ taskId, proxyDigest: runningDigest, pool: settings.pool, loggedPool: logged?.pool ?? null });
  }
  result.ok = effective.verified = mismatches.length === 0;
  return result;
}

function metric(Id, Namespace, MetricName, dimensions, Stat = 'Maximum') {
  const Dimensions = Object.entries(dimensions).map(([Name, Value]) => ({ Name, Value }));
  return { Id, MetricStat: { Metric: { Namespace, MetricName, Dimensions }, Period: intervalSeconds, Stat } };
}

function metricsFor({ cluster, service, dbId, queueName, loadBalancer, shards }) {
  const ecs = { ClusterName: cluster, ServiceName: service };
  const rds = { DBInstanceIdentifier: dbId };
  const alb = { LoadBalancer: loadBalancer };
  const sqs = { QueueName: queueName };
  const shardMetrics = {
    cpu: 'CpuUtilized', memory: 'MemoryUtilized', networkRx: 'NetworkRxBytes', networkTx: 'NetworkTxBytes',
  };
  return {
    database: [metric('db_cpu', 'AWS/RDS', 'CPUUtilization', rds),
      metric('db_connections', 'AWS/RDS', 'DatabaseConnections', rds)],
    service: [metric('ecs_tasks', insights, 'RunningTaskCount', ecs),
      metric('ecs_cpu', 'AWS/ECS', 'CPUUtilization', ecs), metric('ecs_memory', 'AWS/ECS', 'MemoryUtilization', ecs)],
    loadbalancer: [metric('alb_requests', 'AWS/ApplicationELB', 'RequestCount', alb, 'Sum'),
      metric('alb_4xx', 'AWS/ApplicationELB', 'HTTPCode_ELB_4XX_Count', alb, 'Sum'),
      metric('alb_5xx', 'AWS/ApplicationELB', 'HTTPCode_ELB_5XX_Count', alb, 'Sum'),
      metric('target_4xx', 'AWS/ApplicationELB', 'HTTPCode_Target_4XX_Count', alb, 'Sum'),
      metric('target_5xx', 'AWS/ApplicationELB', 'HTTPCode_Target_5XX_Count', alb, 'Sum'),
      metric('alb_latency', 'AWS/ApplicationELB', 'TargetResponseTime', alb, 'p95')],
    queue: [metric('sqs_visible', 'AWS/SQS', 'ApproximateNumberOfMessagesVisible', sqs),
      metric('sqs_in_flight', 'AWS/SQS', 'ApproximateNumberOfMessagesNotVisible', sqs),
      metric('sqs_age', 'AWS/SQS', 'ApproximateAgeOfOldestMessage', sqs),
      metric('sqs_sent', 'AWS/SQS', 'NumberOfMessagesSent', sqs, 'Sum'),
      metric('sqs_deleted', 'AWS/SQS', 'NumberOfMessagesDeleted', sqs, 'Sum')],
    generator: shards.flatMap(({ taskId, family }, i) => Object.entries(shardMetrics).map(([id, name]) =>
      metric(`shard_${i}_${id.toLowerCase()}`, insights, name,
        { ClusterName: cluster, TaskDefinitionFamily: family, TaskId: taskId }))),
  };
}

function timestamp(value) {
  // Accept ISO/Date values and epoch timestamps used by launch code.
  let ms;
  if (typeof value === 'number') ms = value < 1e12 ? value * 1000 : value;
  else if (value instanceof Date) ms = value.getTime();
  else ms = Date.parse(value);
  if (!Number.isFinite(ms)) throw new RangeError('Invalid collection window timestamp');
  return ms;
}

const iso = (ms) => new Date(ms).toISOString();

async function metricData(queries, start, end) {
  const series = Object.fromEntries(queries.map(({ Id }) => [Id, []]));
  // Bound the serialized CLI argument as well as respecting CloudWatch's limit.
  for (let offset = 0; offset < queries.length; offset += 40) {
    const batch = queries.slice(offset, offset + 40);
    const args = ['cloudwatch', 'get-metric-data', '--metric-data-queries', JSON.stringify(batch),
      '--start-time', iso(start), '--end-time', iso(end), '--scan-by', 'TimestampAscending'];
    for await (const page of pages(args, 'NextToken')) {
      for (const { Id, Timestamps = [], Values = [] } of page.MetricDataResults ?? []) {
        for (let i = 0; i < Timestamps.length; i++) {
          const time = timestamp(Timestamps[i]);
          if (time >= start && time < end && Number.isFinite(Values[i])) {
            series[Id].push({ time: iso(time), value: Values[i] });
          }
        }
      }
    }
  }
  return series;
}

async function filteredLogs(group, start, end, extra) {
  const events = [];
  const args = ['logs', 'filter-log-events', '--log-group-name', group,
    '--start-time', String(start), '--end-time', String(end), ...extra];
  for await (const page of pages(args, 'nextToken')) {
    events.push(...(page.events ?? []).filter((event) => event.timestamp >= start && event.timestamp < end));
  }
  return events;
}

async function poolStats(start, end) {
  const events = await filteredLogs(appLogs, start, end,
    ['--log-stream-name-prefix', 'pgbouncer/pgbouncer/', '--filter-pattern', '"stats:"']);
  return events.flatMap(({ timestamp: time, message, logStreamName }) => {
    const xacts = /\bstats:\s*(\d+)\s+xacts?\/s\b/.exec(message);
    const wait = /\bwait\s+(\d+)\s+us\b|\b(\d+)\s+us\s+wait\b/.exec(message);
    return xacts && wait ? [{ taskId: logStreamName ? shortName(logStreamName) : null, time: iso(time),
      transactionsPerSecond: Number(xacts[1]), waitUs: Number(wait[1] ?? wait[2]) }] : [];
  });
}

async function generatorLogMetrics(cluster, shards, full, hold, start, end, holdStart, holdEnd) {
  // Standard Container Insights publishes these fields to the performance log
  // group. Enhanced Container Insights also publishes the TaskId metrics.
  const names = { cpu: 'CpuUtilized', memory: 'MemoryUtilized',
    networkrx: 'NetworkRxBytes', networktx: 'NetworkTxBytes' };
  for (const [i, { taskId }] of shards.entries()) {
    const missing = Object.entries(names).filter(([key]) => !full[`shard_${i}_${key}`].length);
    if (!missing.length) continue;
    const events = await filteredLogs(`/aws/ecs/containerinsights/${cluster}/performance`, start, end,
      ['--filter-pattern', `{ ($.Type = "Task") && ($.TaskId = "${taskId}") }`]);
    for (const event of events) {
      const sample = JSON.parse(event.message);
      for (const [key, name] of missing) {
        if (!Number.isFinite(sample[name])) continue;
        const id = `shard_${i}_${key}`;
        const point = { time: iso(event.timestamp), value: sample[name], source: 'performance-log' };
        full[id].push(point);
        if (event.timestamp >= holdStart && event.timestamp < holdEnd) hold[id].push(point);
      }
    }
  }
}

const peak = (samples, value = ({ value }) => value) =>
  samples.reduce((highest, sample) => highest === null ? value(sample) : Math.max(highest, value(sample)), null);

async function writeJson(path, value) {
  await writeFile(path, `${JSON.stringify(value, null, 2)}\n`, { mode: 0o600 });
  return path;
}

async function widgetImages(dir, groups, start, end) {
  await mkdir(dir, { recursive: true });
  const paths = [];
  for (const [group, queries] of Object.entries(groups)) {
    for (let offset = 0; offset < queries.length; offset += 40) {
      const name = offset === 0 ? group : `${group}-${offset / 40 + 1}`;
      const metrics = queries.slice(offset, offset + 40).map(({ Id, MetricStat: { Metric, Stat } }) => [
        Metric.Namespace, Metric.MetricName, ...Metric.Dimensions.flatMap(({ Name, Value }) => [Name, Value]),
        { stat: Stat, label: Id },
      ]);
      const widget = { title: name, width: 1000, height: 400, start: iso(start), end: iso(end),
        period: intervalSeconds, metrics };
      const response = await aws(['cloudwatch', 'get-metric-widget-image', '--metric-widget', JSON.stringify(widget)]);
      if (!response.MetricWidgetImage) throw new Error(`CloudWatch returned no PNG for ${name}`);
      const path = join(dir, `${name}.png`);
      await writeFile(path, Buffer.from(response.MetricWidgetImage, 'base64'), { mode: 0o600 });
      paths.push(path);
    }
  }
  return paths;
}

async function traceEvidence(dir, start, end) {
  await mkdir(dir, { recursive: true });
  // The app's X-Ray service name is shared with production. Scope retrieval
  // to request IDs observed in the stand's log group, with a bounded sample.
  const args = ['logs', 'filter-log-events', '--log-group-name', appLogs,
    '--start-time', String(start), '--end-time', String(end), '--limit', '100',
    '--filter-pattern', '{ ($.msg = "request") && ($.trace_id = *) }'];
  const ids = new Set();
  let scannedPages = 0;
  for await (const page of pages(args, 'nextToken')) {
    for (const event of page.events ?? []) {
      if (event.timestamp < start || event.timestamp >= end) continue;
      const { trace_id: traceId } = JSON.parse(event.message);
      if (!/^[0-9a-f]{32}$/i.test(traceId)) continue;
      ids.add(`1-${traceId.slice(0, 8)}-${traceId.slice(8)}`.toLowerCase());
      if (ids.size === 5) break;
    }
    scannedPages += 1;
    if (ids.size === 5 || scannedPages === 5) break;
  }
  const traceIds = [...ids];
  const sampled = traceIds.length ? await aws(['xray', 'batch-get-traces', '--trace-ids', ...traceIds]) : { Traces: [] };
  return [await writeJson(join(dir, 'xray.json'), {
    start: iso(start), end: iso(end), sourceLogGroup: appLogs, scannedPages, traceIds, ...sampled,
  })];
}

function describeMetadata(definition) {
  return { arn: definition.taskDefinitionArn, cpu: definition.cpu, memory: definition.memory,
    images: Object.fromEntries((definition.containerDefinitions ?? []).map(({ name, image }) => [name, image])) };
}

function environmentOverrides(task) {
  return (task.overrides?.containerOverrides ?? []).map(({ name, environment = [] }) => ({
    name, environment: environment.map(({ name: key, value }) => ({ name: key,
      value: /password|secret|credential|authorization|api_?key|token$/i.test(key) ? '[redacted]' : value,
    })),
  }));
}

export async function collectTier({ outputs, window, dir, shardTaskArns, effective, indexInventory,
  imagesJson = output(outputs, 'imagesJson') ?? imageManifest, seedCount = output(outputs, 'seed_count') }) {
  if (effective?.verified !== true || !hasEffectiveSettings(effective)) {
    throw new Error('A verified effective configuration with nginx, nginxSha256, pool and proxyDigest is required');
  }
  if (indexInventory == null) throw new Error('indexInventory is required');
  const { start, holdStart, holdEnd, end } = Object.fromEntries(
    ['start', 'holdStart', 'holdEnd', 'end'].map((key) => [key, timestamp(window[key])]),
  );
  if (!(start <= holdStart && holdStart < holdEnd && holdEnd <= end)) throw new RangeError('Invalid collection window');
  const imagesRecord = await manifest(imagesJson);
  const imageSettings = imagesRecord.configs?.[effective.config];
  for (const field of ['proxyDigest', 'nginx', 'nginxSha256', 'pool']) {
    if (!isDeepStrictEqual(effective[field], imageSettings?.[field])) {
      throw new Error(`images.json does not match the verified effective configuration on ${field}`);
    }
  }

  const cluster = output(outputs, 'cluster');
  const clusterName = shortName(cluster);
  const dbId = output(outputs, 'db_id') ?? 'eb-loadtest';
  const queueName = shortName(output(outputs, 'queue_url') ?? 'eb-loadtest');
  const [service, db, generators] = await Promise.all([
    describeService(outputs), aws(['rds', 'describe-db-instances', '--db-instance-identifier', dbId]),
    describeTasks(cluster, shardTaskArns),
  ]);
  const targetGroup = service?.loadBalancers?.[0]?.targetGroupArn;
  if (!targetGroup) throw new Error('Stand service has no ALB target group');
  const targets = await aws(['elbv2', 'describe-target-groups', '--target-group-arns', targetGroup]);
  const albArn = targets.TargetGroups?.[0]?.LoadBalancerArns?.[0];
  if (!albArn) throw new Error('Stand target group has no load balancer');
  const loadBalancer = albArn.split('loadbalancer/')[1];
  const definitions = new Map();
  const appDefinition = await taskDefinition(service.taskDefinition ?? service.deployments?.[0]?.taskDefinition, definitions);
  if (!appDefinition) throw new Error('Stand service has no task definition');
  const shards = [];
  for (const arn of shardTaskArns) {
    const task = generators.get(arn);
    if (!task) throw new Error(`Generator task ${shortName(arn)} could not be described`);
    const definition = await taskDefinition(task.taskDefinitionArn, definitions);
    if (!definition) throw new Error(`Generator task ${shortName(arn)} has no task definition`);
    shards.push({ taskId: shortName(arn), taskArn: arn,
      family: definition.family ?? shortName(task.taskDefinitionArn).split(':')[0], definition: describeMetadata(definition),
      overrides: environmentOverrides(task) });
  }

  const groups = metricsFor({ cluster: clusterName, service: service.serviceName ?? shortName(output(outputs, 'service')),
    dbId, queueName, loadBalancer, shards });
  const queries = Object.values(groups).flat();
  const [hold, full, pgbouncer] = await Promise.all([
    metricData(queries, holdStart, holdEnd), metricData(queries, start, end), poolStats(start, end),
  ]);
  await generatorLogMetrics(clusterName, shards, full, hold, start, end, holdStart, holdEnd);
  const holdPool = pgbouncer.filter(({ time }) => timestamp(time) >= holdStart && timestamp(time) < holdEnd);
  const infra = {
    dbCpuPeak: peak(hold.db_cpu), dbConnPeak: peak(hold.db_connections), ecsTasksPeak: peak(hold.ecs_tasks),
    pgbouncerWaitUsPeak: peak(holdPool, ({ waitUs }) => waitUs),
    pgbouncerTransactionsPerSecondPeak: peak(holdPool, ({ transactionsPerSecond }) => transactionsPerSecond),
    generator: shards.map(({ taskId }, i) => ({ taskId, cpuPeak: peak(hold[`shard_${i}_cpu`]),
      memoryPeak: peak(hold[`shard_${i}_memory`]), networkRxPeak: peak(hold[`shard_${i}_networkrx`]),
      networkTxPeak: peak(hold[`shard_${i}_networktx`]) })),
    intervalSeconds,
  };
  const stand = output(outputs, 'stand_config');
  const configSnapshot = {
    commit: imagesRecord.commit, digests: imageSettings.digests, imagesJson: imagesRecord, effective, indexInventory,
    sizes: stand?.sizes, stand, appMinTasks: stand?.appMinTasks, appMaxTasks: stand?.appMaxTasks,
    appTasksPeak: peak(full.ecs_tasks), dbInstanceClass: db.DBInstances?.[0]?.DBInstanceClass ?? stand?.dbInstanceClass,
    seedCount: seedCount ?? indexInventory.seedCount,
    service: { name: service.serviceName, desiredCount: service.desiredCount, task: describeMetadata(appDefinition) },
    shards: shards.map(({ overrides, ...shard }) => shard),
    overrides: shards.map(({ taskId, overrides }) => ({ taskId, overrides })),
  };
  await mkdir(dir, { recursive: true });
  const boundaries = { start: iso(start), holdStart: iso(holdStart), holdEnd: iso(holdEnd), end: iso(end) };
  await writeJson(join(dir, 'metrics.json'), { window: boundaries, intervalSeconds, queries, hold, full, pgbouncer });
  await writeJson(join(dir, 'config.json'), configSnapshot);
  const evidence = await Promise.allSettled([
    widgetImages(join(dir, 'images'), groups, holdStart, holdEnd),
    traceEvidence(join(dir, 'traces'), holdStart, holdEnd),
  ]);
  for (const item of evidence) if (item.status === 'rejected') throw item.reason;
  const [{ value: images }, { value: traces }] = evidence;
  return { infra, configSnapshot, images, traces };
}
