// WCAG 2.2: text 4.5:1 (1.4.3); field boundaries and focus 3:1 (1.4.11).
import { test } from "node:test";
import assert from "node:assert/strict";
import { cssVar, contrast } from "./helpers.mjs";

const themes = { light: "", dark: "-dark" };
const c = (name, suffix) => {
  const v = cssVar(`c-${name}${suffix}`) ?? cssVar(`c-${name}`);
  assert.ok(v?.startsWith("#"), `--c-${name}${suffix}`);
  return v;
};
const surfaces = ["page", "tray", "surface", "subtle"];

for (const [theme, s] of Object.entries(themes)) {
  test(`${theme}: reading text on every working surface ≥ 4.5`, () => {
    for (const fg of ["ink", "text", "text-muted"]) {
      for (const bg of surfaces) {
        const r = contrast(c(fg, s), c(bg, s));
        assert.ok(r >= 4.5, `${fg} on ${bg}: ${r.toFixed(2)}`);
      }
    }
  });

  test(`${theme}: state text on its tint ≥ 4.5`, () => {
    for (const k of ["brand-text", "cooling", "closed", "info", "success", "error"]) {
      const tint = k === "brand-text" ? "brand-tint" : `${k}-tint`;
      const r = contrast(c(k, s), c(tint, s));
      assert.ok(r >= 4.5, `${k} on ${tint}: ${r.toFixed(2)}`);
    }
  });

  test(`${theme}: primary key label ≥ 4.5`, () => {
    for (const bg of ["primary", "primary-hover"]) {
      const r = contrast(c("on-primary", s), c(bg, s));
      assert.ok(r >= 4.5, `on-primary on ${bg}: ${r.toFixed(2)}`);
    }
  });

  test(`${theme}: field boundary and focus ring ≥ 3 on adjacent surfaces`, () => {
    for (const fg of ["field-border", "focus"]) {
      for (const bg of surfaces) {
        const r = contrast(c(fg, s), c(bg, s));
        assert.ok(r >= 3, `${fg} on ${bg}: ${r.toFixed(2)}`);
      }
    }
  });

  test(`${theme}: visited links stay readable ≥ 4.5`, () => {
    for (const bg of surfaces) {
      const r = contrast(c("link-visited", s), c(bg, s));
      assert.ok(r >= 4.5, `link-visited on ${bg}: ${r.toFixed(2)}`);
    }
  });
}

test("brand red stays out of small text on light surfaces", () => {
  // DESIGN.md: #FF360B is 3.63:1 on white — large text and icons only.
  assert.ok(contrast(c("brand", ""), c("page", "")) < 4.5);
  assert.ok(contrast(c("brand-text", ""), c("page", "")) >= 4.5);
});
