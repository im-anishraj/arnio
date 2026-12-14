// A local four-row example. The Chrome test compares every setting to Python.
(() => {
  const demo = document.getElementById('clean-demo');
  if (!demo) return;
  const ids = [' AC7', 'ac7', 'B2', 'B2'];
  const controls = [...demo.querySelectorAll('input')];
  const decision = demo.querySelector('#demo-decision');
  const reason = demo.querySelector('#demo-reason');
  const table = demo.querySelector('tbody');

  function render() {
    const [trim, lower, drop, protect] = controls.map((input) => input.checked);
    const steps = controls
      .slice(0, 3)
      .filter((input) => input.checked)
      .map((input) => input.value);
    const stripped = ids.map((id) => (trim ? id.trim() : id));
    const output = stripped.map((id) => (lower ? id.toLowerCase() : id));
    const edits =
      ids.filter((id, i) => id !== stripped[i]).length +
      stripped.filter((id, i) => id !== output[i]).length;
    const removed = output.map((id, i) => drop && output.indexOf(id) !== i);
    const loss = removed.filter(Boolean).length;
    // Only the first two distinct IDs can collide in this fixed sample.
    const joined = output[0] === output[1];
    const state =
      joined && protect ? 'BLOCKED' : loss || joined ? 'REVIEW' : 'READY';
    demo.dataset.state = state;
    decision.textContent = state;
    if (state === 'BLOCKED') {
      reason.textContent =
        'Rows 0 and 1 would share an ID. Change the steps before applying.';
    } else if (state === 'REVIEW') {
      reason.textContent = joined
        ? 'Rows 0 and 1 become duplicates. Check that they represent the same record.'
        : 'Row 3 repeats row 2. Check that removing it is appropriate.';
    } else {
      reason.textContent =
        'No new duplicates or row removals. The original B2 pair remains.';
    }
    const collisions = protect ? Number(joined) : 'unchecked';
    demo.querySelector('#demo-counts').textContent =
      `Cell edits ${edits} · Key collisions ${collisions} · Rows removed ${loss}`;
    table.replaceChildren();
    output.forEach((id, i) => {
      const row = table.insertRow();
      for (const value of [
        i,
        JSON.stringify(ids[i]),
        JSON.stringify(id),
        removed[i] ? 'Remove' : 'Keep',
      ]) {
        row.insertCell().textContent = value;
      }
      if (removed[i]) row.classList.add('demo-removed');
    });
    demo.querySelector('#demo-code').textContent = [
      'import arnio as ar',
      'import pandas as pd',
      '',
      `df = pd.DataFrame({"id": ${JSON.stringify(ids)}})`,
      `steps = ${JSON.stringify(steps)}`,
      `plan = ar.preview(df, steps${protect ? ', key="id"' : ''})`,
      'print(plan.report())',
      'print(plan.removed_positions)',
    ].join('\n');
  }

  demo.addEventListener('change', render);
  render();
  demo.hidden = false;
})();
