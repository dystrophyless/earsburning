import { check, sleep } from 'k6';
import exec from 'k6/execution';
import http from 'k6/http';
import { Rate } from 'k6/metrics';
import { load, origin, preflight, summaryTrendStats, tiers, tokens } from './lib/runtime.js';

const errors = new Rate('session_errors');
const feed = '/api/discover';
const profile = '/api/discover/profile';
const product = '/api/discover/product';

export const options = {
  summaryTrendStats,
  scenarios: {
    protocol: {
      exec: 'protocol', executor: 'ramping-arrival-rate', startRate: 0, timeUnit: '1m',
      preAllocatedVUs: load.protocolVus, maxVUs: load.protocolVus,
      stages: [
        { target: load.ratePerMinute, duration: `${load.ramp}s` },
        { target: load.ratePerMinute, duration: `${load.hold}s` },
        { target: 0, duration: `${load.rampDown}s` },
      ],
      gracefulStop: `${load.gracefulStop}s`,
    },
  },
  thresholds: {
    'http_req_failed{scenario:protocol}': [{ threshold: 'rate<0.05', abortOnFail: true, delayAbortEval: '15s' }],
    'http_req_duration{scenario:protocol}': ['p(95)<2000'],
    dropped_iterations: ['count==0'],
    session_errors: ['rate<0.05'],
  },
};

export function setup() {
  preflight(true, false);
}

function choosePersona() {
  let draw = Math.random();
  let selected;
  for (const [name, weight] of load.weights) {
    if (weight > 0) selected = name;
    draw -= weight;
    if (draw < 0) return name;
  }
  return selected;
}

function think(seconds) {
  sleep(seconds * (0.8 + Math.random() * 0.4));
}

function request(method, path, token, persona, body) {
  const tags = { name: `${method} ${path}`, persona };
  const response = http.request(method, origin + path, body ? JSON.stringify(body) : null, {
    headers: { 'Content-Type': 'application/json' }, cookies: { eb_session: token },
    redirects: 0, timeout: '10s', tags,
  });
  if (!check(response, { 'API status 200': (res) => res.status === 200 }, tags)) {
    throw new Error(`${tags.name} failed`);
  }
  return response.json();
}

export function protocol() {
  const persona = choosePersona();
  const token = tokens[exec.vu.idInTest - 1];
  const pause = load.sessionSeconds / (tiers.personas[persona].requests - 1);
  const get = (path) => request('GET', path, token, persona);
  const write = (method, path, payload) => request(method, path, token, persona, payload);
  const visit = (path) => { think(pause); return get(path); };
  try {
    const user = get('/api/auth/me');
    if (!user.email || user.verified === false) throw new Error('Invalid fixture session');

    if (persona === 'reader') {
      for (const path of [product, feed, feed, profile, feed, feed]) visit(path);
    } else if (persona === 'creator') {
      visit(product);
      const { items } = visit(feed);
      const item = items[Math.floor(Math.random() * items.length)];
      if (!item) throw new Error('Fixture feed has no decisions to mutate');
      const decision = item.decision === 'watch' ? 'pass' : 'watch';
      think(pause);
      const saved = write('POST', '/api/discover/decisions', { item: item.id, decision });
      if (saved.id !== item.id || saved.decision !== decision) throw new Error('Decision did not persist');
      for (const path of [feed, profile, feed]) visit(path);
    } else if (persona === 'power') {
      // Feed filters run in the browser. Model revisits and product route changes here.
      for (const path of [product, feed, profile, feed, feed, product, feed, feed]) visit(path);
    } else {
      const current = visit(product);
      const { profile: previous } = visit(profile);
      const suffix = Math.random().toString(36).slice(2, 10);
      think(pause);
      write('PUT', profile, {
        ...previous,
        product: current.product, description: `Fixture profile ${suffix}`, confirmed: true,
        phrases: [{ text: `fixture search ${suffix}`, source: 'founder' }],
      });
      think(pause);
      write('PUT', product, { product: current.product, phrases: [`fixture filter ${suffix}`] });
      // Mirror the pending feed's four-second polling after asynchronous collection starts.
      let state;
      for (let poll = 0; poll < 4; poll++) {
        think(4);
        state = get(feed).state;
      }
      think(5 * pause - 16);
      get(profile);
      if (state !== 'ready') throw new Error('Fixture collection did not reach ready state');
    }
    errors.add(false, { persona });
  } catch (error) {
    errors.add(true, { persona });
    if (exec.vu.idInTest <= 10 && exec.vu.iterationInScenario === 0) {
      console.error(`${persona}: ${error.message}`);
    }
  }
}
