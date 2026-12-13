# Arnio website

Serve the static site from the repository root with `python -m http.server 8000 --directory website`.
Vercel serves this directory directly. Keep the published examples separate from the development preview.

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
