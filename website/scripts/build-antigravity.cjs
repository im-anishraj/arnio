// Maintainer-only JSX build. See website/README.md for the pinned compiler.
const fs = require('node:fs');
const path = require('node:path');
const babel = require('@babel/standalone');

const base = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(base, name), 'utf8');
const source = read('vendor/react-bits/Antigravity.jsx');
const entry = source
  .replace("import { useEffect, useRef, useState } from 'react';",
    "const { useEffect, useRef, useState } = React;")
  .replace("import './Antigravity.css';", ''); // Loaded by the homepage stylesheet link.

const { code } = babel.transform(entry, {
  filename: 'Antigravity.jsx',
  plugins: [['transform-react-jsx', { runtime: 'classic' }]]
});
const notice = '// Generated from the unmodified React Bits source. Copyright (c) 2026 David Haz.\n' +
  '// See ../vendor/react-bits/LICENSE.md for MIT + Commons Clause terms.\n';
fs.writeFileSync(path.join(base, 'js/antigravity.generated.js'), notice + code + '\n');
