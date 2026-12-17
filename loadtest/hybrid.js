import { options as protocolOptions } from './protocol.js';
import { options as browserOptions } from './browser.js';
import { preflight, summaryTrendStats } from './lib/runtime.js';

export { protocol } from './protocol.js';
export { journey } from './browser.js';

export const options = {
  summaryTrendStats,
  scenarios: { ...protocolOptions.scenarios, ...browserOptions.scenarios },
  thresholds: { ...protocolOptions.thresholds, ...browserOptions.thresholds },
};

export function setup() {
  preflight(true, true);
}
