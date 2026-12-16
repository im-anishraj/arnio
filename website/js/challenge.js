// The browser only simulates these three synthetic joins. The smoke test
// checks the examples and results against pandas and the installed Arnio.
(() => {
  const rounds = [
    {
      rule: 'Lowercase the parcel routes.',
      step: 'lower',
      parcels: [
        ['NE', 42],
        ['sw', 4],
        ['sw', 7],
      ],
      directory: [
        ['NE', 'Hill'],
        ['ne', 'Lake'],
        ['sw', 'West'],
      ],
      choices: [0, 11, 42],
      explain:
        'NE and ne belong to different depots. The directory still has a unique row for each key, so pandas accepts the merge.',
    },
    {
      rule: 'Remove leading zeros from parcel routes.',
      step: 'unpad_digits',
      parcels: [
        ['07', 6],
        ['7', 36],
        ['007', 11],
      ],
      directory: [
        ['7', 'Pier'],
        ['007', 'East'],
        ['07', 'Park'],
      ],
      choices: [6, 17, 53],
      explain:
        'Both 07 and 007 turn into 7. That sends two parcels to Pier. Keep the leading zeros when they identify different routes.',
    },
    {
      rule: 'Trim the spaces around parcel routes.',
      step: 'strip',
      parcels: [
        [' R2', 15],
        ['R3', 23],
        [' R2', 15],
      ],
      directory: [
        ['R2', 'Bay'],
        [' R2', 'Bay'],
        ['R3', 'Mill'],
      ],
      choices: [0, 15, 30],
      explain:
        'Both spellings point to Bay. Arnio flags a different directory row for 30 units. Checking the depot names shows that none changed destination.',
    },
  ];

  const byId = (id) => document.getElementById(id);
  const challenge = byId('challenge');
  const choices = byId('choices');
  const result = byId('result');
  const share = byId('share');
  const next = byId('next');
  const history = [];

  function table(id, rows) {
    const body = byId(id);
    body.replaceChildren();
    for (const values of rows) {
      const row = body.insertRow();
      for (const value of values) row.insertCell().textContent = value;
    }
  }

  function showRound() {
    const round = rounds[history.length];
    byId('round').textContent =
      'Round ' + (history.length + 1) + ' of ' + rounds.length;
    byId('rule').textContent = round.rule;
    table(
      'parcels',
      round.parcels.map(([route, units], i) => [
        'P' + (i + 1),
        JSON.stringify(route),
        units,
      ])
    );
    table(
      'directory',
      round.directory.map(([route, depot]) => [JSON.stringify(route), depot])
    );
    choices.replaceChildren();
    for (const value of round.choices) {
      const button = document.createElement('button');
      button.textContent = value + ' units';
      button.type = 'button';
      button.addEventListener('click', () => reveal(round, value));
      choices.append(button);
    }
    byId('question').hidden = false;
    result.hidden = true;
    byId('python-details').open = false;
    byId('manual-share').hidden = true;
  }

  function reveal(round, guess) {
    if (round !== rounds[history.length]) return;
    const directory = new Map(round.directory);
    let moved = 0;
    const rows = round.parcels.map(([route, units], i) => {
      const edited = {
        lower: route.toLowerCase(),
        unpad_digits: route.replace(/^0+/, '') || '0',
        strip: route.trim(),
      }[round.step];
      const before = directory.get(route);
      const after = directory.get(edited);
      if (before !== after) moved += units;
      return ['P' + (i + 1), before, after, units];
    });
    history.push(guess === moved);
    const done = history.length === rounds.length;
    byId('question').hidden = true;
    byId('verdict').textContent =
      (guess === moved ? 'Correct! ' : 'You picked ' + guess + '. ') +
      moved +
      ' of 53 units change depots.';
    byId('explain').textContent = round.explain;
    table('changes', rows);
    for (const row of byId('changes').rows) {
      row.classList.toggle(
        'changed',
        row.cells[1].textContent !== row.cells[2].textContent
      );
    }
    byId('python').textContent = python(round);
    byId('score').textContent =
      history.filter(Boolean).length + '/' + history.length + ' correct';
    next.textContent = done ? 'Play again' : 'Next round →';
    share.textContent = done ? 'Copy score & link' : 'Copy challenge link';
    result.hidden = false;
    byId('verdict').focus();
  }

  function python({ parcels, directory, step }) {
    const edit = {
      lower: 'str.lower()',
      unpad_digits: 'map(lambda x: x.lstrip("0") or "0")',
      strip: 'str.strip()',
    }[step];
    return `import pandas as pd
import arnio as ar

parcels = pd.DataFrame(
    ${JSON.stringify(parcels)},
    columns=["route", "units"],
)
depots = pd.DataFrame(
    ${JSON.stringify(directory)},
    columns=["route", "depot"],
)

def deliver(frame):
    return frame.merge(depots, on="route", how="left", validate="m:1")

before = deliver(parcels)
after = deliver(parcels.assign(route=parcels.route.${edit}))
changed = before.depot != after.depot
print("Units changing depots", after.loc[changed, "units"].sum())
print("Total units", after.units.sum())

plan = ar.preview_merge(
    parcels, depots, on="route", how="left",
    steps=["${step}"], validate="m:1", protect=["units"],
)
print(plan.report())`;
  }

  next.addEventListener('click', () => {
    if (history.length === rounds.length) history.length = 0;
    showRound();
    byId('round').focus();
    challenge.scrollIntoView({ block: 'start' });
  });

  share.addEventListener('click', async () => {
    const url = document.querySelector('link[rel="canonical"]').href;
    const message =
      history.length === rounds.length
        ? 'I got ' +
          history.filter(Boolean).length +
          '/' +
          rounds.length +
          ' on Arnio’s pandas merge challenge. Can you track all 53 units? ' +
          url
        : url;
    try {
      await navigator.clipboard.writeText(message);
      share.textContent = 'Copied!';
    } catch {
      const fallback = byId('manual-share');
      fallback.hidden = false;
      fallback.value = message;
      fallback.select();
    }
  });

  showRound();
  challenge.hidden = false;
})();
