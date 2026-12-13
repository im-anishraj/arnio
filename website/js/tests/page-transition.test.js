// Run the shipped transition handler in a minimal document.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { runInNewContext } = require("node:vm");
const source = readFileSync(join(__dirname, "../page-transition.js"), "utf8");

function shouldSkipLink(href, attributes = {}, event = {}, reduced = false) {
  let handleClick;
  let prevented = false;
  const link = {
    getAttribute: () => href,
    hasAttribute: (key) => key in attributes,
    target: attributes.target,
    addEventListener: (_, handler) => { handleClick = handler; },
  };
  const document = {
    addEventListener: (_, handler) => handler(),
    querySelectorAll: () => [link],
    body: { classList: { add() {} } },
  };
  const window = {
    location: { origin: "https://example.com" },
    matchMedia: () => ({ matches: reduced }),
  };
  runInNewContext(source, { document, window, URL, setTimeout: (fn) => fn() });
  handleClick({ button: 0, preventDefault: () => { prevented = true; }, ...event });
  if (prevented) assert.equal(window.location.href, href);
  return !prevented;
}

assert(shouldSkipLink("mailto:test@example.com"), "skips mailto links");
assert(shouldSkipLink("tel:+911234567890"), "skips tel links");
assert(shouldSkipLink("#section"), "skips hash links");
assert(shouldSkipLink("javascript:void(0)"), "skips javascript links");
assert(shouldSkipLink("https://external.com/page"), "skips external links");
assert(shouldSkipLink("/about.html", { download: true }), "skips download links");
assert(!shouldSkipLink("/about.html"), "allows local page links");
assert(!shouldSkipLink("/contact.html"), "allows local contact page");
assert(shouldSkipLink("docs.html", { target: "_blank" }));
assert(shouldSkipLink("docs.html", {}, { ctrlKey: true }));
assert(shouldSkipLink("docs.html", {}, {}, true));
