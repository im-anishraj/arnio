// Enhance the static instructions. All commands remain visible without JS.
document.querySelectorAll('[data-install-options]').forEach(function (group) {
  const controls = group.querySelector('[role="group"]');
  const buttons = controls.querySelectorAll('button');
  const panels = group.querySelectorAll('[data-manager]');
  const demo = document.querySelector('[data-example="demo"]');
  const commands = demo.textContent.split('\n');

  function select(selected) {
    buttons.forEach((button) =>
      button.setAttribute('aria-pressed', String(button === selected))
    );
    panels.forEach((panel) => {
      panel.hidden = panel.dataset.manager !== selected.value;
    });
    const prefix =
      selected.value === 'pip' ? '' : selected.value.toLowerCase() + ' run ';
    demo.textContent = commands.map((command) => prefix + command).join('\n');
  }
  buttons.forEach((button) =>
    button.addEventListener('click', () => select(button))
  );
  select(buttons[0]);
  controls.hidden = false;
});

// Mirror the one Int(min=1) example locally. Only numbers reach the Python snippet.
document.querySelectorAll('#toggle-qty').forEach(function (quantityButton) {
  const panel = quantityButton.closest('.lab-panel');
  const fields = Array.from(panel.querySelectorAll('.qty input'));
  const verdict = document.getElementById('qty-result');
  const code = panel.querySelector('pre code');
  const original = code.textContent;
  const initial =
    '[' + fields.map((field) => field.defaultValue).join(', ') + ']';

  function update() {
    const values = fields.map((field) => field.valueAsNumber);
    const invalid = values.findIndex((value) => !Number.isSafeInteger(value));
    const failed = [];
    fields.forEach((field, i) => {
      if (values[i] < 1) failed.push(i + 1);
      field.setAttribute(
        'aria-invalid',
        String(!Number.isSafeInteger(values[i]) || values[i] < 1)
      );
    });
    const passed = failed.length === 0 && invalid < 0;
    verdict.classList.toggle('success', passed);
    const copy = panel.querySelector('.copy-btn');
    if (copy) copy.disabled = invalid >= 0;
    if (invalid >= 0) {
      verdict.textContent =
        'Enter a whole number for order ' + (invalid + 1) + '.';
      code.textContent = '# Enter whole numbers to generate the example.';
      quantityButton.firstChild.textContent = 'Reset example ';
    } else {
      const rows = (failed.length === 1 ? 'Row ' : 'Rows ') + failed.join(', ');
      verdict.textContent = passed
        ? 'All 3 rows passed'
        : rows + ' failed · Minimum quantity is 1';
      quantityButton.firstChild.textContent = passed
        ? 'Reset example '
        : failed.length === 1
          ? 'Fix quantity '
          : 'Fix quantities ';
      code.textContent = original
        .replace(initial, '[' + values.join(', ') + ']')
        .replace('# False', passed ? '# True' : '# False');
    }
    code.dispatchEvent(new Event('examplechange'));
  }

  fields.forEach((field) => {
    field.disabled = false;
    field.addEventListener('input', update);
  });
  quantityButton.hidden = false;
  quantityButton.addEventListener('click', function () {
    const reset =
      fields.some((field) => !Number.isSafeInteger(field.valueAsNumber)) ||
      fields.every((field) => field.valueAsNumber >= 1);
    fields.forEach((field) => {
      field.value = reset
        ? field.defaultValue
        : Math.max(1, field.valueAsNumber);
    });
    update();
  });
  update();
});

document.querySelectorAll('.contents-toggle').forEach(function (toggle) {
  const contents = document.getElementById(
    toggle.getAttribute('aria-controls')
  );
  toggle.hidden = false;
  toggle.addEventListener('click', function () {
    toggle.setAttribute(
      'aria-expanded',
      String(toggle.getAttribute('aria-expanded') !== 'true')
    );
  });
  contents.addEventListener('click', function (event) {
    if (event.target.closest('a'))
      toggle.setAttribute('aria-expanded', 'false');
  });
});
