# Arnio website

**Trust every DataFrame.**

The site needs no build step. Serve it from the repository root with `python -m http.server 8000 --directory website`.
Vercel serves this directory directly. Label the minimum version for each example.

The shared styles live in `css/`. Light mode is the default. The theme switch saves the visitor's choice locally. Navigation uses ordinary links. All four examples and the three installation commands remain readable without JavaScript. The display font is [Geist](https://github.com/google/fonts/tree/main/ofl/geist), distributed with its [SIL Open Font License](fonts/OFL.txt).

On a direct visit or refresh, the homepage opens with a 2.5-second animation. Seven squares jump in a wave, form the Arnio mark and fade into the page. Tapping, scrolling or pressing a key skips the animation. Other pages, internal links, section links, browser history and reduced motion skip it automatically.

## Licensing

The website source uses the [Apache License 2.0](../LICENSE). Keep the [MIT notice](../NOTICE.txt) for earlier work and the [Geist font license](fonts/OFL.txt) with their respective materials.

## Updating the guides

- Keep the installation prompt in `index.html` and `agents.html` in sync with [install-prompt.txt](install-prompt.txt). The homepage uses a template so copying works without an extra network request.
- Update [llms.txt](llms.txt) when installation or verification changes. The site tests compare its instructions with the guides and run the Data Doctor example.
- The [sample report](examples/data-doctor.html) is the output of `report.to_html()` from the three-order example in the Data Doctor guide. Regenerate it with synthetic data if the example changes.
- Add search entries to `js/search.js` and canonical URLs to [sitemap.xml](sitemap.xml) when adding pages. Keep the version query on each changed stylesheet or script consistent across the pages that load it.

## Homepage background

The navigation and footer use the transparent mark from `assets/Icon.png`. The About page and social previews use `assets/arnio_banner.png`. Keep both files in the website's assets directory identical to the originals in the repository's top-level `assets` directory. The [brand assets section](about.html#brand) offers both downloads.

`js/data-wave.js` draws the two groups of isometric data columns on the homepage. On phones, they sit below the installation controls. The columns rise and fall over a fixed grid. The animation pauses when the hero is offscreen or the tab is hidden. Visitors who prefer reduced motion see a still illustration. The guides and AI setup banner use `assets/blocks.svg`.

The benchmark selector uses the one-million-row median times from the Arnio 2.4 study. Keep its options in sync with the table in `benchmarks.html`. The website tests compare all 12 pairs.

## Tests

Run the checks from the repository root in a fresh Python environment with Node.js available. Use `npm ci` and `npm run format:check` to check formatting.

```sh
python -m pip install . pytest
python tools/check_website.py
node --test website/js/code.test.js website/js/tests/page-transition.test.js
python -m pytest tests/website/
# With Google Chrome or Chromium installed
python -m pip install playwright
python tests/website/browser_smoke.py
```

The website workflow checks core examples with PyPI 2.0.0 and identifier previews with 2.1.0. The browser tests check the prompt, package manager commands and validation example, then compare all 16 settings in each of the merge and cleaning demos with the installed build.
