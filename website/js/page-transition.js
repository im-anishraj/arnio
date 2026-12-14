// Run at the start of the homepage. Keep links and history navigation instant.
(() => {
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const navigation = performance.getEntriesByType('navigation')[0]?.type;
  const internal = document.referrer.startsWith(location.origin + '/');
  if (motion.matches || location.hash || navigation === 'back_forward') return;
  if (internal && navigation !== 'reload') return;

  // From left to right. Final positions and colors match arnio-icon.svg.
  const tiles = [
    [0, 0, 112, 81, '#00baaa'],
    [69, 81, 112, 81, '#5c29ae'],
    [183, 0, 112, 81, '#5c29ae'],
    [209, 244, 111, 80, '#f14e24'],
    [252, 82, 112, 80, '#00baaa'],
    [323, 163, 111, 80, '#f14e24'],
    [366, 0, 112, 81, '#f14e24'],
  ];
  const squares = tiles.map(([x, y, width, height, color], i) => {
    // Start on a common baseline, then build the logo from the top down.
    const dx = 239 + (i - 3) * 112 - x - width / 2;
    const dy = 340 - y - height / 2;
    return `<g style="--dx:${dx}px;--dy:${dy}px;--jump:${100 + i * 70}ms;--join:${980 + y * 0.65}ms">
      <rect x="${x}" y="${y}" width="${width}" height="${height}" fill="${color}"/>
    </g>`;
  });

  const loader = document.createElement('div');
  loader.className = 'site-loader';
  loader.setAttribute('aria-hidden', 'true');
  loader.innerHTML = `<div class="loader-brand">
    <svg viewBox="0 0 478 324" focusable="false">${squares.join('')}</svg>
    <span>Arnio</span>
  </div>`;

  const events = new AbortController();
  const options = {
    once: true,
    capture: true,
    passive: true,
    signal: events.signal,
  };
  function dismiss() {
    clearTimeout(minimum);
    clearTimeout(fallback);
    events.abort();
    loader.remove();
  }

  for (const event of [
    'pointerdown',
    'keydown',
    'wheel',
    'touchstart',
    'pagehide',
  ]) {
    window.addEventListener(event, dismiss, options);
  }
  motion.addEventListener('change', dismiss, options);
  loader.addEventListener('transitionend', dismiss, options);
  document.querySelector('.hero-lockup').prepend(loader);

  // Crossfade the assembled mark into its static equivalent at 2.15 seconds.
  function fade() {
    loader.classList.add('is-ready');
  }
  const minimum = setTimeout(() => {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fade, options);
    } else {
      fade();
    }
  }, 2150);
  // Always release the page if a resource stalls or transitions are disabled.
  const fallback = setTimeout(dismiss, 3000);
})();
