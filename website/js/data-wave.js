// Cache the grid and each column, then move the columns in depth order.
(() => {
  const canvas = document.querySelector('.data-wave canvas');
  const view = canvas?.getContext('2d');
  if (!view) return;

  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let visible = true;
  let frame = 0;
  let lastTime = null;
  let elapsed = 0;
  let paint;

  function tick(now) {
    if (lastTime !== null) elapsed += now - lastTime;
    lastTime = now;
    paint(elapsed);
    frame = requestAnimationFrame(tick);
  }

  function syncMotion() {
    if (!paint) return;
    if (reduced.matches || document.hidden || !visible) {
      cancelAnimationFrame(frame);
      frame = 0;
      lastTime = null;
      if (reduced.matches) paint(null);
    } else if (!frame) {
      frame = requestAnimationFrame(tick);
    }
  }

  // Each column is [grid x, grid y, height, color, optional symbol].
  const grids = [
    [
      [0, -4, 46, 0],
      [2, -4, 54, 1],
      [4, -4, 24, 0],
      [1, -3, 82, 0],
      [3, -3, 117, 3],
      [5, -3, 12, 0],
      [0, -2, 53, 1],
      [2, -2, 213, 2, 'check'],
      [4, -2, 42, 0],
      [1, -1, 120, 1],
      [3, -1, 57, 0],
      [5, -1, 100, 4, 'rows'],
      [0, 0, 36, 0],
      [2, 0, 65, 0],
      [4, 0, 42, 3],
      [6, 0, 21, 0],
      [1, 1, 25, 1],
      [3, 1, 22, 0],
      [5, 1, 10, 3],
      [2, 2, 10, 0],
    ],
    [
      [0, -4, 24, 0],
      [2, -4, 58, 3],
      [1, -3, 117, 3],
      [3, -3, 86, 0],
      [5, -3, 28, 3],
      [0, -2, 50, 4],
      [2, -2, 90, 0],
      [4, -2, 195, 4, 'merge'],
      [1, -1, 48, 0],
      [3, -1, 88, 3],
      [5, -1, 57, 0],
      [0, 0, 26, 0],
      [2, 0, 132, 5, 'rows'],
      [4, 0, 48, 0],
      [6, 0, 66, 3],
      [1, 1, 59, 0],
      [3, 1, 31, 0],
      [5, 1, 15, 4],
      [2, 2, 12, 5],
      [4, 2, 9, 0],
    ],
  ];
  const theme = document.documentElement;
  function layer(width, height, scale) {
    const surface = document.createElement('canvas');
    surface.width = Math.ceil(width * scale);
    surface.height = Math.ceil(height * scale);
    const context = surface.getContext('2d');
    context.scale(scale, scale);
    context.lineJoin = context.lineCap = 'round';
    return context;
  }

  function path(ctx, points, fill, stroke, thickness = 1) {
    ctx.beginPath();
    for (const [x, y] of points) ctx.lineTo(x, y);
    if (fill) {
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (stroke) {
      ctx.lineWidth = thickness;
      ctx.strokeStyle = stroke;
      ctx.stroke();
    }
  }

  function gradient(ctx, x1, y1, x2, y2, ...colors) {
    const g = ctx.createLinearGradient(x1, y1, x2, y2);
    colors.forEach((c, i) => g.addColorStop(i / (colors.length - 1), c));
    return g;
  }

  function prepare() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const dark = theme.dataset.theme === 'dark';
    const narrow = matchMedia('(max-width: 760px)').matches;
    const dpr = Math.min(2, devicePixelRatio || 1);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    const space = width / 2 - Math.max(195, Math.min(278, width * 0.194));
    const scale = narrow
      ? Math.min(width / 780, height / 420)
      : Math.min(space / 410, height / 585, 1.3);
    const baseline = height * (narrow ? 0.78 : 0.615);

    // Top highlight, top face, lit side, shaded side and lower edge.
    const colors = [
      dark
        ? ['#8179bc', '#4d4979', '#39346a', '#262250', '#191633']
        : ['#ffffff', '#f3f5ff', '#ebeefe', '#d9dcfa', '#b2b3e5'],
      dark
        ? ['#93fbfb', '#47cccc', '#219ba9', '#236b88', '#143b68']
        : ['#edfffe', '#9bf7f1', '#66ebe0', '#3bc8c7', '#2f94bb'],
      ['#95fff4', '#25e1ca', '#13cdbb', '#0394a4', '#006087'],
      dark
        ? ['#c6beff', '#9485ff', '#7864d9', '#5041af', '#32256d']
        : ['#fcf9ff', '#d6ceff', '#b8a9ff', '#8e75f1', '#6c53da'],
      ['#e0d7ff', '#a18aff', '#8961ff', '#5a31f4', '#331794'],
      ['#ffdfb4', '#ff9965', '#ff7448', '#fa4a29', '#bd2e54'],
    ];

    // Per-side highlights, thin cut lines, and a translucent lip give the
    // blocks depth while keeping the underlying grid legible.
    function block(h, key, symbol, r = 47) {
      const x = r + 2;
      const y = h + r * 0.54 + 2;
      const ctx = layer(2 * x, y + r * 0.54 + 2, scale * dpr);
      const [shine, top, light, shade, base] = colors[key];
      const t = y - h;
      const s = r * 0.54;
      const edge = key === 0 ? (dark ? '#c5baff63' : '#acaad28c') : '#ffffffb8';
      for (const dir of [-1, 1]) {
        const a = x + dir * r;
        const face =
          dir < 0
            ? gradient(ctx, a, t, x, y, top, light, shade)
            : gradient(ctx, x, t, a, y, light, shade, base);
        path(
          ctx,
          [
            [x, t + s],
            [a, t],
            [a, y],
            [x, y + s],
          ],
          face,
          edge,
          1
        );
        path(
          ctx,
          [
            [a, t],
            [x, t + s],
            [x, y + s],
            [a, y],
          ],
          gradient(ctx, x, t, a, t, '#ffffff30', '#ffffff00', '#ffffff40')
        );
        if (h > 75) {
          for (let offset = 16; offset < h - 4; offset += 26) {
            path(
              ctx,
              [
                [a, t + offset],
                [x, t + offset + s],
              ],
              null,
              '#ffffff5e',
              1.3
            );
            path(
              ctx,
              [
                [a, t + offset + 1.4],
                [x, t + offset + s + 1.4],
              ],
              null,
              '#23205620'
            );
          }
        }
      }
      path(
        ctx,
        [
          [x, t - s],
          [x + r, t],
          [x, t + s],
          [x - r, t],
        ],
        gradient(ctx, x - r, t - s, x + r, t + s, shine, top, light),
        edge,
        1.5
      );
      path(
        ctx,
        [
          [x - r, t],
          [x, t + s],
          [x + r, t],
        ],
        null,
        '#ffffffae',
        1.8
      );
      if (!symbol) return ctx.canvas;
      ctx.translate(x, t);
      ctx.transform(0.75, -0.405, 0.75, 0.405, 0, 0);
      if (symbol === 'check')
        path(
          ctx,
          [
            [-13, -1],
            [-4, 8],
            [14, -10],
          ],
          null,
          'white',
          5
        );
      if (symbol === 'rows')
        for (const i of [-9, 0, 9])
          path(
            ctx,
            [
              [-12, i],
              [12, i],
            ],
            null,
            'white',
            4
          );
      if (symbol === 'merge') {
        path(
          ctx,
          [
            [-11, -12],
            [-11, -5],
            [0, 4],
            [0, 13],
          ],
          null,
          'white',
          4
        );
        path(
          ctx,
          [
            [11, -12],
            [11, -5],
            [0, 4],
          ],
          null,
          'white',
          4
        );
      }
      return ctx.canvas;
    }

    // Cache only the two illustrated edges. The center behind the text stays empty.
    const sides = grids.map((grid, side) => {
      const ctx = layer(Math.min(width / 2, 410 * scale), height, dpr);
      const columns = [];
      ctx.translate(0, baseline);
      ctx.scale(scale, scale);
      ctx.translate(16, 0);
      const line = gradient(
        ctx,
        0,
        0,
        390,
        0,
        dark ? '#a896ff38' : '#908bc849',
        dark ? '#a896ff27' : '#908bc83a',
        '#908bc800'
      );
      for (let j = -7; j <= 7; j++) {
        for (const dir of [-1, 1]) {
          path(
            ctx,
            [
              [-35, 54 * j - dir * 18.9],
              [495, 54 * j + dir * 267.3],
            ],
            null,
            line
          );
        }
      }
      const accent = side ? '#995feb' : '#09b8ae';
      for (const [u, v] of [
        [5, -5],
        [7, 3],
        [3, 5],
      ]) {
        const x = u * 50,
          y = v * 27;
        path(
          ctx,
          [
            [-50, y + 0.54 * (x + 50)],
            [x, y],
          ],
          null,
          accent + '91',
          1.65
        );
        path(
          ctx,
          [
            [x - 6, y],
            [x, y - 3.5],
            [x + 6, y],
            [x, y + 3.5],
          ],
          accent
        );
      }
      // A single soft shadow under the grid keeps redraws inexpensive.
      ctx.save();
      ctx.scale(1, 0.46);
      const shadow = ctx.createRadialGradient(130, 48, 5, 130, 48, 253);
      shadow.addColorStop(0, dark ? '#6a4bff73' : '#6455bc60');
      shadow.addColorStop(1, '#7661e500');
      ctx.fillStyle = shadow;
      ctx.fillRect(-130, -210, 520, 520);
      ctx.restore();

      function add(x, y, h, key, symbol, radius = 47) {
        const floating = radius < 47;
        const amplitude = floating ? 18 : Math.min(13, 3 + h * 0.06);
        const phase = x / 92 + y / 130 + side * Math.PI;
        columns.push({
          image: block(h, key, symbol, radius),
          phase,
          amplitude: amplitude * scale * dpr,
          x: Math.round((16 + x - radius - 2) * scale * dpr),
          y: (baseline + (y - h - radius * 0.54 - 2) * scale) * dpr,
          period: floating ? 3700 : 5200,
        });
      }
      for (const [i, j, h, key, symbol] of grid)
        add(i * 50, j * 27, h, key, symbol);
      if (!narrow) {
        add(330, -138, 27, side ? 5 : 1, null, 23);
        add(193, 137, 18, side ? 3 : 2, null, 16);
      }
      return (time) => {
        view.setTransform(side ? -1 : 1, 0, 0, 1, side ? canvas.width : 0, 0);
        view.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
        view.drawImage(ctx.canvas, 0, 0);
        for (const { image, phase, amplitude, period, x, y } of columns) {
          const lift =
            time === null
              ? 0
              : amplitude * Math.sin((time * 2 * Math.PI) / period - phase);
          view.drawImage(image, x, y - lift);
        }
      };
    });
    paint = (time) => sides.forEach((draw) => draw(time));
    if (!reduced.matches) paint(elapsed);
    syncMotion();
  }

  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      syncMotion();
    }).observe(canvas);
  }
  document.addEventListener('visibilitychange', syncMotion);
  reduced.addEventListener('change', syncMotion);
  if ('ResizeObserver' in window) new ResizeObserver(prepare).observe(canvas);
  else {
    window.addEventListener('resize', prepare);
    prepare();
  }
  new MutationObserver(prepare).observe(theme, {
    attributes: true,
    attributeFilter: ['data-theme'],
  });
})();
