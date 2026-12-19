import { execFile } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { plan } from '../lib/plan.js';
import { aws } from './aws.mjs';
import {
  estimateAttempt, fixedReservation, initLedger, notRunReason, readLedger, reserveWithinCap, settle,
} from './budget.mjs';
import { collectTier, verifyConfig } from './collect.mjs';
import { publish, render } from './report.mjs';
import { classify, saturated, summarizeK6, tuningTarget } from './summarize.mjs';

const exec = promisify(execFile);
const repoRoot = fileURLToPath(new URL('../../', import.meta.url));
const privateDir = fileURLToPath(new URL('../private/stand/', import.meta.url));
const suiteDir = fileURLToPath(new URL('../', import.meta.url));
const tuningDirDefault = fileURLToPath(new URL('../../infra/loadtest/tuning/', import.meta.url));

const CAP_USD = 60;
const START_DELAY_SECONDS = 180;
const LATE_START_SECONDS = 30;
const SEED_SESSIONS = 13_200;
const SEED_PER_TASK = 1_100;
const SEED_BROWSER = 8;
const ALL_KINDS = ['migrate', 'seed', 'indexes', 'inventory'];
const DEFAULT_SECONDS = { migrate: 900, seed: 2_400, indexes: 1_800, inventory: 300 };
const MODULES = {
  migrate: ['discover.migrate'],
  seed: ['loadtest.stand.seed'],
  indexes: ['loadtest.stand.seed', '--apply-indexes'],
  inventory: ['loadtest.stand.seed', '--inventory'],
};
const INT = /^(?:0|[1-9]\d*)$/;
const FLAGS = {
  '--offset': INT, '--count': INT, '--browser': INT,
  '--bucket': /^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$/,
  '--run': /^[A-Za-z0-9_-]+$/, '--label': /^[A-Za-z0-9_-]+$/,
};

export class UsageError extends Error {}
export class BudgetRefused extends Error {}
export class StandExpired extends Error {}
export class AwsFailure extends Error {}
export class ConfigNotVerified extends Error {}
const EXIT = new Map([[UsageError, 2], [BudgetRefused, 3], [StandExpired, 4], [AwsFailure, 5], [ConfigNotVerified, 6]]);

export function oneoffCommand(kind, maxSeconds, args = []) {
  if (!Object.hasOwn(MODULES, kind)) throw new TypeError(`Unknown one-off kind: ${kind}`);
  if (!Number.isInteger(maxSeconds) || maxSeconds < 60 || maxSeconds > 14_400) {
    throw new RangeError('maxSeconds must be an integer from 60 to 14400');
  }
  if (!Array.isArray(args) || args.length % 2 !== 0) throw new TypeError('args must be flag/value pairs');
  const seen = new Set();
  for (let i = 0; i < args.length; i += 2) {
    const [flag, value] = [args[i], args[i + 1]];
    if (typeof flag !== 'string' || !Object.hasOwn(FLAGS, flag)) throw new TypeError(`Flag not allowed: ${flag}`);
    if (seen.has(flag)) throw new TypeError(`Duplicate flag: ${flag}`);
    seen.add(flag);
    if (typeof value !== 'string' || !FLAGS[flag].test(value)) throw new TypeError(`Invalid value for ${flag}`);
  }
  return [String(maxSeconds), 'python', '-B', '-m', ...MODULES[kind], ...args];
}

const out = (outputs, key) => {
  const entry = outputs?.[key];
  return entry !== null && typeof entry === 'object' && Object.hasOwn(entry, 'value') ? entry.value : entry;
};
const readJson = async (path) => JSON.parse(await readFile(path, 'utf8'));
const writeJson = (path, value) => writeFile(path, `${JSON.stringify(value, null, 2)}\n`, { mode: 0o600 });
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function createRunner({
  outputs, dir = privateDir, pricing, tiersConfig, tuningDir = tuningDirDefault, suitePath = suiteDir,
  now = () => Date.now(), sleep = pause, pollMs = 15_000, deps = {}, env = process.env,
  log = (line) => console.log(line),
}) {
  const d = { verifyConfig, collectTier, summarizeK6, ...deps };
  const ledgerPath = join(dir, 'ledger.json');
  const imagesPath = join(dir, 'images.json');
  const tierNames = Object.keys(tiersConfig.tiers);
  const open = new Set();
  const getPricing = () => pricing ?? JSON.parse(readFileSync(
    new URL('../../infra/loadtest/pricing.json', import.meta.url), 'utf8'));
  const standConfig = () => existsSync(ledgerPath) ? readLedger(ledgerPath).stand : out(outputs, 'stand_config');
  const bucket = () => out(outputs, 'results_bucket');

  async function state() {
    const path = join(dir, 'state.json');
    if (!existsSync(path)) throw new UsageError('Run init first');
    return readJson(path);
  }

  function shardPlan(tier, vusPerShard, arrivalRate) {
    const extra = arrivalRate === undefined ? {} : { ARRIVAL_RATE: String(arrivalRate) };
    const full = plan(tiersConfig, { TIER: tier, ...extra });
    const cap = Math.max(1, standConfig().generatorMaxTasks - 1);
    const shards = Math.min(cap, Math.max(1, Math.ceil(full.protocolVus / vusPerShard)));
    const loads = Array.from({ length: shards }, (_, i) =>
      plan(tiersConfig, { TIER: tier, SHARD: `${i + 1}/${shards}`, ROLE: 'protocol', ...extra }));
    return { full, shards, loads, plannedStarts: full.ratePerMinute * full.hold / 60,
      maxSeconds: Math.min(14_400, full.duration + full.gracefulStop + 120) };
  }

  const vusPerShardEnv = () => {
    const value = Number(env.VUS_PER_SHARD ?? 2_000);
    if (!Number.isInteger(value) || value < 1) throw new UsageError('VUS_PER_SHARD must be a positive integer');
    return value;
  };

  function estimate(kind, params) {
    const stand = standConfig();
    if (kind === 'tier') {
      return estimateAttempt('tier', { maxSeconds: params.maxSeconds, shards: params.shards,
        startDelaySeconds: START_DELAY_SECONDS, plan: params.plan }, stand, getPricing());
    }
    return estimateAttempt(kind, { maxSeconds: params.maxSeconds, tasks: params.argsList.length }, stand, getPricing());
  }

  const networkFor = (securityGroup) => JSON.stringify({ awsvpcConfiguration: {
    subnets: out(outputs, 'subnets'), securityGroups: [out(outputs, securityGroup)], assignPublicIp: 'DISABLED' } });

  async function describe(arns) {
    const tasks = [];
    for (let i = 0; i < arns.length; i += 100) {
      const response = await aws(['ecs', 'describe-tasks', '--cluster', out(outputs, 'cluster'),
        '--tasks', ...arns.slice(i, i + 100)]);
      tasks.push(...(response?.tasks ?? []));
    }
    return tasks;
  }

  // The only caller of `ecs run-task`.
  async function runTask(spec) {
    const response = await aws(['ecs', 'run-task', '--cluster', out(outputs, 'cluster'),
      '--task-definition', out(outputs, 'task_definitions')[spec.definition], '--count', '1',
      '--started-by', 'eb-loadtest-runner', '--tags', 'key=Stand,value=eb-loadtest', ...spec.placement,
      '--network-configuration', networkFor(spec.securityGroup),
      '--overrides', JSON.stringify({ containerOverrides: spec.containers })]);
    if (response?.failures?.length || !response?.tasks?.[0]?.taskArn) {
      throw new AwsFailure('ecs run-task did not start the task');
    }
    return response.tasks[0].taskArn;
  }

  async function waitStopped(arns, limitSeconds) {
    const deadline = now() + limitSeconds * 1000;
    for (;;) {
      const tasks = await describe(arns);
      if (tasks.length === arns.length && tasks.every((task) => task.lastStatus === 'STOPPED')) return tasks;
      if (now() > deadline) throw new AwsFailure('Timed out waiting for tasks to stop');
      await sleep(pollMs);
    }
  }

  function envList(values) {
    return Object.entries(values).map(([name, value]) => ({ name, value: String(value) }));
  }

  // kind: migrate|seed|indexes|inventory|tier.
  async function launch(kind, params) {
    const ledger = existsSync(ledgerPath) ? readLedger(ledgerPath) : null;
    if (!ledger) throw new UsageError('Run init first');
    const isTier = kind === 'tier';
    if (!isTier && !ALL_KINDS.includes(kind)) throw new TypeError(`Unknown launch kind: ${kind}`);
    const maxSeconds = params.maxSeconds ?? DEFAULT_SECONDS[kind];
    let specs;
    if (isTier) {
      if (!Number.isInteger(maxSeconds)) throw new RangeError('MAX_SECONDS must be an integer');
      const { tier, config, startAt, run } = params;
      const base = { BASE_URL: out(outputs, 'alb_url'), TLS_INSECURE: '1', EARLY_ABORT: '0', TIER: tier,
        START_AT: startAt, MAX_SECONDS: maxSeconds };
      const names = [...Array.from({ length: params.shards }, (_, i) => ({ role: 'protocol', name: `p${i + 1}`,
        shard: `${i + 1}/${params.shards}` })), { role: 'browser', name: 'browser', shard: '1/1' }];
      specs = names.map(({ role, name, shard }) => ({
        name, definition: role, securityGroup: 'generator_sg',
        placement: ['--capacity-provider-strategy', 'capacityProvider=FARGATE_SPOT,weight=1'],
        containers: [
          { name: 'fetch', environment: envList({ RUN: run, TOKENS_KEY: `${run}/tokens/${tier}/${name}.json` }) },
          { name: 'k6', environment: envList({ ...base, SHARD: shard,
            ...(role === 'protocol' && params.arrivalRate !== undefined ? { ARRIVAL_RATE: params.arrivalRate } : {}) }) },
          { name: 'upload', environment: envList({ RUN: run, OUTPUT_PREFIX: `${run}/results/${tier}-${config}-a${params.attempt}/${name}` }) },
        ],
      }));
    } else {
      specs = params.argsList.map((args) => ({
        definition: kind, securityGroup: 'oneoff_sg', placement: ['--launch-type', 'FARGATE'],
        containers: [{ name: kind, command: oneoffCommand(kind, maxSeconds, args) }],
      }));
    }
    const attempt = params.attempt ?? 1 + ledger.entries.filter((e) =>
      e.kind === kind && e.tier === params.tier && e.config === params.config).length;
    const id = `${kind}${params.tier ? `-${params.tier}` : ''}${params.config ? `-${params.config}` : ''}-${attempt}-${randomUUID().slice(0, 8)}`;
    const verdict = reserveWithinCap(ledgerPath, getPricing(), {
      id, kind, tier: params.tier, config: params.config, attempt,
      estimateUsd: estimate(kind, { ...params, maxSeconds }), startedAt: new Date(now()).toISOString(),
    }, CAP_USD);
    if (!verdict.allowed) throw new BudgetRefused(`Budget cap: ${verdict.remainingUsd} USD remaining`);
    open.add(id);
    const arns = [];
    for (const spec of specs) arns.push(await runTask(spec));
    const billed = maxSeconds + 30 + (isTier ? START_DELAY_SECONDS : 0) + 900;
    const tasks = await waitStopped(arns, billed);
    const interrupted = tasks.some((task) => /spot/i.test(task.stoppedReason ?? ''));
    const failed = !isTier && tasks.some((task) => (task.containers ?? []).some((c) => c.name === kind && c.exitCode !== 0));
    const status = interrupted ? 'interrupted' : failed ? 'failed' : 'done';
    settle(ledgerPath, id, { status });
    open.delete(id);
    if (failed) throw new AwsFailure(`${kind} task failed`);
    return { id, attempt, status, arns, tasks };
  }

  const s3 = (args) => aws(['s3', 'cp', ...args, '--only-show-errors'], { json: false });

  async function inventory(label) {
    const { run } = await state();
    await launch('inventory', { argsList: [['--label', label, '--bucket', bucket(), '--run', run]] });
    await mkdir(join(dir, 'inventory'), { recursive: true, mode: 0o700 });
    const file = join(dir, 'inventory', `${label}.json`);
    await s3([`s3://${bucket()}/${run}/inventory/${label}.json`, file]);
    return readJson(file);
  }

  async function init() {
    const stand = out(outputs, 'stand_config');
    await mkdir(dir, { recursive: true, mode: 0o700 });
    initLedger(ledgerPath, stand, getPricing());
    const run = `run-${String(stand.createdAt).replace(/[^0-9]/g, '')}`;
    await writeJson(join(dir, 'state.json'), { run, vusPerShard: vusPerShardEnv() });
    log(`Ledger created for ${run}`);
    return 0;
  }

  function planCommand(tuningTier = tierNames.at(-1), rehearsalRate = 0.1) {
    const stand = standConfig();
    const prices = getPricing();
    const fixed = fixedReservation(stand, prices);
    const vus = vusPerShardEnv();
    let total = fixed;
    const line = (label, usd) => { total += usd; log(`${label}: $${usd.toFixed(2)}`); };
    log(`Fixed reservation: $${fixed.toFixed(2)}`);
    const one = (kind, tasks = 1) => estimate(kind, { maxSeconds: DEFAULT_SECONDS[kind], argsList: Array(tasks).fill([]) });
    const tierCost = (tier, rate) => { const s = shardPlan(tier, vus, rate);
      return estimate('tier', { maxSeconds: s.maxSeconds, shards: s.shards, plan: s.full }); };
    line('migrate', one('migrate'));
    line(`rehearsal ${tierNames[0]} at arrival rate ${rehearsalRate}`, one('inventory') + tierCost(tierNames[0], rehearsalRate));
    line(`seed (${SEED_SESSIONS / SEED_PER_TASK} tasks)`, one('seed', SEED_SESSIONS / SEED_PER_TASK));
    for (const tier of tierNames) { line(`inventory ${tier}`, one('inventory')); line(`tier ${tier}`, tierCost(tier)); }
    line('indexes', one('indexes'));
    line('inventory after-indexes', one('inventory'));
    line(`tuning tier ${tuningTier}`, tierCost(tuningTier));
    log(`Total: $${total.toFixed(2)} of $${CAP_USD}`);
    return total > CAP_USD ? 3 : 0;
  }

  async function seed() {
    const { run, vusPerShard } = await state();
    await launch('migrate', { argsList: [[]] });
    const tasks = SEED_SESSIONS / SEED_PER_TASK;
    const argsList = Array.from({ length: tasks }, (_, i) => ['--offset', String(i * SEED_PER_TASK),
      '--count', String(SEED_PER_TASK), '--browser', String(i === 0 ? SEED_BROWSER : 0),
      '--bucket', bucket(), '--run', run]);
    await launch('seed', { argsList });
    const sessions = new Set();
    const browser = [];
    const tmp = join(dir, 'tmp-seed');
    await mkdir(tmp, { recursive: true, mode: 0o700 });
    try {
      for (let i = 0; i < tasks; i++) {
        const file = join(tmp, `${i}.json`);
        await s3([`s3://${bucket()}/${run}/seed/${i * SEED_PER_TASK}.json`, file]);
        const fragment = await readJson(file);
        for (const token of fragment.sessions ?? []) sessions.add(token);
        browser.push(...(fragment.browser ?? []));
        await rm(file, { force: true });
      }
      const pool = [...sessions];
      if (pool.length < SEED_SESSIONS || browser.length < SEED_BROWSER) {
        throw new AwsFailure('Seed fragments are incomplete');
      }
      for (const tier of tierNames) {
        const { loads } = shardPlan(tier, vusPerShard);
        let cursor = 0;
        const slices = loads.map((load, i) => {
          const slice = { name: `p${i + 1}`, body: { sessions: pool.slice(cursor, cursor + load.protocolVus) } };
          cursor += load.protocolVus;
          return slice;
        });
        slices.push({ name: 'browser', body: { sessions: [], browser: browser.slice(0, SEED_BROWSER) } });
        for (const { name, body } of slices) {
          const file = join(tmp, 'slice.json');
          await writeJson(file, body);
          try { await s3([file, `s3://${bucket()}/${run}/tokens/${tier}/${name}.json`]); } finally { await rm(file, { force: true }); }
        }
      }
    } finally {
      await rm(tmp, { recursive: true, force: true });
    }
    for (const file of ['hybrid.js', 'protocol.js', 'browser.js', 'tiers.json']) {
      await s3([join(suitePath, file), `s3://${bucket()}/${run}/suite/${file}`]);
    }
    await s3([join(suitePath, 'lib'), `s3://${bucket()}/${run}/suite/lib/`, '--recursive']);
    log('Seed complete; suite uploaded');
    return 0;
  }

  async function resultsDir() {
    const path = join(dir, 'results');
    await mkdir(path, { recursive: true, mode: 0o700 });
    return path;
  }

  async function writeNotRun(fromTier, config) {
    const index = tierNames.indexOf(fromTier);
    const results = await resultsDir();
    for (const [i, tier] of tierNames.entries()) {
      if (i < index) continue;
      const last = tierNames[i - 1] ?? fromTier;
      await writeJson(join(results, `${tier}-${config}.json`),
        { tier, status: 'not_run', reason: notRunReason(i === 0 ? tier : last) });
    }
  }

  async function runTier(tier, config, arrivalRate) {
    const stand = standConfig();
    if (Date.parse(stand.expiresAt) <= now()) throw new StandExpired('The stand has expired');
    const { run, vusPerShard } = await state();
    const verified = await d.verifyConfig({ outputs, imagesJson: imagesPath,
      tuningFile: join(tuningDir, `${config}.json`), config });
    if (!verified.ok) {
      for (const m of verified.mismatches) log(`Mismatch ${m.taskId ?? ''} ${m.field}: expected ${JSON.stringify(m.expected)}, actual ${JSON.stringify(m.actual)}`);
      throw new ConfigNotVerified('Configuration not verified');
    }
    const sp = shardPlan(tier, vusPerShard, arrivalRate);
    let launched;
    let startAt;
    let indexInventory;
    try {
      indexInventory = await inventory(`${tier}-${config}`);
      for (let tries = 0; tries < 2; tries++) {
        startAt = Math.floor(now() / 1000) + START_DELAY_SECONDS;
        launched = await launch('tier', { tier, config, shards: sp.shards, plan: sp.full, maxSeconds: sp.maxSeconds,
          startAt, run, arrivalRate });
        if (launched.status !== 'interrupted') break;
      }
    } catch (error) {
      if (error instanceof BudgetRefused) {
        if (config === 'before') await writeNotRun(tier, 'before');
        throw error;
      }
      throw error;
    }
    const late = launched.tasks.some((task) => {
      const started = typeof task.startedAt === 'number' ? task.startedAt * 1000 : Date.parse(task.startedAt);
      return Number.isFinite(started) && started > startAt * 1000 + LATE_START_SECONDS * 1000;
    });
    const base = join(await resultsDir(), `${tier}-${config}`);
    const names = [...sp.loads.map((_, i) => `p${i + 1}`), 'browser'];
    const files = [];
    for (const name of names) {
      const local = join(base, name);
      await mkdir(local, { recursive: true, mode: 0o700 });
      await s3([`s3://${bucket()}/${run}/results/${tier}-${config}-a${launched.attempt}/${name}/`, local, '--recursive']);
      files.push(join(local, 'metrics.json.gz'));
    }
    const holdStart = (startAt + sp.full.ramp) * 1000;
    const summary = await d.summarizeK6(files, { holdStart, holdEnd: holdStart + sp.full.hold * 1000,
      plannedStarts: sp.plannedStarts, expectedShards: names.length }, out(outputs, 'alb_url'));
    const resultPath = join(await resultsDir(), `${tier}-${config}.json`);
    if (!summary.shardsComplete) {
      await writeJson(resultPath, { tier, status: 'incomplete', summary, coverageDegraded: late,
        ...(arrivalRate === undefined ? {} : { arrivalRateOverride: arrivalRate }) });
      throw new AwsFailure(`Incomplete k6 results for ${tier}; partial results kept`);
    }
    const collected = await d.collectTier({ outputs, window: { start: startAt * 1000, holdStart,
      holdEnd: holdStart + sp.full.hold * 1000, end: (startAt + sp.full.duration) * 1000 },
    dir: join(base, 'collect'), shardTaskArns: launched.arns, effective: verified.effective, indexInventory,
    imagesJson: imagesPath });
    const status = classify(summary);
    const override = arrivalRate === undefined ? {} : { arrivalRateOverride: arrivalRate };
    if (collected.configSnapshot) Object.assign(collected.configSnapshot, override);
    await writeJson(resultPath, { tier, status, summary, ...collected, ...override, coverageDegraded: late,
      saturated: saturated(collected.infra, collected.configSnapshot?.appMaxTasks) });
    log(`${tier} (${config}): ${status}${late ? ' (coverage degraded)' : ''}`);
    return status;
  }

  async function all(config) {
    for (const tier of tierNames) await runTier(tier, config);
    return 0;
  }

  async function loadResults() {
    const results = await resultsDir();
    const read = (name) => existsSync(join(results, name)) ? readJson(join(results, name)) : null;
    const before = (await Promise.all(tierNames.map((t) => read(`${t}-before.json`)))).filter(Boolean);
    return { before, after: (await Promise.all(tierNames.map((t) => read(`${t}-after.json`)))).filter(Boolean) };
  }

  async function tune(confirmed) {
    const { before } = await loadResults();
    const target = tuningTarget(before);
    if (!target) { log('No tuning target: no tier breached or saturated'); return 0; }
    if (!confirmed) {
      log(`Tuning target: ${target}`);
      log('1. Edit infra/loadtest/tuning/after.json');
      log('2. Run infra/loadtest/images/build.sh --commit <sha> --config after');
      log('3. Run the phase-3 terraform apply with both var-files, then rerun with --confirm-applied');
      return 0;
    }
    const verified = await d.verifyConfig({ outputs, imagesJson: imagesPath,
      tuningFile: join(tuningDir, 'after.json'), config: 'after' });
    if (!verified.ok) {
      for (const m of verified.mismatches) log(`Mismatch ${m.taskId ?? ''} ${m.field}: expected ${JSON.stringify(m.expected)}, actual ${JSON.stringify(m.actual)}`);
      throw new ConfigNotVerified('Configuration not verified');
    }
    await launch('indexes', { argsList: [[]] });
    await inventory('after-indexes');
    await runTier(target, 'after');
    return 0;
  }

  async function reap() {
    const file = join(dir, 'reap-response.json');
    await aws(['lambda', 'invoke', '--function-name', out(outputs, 'reaper_function'),
      '--cli-binary-format', 'raw-in-base64-out', '--payload', JSON.stringify({ mode: 'reap', reason: 'runner' }), file]);
    log('Reaper invoked');
    return 0;
  }

  async function ledgerCommand(measured) {
    if (measured) {
      const [id, usd] = measured.split(':');
      const value = Number(usd);
      if (!id || usd === '' || !Number.isFinite(value) || value < 0) throw new UsageError('--measured needs <id>:<usd>');
      if (id === 'total') {
        await mkdir(dir, { recursive: true, mode: 0o700 });
        await writeJson(join(dir, 'run.json'), { reconciledTotalUsd: value });
      } else {
        const entry = readLedger(ledgerPath).entries.find((e) => e.id === id);
        if (!entry) throw new UsageError('Unknown ledger entry');
        settle(ledgerPath, id, { status: entry.status === 'reserved' ? 'crashed' : entry.status, measuredUsd: value });
      }
    }
    const ledger = readLedger(ledgerPath);
    const fixed = fixedReservation(ledger.stand, getPricing());
    const spent = ledger.entries.reduce((sum, e) => sum + (e.measuredUsd ?? e.estimateUsd), 0);
    for (const e of ledger.entries) log(`${e.id} ${e.status} ${e.measuredUsd ?? e.estimateUsd}${e.measuredUsd === undefined ? ' (estimate)' : ''}`);
    log(`Fixed ${fixed.toFixed(2)} + attempts ${spent.toFixed(2)} = ${(fixed + spent).toFixed(2)} of ${CAP_USD}`);
    return 0;
  }

  async function report(doPublish) {
    const { before, after } = await loadResults();
    const { run } = await state();
    const total = existsSync(join(dir, 'run.json')) ? (await readJson(join(dir, 'run.json'))).reconciledTotalUsd : undefined;
    const attempts = readLedger(ledgerPath).entries.map(({ id, kind, tier, config, attempt, status, measuredUsd }) =>
      ({ id, kind, tier, config, attempt, status, measuredUsd }));
    const inventories = {};
    const afterInv = join(dir, 'inventory', 'after-indexes.json');
    if (existsSync(afterInv)) inventories['after-indexes'] = await readJson(afterInv);
    const results = [...before, ...after];
    const rendered = render(results, { tiersConfig, run: { id: run, reconciledTotalUsd: total, attempts }, inventories });
    const target = join(dir, 'report');
    await mkdir(target, { recursive: true, mode: 0o700 });
    for (const [name, text] of Object.entries(rendered)) await writeFile(join(target, `${name}.md`), `${text}\n`);
    log(`Report fragments written to ${target}`);
    if (doPublish) for (const link of await publish(results, run)) log(link);
    return 0;
  }

  async function cleanup() {
    if (!open.size) return;
    for (const id of open) {
      try { settle(ledgerPath, id, { status: 'crashed' }); } catch { /* keep going */ }
    }
    open.clear();
    try { await reap(); } catch (error) { log(`Reap failed: ${error.message}`); }
  }

  function parse(argv) {
    const [command, ...rest] = argv;
    const opts = { positional: [] };
    for (let i = 0; i < rest.length; i++) {
      const arg = rest[i];
      if (['--tier', '--config', '--measured', '--arrival-rate'].includes(arg)) {
        if (rest[i + 1] === undefined) throw new UsageError(`${arg} needs a value`);
        opts[arg.slice(2)] = rest[++i];
      } else if (['--confirm-applied', '--publish'].includes(arg)) opts[arg.slice(2)] = true;
      else if (arg.startsWith('--')) throw new UsageError(`Unknown option ${arg}`);
      else opts.positional.push(arg);
    }
    const config = opts.config ?? 'before';
    if (!['before', 'after'].includes(config)) throw new UsageError('--config must be before or after');
    const tier = command === 'tier' ? opts.positional[0] : opts.tier;
    if (tier !== undefined && !tierNames.includes(tier)) throw new UsageError(`Unknown tier ${tier}`);
    let arrivalRate;
    if (opts['arrival-rate'] !== undefined) {
      if (command !== 'tier' && command !== 'plan') throw new UsageError('--arrival-rate applies to tier and plan');
      const raw = opts['arrival-rate'];
      arrivalRate = /^(?:\d+(?:\.\d+)?|\.\d+)$/.test(raw) ? Number(raw) : NaN;
      if (!(arrivalRate >= 1 / 60 && arrivalRate <= 1000)) {
        throw new UsageError('--arrival-rate must be a decimal from 1/60 to 1000');
      }
    }
    return { command, opts, config, tier, arrivalRate };
  }

  async function run(argv) {
    try {
      const { command, opts, config, tier, arrivalRate } = parse(argv);
      switch (command) {
        case 'init': return await init();
        case 'plan': return planCommand(tier, arrivalRate);
        case 'seed': return await seed();
        case 'tier':
          if (!tier) throw new UsageError('tier needs a tier name');
          await runTier(tier, config, arrivalRate);
          return 0;
        case 'all': return await all(config);
        case 'tune': return await tune(opts['confirm-applied'] === true);
        case 'report': return await report(opts.publish === true);
        case 'ledger': return await ledgerCommand(opts.measured);
        case 'reap': return await reap();
        default: throw new UsageError('Usage: run.mjs init|plan|seed|tier|all|tune|report|ledger|reap');
      }
    } catch (error) {
      log(`Error: ${error.message}`);
      await cleanup();
      for (const [type, code] of EXIT) if (error instanceof type) return code;
      return 5;
    }
  }

  return { run, launch, cleanup, init, planCommand };
}

async function main() {
  const { stdout } = await exec('terraform', ['-chdir=infra/loadtest', 'output', '-json'],
    { cwd: repoRoot, windowsHide: true, maxBuffer: 16 * 1024 * 1024 });
  const tiersConfig = JSON.parse(readFileSync(new URL('../tiers.json', import.meta.url), 'utf8'));
  const runner = createRunner({ outputs: JSON.parse(stdout), tiersConfig });
  process.once('SIGINT', async () => {
    await runner.cleanup();
    process.exit(5);
  });
  process.exitCode = await runner.run(process.argv.slice(2));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((error) => {
    console.error(`Error: ${error.message}`);
    process.exit(5);
  });
}
