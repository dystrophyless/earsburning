import { browser } from 'k6/browser';
import exec from 'k6/execution';
import { Rate } from 'k6/metrics';
import { entryOptions } from './lib/options.js';
import { plan } from './lib/plan.js';
import { browserUsers, origin, preflight, summaryTrendStats, tiers } from './lib/runtime.js';

const errors = new Rate('browser_journey_errors');

const load = plan(tiers, { ...__ENV, ROLE: 'browser' });
export const options = entryOptions(load, origin, summaryTrendStats);

export function setup() {
  preflight(false, true);
}

export async function journey() {
  const user = browserUsers[exec.vu.idInTest % browserUsers.length];
  let context;
  let page;
  let step = 'landing';
  try {
    context = await browser.newContext({ ignoreHTTPSErrors: load.tlsInsecure });
    page = await context.newPage();
    page.setDefaultTimeout(10000);
    await page.goto(origin + '/');
    await page.waitForTimeout(1200);
    let login;
    for (const link of await page.$$('a[href="/login"]')) {
      if (await link.isVisible()) {
        login = link;
        break;
      }
    }
    if (!login) throw new Error('No visible sign-in link');
    await login.click();
    step = 'login';
    await page.locator('input[type="email"]').type(user.email, { delay: 25 });
    await page.locator('input[type="password"]').type(user.password, { delay: 25 });
    await page.locator('form button[type="submit"]').click();
    step = 'feed';
    const filter = page.locator('#feed-tab-day');
    await filter.waitFor({ state: 'visible' });
    if (page.url() !== origin + '/feed') throw new Error('Unexpected feed URL');
    // Reload after React's client-side navigation to capture feed document paint metrics.
    await page.reload();
    await filter.waitFor({ state: 'visible' });
    await page.waitForTimeout(1200);
    await filter.click();
    if (await filter.getAttribute('aria-selected') !== 'true') throw new Error('Feed filter did not apply');
    await page.waitForTimeout(2500);
    errors.add(false);
  } catch (_) {
    errors.add(true, { step });
    console.error(`Browser journey failed at ${step}`);
  } finally {
    if (page) await page.close();
    if (context) await context.close();
  }
}
