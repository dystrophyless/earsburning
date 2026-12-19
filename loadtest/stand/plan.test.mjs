import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { plan, targetOrigin, tlsInsecureAllowed } from '../lib/plan.js';

const config = JSON.parse(readFileSync(new URL('../tiers.json', import.meta.url), 'utf8'));
const albOrigin = 'https://internal-eb-123.eu-central-1.elb.amazonaws.com';

test('all seven default plans preserve the legacy tier model', () => {
  const tiers = [
    ['1K', 1000, 100, 125, 1, 120, 300],
    ['5K', 5000, 500, 625, 1, 120, 300],
    ['10K', 10000, 1000, 1250, 2, 120, 300],
    ['25K', 25000, 2500, 3125, 2, 60, 120],
    ['50K', 50000, 5000, 6250, 3, 60, 120],
    ['75K', 75000, 7500, 9375, 3, 60, 120],
    ['100K', 100000, 10000, 12500, 4, 60, 120],
  ];
  for (const [tierName, users, ratePerMinute, protocolVus, browserVus, ramp, hold] of tiers) {
    const arrival = ratePerMinute / 60;
    const { targetRps, ...load } = plan(config, { TIER: tierName });
    assert.deepEqual(load, {
      tierName, users, concurrent: ratePerMinute, arrival, ratePerMinute, protocolVus, browserVus,
      ramp, hold, rampDown: 30, duration: ramp + hold + 30, gracefulStop: 100,
      sessionSeconds: 60, weights: [['reader', 0.6], ['creator', 0.25], ['power', 0.1], ['async', 0.05]],
      maxRequests: 10, shard: 1, shards: 1, role: 'hybrid', abortOnFail: true, tlsInsecure: false,
    });
    assert.ok(Math.abs(targetRps - arrival * 7.35) < 1e-12);
  }
});

test('protocol shards distribute whole starts with the remainder on the first shards', () => {
  for (const tierName of Object.keys(config.tiers)) {
    const full = plan(config, { TIER: tierName });
    for (const shards of [1, 3, 7, 9]) {
      const loads = Array.from({ length: shards }, (_, index) => plan(config, {
        TIER: tierName, SHARD: `${index + 1}/${shards}`, ROLE: 'protocol',
      }));
      assert.equal(loads.reduce((sum, load) => sum + load.ratePerMinute, 0), full.ratePerMinute);
      for (const [index, load] of loads.entries()) {
        assert.equal(load.shard, index + 1);
        assert.equal(load.shards, shards);
        const expected = Math.floor(full.ratePerMinute / shards) + Number(index < full.ratePerMinute % shards);
        assert.equal(load.ratePerMinute, expected);
        assert.equal(load.protocolVus, Math.ceil(expected * 1.25));
        assert.equal(load.browserVus, 0);
      }
    }
  }
  const rates = ['1/3', '2/3', '3/3'].map((SHARD) =>
    plan(config, { SHARD, ARRIVAL_RATE: '0.02' }).ratePerMinute);
  assert.deepEqual(rates, [1, 0, 0]);
  const browser = plan(config, { ROLE: 'browser', TIER: '100K' });
  assert.equal(browser.protocolVus, 0);
  assert.equal(browser.browserVus, 4);
});

test('invalid shard, role and early-abort settings fail', () => {
  for (const SHARD of ['', '0/1', '01/2', '1/02', '2/1', '1/0', '1/1 ', '1 / 2', '1/2/3', '1.5/2']) {
    assert.throws(() => plan(config, { SHARD }), {
      message: 'SHARD must be i/n with 1 ≤ i ≤ n',
    });
  }
  for (const ROLE of ['', 'Protocol', 'worker']) {
    assert.throws(() => plan(config, { ROLE }), /ROLE must be/);
  }
  for (const EARLY_ABORT of ['', 'true', '2', ' 1', '1.0']) {
    assert.throws(() => plan(config, { EARLY_ABORT }), /EARLY_ABORT must be/);
  }
});

test('TLS opt-out requires an HTTPS ELB origin', () => {
  assert.equal(tlsInsecureAllowed(albOrigin), true);
  assert.equal(plan(config, { BASE_URL: albOrigin }).tlsInsecure, false);
  assert.equal(plan(config, { BASE_URL: albOrigin, TLS_INSECURE: '1' }).tlsInsecure, true);
  assert.equal(plan(config, { BASE_URL: 'http://localhost', TLS_INSECURE: '0' }).tlsInsecure, false);
  for (const BASE_URL of [undefined, 'http://fixture.elb.amazonaws.com', 'https://elb.amazonaws.com',
    'https://fixture.elb.amazonaws.com.example.org', `${albOrigin}/feed`, 'https://localhost',
    'https://earsburning.app']) {
    assert.equal(tlsInsecureAllowed(BASE_URL), false);
    assert.throws(() => plan(config, { BASE_URL, TLS_INSECURE: '1' }), {
      message: 'TLS_INSECURE requires an https *.elb.amazonaws.com origin',
    });
  }
});

test('the production domain and its subdomains are rejected', () => {
  for (const origin of ['https://earsburning.app', 'https://app.earsburning.app',
    'https://api.app.EarsBurning.App.:443/']) {
    assert.throws(() => targetOrigin(origin), /BASE_URL must be a fixture deployment origin/);
  }
  assert.equal(targetOrigin('http://127.0.0.1:8767/'), 'http://127.0.0.1:8767');
});
