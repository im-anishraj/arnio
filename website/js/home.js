(() => {
  // The examples remain readable in document order without JavaScript.
  const list = document.querySelector('.feature-tabs');
  const tabs = Array.from(list.querySelectorAll('button'));
  const panels = tabs.map((tab) => document.getElementById(tab.dataset.panel));

  function select(index) {
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', i === index ? 'true' : 'false');
      tab.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
  }

  function reveal(index) {
    select(index);
    // The tab strip is often the last visible row below the hero.
    // Keep the user's scroll position when the example is already in view.
    const bounds = list.getBoundingClientRect();
    if (bounds.bottom > window.innerHeight * 0.45 || bounds.top < 0) {
      list.scrollIntoView({ block: 'start' });
    }
  }

  list.setAttribute('role', 'tablist');
  tabs.forEach((tab, index) => {
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panels[index].id);
    panels[index].setAttribute('role', 'tabpanel');
    panels[index].setAttribute('aria-labelledby', tab.id);
    panels[index].tabIndex = 0;
    tab.addEventListener('click', () => reveal(index));
    tab.addEventListener('keydown', (event) => {
      const targets = {
        ArrowRight: (index + 1) % tabs.length,
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      };
      if (!Object.prototype.hasOwnProperty.call(targets, event.key)) return;
      event.preventDefault();
      reveal(targets[event.key]);
      tabs[targets[event.key]].focus({ preventScroll: true });
    });
  });
  select(
    Math.max(
      0,
      panels.findIndex((panel) => '#' + panel.id === location.hash)
    )
  );
  list.hidden = false;
})();

// Compare the published medians. No network request or timing loop is needed.
(() => {
  const chart = document.querySelector('.speed');
  const tasks = chart.querySelector('select');
  const rows = chart.querySelectorAll('.measurement');

  function compare() {
    const task = tasks.selectedOptions[0].dataset;
    const times = [Number(task.arnio), Number(task.pandas)];
    const longest = Math.max(...times);
    rows.forEach((row, i) => {
      row.querySelector('span').textContent = times[i].toFixed(3) + ' ms';
      row.style.setProperty('--fraction', times[i] / longest);
    });
    chart.querySelector('.speed-caption').textContent =
      'Arnio speedup ' +
      (times[1] / times[0]).toFixed(2) +
      '×  ·  Median of 14 runs, lower is better';
  }

  tasks.addEventListener('change', compare);
  compare();
  chart.hidden = false;
})();
