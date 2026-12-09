// The core of the frontend never imports the code of an optional feature (config/features.py): an installation
// without that feature does not have those files. Features are loaded with import() where the page says they exist.

import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';

const ROOT = new URL('../../web/js/', import.meta.url).pathname;
const FEATURE_FILES = [
  /^scan\//,
  /^dashboard\//,
  /^vault\//,
  /^kiosk\.js$/,
  /^inspector\/monitor\.js$/,
  /^i18n\/en-(scan|dashboard|vault)\.js$/,
];
const isFeature = (rel) => FEATURE_FILES.some((re) => re.test(rel));

function sources(dir = ROOT) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? sources(path) : path.endsWith('.js') ? [path] : [];
  });
}

test('core modules import no feature module statically', () => {
  const wrong = [];
  for (const file of sources()) {
    const rel = file.replace(ROOT, '');
    if (isFeature(rel)) continue;
    for (const m of readFileSync(file, 'utf8').matchAll(
      /^\s*(?:import|export)\b[^;]*?from\s+'([^']+)'|^\s*import\s+'([^']+)'/gm,
    )) {
      const target = new URL(m[1] || m[2], `file://${file}`).pathname.replace(ROOT, '');
      if (isFeature(target)) wrong.push(`${rel} -> ${target}`);
    }
  }
  assert.deepEqual(wrong, []);
});
