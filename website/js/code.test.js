// Exercise the shipped highlighter. Simulating the source as escaped HTML can
// hide bugs where highlighting splits a character reference across spans.
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { runInNewContext } = require('node:vm');
const script = readFileSync(join(__dirname, 'code.js'), 'utf8');

function render(textContent, language = 'python') {
  const block = {
    textContent,
    replaceChildren(...parts) {
      this.tokens = parts.filter((part) => typeof part !== 'string');
      this.textContent = parts
        .map((part) => (typeof part === 'string' ? part : part.textContent))
        .join('');
    },
  };
  const document = {
    addEventListener(event, handler) {
      handler();
    },
    querySelectorAll(selector) {
      return selector === 'pre code.language-' + language ? [block] : [];
    },
    createElement(tag) {
      assert.equal(tag, 'span');
      return {};
    },
  };
  runInNewContext(script, { document });
  assert.equal(block.textContent, textContent);
  return block.tokens;
}

const cases = [
  {
    label: 'import + as + class (original bug report)',
    source: 'import arnio as ar\nclass MyModel:\n    pass',
  },
  {
    label: 'from / import + comment + string',
    source:
      'from arnio import ArFrame\n# Load data\ndf = ar.read_csv("data.csv")\nresult = schema.validate(df)',
  },
  {
    label: 'keyword inside an identifier should not match',
    source:
      'import arnio\nclass DataClass:\n    is_valid = True\n    if is_valid:\n        return None',
  },
  {
    label: 'source containing < and > literals',
    source: '# assert x > 0 and x < 100\nassert x > 0',
  },
  {
    label: 'keyword inside a string literal',
    source: 'msg = "class is not a problem"\nprint(msg)',
  },
  {
    label: 'no broken nested spans in innerHTML',
    source: 'import arnio as ar\nclass MyModel:\n    pass',
  },
  {
    label: 'quoted output in cleaning example',
    source: "print(cleaned['name'].tolist())  # ['Ada', 'Lin']",
  },
  {
    label: 'numeric entities are preserved exactly',
    source: "msg = '&#39; &amp; <span> 100 #12'",
  },
];

for (const item of cases) {
  render(item.source);
  console.log('PASS', item.label);
}
for (const language of ['python', 'bash']) {
  const tokens = render("x = 'A#123' # 'Ada', 100", language);
  assert.equal(tokens.length, 2);
  assert.equal(tokens[0].className, 'token-string');
  assert.equal(tokens[1].className, 'token-comment');
}
assert.equal(render('class C')[0].className, 'token-keyword');
assert.equal(render('14.4')[0].className, 'token-number');
