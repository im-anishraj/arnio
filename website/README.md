# Arnio website

Serve the static site from the repository root with `python -m http.server 8000 --directory website`.
Vercel serves this directory directly. Keep the published examples separate from the development preview.

The shared styles live in `css/`. Light mode is the default. The theme switch saves the visitor's choice locally. Native page transitions leave link handling to the browser. All three examples remain readable without JavaScript. The display font is [Geist](https://github.com/google/fonts/tree/main/ofl/geist), distributed with its [SIL Open Font License](fonts/OFL.txt).

## Homepage background

The homepage loads [React Bits Antigravity](https://reactbits.dev/backgrounds/antigravity) on demand. The only component prop supplied by `js/home.js` is `lightMode`. The homepage uses the original preview stills when paused, when reduced motion is requested or when WebGL 2 is unavailable. The guide and API reference do not load React.

- [Original JSX and CSS](https://github.com/DavidHDev/react-bits/tree/c58b18c20c0ef0e22a22b01fec3ae2ff59f5d5e3/src/content/Backgrounds/Antigravity) and [preview images](https://github.com/DavidHDev/react-bits/tree/c58b18c20c0ef0e22a22b01fec3ae2ff59f5d5e3/public/assets/video) by David Haz. See the [MIT + Commons Clause license](vendor/react-bits/LICENSE.md). The upstream `antigravity.webp` still is named `antigravity-dark.webp` here.
- React and React DOM 18.3.1 production UMD builds are served locally from [vendor/react](vendor/react/) under the [MIT license](vendor/react/LICENSE.txt).

No build step is required to serve or deploy the site. When updating the vendored JSX, regenerate the browser module with the following commands from the repository root. The script adapts imports for the local React runtime and compiles JSX. Keep the source, generated module and third-party notices together.

```sh
npm install --no-save --no-package-lock --ignore-scripts @babel/standalone@7.26.10
node website/scripts/build-antigravity.cjs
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

The website workflow checks core examples with PyPI 2.0.0 and identifier previews with 2.1.0. The browser tests compare all 16 settings in the cleaning demo against the installed development build.
