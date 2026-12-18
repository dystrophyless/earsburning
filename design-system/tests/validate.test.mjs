// Account and product form checks used by the application screens.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  codeError, emailError, MAX_PHRASES, normalizeProduct, passwordError, productPayload,
  validatePasswordChange, validateProduct, validateSignIn, validateSignUp,
} from "../src/app/validate.ts";

test("email must be present and shaped like an address", () => {
  assert.equal(emailError(""), "Enter your email.");
  assert.match(emailError("founder@"), /name@example.com/);
  assert.equal(emailError("  founder@example.com "), undefined);
});

test("sign-up enforces the minimum password length; sign-in only asks for one", () => {
  assert.deepEqual(validateSignUp({ email: "a@b.co", password: "short" }), { password: "Use at least 8 characters." });
  assert.deepEqual(validateSignUp({ email: "a@b.co", password: "long enough" }), {});
  assert.deepEqual(validateSignIn({ email: "a@b.co", password: "x" }), {});
  assert.deepEqual(validateSignIn({ email: "", password: "" }), { email: "Enter your email.", password: "Enter your password." });
  assert.equal(passwordError("12345678", 10), "Use at least 10 characters.");
});

test("the email code has exactly the expected digits", () => {
  assert.equal(codeError(""), "Enter the code from the email.");
  assert.equal(codeError("12345"), "The code has 6 digits.");
  assert.equal(codeError("123456"), undefined);
  assert.equal(codeError("1234", 4), undefined);
});

test("a new password must differ from the current one", () => {
  assert.deepEqual(validatePasswordChange({ current: "same password", next: "same password" }), { next: "Choose a password different from the current one." });
  assert.deepEqual(validatePasswordChange({ current: "", next: "new password" }), { current: "Enter your current password." });
});

const product = (patch = {}) => ({ name: "Scheduler", phrases: ["schedule posts"], facts: [], ...patch });

test("a product needs a name and at least one phrase", () => {
  assert.deepEqual(validateProduct(product()), {});
  assert.deepEqual(validateProduct(product({ name: " ", phrases: ["", " "] })), { name: "Name the product.", phrases: "Add at least one search phrase." });
});

test("duplicate phrases are caught case- and space-insensitively", () => {
  assert.deepEqual(validateProduct(product({ phrases: ["Schedule  posts", "schedule posts"] })), { "phrase-1": "Same as phrase 1." });
});

test("more than ten phrases is refused", () => {
  const phrases = Array.from({ length: MAX_PHRASES + 1 }, (_, i) => `phrase ${i}`);
  assert.equal(validateProduct(product({ phrases })).phrases, "Use at most 10 phrases.");
});

test("a fact needs text and a source; an empty row is ignored", () => {
  const facts = [
    { id: "a", kind: "supported", text: "LinkedIn on paid plans", source: "", checked: "2026-12-01" },
    { id: "b", kind: "limit", text: "", source: "", checked: "2026-12-01" },
  ];
  assert.deepEqual(validateProduct(product({ facts })), { "fact-a-source": "Say where this comes from, e.g. Pricing page." });
  const saved = normalizeProduct(product({ phrases: [" a ", ""], facts }));
  assert.deepEqual(saved.phrases, ["a"]);
  assert.deepEqual(saved.facts.map((f) => f.id), ["a"]);
});

test("without facts editing the payload has no facts key, so nothing is deleted", () => {
  const facts = [{ id: "a", kind: "supported", text: "LinkedIn on paid plans", source: "Pricing page", checked: "2026-12-01" }];
  const without = productPayload(product({ name: " Inbox ", phrases: [" a ", ""], facts }), false);
  assert.deepEqual(without, { name: "Inbox", phrases: ["a"] });
  assert.equal("facts" in without, false);
  assert.deepEqual(productPayload(product({ facts }), true).facts.map((f) => f.id), ["a"]);
});
