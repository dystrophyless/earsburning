// Shared by k6 and the cost preflight.
export function number(env, name, fallback, min, max) {
  const raw = env[name] ?? fallback;
  const value = Number(raw);
  if (raw == null || String(raw).trim() === '' || !Number.isFinite(value) || value < min || value > max) {
    throw new Error(`${name} must be between ${min} and ${max}`);
  }
  return value;
}

function seconds(value) {
  if (!/^[1-9]\d*[sm]$/.test(value)) throw new Error('Duration must be whole seconds or minutes');
  return parseInt(value, 10) * (value.endsWith('m') ? 60 : 1);
}

export function targetOrigin(raw = 'http://127.0.0.1:8767') {
  const match = /^https?:\/\/([a-z0-9.-]+)(?::[0-9]{1,5})?\/?$/i.exec(raw);
  if (!match || /(^|\.)earsburning\.app\.?$/i.test(match[1])) {
    throw new Error('BASE_URL must be a fixture deployment origin outside earsburning.app');
  }
  return raw.replace(/\/$/, '');
}

export function tlsInsecureAllowed(origin) {
  return /^https:\/\/(?:[a-z0-9-]+\.)+elb\.amazonaws\.com(?::[0-9]{1,5})?\/?$/i.test(origin);
}

export function plan(config, env) {
  const shardSpec = env.SHARD ?? '1/1';
  const shardMatch = /^([1-9]\d*)\/([1-9]\d*)$/.exec(shardSpec);
  const shard = Number(shardMatch?.[1]);
  const shards = Number(shardMatch?.[2]);
  if (!Number.isSafeInteger(shard) || !Number.isSafeInteger(shards) || shard > shards) {
    throw new Error('SHARD must be i/n with 1 ≤ i ≤ n');
  }
  const role = env.ROLE ?? 'hybrid';
  if (!['protocol', 'browser', 'hybrid'].includes(role)) {
    throw new Error('ROLE must be protocol, browser or hybrid');
  }
  const earlyAbort = env.EARLY_ABORT ?? '1';
  if (earlyAbort !== '0' && earlyAbort !== '1') throw new Error('EARLY_ABORT must be 0 or 1');
  const tlsInsecure = env.TLS_INSECURE === '1';
  if (tlsInsecure && !tlsInsecureAllowed(env.BASE_URL)) {
    throw new Error('TLS_INSECURE requires an https *.elb.amazonaws.com origin');
  }

  const tierName = (env.TIER || '1K').toUpperCase();
  if (!Object.hasOwn(config.tiers, tierName)) throw new Error(`Unknown tier ${tierName}`);
  const tier = config.tiers[tierName];
  const { concurrency, session_seconds: sessionSeconds } = config.assumptions;
  const concurrent = tier.users * concurrency;
  const totalRate = Math.round(60 * number(env, 'ARRIVAL_RATE', concurrent / sessionSeconds, 1 / 60, 1000));
  const ratePerMinute = Math.floor(totalRate / shards) + (shard <= totalRate % shards ? 1 : 0);
  const arrival = ratePerMinute / 60;
  const names = Object.keys(config.personas);
  const parts = env.PERSONA
    ? env.PERSONA.split(',').map((part) => part.trim() === '' ? NaN : Number(part))
    : names.map((name) => config.personas[name].weight);
  const total = parts.reduce((sum, part) => sum + part, 0);
  if (parts.length !== names.length || parts.some((part) => !Number.isFinite(part) || part < 0) ||
      !Number.isFinite(total) || total <= 0) {
    throw new Error('PERSONA requires four non-negative weights with a positive sum');
  }
  const weights = names.map((name, index) => [name, parts[index] / total]);
  const requestsPerSession = weights.reduce((sum, [name, weight]) => sum + weight * config.personas[name].requests, 0);
  const maxRequests = Math.max(...weights.filter(([, weight]) => weight > 0).map(([name]) => config.personas[name].requests));
  const d = config.durations;
  const ramp = seconds(env.RAMP || (tier.burst ? d.burst_ramp : d.ramp));
  const hold = seconds(env.HOLD || (tier.burst ? d.burst_hold : d.hold));
  if (ramp > (tier.burst ? 60 : 120) || hold > (tier.burst ? 120 : 300)) {
    throw new Error('RAMP or HOLD exceeds the tier duration cap');
  }
  const rampDown = seconds(d.ramp_down);
  return {
    tierName, users: tier.users, concurrent, arrival, ratePerMinute,
    protocolVus: role === 'browser' ? 0 : Math.ceil(ratePerMinute * sessionSeconds * 1.25 / 60),
    browserVus: role === 'protocol' ? 0 : tier.browser_vus,
    ramp, hold, rampDown, duration: ramp + hold + rampDown, gracefulStop: 100,
    sessionSeconds, weights, maxRequests, targetRps: arrival * requestsPerSession,
    shard, shards, role, abortOnFail: earlyAbort === '1', tlsInsecure,
  };
}
