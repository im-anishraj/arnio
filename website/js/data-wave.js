// Project a moving field of Arnio tiles onto a plane behind the headline.
(() => {
  const hero = document.querySelector('.hero');
  const canvas = hero.querySelector('.data-wave canvas');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const tau = 2 * Math.PI;
  const colors = [
    '#592bb8',
    '#00a99b',
    '#f14e24',
    '#6744e3',
    '#008e99',
    '#ec6237',
  ];
  // Reuse the same paths on resize and when motion preferences change.
  const tiles = Array.from({ length: 1600 }, (_, i) => ({
    angle: (i * 2.39996323) % tau,
    depth: ((i * 643) % 1601) / 1601,
    speed: 0.048 + 0.021 * Math.sin(i * 42.3),
    size: 0.78 + 0.35 * Math.cos(i * 7.3),
  }));
  let width, height, scale, count;
  let elapsed = 0,
    previous,
    frame;
  let visible = true;
  const cursor = { x: 0, y: 0, dx: 0, dy: 0 };

  function paint() {
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const t = reduce.matches ? 0 : elapsed;
    const ox = width * (0.5 + cursor.x * 0.14);
    const oy = height * (0.44 + cursor.y * 0.16);
    for (let i = 0; i < count; i++) {
      const tile = tiles[i];
      const z = (tile.depth + t * tile.speed) % 1;
      // Inverse distance makes near tiles separate and accelerate.
      const r = 0.105 / (1.13 - z);
      const a =
        tile.angle +
        0.14 * Math.sin(tile.angle * 3 + t * 0.22 + r * 4) +
        r * 0.24;
      const dx = Math.cos(a),
        dy = Math.sin(a);
      let x = ox + width * r * dx;
      let y = oy + height * r * dy * 1.18;
      const px = x - width * (0.5 + cursor.x);
      const py = y - height * (0.5 + cursor.y);
      const push = Math.max(0, 1 - (px * px + py * py) / 57000);
      x += px * push * push * 0.75;
      y += py * push * push * 0.75;
      if (x < 0 || x > width || y < 0 || y > height) continue;
      const zone = Math.hypot((x / width - 0.5) * 1.62, y / height - 0.45);
      const contrast = Math.min(1, Math.max(0, (zone - 0.21) * 4.2));
      const fade = Math.min(1, (1 - z) * 9, r * 3.5, (0.77 - r) * 4);
      if (contrast <= 0 || fade <= 0) continue;
      const size = (width < 650 ? 0.83 : 1) * tile.size * (0.7 + r * 3.6);
      const angle =
        Math.atan2(dy * height, dx * width) + 0.23 * Math.sin(a * 4 + t * 0.4);
      const cos = Math.cos(angle) * scale,
        sin = Math.sin(angle) * scale;
      ctx.setTransform(cos, sin, -sin, cos, x * scale, y * scale);
      const palette = Math.floor(
        6 +
          1.8 * Math.sin(a * 2.6 + t * 0.34) +
          1.5 * Math.cos(r * 9 - a * 3 - t * 0.45)
      );
      ctx.fillStyle = colors[palette % colors.length];
      ctx.globalAlpha = contrast * fade * 0.87;
      ctx.fillRect(-size, -size / 2, (1.12 + r * 2.7) * size, size);
    }
  }

  function animate(now) {
    const dt = previous ? Math.min(0.06, (now - previous) / 1000) : 0;
    elapsed += dt;
    previous = now;
    const follow = 1 - Math.exp(-dt * 4.8);
    cursor.x += (cursor.dx - cursor.x) * follow;
    cursor.y += (cursor.dy - cursor.y) * follow;
    paint();
    frame = requestAnimationFrame(animate);
  }
  function sync() {
    cancelAnimationFrame(frame);
    previous = undefined;
    if (!visible || document.hidden) return;
    if (reduce.matches) {
      cursor.x = cursor.y = 0;
      paint();
    } else frame = requestAnimationFrame(animate);
  }
  function sizeField() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    scale = Math.min(2, devicePixelRatio || 1);
    count = Math.min(
      tiles.length,
      Math.max(450, Math.round((width * height) / 620))
    );
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    sync();
  }
  hero.addEventListener('pointermove', (e) => {
    if (reduce.matches || e.pointerType === 'touch') return;
    const bounds = hero.getBoundingClientRect();
    cursor.dx = (e.clientX - bounds.left) / bounds.width - 0.5;
    cursor.dy = (e.clientY - bounds.top) / bounds.height - 0.5;
  });
  hero.addEventListener('pointerleave', () => {
    cursor.dx = cursor.dy = 0;
  });
  new ResizeObserver(sizeField).observe(hero);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  }).observe(hero);
  reduce.addEventListener('change', sync);
  document.addEventListener('visibilitychange', sync);
  sizeField();
})();
