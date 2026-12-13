const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { runInNewContext } = require("node:vm");
const source = readFileSync(join(__dirname, "../page-transition.js"), "utf8");

function run({ reduced = false, native = false, hasHeader = true } = {}) {
  let animations = 0;
  const window = { matchMedia: () => ({ matches: reduced }) };
  if (native) window.onpagereveal = null;
  const document = {
    addEventListener(type, callback) {
      assert.equal(type, "DOMContentLoaded");
      callback();
    },
    querySelector(selector) {
      // Navigation, anchors, downloads and external links are all left to the browser.
      assert.equal(selector, ".page-hero");
      return hasHeader ? { animate: () => animations++ } : null;
    }
  };
  runInNewContext(source, { document, window });
  return animations;
}

assert.equal(run(), 1);
assert.equal(run({ native: true }), 0);
assert.equal(run({ reduced: true }), 0);
assert.equal(run({ hasHeader: false }), 0);
