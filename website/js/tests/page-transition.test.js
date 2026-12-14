const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const source = readFileSync(join(__dirname, '../page-transition.js'), 'utf8');
const origin = 'https://arnio.test';

function run({
  reduced = false,
  referrer = '',
  hash = '',
  type = 'navigate',
} = {}) {
  const motion = Object.assign(new EventTarget(), { matches: reduced });
  const window = Object.assign(new EventTarget(), { matchMedia: () => motion });
  const body = {
    prepend(node) {
      this.loader = node;
    },
  };
  const document = Object.assign(new EventTarget(), {
    querySelector(selector) {
      assert.equal(selector, '.hero-lockup');
      return body;
    },
    referrer,
    readyState: 'loading',
    createElement: () =>
      Object.assign(new EventTarget(), {
        classList: new Set(),
        setAttribute(key, value) {
          this[key] = value;
        },
        remove() {
          delete body.loader;
        },
      }),
  });
  const timers = new Map();
  runInNewContext(source, {
    window,
    document,
    AbortController,
    location: { origin, hash },
    performance: { getEntriesByType: () => [{ type }] },
    setTimeout(callback, delay) {
      timers.set(delay, callback);
      return delay;
    },
    clearTimeout(id) {
      timers.delete(id);
    },
  });
  function nextTimer() {
    const key = Math.min(...timers.keys());
    const callback = timers.get(key);
    timers.delete(key);
    callback();
  }
  function ready() {
    document.readyState = 'interactive';
    document.dispatchEvent(new Event('DOMContentLoaded'));
  }
  return { body, window, motion, timers, nextTimer, ready };
}

test('internal links, fragments, history and reduced motion skip the loader', () => {
  for (const options of [
    { referrer: origin + '/index.html' },
    { hash: '#install' },
    { type: 'back_forward' },
    { reduced: true },
  ]) {
    const { body, timers } = run(options);
    assert.equal(body.loader, undefined);
    assert.equal(timers.size, 0);
  }
});

test('the intro uses seven tiles in the Arnio colors and stays within three seconds', () => {
  const { body, timers } = run();
  const tiles = body.loader.innerHTML.match(/<rect\b[^>]*>/g);
  assert.equal(tiles.length, 7);
  const jumps = [...body.loader.innerHTML.matchAll(/--jump:(\d+)ms/g)];
  assert.equal(new Set(jumps.map((match) => match[1])).size, 7);
  const colors = tiles.map((tile) => tile.match(/fill="(#[a-f0-9]+)"/)[1]);
  assert.deepEqual(colors.sort(), [
    '#00baaa',
    '#00baaa',
    '#5c29ae',
    '#5c29ae',
    '#f14e24',
    '#f14e24',
    '#f14e24',
  ]);
  assert.deepEqual([...timers.keys()], [2150, 3000]);
});

test('direct arrivals and reloads fade once the page and logo are ready', () => {
  for (const options of [{}, { type: 'reload', referrer: origin + '/' }]) {
    const { body, timers, ready, nextTimer } = run(options);
    assert.equal(body.loader['aria-hidden'], 'true');
    assert.match(body.loader.innerHTML, />Arnio</);
    const [first, last] = options.type
      ? [ready, nextTimer]
      : [nextTimer, ready];
    first();
    assert.equal(body.loader.classList.has('is-ready'), false);
    last();
    assert.equal(body.loader.classList.has('is-ready'), true);
    body.loader.dispatchEvent(new Event('transitionend'));
    assert.equal(body.loader, undefined);
    assert.equal(timers.size, 0);
  }
});

test('input, leaving the page or changing motion preferences dismisses immediately', () => {
  for (const name of [
    'keydown',
    'pointerdown',
    'touchstart',
    'wheel',
    'pagehide',
    'change',
  ]) {
    const { window, motion, body, timers } = run();
    const target = name === 'change' ? motion : window;
    assert.ok(target.dispatchEvent(new Event(name, { cancelable: true })));
    assert.equal(body.loader, undefined);
    assert.equal(timers.size, 0);
  }
});

test('a stalled page or missing transition event cannot leave the loader up', () => {
  for (const stalled of [true, false]) {
    const { body, nextTimer, ready } = run();
    if (!stalled) ready();
    nextTimer();
    nextTimer();
    assert.equal(body.loader, undefined);
  }
});
