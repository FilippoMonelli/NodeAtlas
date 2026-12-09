# Contributing to NodeAtlas

Thank you for wanting to help. Bug reports, ideas, translations and code are all welcome.

## Before you start

- **Bugs**: open an issue with what you did, what you expected and what happened instead (browser, how you run the
  app: Docker or not, and the version).
- **Larger changes**: open an issue first and describe the idea, so we can agree on the approach before you spend
  time on it. Small fixes can go straight to a pull request.
- **Security problems**: do not open a public issue; report them privately with "Report a vulnerability" in the
  repository's Security tab.

## License and Contributor License Agreement

NodeAtlas is released under the GNU Affero General Public License, version 3 (AGPL-3.0-only): see `LICENSE`.

Before your first pull request can be merged you are asked to sign a **Contributor License Agreement** (CLA); a bot
asks you in the pull request, and signing takes one click. You keep the copyright of what you write. The CLA lets
the maintainer distribute your contribution as part of NodeAtlas under the AGPL and, if needed, under other licenses
too (for example a commercial license for organisations that cannot use the AGPL). This keeps that option open for
the whole project; without it every contributor would have to be asked again.

By contributing you also confirm that you wrote the code yourself, or have the right to contribute it.

## Setting up

See "Running without Docker (development)" in the README. In short:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
DJANGO_DEBUG=1 python manage.py runserver
npm install   # frontend tests, style and type checks
```

## Checks to run before a pull request

```bash
pytest                       # backend, and the end-to-end tests in Chromium (tests/e2e)
npm test                     # frontend logic, style (ESLint, Prettier) and types
npm run format               # fixes most style problems
npm run typecheck            # JSDoc types (TypeScript, no build step)
python tools/i18n.py check   # server translations complete and compiled
```

The end-to-end tests need the browser once: `python -m playwright install chromium`.

## How the code is written

- **Frontend**: plain ES modules, no build step and no framework. The DOM is built with `h()` (`web/js/dom.js`); the
  board's state lives in the Store (`web/js/store.js` and `web/js/store/`), which has no DOM code and is tested
  with Node. Types are JSDoc comments (`web/js/types.js`), checked by `npm run typecheck`; the data model is checked
  in strict mode.
- **Texts**: the source language is Italian. A text shown in the interface is written in Italian and translated in
  `web/js/i18n/` (JavaScript) or `locale/en/LC_MESSAGES/django.po` (server; `python tools/i18n.py update`, then
  `compile`). Comments, names and documentation are in English.
- **Tests**: a change in behaviour comes with a test. A fixed bug gets a test that fails without the fix.
- **Commits**: one change per commit, with a message that says what changes and why.
