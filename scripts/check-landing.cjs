// Browser checks for the smoke-test landing (#31). Run from the repository root
// after `npm run build` in landing/. Playwright is a test-only dependency:
//   PLAYWRIGHT_PATH=<abs path to node_modules/playwright> node scripts/check-landing.cjs
// Profile: local. Starts landing/server.py on loopback with a temporary event
// log and blocks every request that leaves that origin. A passing local run is
// not evidence that hosted measurement works (eng-review 2.5).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');

const PORT = 4300 + Math.floor(Math.random() * 500);
const ORIGIN = `http://127.0.0.1:${PORT}`;
const P = 'Qa7f3c9e2b1d4a6058';
const LOG = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'eb-check-')), 'events.jsonl');
const TIERS = JSON.parse(fs.readFileSync('landing/src/tiers.json', 'utf8'));
// Frozen independently of the implementation (D14.2): a changed tier table must fail here.
const FROZEN = { starter: ['Starter', 19], pro: ['Pro', 39], business: ['Business', 79] };
const BANNED = [/AI finds buyers/i, /never miss/i, /guaranteed/i, /\bleads?\b/i, /customers love/i,
  /under consideration/i, /🔥/, /order (is )?confirmed/i, /reservation (is )?confirmed/i,
  /thank you for your (order|purchase)/i, /you('re| are) (all )?set/i, /payment (successful|received)/i];

const results = [];
async function step(name, fn) {
  try { await fn(); results.push(['ok', name]); }
  catch (e) { results.push(['FAIL', name, e.message.split('\n')[0]]); }
}

function events() {
  if (!fs.existsSync(LOG)) return [];
  return fs.readFileSync(LOG, 'utf8').trim().split('\n').filter(Boolean).map(JSON.parse);
}

async function startServer() {
  const child = spawn(process.env.PYTHON || 'python', ['landing/server.py'], {
    env: { ...process.env, EB_PORT: String(PORT), EB_LOG: LOG, EB_EXPERIMENT: 'qa-local' },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let stderr = '';
  child.stderr.on('data', (d) => { stderr += d; });
  for (let i = 0; i < 50; i++) {
    try { const r = await fetch(ORIGIN + '/js-flag.js'); if (r.ok) return child; } catch {}
    await new Promise((r) => setTimeout(r, 100));
  }
  child.kill();
  throw new Error('server did not start: ' + stderr);
}

async function newPage(browser, opts = {}) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce', ...opts });
  const page = await context.newPage();
  page.setDefaultTimeout(4000);
  page.errors = [];
  page.on('pageerror', (e) => page.errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') page.errors.push(m.text()); });
  page.ready = () => page.waitForFunction(() => document.documentElement.dataset.demoReady === 'true');
  await page.route('**/*', (route) => {
    const url = route.request().url();
    if (!url.startsWith(ORIGIN + '/')) { page.errors.push('external request: ' + url); return route.abort(); }
    return route.continue();
  });
  return page;
}

async function checkSeeking(page) {
  for (const time of [22, 3]) {
    await page.locator('video').evaluate((v, seconds) => {
      v.pause();
      v.currentTime = seconds;
    }, time);
    await page.waitForFunction((seconds) => {
      const v = document.querySelector('video');
      return !v.seeking && Math.abs(v.currentTime - seconds) < 0.25;
    }, time);
  }
  await page.locator('video').evaluate((v) => v.play());
}

const inViewport = (page, sel) => page.locator(sel).first().evaluate((el) => {
  const r = el.getBoundingClientRect();
  return r.top >= 0 && r.left >= 0 && r.bottom <= window.innerHeight && r.right <= window.innerWidth;
});

(async () => {
  const server = await startServer();
  const browser = await chromium.launch();
  try {
    await step('security and robots headers', async () => {
      const r = await fetch(`${ORIGIN}/?p=${P}`);
      assert.match(r.headers.get('content-security-policy'), /default-src 'none'.*form-action 'self'/);
      assert.equal(r.headers.get('referrer-policy'), 'same-origin');
      assert.match(r.headers.get('x-robots-tag'), /noindex/);
      assert.equal(r.headers.get('set-cookie'), null);
    });

    await step('desktop 1440x900: first viewport, fonts, no external requests (DR2)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      await page.evaluate(() => document.fonts.ready);
      assert.equal(await page.locator('h1').innerText(), 'Find conversations where people ask for a tool like yours.');
      assert(await inViewport(page, '.hero .button-primary'));
      assert(await inViewport(page, '#demo-title'));
      assert(await inViewport(page, '.hero-art'));
      await page.click('.hero a[href="#discover"]');
      assert(await inViewport(page, '.demo'));
      assert.deepEqual(await page.locator('.story h3').allInnerTexts(), ['Find', 'Check', 'Reply']);
      assert(await inViewport(page, '.composer summary'));
      assert(await inViewport(page, '.watch'));
      assert(await page.evaluate(() => [...document.fonts].some((f) => f.family.includes('Inter') && f.status === 'loaded')));
      assert((await page.locator('.demo').boundingBox()).height <= 720, 'demo too tall');
      await page.evaluate(() => Promise.all([...document.images].map((i) => { i.loading = 'eager'; return i.decode(); })));
      assert(await page.evaluate(() => [...document.images].every((i) => i.naturalWidth > 0)));
      assert.deepEqual(page.errors, []);
      await page.context().close();
    });

    await step('local demo video plays only on request and pauses on Escape', async () => {
      const page = await newPage(browser);
      await page.goto(ORIGIN + '/?p=' + P);
      await page.ready();
      const movie = page.locator('.film video');
      assert(await movie.evaluate((v) => v.paused && !v.currentSrc));
      await page.click('.watch');
      await page.waitForFunction(() => document.querySelector('video').currentTime > 0);
      assert(await movie.evaluate((v) => v.videoWidth > 0 && v.duration > 10 && v.duration < 60));
      await checkSeeking(page);
      await page.keyboard.press('Escape');
      await page.waitForFunction(() => document.querySelector('video').paused);
      assert(await page.locator('.watch').evaluate((el) => el === document.activeElement));
      assert.deepEqual(page.errors, []);
      await page.context().close();
    });

    await step('phone uses the portrait recording and returns to the draft', async () => {
      const page = await newPage(browser, { viewport: { width: 390, height: 844 } });
      await page.goto(ORIGIN + '/?p=' + P);
      await page.ready();
      await page.click('.hero a[href="#discover"]');
      await page.click('.composer summary');
      await page.waitForFunction(() => document.querySelector('#generate').getBoundingClientRect().bottom <= innerHeight);
      assert(await inViewport(page, '#reply'));
      await page.fill('#reply', 'Here is my question');
      await page.click('.watch');
      await page.waitForFunction(() => document.querySelector('video').currentTime > 0);
      assert(await page.locator('video').evaluate((v) => v.videoHeight > v.videoWidth));
      await checkSeeking(page);
      await page.click('.film button');
      assert.equal(await page.inputValue('#reply'), 'Here is my question');
      assert.deepEqual(page.errors, []);
      await page.context().close();
    });

    await step('tier table matches the frozen prices (D14.2)', async () => {
      assert.deepEqual(Object.fromEntries(Object.entries(TIERS).map(([k, v]) => [k, [v.name, v.price]])), FROZEN);
    });

    await step('copy: banned and confirmation wording absent on every page, including closed FAQ answers', async () => {
      const page = await newPage(browser);
      for (const url of ['/', '/reserve/starter', '/reserve/pro', '/reserve/business', '/reserved/starter', '/reserved/pro', '/reserved/business', '/reserve/gold']) {
        await page.goto(`${ORIGIN}${url}?p=${P}`);
        const all = await page.evaluate(() => document.body.textContent + ' ' + document.title + ' ' + (document.querySelector('meta[name=description]')?.content || ''));
        for (const re of BANNED) assert(!re.test(all), `banned wording ${re} on ${url}`);
      }
      await page.context().close();
    });

    await step('copy: required disclosures present', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      const text = await page.locator('body').innerText();
      for (const s of ['Discover is a proposal. There are no customers yet.', 'Early access is planned. Nothing is charged.',
        'Pricing for Monitor and Showcase has not been decided.', 'Paraphrase of a public post', 'No account connected. Nothing is sent.',
        'No source is promised']) assert(text.includes(s), `missing: ${s}`);
      assert.equal(await page.locator('.mock-label', { hasText: 'Mockup of a planned function' }).count(), 2);
      assert.equal(await page.locator('#monitor button:disabled, #showcase button:disabled').count(), 2);
      const external = await page.locator('a[href^="http"]').evaluateAll((as) => as.map((a) => a.href));
      assert(external.every((h) => !h.includes(P)), 'personal id leaks into an external link');
      await page.context().close();
    });

    await step('pricing: three equal tiers with correct prices (RC1, DR21, DR39)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      const boxes = [];
      for (const [slug, [name, price]] of Object.entries(FROZEN)) {
        const button = page.locator(`#reserve-${slug}`);
        assert.equal(await button.getAttribute('aria-label'), `Reserve early access, ${name}, $${price} per month`);
        assert.equal((await button.innerText()).trim(), 'Reserve early access');
        assert.match(await page.locator(`#tier-${slug}`).innerText(), new RegExp(`\\$${price}\\s*/month`));
        assert.equal(await button.evaluate((b) => b.form.getAttribute('action')), `/reserve/${slug}?p=${P}`);
        boxes.push(await button.boundingBox());
      }
      assert(boxes.every((b) => Math.abs(b.width - boxes[0].width) < 1 && Math.abs(b.y - boxes[0].y) < 1), 'unequal tier actions');
      assert(await page.locator('.shared-disclosure').isVisible());
      await page.context().close();
    });

    await step('composer: generate, consent before replace, Esc keeps text, single Post notice (DR7, DR10)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      await page.ready();
      assert(!(await page.locator('#reply').isVisible()));
      await page.click('.composer summary');
      assert(await page.locator('#post').isDisabled());
      await page.click('#generate');
      assert.match(await page.inputValue('#reply'), /^I make Post Bridge/);
      assert(await page.locator('#prepared-mark').isVisible());
      await page.fill('#reply', 'My own words');
      await page.click('#post');
      await page.click('#generate');
      assert(await page.locator('#replace-row').isVisible());
      assert.equal(await page.locator('#post-notice').count(), 0, 'Post feedback must clear when the replace question opens');
      assert(await page.locator('#post').isDisabled() && await page.locator('#generate').isDisabled());
      await page.keyboard.press('Escape');
      await page.waitForFunction(() => document.activeElement?.id === 'generate');
      assert.equal(await page.inputValue('#reply'), 'My own words');
      await page.click('#post'); await page.click('#post');
      assert.equal(await page.locator('#post-notice').count(), 1);
      assert.equal(await page.locator('#post-notice').innerText(), 'Demo: nothing was sent.');
      await page.click('#generate');
      await page.locator('#replace-row').getByRole('button', { name: 'Replace', exact: true }).click();
      assert.match(await page.inputValue('#reply'), /^I make Post Bridge/);
      assert.equal(await page.locator('#reply').getAttribute('aria-describedby'), 'reply-context reply-count draft-note');
      const [g, p] = [await page.locator('#generate').boundingBox(), await page.locator('#post').boundingBox()];
      assert(p.x - (g.x + g.width) >= 8, 'Generate and Post must not touch');
      assert.deepEqual(page.errors, []);
      await page.context().close();
    });

    await step('replay: keyboard radio group switches scenario and keeps the draft (DR9, DR37)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      await page.ready();
      const evidence = await page.locator('.evidence').innerText();
      assert(!(await page.locator('#scenario-budget .timeline').isVisible()));
      await page.click('#scenario-budget summary');
      assert(await page.locator('#scenario-budget .timeline').isVisible());
      await page.click('.composer summary');
      await page.fill('#reply', 'kept');
      await page.click('.composer summary');
      assert(await page.locator('#scenario-budget').isVisible());
      assert(!(await page.locator('#scenario-tool').isVisible()));
      await page.focus('input[value="budget"]');
      await page.keyboard.press('ArrowRight');
      assert(await page.locator('#scenario-tool').isVisible());
      assert(!(await page.locator('#scenario-budget').isVisible()));
      assert.equal(await page.locator('.evidence').innerText(), evidence);
      await page.click('.composer summary');
      assert.match(await page.locator('#reply-context').innerText(), /before either simulated update/);
      assert.match(evidence, /14 Dec 2026/);
      assert.match(await page.locator('#outcome-summary').innerText(), /Skip this repost/);
      assert.equal(await page.inputValue('#reply'), 'kept');
      await page.context().close();
    });

    for (const [slug, [fname, fprice]] of Object.entries(FROZEN)) {
      const t = { name: fname, price: fprice };
      await step(`checkout journey ${t.name}: summary, continue, reveal, focus, return (D14.6, D14.7, DR16, DR17, DR38)`, async () => {
        const page = await newPage(browser);
        await page.goto(`${ORIGIN}/?p=${P}`);
        await page.click(`#reserve-${slug}`);
        await page.waitForURL(`${ORIGIN}/reserve/${slug}?p=${P}`);
        await page.waitForFunction(() => document.activeElement?.id === 'checkout-title');
        assert.equal(await page.locator('h1').innerText(), `Discover ${t.name}`);
        const summary = await page.locator('main').innerText();
        assert.match(summary, new RegExp(`Proposed monthly price\\s+\\$${t.price}/month`));
        assert.match(summary, /Due today\s+\$0/);
        assert.match(summary, /Early access is planned\. Nothing is charged\.\s+Continue with/);
        assert.equal(await page.locator('form button').innerText(), `Continue with ${t.name} — $${t.price}/month`);
        assert.equal(await page.locator('input').count(), 0, 'no payment or email fields');
        await page.click('text=Back to plans');
        await page.waitForURL(`${ORIGIN}/?p=${P}#reserve-${slug}`);
        await page.waitForFunction((id) => document.activeElement?.id === id, `reserve-${slug}`);
        await page.click(`#reserve-${slug}`);
        await page.waitForURL(`${ORIGIN}/reserve/${slug}?p=${P}`);
        await page.click('form button');
        await page.waitForURL(`${ORIGIN}/reserved/${slug}?p=${P}`);
        const reveal = await page.locator('main').innerText();
        assert.match(reveal, /Not open yet\. You were not charged\./);
        assert(reveal.includes(`You chose ${t.name} — $${t.price}/month. No order was placed.`));
        assert.match(reveal, /Want early access\? Reply to the message that brought you here\./);
        for (const re of BANNED) assert(!re.test(reveal));
        await page.click('text=Back to the website');
        await page.waitForURL(`${ORIGIN}/?p=${P}#pricing`);
        await page.waitForFunction(() => document.activeElement?.id === 'pricing-title');
        assert.equal(await page.evaluate(() => document.cookie + localStorage.length + sessionStorage.length), '00');
        assert.deepEqual(await page.context().cookies(), []);
        assert.deepEqual(page.errors, []);
        await page.context().close();
      });
    }

    await step('hydration recovery keeps the personal id through Reserve, Continue and reveal', async () => {
      const PH = 'Qa_hydration_recovery1';
      const page = await newPage(browser);
      // Force a recoverable mismatch: extra text in the hero heading makes React
      // discard the server markup and render the root on the client. The server's
      // ?p= on the forms is stripped too, so only data-p can supply the id.
      await page.route(`${ORIGIN}/?p=${PH}`, async (route) => {
        const response = await route.fetch();
        let body = await response.text();
        assert.match(body, new RegExp(`data-p="${PH}"`));
        body = body.replace(/(<h1[^>]*>)/, '$1SERVER-ONLY ').split(`?p=${PH}`).join('');
        await route.fulfill({ response, body });
      });
      await page.goto(`${ORIGIN}/?p=${PH}`);
      await page.ready();
      assert.doesNotMatch(await page.locator('h1').first().textContent(), /SERVER-ONLY/, 'client render did not happen');
      const actions = await page.locator('form').evaluateAll((fs) => fs.map((f) => f.getAttribute('action')));
      assert.deepEqual(actions, ['starter', 'pro', 'business'].map((s) => `/reserve/${s}?p=${PH}`));
      await page.click('#reserve-starter');
      await page.waitForURL(`${ORIGIN}/reserve/starter?p=${PH}`);
      await page.getByRole('button', { name: /Continue with Starter/ }).click();
      await page.waitForURL(`${ORIGIN}/reserved/starter?p=${PH}`);
      assert.equal(await page.getByRole('link', { name: 'Back to the website' }).getAttribute('href'), `/?p=${PH}#pricing`);
      const mine = events().filter((e) => e.p === PH).map((e) => e.event);
      assert.deepEqual(mine.filter((e) => e !== 'pricing_visible'),
        ['landing_requested', 'reserve_activated', 'summary_requested', 'continue_activated', 'reveal_requested']);
      await page.context().close();
    });

    await step('in-page links move focus to the destination heading (DR38)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      await page.ready();
      await page.locator('.hero .button-primary').focus();
      await page.keyboard.press('Enter');
      await page.waitForFunction(() => document.activeElement?.id === 'pricing-title');
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.textContent), 'See the example');
      await page.keyboard.press('Enter');
      await page.waitForFunction(() => document.activeElement?.id === 'discover-title');
      assert.equal(new URL(page.url()).search, `?p=${P}`);
      await page.context().close();
    });

    await step('a draft the browser restores after Back is never replaced without consent (DR10)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      await page.ready();
      await page.click('.composer summary');
      await page.fill('#reply', 'Typed before opening a plan');
      await page.click('#reserve-pro');
      await page.waitForURL((u) => u.pathname === '/reserve/pro');
      await page.goBack();
      await page.ready();
      if (!(await page.locator('#reply').isVisible())) await page.click('.composer summary');
      const value = await page.inputValue('#reply');
      const count = await page.locator('#reply-count').innerText();
      assert.equal(count, `${value.length} ${value.length === 1 ? 'character' : 'characters'}`);
      if (value.trim()) {
        await page.click('#generate');
        assert(await page.locator('#replace-row').isVisible(), 'restored text replaced without asking');
      }
      await page.context().close();
    });

    await step('late or missing script: static fallback, then recovery when the script arrives (DR12)', async () => {
      const isBundle = (u) => u.pathname.startsWith('/assets/') && u.pathname.endsWith('.js');
      const late = await newPage(browser);
      await late.route(isBundle, async (route) => { await new Promise((r) => setTimeout(r, 6500)); return route.continue(); });
      await late.goto(`${ORIGIN}/?p=${P}`, { waitUntil: 'commit' });
      await late.waitForTimeout(5600);
      assert(await late.locator('#scenario-tool').isVisible(), 'fallback not shown while the script is late');
      await late.waitForFunction(() => document.documentElement.dataset.demoReady === 'true', null, { timeout: 8000 });
      await late.click('.composer summary');
      assert(await late.locator('#reply').isVisible(), 'demo did not recover after the late script');
      assert(!(await late.locator('#scenario-tool').isVisible()));
      await late.context().close();
      const missing = await newPage(browser);
      await missing.route(isBundle, (route) => route.abort());
      await missing.goto(`${ORIGIN}/?p=${P}`);
      await missing.waitForTimeout(5600);
      assert(await missing.locator('#scenario-tool').isVisible() && await missing.locator('#scenario-budget').isVisible());
      assert(!(await missing.locator('#reply').isVisible()));
      await missing.context().close();
    });

    await step('measurement: POST actions recorded, GETs never counted, no IP (D14.8, DR45)', async () => {
      const before = events().filter((e) => e.event === 'continue_activated').length;
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/reserved/starter?p=${P}`); // direct reveal load, refresh, history restore
      await page.reload();
      await page.goto(`${ORIGIN}/reserve/pro?p=${P}`);
      await page.goBack(); await page.goForward();
      await page.context().close();
      const all = events();
      assert.equal(all.filter((e) => e.event === 'continue_activated').length, before, 'a GET was counted as Continue');
      const cont = all.filter((e) => e.event === 'continue_activated' && e.p === P);
      assert.deepEqual(cont.map((e) => e.tier).sort(), ['business', 'pro', 'starter']);
      assert(cont.every((e) => e.p === P && e.method === 'POST' && e.status === 303 && e.origin_status === 'same'));
      assert(all.filter((e) => e.event === 'reserve_activated').length >= 6);
      assert(all.some((e) => e.event === 'pricing_visible' && e.p === P));
      assert(all.every((e) => !('ip' in e) && !JSON.stringify(e).includes('127.0.0.1')), 'IP address in log');
      assert(all.every((e, i) => e.seq === i + 1 && e.experiment_id === 'qa-local' && e.measurement_version === '1'));
    });

    await step('rejections: unknown tier, cross-origin POST, malformed ids (DR44)', async () => {
      const n = events().length;
      let r = await fetch(`${ORIGIN}/reserve/gold?p=${P}`);
      assert.equal(r.status, 404);
      assert.match(await r.text(), /This page couldn’t open\. No order was placed\./);
      r = await fetch(`${ORIGIN}/continue/gold?p=${P}`, { method: 'POST', redirect: 'manual' });
      assert.equal(r.status, 404);
      r = await fetch(`${ORIGIN}/continue/starter?p=${P}`, { method: 'POST', redirect: 'manual', headers: { Origin: 'https://evil.example' } });
      assert.equal(r.status, 403);
      r = await fetch(`${ORIGIN}/continue/starter?p=${P}`, { method: 'PUT' });
      assert.equal(r.status, 405);
      assert.equal(r.headers.get('referrer-policy'), 'same-origin');
      r = await fetch(`${ORIGIN}/?p=${P}&p=other12345`);
      assert.doesNotMatch(await r.text(), new RegExp(P));
      const added = events().slice(n);
      assert(!added.some((e) => e.event === 'continue_activated'));
      assert(added.some((e) => e.p_status === 'duplicate' && e.p === null));
    });

    await step('mobile replay: switching shows a visible outcome next to the control (DR9)', async () => {
      const page = await newPage(browser, { viewport: { width: 390, height: 844 } });
      await page.goto(`${ORIGIN}/?p=${P}#discover`);
      await page.ready();
      await page.locator('#scenario-control').scrollIntoViewIfNeeded();
      assert.match(await page.locator('#outcome-summary').innerText(), /Still active/);
      await page.locator('label:has(input[value="tool"])').click();
      assert.match(await page.locator('#outcome-summary').innerText(), /Closed/);
      assert(await inViewport(page, '#outcome-summary'));
      await page.context().close();
    });

    await step('200% text at 320px: no sideways scroll on landing and checkout (DR32, DR48)', async () => {
      const page = await newPage(browser, { viewport: { width: 320, height: 568 } });
      for (const url of [`/?p=${P}`, `/reserve/business?p=${P}`, `/reserved/business?p=${P}`]) {
        await page.goto(ORIGIN + url);
        if (url === `/?p=${P}`) { await page.ready(); await page.click('.composer summary'); await page.click('#generate'); }
        await page.evaluate(() => { document.documentElement.style.fontSize = '200%'; });
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        assert(overflow <= 0, `${url} scrolls sideways by ${overflow}px at 200% text`);
      }
      await page.context().close();
    });

    await step('without JavaScript: static demo and full checkout work (DR12, DR42)', async () => {
      const page = await newPage(browser, { javaScriptEnabled: false });
      await page.goto(`${ORIGIN}/?p=${P}`);
      assert(await page.locator('#scenario-budget').isVisible());
      assert(await page.locator('#scenario-tool').isVisible());
      assert(await page.locator('text=The interactive demo needs JavaScript.').isVisible());
      assert(await page.locator('.hero >> text=See the example').isVisible());
      assert.match(await page.locator('#discover .module-line').innerText(), /Discover ·\s+Static example/);
      assert(!(await page.locator('#reply').isVisible()));
      assert(!(await page.locator('#generate').isVisible()));
      for (const [slug, [name, price]] of Object.entries(FROZEN)) {
        await page.goto(`${ORIGIN}/?p=${P}`);
        await page.click(`#reserve-${slug}`);
        await page.waitForURL(`${ORIGIN}/reserve/${slug}?p=${P}`);
        await page.click('form button');
        await page.waitForURL(`${ORIGIN}/reserved/${slug}?p=${P}`);
        assert((await page.locator('main').innerText()).includes(`You chose ${name} — $${price}/month`));
        await page.click('text=Back to the website');
        await page.waitForURL(`${ORIGIN}/?p=${P}#pricing`);
      }
      await page.context().close();
    });

    await step('responsive: no horizontal scroll 320–1440; priced button in first mobile viewport (DR33, DR34)', async () => {
      for (const [w, h] of [[320, 568], [360, 740], [375, 667], [390, 844], [430, 932], [768, 1024], [900, 900], [1024, 768], [1440, 900]]) {
        const page = await newPage(browser, { viewport: { width: w, height: h } });
        for (const url of [`/?p=${P}`, `/reserve/starter?p=${P}`, `/reserved/pro?p=${P}`]) {
          await page.goto(ORIGIN + url);
          const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
          assert(overflow <= 0, `${w}px ${url} scrolls sideways by ${overflow}px`);
        }
        await page.goto(`${ORIGIN}/?p=${P}`);
        if (w <= 430) {
          for (const sel of ['h1', '.lede', '.hero .button-primary']) assert(await inViewport(page, sel), `${w}x${h}: ${sel} below the fold`);
          assert((await page.locator('.hero .button-primary').boundingBox()).height >= 44);
          assert(await page.locator('#tier-starter .tier-disclosure').isVisible());
          assert(await page.locator('.tier-overview').isVisible());
          for (const slug of Object.keys(TIERS)) assert((await page.locator(`#reserve-${slug}`).boundingBox()).height >= 44);
        }
        await page.context().close();
      }
    });

    await step('light theme even when the system is dark (DR26, owner 16 Dec)', async () => {
      const page = await newPage(browser, { colorScheme: 'dark' });
      for (const url of ['/', '/reserve/pro', '/reserved/business']) {
        await page.goto(`${ORIGIN}${url}?p=${P}`);
        assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), 'rgb(255, 255, 255)');
        assert.match(await page.evaluate(() => document.querySelector('.logo').currentSrc), /earsburning-light\.svg$/);
      }
      await page.context().close();
    });

    await step('normal motion: nothing animates on its own (DR41)', async () => {
      const page = await newPage(browser, { reducedMotion: 'no-preference' });
      await page.goto(`${ORIGIN}/?p=${P}`);
      assert(await page.evaluate(() => [...document.querySelectorAll('*')].every((el) => getComputedStyle(el).animationName === 'none')));
      await page.context().close();
    });

    await step('reduced motion: no transitions; no pulse anywhere (DR41)', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      assert(await page.evaluate(() => [...document.querySelectorAll('*')].every((el) => {
        const s = getComputedStyle(el);
        return s.animationName === 'none' && s.transitionDuration.split(',').every((d) => parseFloat(d) === 0);
      })));
      await page.context().close();
    });

    await step('keyboard: skip link first, visible focus ring on actions', async () => {
      const page = await newPage(browser);
      await page.goto(`${ORIGIN}/?p=${P}`);
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.className), 'skip');
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.textContent), 'See plans — from $19/month');
      assert.notEqual(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle), 'none');
      await page.context().close();
    });
  } finally {
    await browser.close();
    server.kill();
  }

  for (const r of results) console.log(r.join('  '));
  const failed = results.filter((r) => r[0] === 'FAIL').length;
  console.log(`\n${results.length - failed}/${results.length} checks passed. Event log: ${LOG}`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
