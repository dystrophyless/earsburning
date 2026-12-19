import { entryOptions, preflightFlags } from './lib/options.js';
import { load, origin, preflight, summaryTrendStats } from './lib/runtime.js';

export { protocol } from './protocol.js';
export { journey } from './browser.js';

export const options = entryOptions(load, origin, summaryTrendStats);

export function setup() {
  const flags = preflightFlags(load.role);
  preflight(flags.protocol, flags.browser);
}
