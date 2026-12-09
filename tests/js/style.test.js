// Code style of the frontend: ESLint (eslint.config.js) and Prettier (.prettierrc.json) must have nothing to say,
// and the type checker (tsconfig.json: the JSDoc types, see web/js/types.js) must find no error.
// `npm run format` fixes most of the style. Skipped where the dev dependencies are not installed.

import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { test } from 'node:test';

const ROOT = new URL('../../', import.meta.url).pathname;
const bin = (name) => `${ROOT}node_modules/.bin/${name}`;

for (const [name, args] of [
  ['eslint', ['.']],
  ['prettier', ['--check', '.']],
  ['tsc', ['-p', '.']],
  ['tsc', ['-p', 'tsconfig.strict.json']],
]) {
  test(
    `${name} ${args.join(' ')} finds nothing to report`,
    { skip: !existsSync(bin(name)) && `${name} not installed` },
    () => {
      const run = spawnSync(bin(name), args, { cwd: ROOT, encoding: 'utf8' });
      const hint = name === 'tsc' ? 'Run: npm run typecheck' : 'Run: npm run format';
      assert.equal(run.status, 0, `${run.stdout}${run.stderr}\n${hint}`);
    },
  );
}
