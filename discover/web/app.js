"use strict";
// External text is only ever written with textContent. Never parse HTML strings here.
(() => {
  const $ = (id) => document.getElementById(id);
  const DECISIONS = [["pass", "Pass"], ["watch", "Watch"], ["ready", "Ready"]];
  const REASONS = [["not_request", "Not a request"], ["no_fit", "Does not fit"], ["too_late", "Too late"],
    ["advertising", "Advertising"], ["other", "Other"]];
  let mode = "login";
  let last = null;
  let product = null;
  let pendingTimer = null;

  function setStatus(text, kind) {
    const el = $("status");
    el.textContent = text || "";
    el.className = "status" + (kind ? " " + kind : "");
  }

  function show(view) {
    $("auth").hidden = view !== "auth";
    $("feed").hidden = view !== "feed";
    $("setup").hidden = view !== "setup";
    $("verify").hidden = view !== "verify";
  }

  function showVerify(email) {
    $("verify-note").textContent =
      "We sent a 6-digit code to " + (email || "your email address") + ". It expires in 10 minutes.";
    $("verify-code").value = "";
    $("verify-error").textContent = "";
    setStatus("");
    show("verify");
    $("verify-code").focus();
  }

  async function submitVerify(event) {
    event.preventDefault();
    const code = $("verify-code").value.trim();
    const error = $("verify-error");
    if (!/^[0-9]{6}$/.test(code)) {
      error.textContent = "Enter the 6-digit code from the email.";
      return;
    }
    $("verify-submit").disabled = true;
    error.textContent = "";
    let res;
    let body = null;
    try {
      res = await fetch("/api/auth/verify", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      });
      body = await res.json().catch(() => null);
    } catch {
      res = null;
    } finally {
      $("verify-submit").disabled = false;
    }
    if (res && res.ok) return start();
    if (res && res.status === 401) return showAuth("Your session ended. Sign in again.");
    if (res && res.status === 429) {
      error.textContent = "Too many wrong codes. Send a new code and try again.";
    } else if (res && res.status === 400 && body && body.error === "Code expired, ask for a new code") {
      error.textContent = "This code has expired. Send a new code.";
    } else if (res && res.status === 400) {
      error.textContent = "That code is not right. Check the email and try again.";
    } else {
      error.textContent = "Verification is unavailable. Try again later.";
    }
  }

  async function resendCode() {
    const error = $("verify-error");
    $("verify-resend").disabled = true;
    let res;
    try {
      res = await fetch("/api/auth/resend", { method: "POST", credentials: "same-origin" });
    } catch {
      res = null;
    } finally {
      $("verify-resend").disabled = false;
    }
    if (res && res.status === 204) {
      error.textContent = "";
      return setStatus("A new code is on its way.", "");
    }
    if (res && res.status === 401) return showAuth("Your session ended. Sign in again.");
    error.textContent = res && res.status === 429
      ? "Please wait a minute before asking for another code."
      : "Could not send a new code. Try again later.";
  }

  function showAuth(message) {
    last = null;
    product = null;
    clearTimeout(pendingTimer);
    $("edit-search").hidden = true;
    $("cards").replaceChildren();
    $("who").textContent = "";
    $("signout").hidden = true;
    setStatus(message || "", message ? "stale" : "");
    setMode(mode);
    show("auth");
  }

  function setMode(next) {
    mode = next;
    const signup = mode === "signup";
    $("auth-title").textContent = signup ? "Create an account" : "Sign in";
    $("auth-submit").textContent = signup ? "Create account" : "Sign in";
    $("auth-toggle").textContent = signup ? "I already have an account" : "Create an account";
    $("password").autocomplete = signup ? "new-password" : "current-password";
    $("auth-error").textContent = "";
  }

  function relative(iso) {
    const t = Date.parse(iso);
    if (Number.isNaN(t)) return "";
    const s = Math.round((Date.now() - t) / 1000);
    const units = [["year", 31536000], ["month", 2592000], ["day", 86400], ["hour", 3600], ["minute", 60]];
    const fmt = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
    for (const [unit, size] of units) {
      if (Math.abs(s) >= size) return fmt.format(-Math.round(s / size), unit);
    }
    return "just now";
  }

  function safeUrl(value) {
    try {
      const url = new URL(value);
      return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
    } catch {
      return null;
    }
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function card(item, readOnly) {
    const li = el("li", "card");
    li.dataset.key = item.productId + ":" + item.id;
    li.append(el("h3", null, item.title));
    const meta = el("div", "meta");
    meta.append(el("span", "badge", item.platform), el("span", null, item.community));
    const time = el("time", null, relative(item.posted));
    time.dateTime = String(item.posted || "");
    time.title = String(item.posted || "");
    meta.append(time);
    const href = safeUrl(item.url);
    if (href) {
      const a = el("a", null, "Open original");
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      meta.append(a);
    }
    li.append(meta);
    const actions = el("div", "actions");
    for (const [value, label] of DECISIONS) {
      const b = el("button", null, label);
      b.type = "button";
      b.setAttribute("aria-pressed", String(item.decision === value));
      b.disabled = readOnly;
      b.addEventListener("click", () => decide(item, value, actions));
      actions.append(b);
    }
    const reasonLabel = (REASONS.find(([v]) => v === item.reason) || [])[1];
    actions.append(el("span", "muted", item.decision
      ? "Marked " + item.decision + (reasonLabel ? ": " + reasonLabel : "") : "Not marked"));
    li.append(actions);
    if (item.decision === "pass") {
      const reasons = el("div", "actions reasons");
      reasons.append(el("span", "muted", "Why pass? (optional)"));
      for (const [value, label] of REASONS) {
        const b = el("button", null, label);
        b.type = "button";
        b.setAttribute("aria-pressed", String(item.reason === value));
        b.disabled = readOnly;
        b.addEventListener("click", () => decide(item, "pass", reasons, value));
        reasons.append(b);
      }
      li.append(reasons);
    }
    return li;
  }

  function render(feed, readOnly) {
    const items = Array.isArray(feed.items) ? feed.items : [];
    $("cards").replaceChildren(...items.map((item) => card(item, readOnly)));
    const when = feed.last_success ? "Last successful search " + relative(feed.last_success) : "";
    $("feed-meta").textContent = [items.length + " discussions", when].filter(Boolean).join(" · ");
    show("feed");
  }

  function showSetup(current, message) {
    clearTimeout(pendingTimer);
    $("setup-product").value = current ? current.product : "";
    $("setup-phrases").value = current ? current.phrases.join("\n") : "";
    $("setup-cancel").hidden = !current;
    $("setup-error").textContent = "";
    const sources = current && Array.isArray(current.sources) ? current.sources.join(", ") : "";
    $("setup-sources").textContent = sources ? "Sources: " + sources : "";
    setStatus(message || "");
    show("setup");
    $("setup-product").focus();
  }

  async function fetchProduct() {
    // Returns {status, body}; body is the saved product on 200.
    let res;
    try {
      res = await fetch("/api/discover/product", { credentials: "same-origin", headers: { Accept: "application/json" } });
    } catch {
      return { status: 0, body: null };
    }
    let body = null;
    try {
      body = await res.json();
    } catch {
      body = null;
    }
    return { status: res.status, body };
  }

  async function editSearch() {
    const { status, body } = await fetchProduct();
    if (status === 401) return showAuth("Your session ended. Sign in again.");
    showSetup(status === 200 && body ? body : product);
  }

  async function submitSetup(event) {
    event.preventDefault();
    const name = $("setup-product").value.trim();
    const phrases = $("setup-phrases").value.split("\n").map((s) => s.trim()).filter(Boolean);
    const error = $("setup-error");
    if (!name) return (error.textContent = "Enter a product name.");
    if (phrases.length < 1 || phrases.length > 10) return (error.textContent = "Enter 1 to 10 search phrases, one per line.");
    $("setup-submit").disabled = true;
    error.textContent = "";
    let res;
    try {
      res = await fetch("/api/discover/product", {
        method: "PUT",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product: name, phrases }),
      });
    } catch {
      res = null;
    } finally {
      $("setup-submit").disabled = false;
    }
    if (res && res.status === 401) return showAuth("Your session ended. Sign in again.");
    let body = null;
    try {
      body = res ? await res.json() : null;
    } catch {
      body = null;
    }
    if (!res || !res.ok) {
      error.textContent = (body && typeof body.error === "string" && body.error) || "Could not save. Try again later.";
      return;
    }
    product = body;
    last = null;
    $("edit-search").hidden = false;
    return loadFeed();
  }

  async function loadFeed() {
    clearTimeout(pendingTimer);
    setStatus("Loading discussions…");
    let res;
    try {
      res = await fetch("/api/discover", { credentials: "same-origin", headers: { Accept: "application/json" } });
    } catch {
      return failed();
    }
    if (res.status === 401) return showAuth("Your session ended. Sign in again.");
    if (res.status === 404 && !$("signout").hidden) return showSetup(null, "Set up your product to start searching.");
    if (!res.ok) return failed();
    let feed;
    try {
      feed = await res.json();
    } catch {
      return failed();
    }
    switch (feed.state) {
      case "pending":
        render(feed, true);
        pendingTimer = setTimeout(loadFeed, 3000);
        return setStatus("Discover is searching your sources. Results appear here when the search finishes.");
      case "empty":
        last = feed;
        render(feed, true);
        return setStatus("No discussions found for these search terms yet.");
      case "unavailable":
        render({ items: [] }, true);
        return setStatus("Sources are unavailable right now. Discover will retry.", "unavailable");
      case "stale":
        last = feed;
        render(feed, true);
        return setStatus("The latest search failed. Showing the last successful results; actions are disabled until the next search succeeds.", "stale");
      default:
        last = feed;
        render(feed, false);
        return setStatus("");
    }
  }

  function failed() {
    if (last) {
      render(last, true);
      setStatus("Discover is not responding. Showing the last results you loaded; actions are disabled.", "stale");
    } else {
      show("feed");
      $("cards").replaceChildren();
      $("feed-meta").textContent = "";
      setStatus("Discover is unavailable. Check that the local server is running and reload.", "unavailable");
    }
  }

  async function decide(item, decision, actions, reason) {
    for (const b of actions.querySelectorAll("button")) b.disabled = true;
    let res;
    try {
      res = await fetch("/api/discover/decisions", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reason ? { item: item.id, decision, reason } : { item: item.id, decision }),
      });
    } catch {
      res = null;
    }
    if (res && res.status === 401) return showAuth("Your session ended. Sign in again.");
    if (!res || !res.ok) {
      setStatus("Could not save the decision. Reloading the feed.", "unavailable");
      return loadFeed();
    }
    await loadFeed();
  }

  async function submitAuth(event) {
    event.preventDefault();
    const email = $("email").value.trim();
    const password = $("password").value;
    const error = $("auth-error");
    if (!email || !password) {
      error.textContent = "Enter an email and a password.";
      return;
    }
    $("auth-submit").disabled = true;
    error.textContent = "";
    let res;
    try {
      res = await fetch(mode === "signup" ? "/api/auth/signup" : "/api/auth/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
    } catch {
      res = null;
    } finally {
      $("auth-submit").disabled = false;
    }
    if (res && res.ok) {
      $("password").value = "";
      return start();
    }
    const messages = {
      400: "Check the email and use a longer password.",
      401: "Wrong email or password.",
      409: "An account with this email already exists. Sign in instead.",
      429: "Too many attempts. Wait a little and try again.",
    };
    error.textContent = (res && messages[res.status]) || "Sign-in is unavailable. Try again later.";
  }

  async function signOut() {
    try {
      await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
    } catch {
      // The session is dropped locally either way.
    }
    showAuth("");
  }

  async function start() {
    setStatus("Loading…");
    let res;
    try {
      res = await fetch("/api/auth/me", { credentials: "same-origin", headers: { Accept: "application/json" } });
    } catch {
      return failed();
    }
    if (res.status === 401) return showAuth("");
    if (res.ok) {
      let me = null;
      try {
        me = await res.json();
      } catch {
        me = null;
      }
      const email = me && typeof me.email === "string" ? me.email : "";
      $("who").textContent = email;
      $("signout").hidden = false;
      if (me && me.verified === false) return showVerify(email);
      const { status, body } = await fetchProduct();
      if (status === 401) return showAuth("Your session ended. Sign in again.");
      if (status === 403) return showVerify($("who").textContent);
      if (status === 404) return showSetup(null, "Set up your product to start searching.");
      if (status === 200 && body) {
        product = body;
        $("edit-search").hidden = false;
      }
    } else {
      // Sign-in is not enabled on this server: show the feed without an account.
      $("who").textContent = "";
      $("signout").hidden = true;
    }
    return loadFeed();
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("auth-form").addEventListener("submit", submitAuth);
    $("auth-toggle").addEventListener("click", () => setMode(mode === "login" ? "signup" : "login"));
    $("signout").addEventListener("click", signOut);
    $("setup-form").addEventListener("submit", submitSetup);
    $("verify-form").addEventListener("submit", submitVerify);
    $("verify-resend").addEventListener("click", resendCode);
    $("setup-cancel").addEventListener("click", loadFeed);
    $("edit-search").addEventListener("click", editSearch);
    start();
  });
})();
