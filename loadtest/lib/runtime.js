import { SharedArray } from 'k6/data';
import http from 'k6/http';
import { plan, targetOrigin } from './plan.js';

export const tiers = JSON.parse(open('../tiers.json'));
export const load = plan(tiers, __ENV);
export const origin = targetOrigin(__ENV.BASE_URL);
const manifest = () => __ENV.TOKENS_FILE ? JSON.parse(open(__ENV.TOKENS_FILE)) : {};
export const tokens = new SharedArray('protocol sessions', () => manifest().sessions || []);
export const browserUsers = new SharedArray('browser users', () => manifest().browser || []);

export function preflight(protocol, browser, entryLoad = load) {
  // The VU ID is test-wide, so hybrid runs reserve token slots for browser VUs too.
  const required = entryLoad.protocolVus + (browser ? entryLoad.browserVus : 0);
  if (protocol && tokens.length < required) {
    throw new Error(`TOKENS_FILE must contain at least ${required} distinct eb_session values`);
  }
  if (protocol) {
    const unique = new Set();
    for (const token of tokens) {
      if (typeof token !== 'string' || !/^[A-Za-z0-9_-]{43}$/.test(token) || unique.has(token)) {
        throw new Error('Invalid or duplicate protocol session');
      }
      unique.add(token);
    }
  }
  if (browser && (!browserUsers.length || browserUsers.some((user) =>
    !user || typeof user.email !== 'string' || typeof user.password !== 'string' ||
    !user.email.includes('@') || user.password.length < 8))) {
    throw new Error('TOKENS_FILE requires browser credentials for an onboarded fixture account');
  }
  const response = http.get(origin + '/', {
    redirects: 0, timeout: '10s', responseType: 'none', tags: { name: 'fixture preflight' },
  });
  if (response.status !== 200 || response.headers['X-Earsburning-Loadtest'] !== 'fixtures') {
    throw new Error('Expected X-Earsburning-Loadtest: fixtures on GET /');
  }
}

export const summaryTrendStats = ['avg', 'med', 'p(95)', 'p(99)', 'max', 'count'];
