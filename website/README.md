# Arnio website

Serve the static site from the repository root with `python -m http.server 8000 --directory website`.
Vercel serves this directory directly. Keep the published examples separate from the development preview.

The shared styles live in `css/`. The wordmark, icon and grid are local SVGs. The layered DataFrame on the homepage is inline so the play control can pause the whole illustration. Animated layers stop offscreen and remain still when the visitor prefers reduced motion. Native page transitions leave link handling to the browser. With JavaScript disabled all three examples remain readable. The display font is [Geist](https://github.com/google/fonts/tree/main/ofl/geist), distributed with its [SIL Open Font License](fonts/OFL.txt). The site uses no remote font requests or frontend build step.

Run the checks from the repository root in a fresh Python environment with Node.js available.

```sh
python -m pip install . pytest
python scripts/check_website.py
node --test website/js/code.test.js website/js/tests/page-transition.test.js
python -m pytest website_tests/
# With Google Chrome or Chromium installed
python -m pip install playwright
python website_tests/browser_smoke.py
```

The website workflow also runs the published examples against the 2.0.0 wheel from PyPI.
