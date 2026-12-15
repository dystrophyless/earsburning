// Run from the repository root. Playwright is a test-only dependency.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.PLAYWRIGHT_PATH || 'playwright');

const root = path.resolve('landing');
const disk = pathToFileURL(path.join(root, 'index.html')).href;
const types = {html:'text/html', css:'text/css', js:'text/javascript', svg:'image/svg+xml', woff2:'font/woff2'};
const assets = new Map();
for (const file of fs.readdirSync(root, {recursive:true})) {
  const type = types[path.extname(file).slice(1)];
  if (type) assets.set('/' + file.replaceAll('\\','/'), {type, data:fs.readFileSync(path.join(root,file))});
}
const size = [...assets.values()].reduce((n,a) => n + a.data.length, 0);
assert(size < 500 * 1024);
const server = http.createServer((req,res) => {
  const asset = assets.get(req.url);
  if (!asset || req.method !== 'GET') return res.writeHead(404).end();
  res.writeHead(200, {'Content-Type':asset.type}).end(asset.data);
});

const row = fs.readFileSync('docs/product/publishing-alerts/screen.csv','utf8')
  .split(/\r?\n/).find(line => line.startsWith('8,'));
assert.match(row,/2026-11-30,.*review,P1 P2,.*15 slots at \$39\/month/);

async function check(browser,url,width,mode='normal') {
  const page = await browser.newPage({viewport:{width,height:850}, reducedMotion:'reduce',
    javaScriptEnabled:mode !== 'static', serviceWorkers:'block'});
  const errors = [];
  let requests = 0;
  page.setDefaultTimeout(3000);
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**/*', route => {
    const req = route.request();
    const u = new URL(req.url());
    requests++;
    const local = url === disk ? req.url().startsWith(new URL('.',disk).href) : u.origin === new URL(url).origin;
    if (!local || req.method() !== 'GET' || !assets.has(url === disk ? '/' + req.url().slice(new URL('.',disk).href.length) : u.pathname)) {
      errors.push(req.url());
      return route.abort();
    }
    if (mode === 'fallback' && ['image','font'].includes(req.resourceType())) return route.abort();
    return route.continue();
  });
  try {
    await page.goto(url);
    await page.evaluate(() => document.fonts.ready);
    const $ = selector => page.locator(selector);
    if (mode !== 'fallback') {
      assert(await page.evaluate(() => Array.from(document.images).every(i=>i.naturalWidth>0)));
      assert.equal(await page.evaluate(() => [...document.fonts].filter(f=>f.status==='loaded').length),2);
    }
    assert.equal(await $('.source').getAttribute('href'),row.split(',')[3]);
    assert.match(await $('.thread').innerText(),/30 Nov 2026[\s\S]*15 accounts[\s\S]*\$39\/month/);
    assert(await page.evaluate(() => [...document.links].every(a=>a.getAttribute('href').startsWith('#')
      ? document.getElementById(a.hash.slice(1))
      : a.protocol==='https:' && a.relList.contains('noreferrer') && a.relList.contains('noopener'))));
    assert.equal(await page.locator('form,input,iframe').count(),0);
    assert(await $('nav').isVisible());
    assert.equal(await page.evaluate(()=>getComputedStyle(document.documentElement).scrollBehavior),'auto');
    const initial = requests;
    await page.keyboard.press('Tab');
    assert(await $('.skip').evaluate(el=>el===document.activeElement && getComputedStyle(el).outlineStyle!=='none'));
    await page.keyboard.press('Enter');
    assert(page.url().endsWith('#main'));
    await page.keyboard.press('Tab');
    assert(await $('.pitch a').evaluate(el=>el===document.activeElement));
    await page.keyboard.press('Enter');
    assert(page.url().endsWith('#example'));
    const original = await $('.thread dl').innerText();
    if (mode === 'static') {
      assert.equal(await $('.outcome:visible').count(),2);
      assert(await $('.choices').isHidden());
    } else {
      for (const key of ['close','review','close','review']) {
        const b = $('button[aria-controls="'+key+'"]');
        await b.focus();
        await page.keyboard.press('Space');
        assert.equal(await b.getAttribute('aria-pressed'),'true');
        assert.equal(await $('.outcome:visible').getAttribute('id'),key);
        assert.equal(await $('.thread dl').innerText(),original);
      }
      await $('button[aria-controls="close"]').click();
      assert(await $('#close').isVisible());
    }
    for (const s of await $('summary').all()) {
      await s.focus();
      await page.keyboard.press('Enter');
      assert(await s.evaluate(el=>el.parentElement.open));
    }
    assert.match(await $('.closing details').innerText(),/Nothing was sent or stored/);
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow at '+width);
    assert.equal(requests,initial);
    if(url!==disk) assert(await page.evaluate(()=>!localStorage.length && !sessionStorage.length && !document.cookie));
    if(mode==='normal') {
      await page.reload();
      assert(await $('#review').isVisible());
    }
    assert.deepEqual(errors,[]);
    console.log('pass',url===disk?'disk':'loopback',width,mode);
  } finally { await page.close(); }
}

(async()=>{
  const browser = await chromium.launch();
  try {
    await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
    const url = 'http://127.0.0.1:'+server.address().port+'/index.html';
    for(const width of [320,390,760,761,768,960,1024,1360]) await check(browser,disk,width);
    await check(browser,url,1280);
    await check(browser,url,390,'static');
    await check(browser,url,320,'fallback');
    console.log('Runtime assets in bytes',size);
  } finally { server.close(); await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1});
