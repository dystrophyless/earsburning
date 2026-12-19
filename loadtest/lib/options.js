export function protocolScenario(load) {
  return {
    exec: 'protocol', executor: 'ramping-arrival-rate', startRate: 0, timeUnit: '1m',
    preAllocatedVUs: load.protocolVus, maxVUs: load.protocolVus,
    stages: [
      { target: load.ratePerMinute, duration: `${load.ramp}s` },
      { target: load.ratePerMinute, duration: `${load.hold}s` },
      { target: 0, duration: `${load.rampDown}s` },
    ],
    gracefulStop: `${load.gracefulStop}s`,
    tags: { shard: String(load.shard) },
  };
}

export function protocolThresholds(load) {
  return {
    'http_req_failed{scenario:protocol}': [
      { threshold: 'rate<0.05', abortOnFail: load.abortOnFail, delayAbortEval: '15s' },
    ],
    'http_req_duration{scenario:protocol}': ['p(95)<2000'],
    dropped_iterations: ['count==0'],
    session_errors: ['rate<0.05'],
  };
}

export function browserScenario(load) {
  return {
    exec: 'journey', executor: 'constant-vus', vus: load.browserVus,
    duration: `${load.duration}s`, gracefulStop: '45s',
    options: { browser: { type: 'chromium' } },
  };
}

export function browserThresholds(origin) {
  return {
    browser_journey_errors: ['rate<0.05'],
    [`browser_web_vital_lcp{url:${origin}/feed}`]: ['p(95)<4000'],
    [`browser_web_vital_fcp{url:${origin}/feed}`]: ['p(95)<3000'],
    [`browser_web_vital_inp{url:${origin}/feed}`]: ['p(95)<500'],
  };
}

export function preflightFlags(role) {
  return { protocol: role !== 'browser', browser: role !== 'protocol' };
}

export function entryOptions(load, origin, summaryTrendStats) {
  const flags = preflightFlags(load.role);
  const scenarios = {};
  const thresholds = {};
  if (flags.protocol) {
    scenarios.protocol = protocolScenario(load);
    Object.assign(thresholds, protocolThresholds(load));
  }
  if (flags.browser) {
    scenarios.browser = browserScenario(load);
    Object.assign(thresholds, browserThresholds(origin));
  }
  return { summaryTrendStats, scenarios, thresholds, insecureSkipTLSVerify: load.tlsInsecure };
}
