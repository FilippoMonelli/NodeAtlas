// English dictionary of the core: the union of the per-area files. Keys are the Italian source texts.
// Optional features (scan, dashboard, vault) add their own file through addTranslations() when they load.
// tests/js/i18n.test.js checks that every t()/tn() call in the code has an entry where its module can reach it.

import app from './en-app.js';
import board from './en-board.js';
import core from './en-core.js';
import inspector from './en-inspector.js';
import inventory from './en-inventory.js';

export default { ...core, ...board, ...inspector, ...app, ...inventory };
