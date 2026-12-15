# Discover local preview

Open [index.html](index.html) directly. No installation or build is required. For an HTTP preview, run `python -m http.server 4173 --bind 127.0.0.1 --directory landing` from the repository root and visit [the local page](http://127.0.0.1:4173/). Stop with Ctrl+C.

## What to try

Choose **Try the demo**. Compare the two simulated histories. The same URL returns on day four. An open choice with confirmed volume and budget warrants review. A repost after the buyer picked a scheduler stays closed. The original question remains visible for comparison. Reload to reset. With scripting disabled both explanations remain visible.

[Screen row 8](../docs/product/publishing-alerts/screen.csv) and [P1 and P2](../docs/product/publishing-alerts/README.md#product-evidence) document the original constraint and historical price. The first two [replay rows](https://github.com/dystrophyless/earsburning/blob/afd326da711140164485171cdfd1db90f7606881/docs/product/kill-the-prompt/replay.md) supply the hypothetical continuations. Source links leave the preview only when clicked.

This static example performs no monitoring or posting. The pilot disclosure sends nothing. No recruitment, payment, visitor measurement or demand test has taken place here.

## Repeat the browser checks

Tested with Node 22 and Playwright 1.65.2. From the repository root, use an existing Playwright installation with Chromium via `PLAYWRIGHT_PATH` (absolute module directory), or install separately in a temporary folder. For example in PowerShell with npm available

```powershell
$tools = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
npm install --prefix $tools playwright@1.65.2
$env:PLAYWRIGHT_PATH = Join-Path $tools 'node_modules/playwright'
node "$env:PLAYWRIGHT_PATH/cli.js" install chromium
node scripts/check-landing.cjs
```

The test starts a temporary loopback server, restricts requests to local assets and exercises keyboard navigation, pointer input, state reset, reduced motion, missing assets, disabled scripting and widths from 320 to 1360 CSS pixels. It checks the archived URL and plan against the ledger. It cannot verify remote availability, physical devices, screen reader announcements or willingness to pay.

The two Latin variable fonts come from Fontsource. See the bundled [Bricolage Grotesque](fonts/bricolage-grotesque-LICENSE.txt) and [DM Sans](fonts/dm-sans-LICENSE.txt) licenses.
