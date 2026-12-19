import assert from "node:assert/strict";
import { test } from "node:test";
import { api, ApiError, onSessionLost } from "../src/api.ts";
import { feedView, links } from "../src/feed-access.ts";
import { currentPath, followLink, navigate } from "../src/router.ts";

function account({ mode = "restricted", saved = false, attempt = "none", used = 0, drafts = 0 } = {}) {
  return { mode, saved_posts: saved, free_check: { attempt, checks_used: used, saved_drafts: drafts } };
}

test("active and switch-off accounts use the normal feed despite a view override", () => {
  for (const mode of ["active", "open"]) {
    const access = account({ mode, saved: true, attempt: "done", used: 1 });
    for (const requested of [null, "saved", "check"]) assert.equal(feedView(access, true, requested), "normal");
  }
});

test("restricted accounts use the first matching row", () => {
  const rows = [
    [account({ saved: true, attempt: "running" }), false, "no-product"],
    [account({ saved: true, attempt: "running", used: 1 }), true, "free-check-start"],
    [account({ saved: true, attempt: "done", used: 1 }), true, "free-check-result"],
    [account({ saved: true }), true, "feed-frozen"],
    [account(), true, "free-check-start"],
    [account({ attempt: "failed" }), true, "free-check-start"],
    [account({ attempt: "failed", used: 1 }), true, "free-check-result"],
  ];
  for (const [access, hasProduct, expected] of rows) {
    assert.equal(feedView(access, hasProduct), expected);
    assert.equal(feedView(access, hasProduct, "unknown"), expected);
  }
});

test("saved and check overrides require available posts or a result", () => {
  const result = account({ saved: true, attempt: "done", used: 1 });
  assert.equal(feedView(result, true, "saved"), "feed-frozen");
  assert.equal(feedView(result, false, "saved"), "no-product");
  assert.equal(feedView(account({ saved: true, attempt: "running" }), true, "saved"), "feed-frozen");
  assert.equal(feedView(account({ attempt: "done", used: 1 }), true, "saved"), "free-check-result");
  assert.equal(feedView(account({ saved: true }), true, "check"), "feed-frozen");
  assert.equal(feedView(account({ saved: true, attempt: "failed", used: 1 }), true, "check"), "free-check-result");
  assert.equal(feedView(account({ saved: true, attempt: "running", used: 1 }), true, "check"), "free-check-result");
});

test("header links follow the displayed screen and the account's saved content", () => {
  const saved = { href: "/feed?view=saved", label: "View saved posts" };
  const check = { href: "/feed?view=check", label: "View free check results" };
  const drafts = { href: "/feed/drafts", label: "Saved drafts" };

  assert.deepEqual(links(account({ saved: true, attempt: "running" }), "free-check-start"), [saved]);
  assert.deepEqual(links(account({ attempt: "running" }), "free-check-start"), []);
  assert.deepEqual(links(account({ saved: true, attempt: "running", used: 1, drafts: 2 }), "free-check-start"), [saved, drafts]);
  assert.deepEqual(links(account({ saved: true }), "free-check-start"), []);
  assert.deepEqual(links(account({ saved: true, used: 1, drafts: 2 }), "free-check-result"), [saved, drafts]);
  assert.deepEqual(links(account({ used: 1, drafts: 2 }), "free-check-result"), [drafts]);
  assert.deepEqual(links(account({ saved: true, used: 1 }), "free-check-result"), [saved]);
  assert.deepEqual(links(account({ saved: true, used: 1, drafts: 2 }), "feed-frozen"), [check, drafts]);
  assert.deepEqual(links(account({ saved: true }), "feed-frozen"), []);
  assert.deepEqual(links(account({ saved: true, used: 1 }), "feed-frozen"), [check]);
  assert.deepEqual(links(account({ saved: true, used: 1, drafts: 2 }), "no-product"), []);
  assert.deepEqual(links(account({ mode: "active", saved: true, used: 1, drafts: 2 }), "normal"), []);
});

test("feed view links preserve the query in client navigation", (t) => {
  const where = new URL("https://example.test/feed");
  const history = { pushState: (_state, _title, to) => { where.href = new URL(to, where).href; } };
  const browser = new EventTarget();
  let notifications = 0;
  browser.addEventListener("eb:navigate", () => { notifications += 1; });
  for (const [name, value] of Object.entries({ location: where, history, window: browser })) {
    Object.defineProperty(globalThis, name, { value, configurable: true });
    t.after(() => { delete globalThis[name]; });
  }

  let intercepted = false;
  followLink({ button: 0, preventDefault: () => { intercepted = true; } }, "/feed?view=saved");
  assert.equal(intercepted, true);
  assert.equal(currentPath(), "/feed");
  assert.equal(where.search, "?view=saved");
  navigate("/feed");
  assert.equal(where.search, "");
  navigate("/feed/drafts");
  assert.equal(currentPath(), "/feed/drafts");
  assert.equal(notifications, 3);
});

test("paid access calls use the agreed methods and draft payload", async (t) => {
  const json = (body, status = 200) => Response.json(body, { status });
  const empty = () => new Response(null, { status: 204 });
  const summary = account().free_check;
  const cases = [
    [api.access, "GET", "/api/access", undefined, json(account())],
    [api.startFreeCheck, "POST", "/api/free-check", undefined, json(summary, 202)],
    [api.freeCheck, "GET", "/api/free-check", undefined, json({ attempt: { state: "running" }, result: null })],
    [api.savedDrafts, "GET", "/api/free-check/drafts", undefined, json([])],
    [() => api.saveDraft(9, "post-1", "Reply"), "PUT", "/api/free-check/drafts",
      { check_id: 9, item: "post-1", text: "Reply" }, empty()],
    [api.billingReturned, "POST", "/api/billing/return", undefined, empty()],
    [api.billingPortal, "POST", "/api/billing/portal", undefined, json({ url: "https://example.test/portal" })],
  ];

  for (const [call, method, path, body, response] of cases) {
    const fetch = t.mock.method(globalThis, "fetch", async () => response);
    const expected = response.status === 204 ? undefined : await response.clone().json();
    assert.deepEqual(await call(), expected);
    assert.equal(fetch.mock.callCount(), 1);
    const [url, options] = fetch.mock.calls[0].arguments;
    assert.equal(url, path);
    assert.equal(options.method, method);
    assert.equal(options.credentials, "same-origin");
    assert.equal(options.body, JSON.stringify(body));
    fetch.mock.restore();
  }
});

test("a coded refusal preserves its message without triggering session loss", async (t) => {
  const sessions = [];
  onSessionLost((status) => sessions.push(status));
  t.after(() => onSessionLost(() => {}));
  const message = "You've used your 3 free AI drafts.";
  t.mock.method(globalThis, "fetch", async () => Response.json({ error: message, code: "draft_limit" }, { status: 403 }));
  await assert.rejects(api.draftReply("post-1"), (error) =>
    error instanceof ApiError && error.status === 403 && error.code === "draft_limit" && error.message === message);
  assert.deepEqual(sessions, []);
});
