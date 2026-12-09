// Documentation pages (wiki/templates/wiki/*), and the password pages for their confirmations and menus.
// The editor's parts are in wiki/.

import { initPageActions } from './wiki/actions.js';
import { initEditor } from './wiki/editor.js';

initPageActions();
const form = document.getElementById('wikiEditor');
if (form) initEditor(form);
