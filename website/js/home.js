(() => {
  // The examples remain readable in document order without JavaScript.
  const list = document.querySelector('.feature-tabs');
  const tabs = Array.from(list.querySelectorAll('button'));
  const panels = tabs.map((tab) => document.getElementById(tab.dataset.panel));

  let selected = 0;
  function select(index) {
    list
      .closest('.lab')
      .style.setProperty('--slide', index < selected ? '-32px' : '32px');
    selected = index;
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
  const arrows = document.querySelector('.lab-arrows');
  arrows.querySelectorAll('button').forEach((button, i) => {
    button.addEventListener('click', () =>
      reveal((selected + (i ? 1 : -1) + tabs.length) % tabs.length)
    );
  });
  arrows.hidden = false;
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

// Step through the same three findings as the Data Doctor example below.
(() => {
  const tour = document.querySelector('.tour');
  const panel = tour.querySelector('.tour-window');
  const controls = tour.querySelector('.tour-buttons');
  const play = controls.querySelector('.tour-play');
  const title = tour.querySelector('.tour-description strong');
  const explanation = tour.querySelector('.tour-description p');
  const steps = [
    [title.textContent, explanation.textContent],
    [
      'A repeated account ID',
      'Rows 2 and 3 share ID 102. Check the original accounts before dropping either row.',
    ],
    [
      'An invalid email address',
      'Row 2 contains “bad” in the email column. It has no @ sign or domain.',
    ],
    [
      'A missing email address',
      'Row 3 has no email. The report flags the empty cell and leaves the source unchanged.',
    ],
  ];
  let step = 0,
    timer;
  function show(index) {
    step = index;
    panel.dataset.step = String(step);
    [title.textContent, explanation.textContent] = steps[step];
    if (step === steps.length - 1) pause();
  }
  function pause() {
    clearInterval(timer);
    timer = undefined;
    const label =
      step === 0
        ? 'Play demo'
        : step === steps.length - 1
          ? 'Replay'
          : 'Resume';
    play.innerHTML = '<span aria-hidden="true">▶</span> ' + label;
  }
  play.addEventListener('click', () => {
    if (timer) return pause();
    play.innerHTML = '<span aria-hidden="true">Ⅱ</span> Pause';
    if (step === 0 || step === steps.length - 1) show(1);
    timer = setInterval(() => show(step + 1), 4000);
  });
  controls.querySelector('.tour-next').addEventListener('click', () => {
    show((step + 1) % steps.length);
    pause();
  });
  controls.hidden = false;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let scheduled;
  function expand() {
    scheduled = false;
    const top = tour.getBoundingClientRect().top;
    const progress = Math.min(1, Math.max(0, (1 - top / innerHeight) * 1.85));
    const shrink = innerWidth < 700 ? 0.12 : 0.43;
    tour.style.setProperty(
      '--expand',
      motion.matches ? 1 : 1 - shrink * (1 - progress) ** 2
    );
  }
  function schedule() {
    if (!scheduled) {
      scheduled = true;
      requestAnimationFrame(expand);
    }
  }
  new IntersectionObserver(
    ([entry]) => {
      if (entry.isIntersecting) {
        schedule();
        window.addEventListener('scroll', schedule, { passive: true });
      } else {
        window.removeEventListener('scroll', schedule);
        if (timer) pause();
      }
    },
    { rootMargin: '100px' }
  ).observe(tour);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && timer) pause();
  });
  motion.addEventListener('change', schedule);
  window.addEventListener('resize', schedule);
  expand();
  const close = document.querySelector('.announcement button');
  close.hidden = false;
  close.addEventListener('click', () => {
    close.parentElement.remove();
    schedule();
  });
})();
