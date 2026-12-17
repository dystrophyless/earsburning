import { readFileSync } from 'node:fs';
import { number, plan, targetOrigin } from './lib/plan.js';

try {
  const tiers = JSON.parse(readFileSync(new URL('./tiers.json', import.meta.url), 'utf8'));
  const load = plan(tiers, process.env);
  const origin = targetOrigin(process.env.BASE_URL);
  const requiredSessions = load.protocolVus + load.browserVus;
  console.log(`${load.tierName} at ${origin}: ${load.arrival.toFixed(2)} sessions/s, ` +
    `${load.targetRps.toFixed(2)} protocol RPS, ${load.protocolVus} protocol + ${load.browserVus} browser VUs, ` +
    `${load.ramp}s ramp / ${load.hold}s hold / ${load.rampDown}s down, ${requiredSessions} session tokens required`);

  // Price peak traffic for the full window, using the most expensive enabled persona.
  // Browser/assets/logging and other deployment overhead belong in the supplied upper bounds.
  const protocolRequests = 1 + Math.ceil(load.arrival * load.duration) * load.maxRequests;
  const billedSeconds = load.duration + load.gracefulStop + 60;
  const spent = number(process.env, 'SPENT_USD', undefined, 0, 30);
  const fixed = number(process.env, 'FIXED_USD', undefined, 0, 1e6);
  const hourly = number(process.env, 'HOURLY_USD', undefined, 0, 1e6);
  const perThousand = number(process.env, 'PER_1K_PROTOCOL_REQUESTS_USD', undefined, 0, 1e6);
  const estimate = fixed + hourly * billedSeconds / 3600 + perThousand * protocolRequests / 1000;
  const reserved = Math.ceil((spent + estimate) * 100) / 100;
  if (reserved > 30) throw new Error(`$30 cap exceeded: prior spend plus estimate = $${reserved.toFixed(2)}`);
  console.log(`Estimated run upper bound $${estimate.toFixed(4)}. Total reserved $${reserved.toFixed(2)} of $30.`);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
