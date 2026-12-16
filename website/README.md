# Arnio website

**Trust every DataFrame.**

The site needs no build step. Serve it from the repository root with `python -m http.server 8000 --directory website`.
Vercel serves this directory directly. Label the minimum version for each example.

The shared styles live in `css/`. Every page uses a light color scheme, including when the operating system prefers dark mode. Navigation uses ordinary links. All four examples and the three installation commands remain readable without JavaScript. The display font is [Geist](https://github.com/google/fonts/tree/main/ofl/geist), distributed with its [SIL Open Font License](fonts/OFL.txt).

On a direct visit or refresh, the homepage opens with a 2.5-second animation. Seven squares jump into place above the headline while it types in. The links and controls are available immediately. Tapping, scrolling or pressing a key skips the animation. Other pages, internal links, section links, browser history and reduced motion skip it automatically.

## Licensing

The website source uses the [Apache License 2.0](../LICENSE). Keep the [MIT notice](../NOTICE.txt) for earlier work and the [Geist font license](fonts/OFL.txt) with their respective materials.

## Updating the guides

- Keep the installation prompt in `index.html` and `agents.html` in sync with [install-prompt.txt](install-prompt.txt). The homepage uses a template so copying works without an extra network request.
- Update [llms.txt](llms.txt) when installation or verification changes. The site tests compare its instructions with the guides and run the Data Doctor example.
- The [sample report](examples/data-doctor.html) is the output of `report.to_html()` from the three-order example in the Data Doctor guide. Regenerate it with synthetic data if the example changes.
- Add search entries to `js/search.js` and canonical URLs to [sitemap.xml](sitemap.xml) when adding pages. Keep the version query on each changed stylesheet or script consistent across the pages that load it.

## Homepage motion and examples

The navigation and footer use the transparent mark from `assets/Icon.png`. The About page and social previews use `assets/arnio_banner.png`. Keep both files in the website's assets directory identical to the originals in the repository's top-level `assets` directory. The [brand assets section](about.html#brand) offers both downloads.

`js/data-wave.js` draws the tiles behind the headline and responds to the pointer. Drawing pauses when the hero is offscreen or the tab is hidden. The guides and AI setup banner use `assets/blocks.svg`.

`js/home.js` controls the expanding Data Doctor walkthrough. Keep its three findings in sync with the guide. Playback starts on request and pauses when the walkthrough leaves the screen. The row of guide links follows the scroll position in browsers that support scroll-driven animations. Shared transitions live in `css/motion.css` and `js/main.js`. With reduced motion enabled, the illustration stays still and visitors can step through the walkthrough manually.

The benchmark selector uses the one-million-row median times from the Arnio 2.4 study. Keep its options in sync with the table in `benchmarks.html`. The website tests compare all 12 pairs.

The [pandas merge challenge](challenge.html) uses three synthetic dispatches. The browser test runs the Python shown after each prediction. In the last round, 30 units switch directory rows but stay at the same depot. Keep both checks when changing the examples. The challenge uses its own 1200 × 630 share image in `assets/merge-challenge.png`.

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
