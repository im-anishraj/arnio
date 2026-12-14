// Synthetic fixture only. The browser suite compares every setting with Arnio.
(() => {
  const demo = document.getElementById('merge-playground');
  if (!demo) return;
  const controls = [...demo.querySelectorAll('input')];
  const target = (id) => demo.querySelector('#merge-' + id);
  const money = (value) => '₹' + value.toLocaleString('en-IN');
  const orders = [
    [101, 'AC7', 8000],
    [102, 'b2', 5000],
    [103, 'c3', 2000],
  ];

  function render() {
    const [lower, duplicate, missing, inner] = controls.map(
      (input) => input.checked
    );
    const customers = [
      ['AC7', 'Asha'],
      ['ac7', 'Ravi'],
      ['b2', 'Ira'],
    ];
    if (!missing) customers.push(['c3', 'Dev']);
    if (duplicate) customers.push(['b2', 'Ira']);
    const body = demo.querySelector('tbody');
    body.replaceChildren();
    let total = 0;
    for (const [order, original, amount] of orders) {
      const id = lower ? original.toLowerCase() : original;
      const matches = customers.filter(([key]) => key === id);
      if (!matches.length && !inner) matches.push([id, 'No match']);
      for (const [, customer] of matches) {
        const row = body.insertRow();
        const changed = original !== id;
        row.classList.toggle(
          'affected',
          changed || matches.length > 1 || customer === 'No match'
        );
        for (const text of [
          order,
          id,
          changed ? 'Asha → ' + customer : customer,
          money(amount),
        ]) {
          row.insertCell().textContent = text;
        }
        total += amount;
      }
    }
    const reasons = [];
    if (lower) reasons.push('Lowercasing moves order 101 from Asha to Ravi.');
    if (duplicate) reasons.push('Two matches count order 102 twice.');
    if (missing)
      reasons.push(
        inner
          ? 'The inner join drops order 103.'
          : 'Order 103 has no customer match.'
      );
    if (!reasons.length)
      reasons.push(
        'All orders keep their customers. Ravi has no order in this sample.'
      );
    const verdict =
      lower || duplicate || total !== 15000 ? 'BLOCKED' : 'REVIEW';
    demo.dataset.state = verdict;
    demo.dataset.total = String(total);
    target('verdict').textContent = verdict;
    target('count').textContent = '3 orders → ' + body.rows.length + ' rows';
    target('amount').textContent = money(15000) + ' → ' + money(total);
    target('reason').textContent = reasons.join(' ');
    target('python').textContent = [
      'import pandas as pd',
      'import arnio as ar',
      '',
      'orders = pd.DataFrame(',
      '    ' + JSON.stringify(orders) + ',',
      '    columns=["order", "id", "amount"],',
      ')',
      'customers = pd.DataFrame(',
      '    ' + JSON.stringify(customers) + ',',
      '    columns=["id", "customer"],',
      ')',
      'plan = ar.preview_merge(',
      '    orders, customers, on="id",',
      '    how="' + (inner ? 'inner' : 'left') + '",',
      '    steps=' + (lower ? '["lower"]' : '[]') + ',',
      '    protect=["amount"], validate="m:1",',
      ')',
      'print(plan.report())',
    ].join('\n');
  }

  demo.addEventListener('change', render);
  render();
  demo.hidden = false;
})();
