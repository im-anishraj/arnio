const searchInput = document.getElementById('docs-search');
const resultsBox = document.getElementById('search-results');

if (searchInput && resultsBox) {
  searchInput.setAttribute('role', 'combobox');
  searchInput.setAttribute('aria-controls', 'search-results');
  searchInput.setAttribute('aria-expanded', 'false');
  searchInput.setAttribute('aria-autocomplete', 'list');
  resultsBox.setAttribute('role', 'listbox');
  resultsBox.id = 'search-results';

  const searchIndex = [
    {
      title: 'Apache License 2.0 and MIT notice',
      page: 'about.html#license',
      keywords: 'licensing copyright redistribution',
    },
    {
      title: 'Brand assets · Arnio logo, icon and banner',
      page: 'about.html#brand',
      keywords: 'download media png',
    },
    {
      title: 'Developers · Deployment checks',
      page: 'docs.html#deployments',
      keywords:
        'builds commits service requests traffic CI coverage require_match',
    },
    {
      title: 'Data scientists · Model evaluation',
      page: 'docs.html#model-evaluation',
      keywords:
        'accuracy predictions labels machine learning ML coverage require_match',
    },
    {
      title: 'Data analysts · A/B test attribution',
      page: 'docs.html#experiment-attribution',
      keywords:
        'experiment clicks analytics events variants assignments dashboard',
    },
    { title: 'Try a cleaning plan · ar.preview', page: 'docs.html#preview' },
    { title: 'CleaningPreview.summary and apply', page: 'api.html#preview' },
    {
      title: 'Install Arnio · pip, uv and Poetry',
      page: 'docs.html#install',
      keywords: 'installation python',
    },
    {
      title: 'Create a virtual environment · venv',
      page: 'docs.html#install',
      keywords: 'windows powershell macos linux',
    },
    {
      title: 'AI setup · copy installation prompt',
      page: 'agents.html#prompt',
      keywords: 'install agent assistant',
    },
    { title: 'Agent resources · llms.txt', page: 'agents.html#resources' },
    {
      title: 'Arnio Guard · data contracts and drift',
      page: 'docs.html#guard',
      keywords: 'arnio guard arnio learn immutable baseline contract csv',
    },
    {
      title: 'ar.guard, ar.learn and DriftConfig',
      page: 'api.html#guard',
      keywords: 'DataContract GuardReport distribution shift threshold',
    },
    {
      title: 'Data Doctor · diagnose a CSV or DataFrame',
      page: 'docs.html#doctor',
      keywords: 'arnio doctor email missing html report',
    },
    {
      title: 'ar.doctor and DoctorReport',
      page: 'api.html#doctor',
      keywords: 'data doctor report',
    },
    {
      title: 'Run the demo · arnio demo --no-input',
      page: 'docs.html#install',
    },
    {
      title: 'Update notices · check_for_updates',
      page: 'api.html#updates',
      keywords: 'disable update-check upgrade',
    },
    {
      title: 'Preview a pandas merge',
      page: 'docs.html#merge-preview',
      keywords:
        'join validate m:1 many-to-one case insensitive lower lowercase wrong customer changed matches',
    },
    {
      title: 'preview_merge, diff and inspect',
      page: 'api.html#merge',
      keywords: 'compare protection join composite keys diagnostics expansions',
    },
    {
      title: 'Merge playground',
      page: 'index.html#merge-playground',
      keywords: 'join interactive',
    },
    {
      title: 'Pandas merge challenge · Track three parcels',
      page: 'challenge.html#main-content',
      keywords: 'quiz puzzle interactive join depot route',
    },
    {
      title: 'Benchmarks · Arnio vs pandas',
      page: 'benchmarks.html#pandas',
      keywords: 'performance speed',
    },
    {
      title: 'Changelog · Arnio 2.6.1',
      page: 'changelog.html#v261',
      keywords: 'release notes',
    },
    {
      title: 'CLI · Command line, arnio --version, arnio -v, arnio --help',
      page: 'docs.html#cli',
    },
    {
      title: 'arnio steps and arnio info · JSON output',
      page: 'docs.html#cli',
    },
    {
      title: 'Quick start',
      page: 'docs.html#quickstart',
      keywords: 'quickstart',
    },
    { title: 'Cleaning and profiling', page: 'docs.html#clean' },
    { title: 'Preview key collisions', page: 'docs.html#keys' },
    { title: 'Migrating from V1', page: 'docs.html#migration' },
    { title: 'Troubleshooting', page: 'docs.html#troubleshooting' },
    { title: 'Read data with pandas', page: 'api.html#io' },
    { title: 'DataFrame inputs', page: 'api.html#frame' },
    { title: 'Schema and fields', page: 'api.html#schema' },
    { title: 'validate and check', page: 'api.html#validate' },
    {
      title: 'profile and suggest',
      page: 'api.html#quality',
      keywords: 'exclude_columns omit columns',
    },
    { title: 'clean and Pipeline', page: 'api.html#clean' },
    { title: 'preview_keys and KeyPreview', page: 'api.html#keys' },
    { title: 'Exceptions', page: 'api.html#exceptions' },
    { title: 'CSV and ArFrame migration', page: 'docs.html#migration' },
    {
      title: 'Int, String, DateTime, Email, URL and Regex',
      page: 'api.html#schema',
    },
    { title: 'Validation errors', page: 'api.html#validate' },
    {
      title: 'KeyConflict, strip, casefold and unpad_digits',
      page: 'api.html#keys',
    },
  ];

  const shortcut = searchInput.parentElement.querySelector('kbd');
  if (shortcut && /mac/i.test(navigator.platform)) shortcut.textContent = '⌘ K';
  let selectedIndex = -1;

  function closeResults() {
    selectedIndex = -1;
    resultsBox.classList.remove('show');
    searchInput.setAttribute('aria-expanded', 'false');
    searchInput.removeAttribute('aria-activedescendant');
  }

  function render(items) {
    closeResults();
    resultsBox.replaceChildren();
    if (!items.length) {
      if (searchInput.value.trim()) {
        const empty = document.createElement('div');
        empty.className = 'no-matches';
        empty.setAttribute('role', 'option');
        empty.setAttribute('aria-disabled', 'true');
        empty.textContent = 'No matches. Try “schema” or “install”.';
        resultsBox.appendChild(empty);
        resultsBox.classList.add('show');
        searchInput.setAttribute('aria-expanded', 'true');
      }
      return;
    }

    items.forEach((item, idx) => {
      const link = document.createElement('a');
      link.className = 'search-result';
      link.href = item.page;
      link.id = `search-result-${idx}`;
      link.tabIndex = -1;
      link.setAttribute('role', 'option');
      link.setAttribute('aria-selected', 'false');
      link.textContent = item.title;
      link.addEventListener('click', closeResults);
      resultsBox.appendChild(link);
    });
    resultsBox.classList.add('show');
    searchInput.setAttribute('aria-expanded', 'true');
  }

  function search() {
    const query = searchInput.value.trim().toLowerCase();
    const words = query.split(/\s+/);
    const matches = searchIndex.filter((item) => {
      const terms = (item.title + ' ' + (item.keywords || '')).toLowerCase();
      return words.every((word) => terms.includes(word));
    });
    render(query ? matches : []);
  }

  searchInput.addEventListener('input', search);
  searchInput.addEventListener('focus', search);
  document.addEventListener('click', (event) => {
    if (event.target !== searchInput && !resultsBox.contains(event.target)) {
      closeResults();
    }
  });

  document.addEventListener('keydown', (e) => {
    if (document.querySelector('dialog[open]')) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      searchInput.focus();
      searchInput.select();
      return;
    }
    if (document.activeElement !== searchInput) return;
    if (e.key === 'Escape' || e.key === 'Tab') {
      closeResults();
      return;
    }
    if (!resultsBox.classList.contains('show')) return;
    const results = resultsBox.querySelectorAll('a');
    if (!results.length) return;
    if (e.key === 'Enter') {
      e.preventDefault();
      const destination = results[Math.max(0, selectedIndex)].href;
      closeResults();
      searchInput.blur();
      window.location.assign(destination);
      return;
    }
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    e.preventDefault();
    if (selectedIndex >= 0) {
      results[selectedIndex].classList.remove('active');
      results[selectedIndex].setAttribute('aria-selected', 'false');
    }
    const last = results.length - 1;
    if (e.key === 'ArrowDown') {
      selectedIndex = selectedIndex === last ? 0 : selectedIndex + 1;
    } else {
      selectedIndex = selectedIndex <= 0 ? last : selectedIndex - 1;
    }

    const selected = results[selectedIndex];
    selected.classList.add('active');
    selected.setAttribute('aria-selected', 'true');
    searchInput.setAttribute('aria-activedescendant', selected.id);
    selected.scrollIntoView({ block: 'nearest' });
  });
}
