# Arnio website

**Trust every DataFrame.**

Serve the static site from the repository root with `python -m http.server 8000 --directory website`.
Vercel serves this directory directly. Label the minimum version for each example.

The shared styles live in `css/`. Light mode is the default. The theme switch saves the visitor's choice locally. Navigation uses ordinary links. All four examples and the three installation commands remain readable without JavaScript. The display font is [Geist](https://github.com/google/fonts/tree/main/ofl/geist), distributed with its [SIL Open Font License](fonts/OFL.txt).

On a direct visit or refresh, the homepage opens with a 2.5-second animation. Seven squares jump in a wave, form the Arnio mark and fade into the page. Tapping, scrolling or pressing a key skips the animation. Other pages, internal links, section links, browser history and reduced motion skip it automatically.

## Updating the guides

- Keep the installation prompt in `index.html` and `agents.html` in sync with [install-prompt.txt](install-prompt.txt). The homepage uses a template so copying works without an extra network request.
- Update [llms.txt](llms.txt) when installation or verification changes. The site tests compare its instructions with the guides and run the Data Doctor example.
- The [sample report](examples/data-doctor.html) is the output of `report.to_html()` from the three-order example in the Data Doctor guide. Regenerate it with synthetic data if the example changes.
- Add search entries to `js/search.js` and canonical URLs to [sitemap.xml](sitemap.xml) when adding pages. Keep the version query on each changed stylesheet or script consistent across the pages that load it.

## Homepage background

The navigation and footer use the transparent mark from `assets/Icon.png`. The About page and social previews use `assets/arnio_banner.png`. Keep both files in the website's assets directory identical to the originals in the repository's top-level `assets` directory. The [brand assets section](about.html#brand) offers both downloads.

`js/data-wave.js` draws the two groups of isometric data columns on the homepage. On phones, they sit below the installation controls. The columns rise and fall over a fixed grid. The animation pauses when the hero is offscreen or the tab is hidden. Visitors who prefer reduced motion see a still illustration. The guides and AI setup banner use `assets/blocks.svg`.

The benchmark selector uses the one-million-row median times from the Arnio 2.4 study. Keep its options in sync with the table in `benchmarks.html`. The website tests compare all 12 pairs.

## Archived background assets

The homepage no longer loads the React or WebGL background.

- Original JSX and CSS by David Haz ([React Bits](https://reactbits.dev/backgrounds/pixel-blast)). See the [MIT + Commons Clause license](vendor/react-bits/LICENSE.md).
- React and React DOM 18.3.1 production UMD builds are stored in [vendor/react](vendor/react/) under the [MIT license](vendor/react/LICENSE.txt).

No build step is required to serve or deploy the site. When updating the vendored JSX, regenerate the browser module with the following commands from the repository root. The script adapts imports for the local React runtime and compiles JSX. Keep the source, generated module and third-party notices together.

```sh
npm install --no-save --no-package-lock --ignore-scripts @babel/standalone@7.26.10
node website/scripts/build-pixel-blast.cjs
```

## Tests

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

The website workflow checks core examples with PyPI 2.0.0 and identifier previews with 2.1.0. The browser tests check the prompt, package manager commands and validation example, then compare all 16 settings in each of the merge and cleaning demos with the installed build.
