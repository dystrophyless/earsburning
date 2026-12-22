import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { test } from "node:test";
import postcss from "postcss";

const read = path => readFileSync(new URL(path, import.meta.url), "utf8");
const theme = postcss.parse(read("../src/styles/affect-theme.css"));
const registry = postcss.parse(read("../src/styles/affect-registry.css"));
const base = postcss.parse(read("../src/styles/base.css"));
const readme = read("../affect/README.md");
const textBoxes = [".ui-tf__box", ".ui-ta__box"];
const controls = [".ui-sel__field", ".ui-seg__opt", ".ui-dm__item", ".ui-pm__item", ".menu-trigger", ".hint"];
const textFocus = 'html:not([data-focus-source="pointer"]) :is(.ui-tf__box, .ui-ta__box):has(:focus-visible)';
const controlFocus = 'html :is(.ui-sel__field, .ui-seg__opt, .ui-dm__item, .ui-pm__item, .menu-trigger, .hint):focus-visible';
const registrySelectFocus = "html :is(.ui-sel__trigger, .ui-tf__action, .ui-ta__expand):focus-visible";
const normalized = text => text.replace(/\s+/g, " ").trim();

function declarations(rule) {
  return Object.fromEntries(rule.nodes.filter(node => node.type === "decl").map(node => [node.prop, node.value]));
}

function findRule(selector) {
  let match;
  theme.walkRules(rule => { if (normalized(rule.selector) === selector) match = rule; });
  assert.ok(match, selector);
  return match;
}

function compare(left, right) {
  for (let i = 0; i < left.length; i += 1) {
    if (left[i] !== right[i]) return left[i] - right[i];
  }
  return 0;
}

// Focus selectors here use IDs, attributes, classes, types and the selector-list pseudos.
function specificity(selector) {
  const score = [0, 0, 0];
  while (selector) {
    const functional = /^:(is|not|has|where)\(/.exec(selector);
    if (functional) {
      let depth = 1;
      let end = functional[0].length;
      for (; end < selector.length && depth > 0; end += 1) {
        if (selector[end] === "(") depth += 1;
        if (selector[end] === ")") depth -= 1;
      }
      if (functional[1] !== "where") {
        const highest = postcss.list.comma(selector.slice(functional[0].length, end - 1))
          .map(specificity).sort(compare).at(-1);
        for (let i = 0; i < score.length; i += 1) score[i] += highest[i];
      }
      selector = selector.slice(end);
      continue;
    }
    const token = /^(#[\w-]+|\.[\w-]+|\[[^\]]+\]|::?[\w-]+|[\w-]+|[\s>*+~]+)/.exec(selector);
    assert.ok(token, `Unsupported selector syntax: ${selector}`);
    if (token[0].startsWith("#")) score[0] += 1;
    else if (/^(\.|\[|:[^:])/.test(token[0])) score[1] += 1;
    else if (/^(::|[\w-])/.test(token[0])) score[2] += 1;
    selector = selector.slice(token[0].length);
  }
  return score;
}

test("maps only the app font, text, focus and functional colors and leaves Classic neutrals alone", () => {
  const mapped = declarations(findRule(":root"));
  assert.deepEqual(Object.keys(mapped).sort(), [
    "blue", "danger", "danger-soft", "focus", "font", "info", "info-soft", "muted", "placeholder",
    "red", "success", "success-soft", "warning", "warning-soft",
  ].map(name => `--aui-${name}`));
  assert.equal(mapped["--aui-muted"], "var(--text-muted)");
  assert.equal(mapped["--aui-placeholder"], "var(--text-muted)");
  assert.equal(mapped["--aui-focus"], "var(--focus)");
  assert.equal(mapped["--aui-font"], "var(--font)");
  const semantic = new Set([...read("../src/styles/tokens.css").matchAll(/(--[\w-]+)\s*:/g)].map(match => match[1]));
  for (const [name, value] of Object.entries(mapped)) {
    for (const [, token] of value.matchAll(/var\((--[\w-]+)/g)) {
      assert.ok(semantic.has(token) && !token.startsWith("--c-"), `${name} must map to a semantic token`);
    }
  }
  theme.walkDecls(decl => {
    assert.doesNotMatch(decl.value, /#[\da-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(/i, decl.prop);
    if (/(?:^|-)color$|^background$/.test(decl.prop)) {
      assert.match(decl.value, /^(?:var\(|transparent$|inherit$|color-mix\()/, decl.prop);
    }
    // Field edges, fills and control heights come from the pinned Classic stylesheet.
    assert.doesNotMatch(decl.prop, /^--ui-(?:tf|ta|sel)-(?:line|edge|edge-focus|surface|readonly)$|^--ui-(?:seg|tgl)-h$/);
  });
});

test("email-code box edges match the Classic text field in both themes", () => {
  const otp = postcss.parse(read("../src/styles/otp-input.css"));
  const values = (root, selector) => {
    let found;
    root.walkRules(rule => { if (!found && normalized(rule.selector) === selector) found = declarations(rule); });
    assert.ok(found, selector);
    return found;
  };
  const fallback = value => /#[\da-f]{6}/i.exec(value)[0];
  for (const prefix of ["", ':where(.dark, [data-theme="dark"]) ']) {
    const field = values(registry, `${prefix}.ui-tf`);
    const box = values(otp, `${prefix}.ui-otp`);
    for (const [code, text] of [["line", "line"], ["edge", "edge"], ["line-strong", "edge-focus"]]) {
      assert.equal(box[`--ui-otp-${code}`], fallback(field[`--ui-tf-${text}`]), `${prefix}${code}`);
    }
  }
});

test("documents each patch rule with the same reason and value", () => {
  const rows = new Set(readme.split("\n").map(line => line.trim()));
  theme.walk(node => {
    if (node.type !== "rule" && node.type !== "atrule") return;
    assert.equal(node.prev()?.type, "comment", node.toString());
    const name = node.type === "rule" ? normalized(node.selector) : `@${node.name} ${node.params}`;
    const value = node.type === "rule"
      ? Object.entries(declarations(node)).map(([key, value]) => `${key}: ${value}`).join("; ")
      : "See scoped rules below";
    assert.ok(rows.has(`| \`${name}\` | \`${value}\` | ${node.prev().text} |`), name);
  });
});

test("Still active uses the three Warm look tokens", () => {
  assert.deepEqual(declarations(findRule(".ui-bdg.badge-active")), {
    "--bg": "var(--brand-tint)",
    "--fg": "var(--brand-text)",
    "--dot": "var(--brand)",
  });
});

test("focus ring selectors retain their pointer scope and win over outline resets", () => {
  for (const selector of [textFocus, controlFocus, registrySelectFocus]) {
    const rule = findRule(selector);
    assert.doesNotMatch(rule.selector, /:where\(/);
    assert.deepEqual(declarations(rule), { outline: "2px solid var(--focus)", "outline-offset": "2px" });
  }
  assert.deepEqual(specificity(textFocus), [0, 3, 1]);
  assert.deepEqual(specificity(controlFocus), [0, 2, 1]);
  theme.walkRules(rule => {
    if (textBoxes.some(box => rule.selector.includes(box)) && Object.hasOwn(declarations(rule), "outline")) {
      assert.equal(rule.selector, textFocus);
    }
  });
  for (const source of [base, registry]) {
    source.walkRules(rule => {
      const outline = declarations(rule).outline;
      if (outline !== "none" && outline !== "0") return;
      for (const selector of rule.selectors.filter(candidate => candidate.includes(":focus-visible"))) {
        const resetsTabIndex = /\[tabindex=(?:"-1"|'-1'|-1)\]/i.test(selector);
        for (const [classes, focus] of [
          [textBoxes, textFocus],
          [controls, controlFocus],
          [[".ui-sel__trigger", ".ui-tf__action", ".ui-ta__expand"], registrySelectFocus],
        ]) {
          const mentionsControl = classes.some(name => selector.includes(name));
          const generic = postcss.list.space(selector).at(-1).replaceAll(":focus-visible", "") === "*";
          if (resetsTabIndex || mentionsControl || generic) {
            assert.ok(compare(specificity(selector), specificity(focus)) < 0, selector);
          }
        }
      }
    });
  }
});

test("retained controls stay matte, the Warm dot static and the Classic skeleton sweeping", () => {
  theme.walkRules(/\.(?:button|chip|notice|toast|tray)\b/, rule => {
    const value = Object.values(declarations(rule)).join(" ");
    assert.doesNotMatch(value, /gradient|\b9999?px\b/i, rule.selector);
    assert.doesNotMatch(declarations(rule)["box-shadow"] ?? "", /glow|shine|color-mix/i, rule.selector);
  });
  assert.equal(declarations(findRule(".ui-bdg__dot[data-live]::after")).animation, "none");
  // The only skeleton override left is the shared reduced-motion block.
  theme.walkRules(/\.ui-skl/, rule => {
    assert.equal(rule.parent.params, "(prefers-reduced-motion: reduce)", rule.selector);
  });
  const sheen = [];
  registry.walkRules(".ui-skl::after", rule => sheen.push([rule.parent.params ?? "", declarations(rule)]));
  assert.ok(sheen.some(([media, value]) => !media && /ui-skl-sweep.*infinite/.test(value.animation)), "sweep");
  assert.ok(sheen.some(([media, value]) => media === "(prefers-reduced-motion: reduce)" && value.display === "none"), "hidden sheen");
});
