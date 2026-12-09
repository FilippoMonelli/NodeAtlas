// Entry point: loads the board from the server, then wires every part of the UI.

import { Api } from './api.js';
import { h } from './dom.js';
import { t } from './i18n.js';
import { initBoard } from './board/index.js';
import { createCalendar } from './calendar/index.js';
import { KINDS } from './config.js';
import { addNodeSection } from './inspector/extensions.js';
import { createInspector } from './inspector/index.js';
import { installShortcuts } from './keyboard.js';
import { Persistence, fetchInitial } from './persistence.js';
import { Store } from './store.js';
import { clearTextCache } from './text.js';
import { createFileMenu } from './ui/file-menu.js';
import { createHistory } from './ui/history.js';
import { renderCrumbs } from './ui/crumbs.js';
import { createSearch } from './ui/search.js';
import { createHeader } from './ui/header.js';
import { InventoryApi } from './inventory-api.js';

const $ = (id) => document.getElementById(id);

// The server page describes this board and what the current user may do with it.
const config = JSON.parse($('board-config').textContent);

const api = new Api(config.apiBase);

// Optional features of this installation (config/features.py). The scan brings the checks, the live status and
// its panel; its code is loaded only where it exists.
const features = new Set(config.features || []);
// A module of an optional feature. A release may leave it out, so the path is a plain string: the type checker
// does not look for it.
const loadOptional = (/** @type {string} */ path) => import(path);
const scan = features.has('scan') ? await loadScan() : null;

async function loadScan() {
  const [scanApi, live, panel, monitor] = await Promise.all([
    loadOptional('./scan/api.js'),
    loadOptional('./scan/live.js'),
    loadOptional('./scan/panel.js'),
    loadOptional('./inspector/monitor.js'),
  ]);
  addNodeSection(monitor.monitorNodeSection);
  return {
    api: new scanApi.ScanApi(config.apiBase),
    startLiveStatus: live.startLiveStatus,
    createScanPanel: panel.createScanPanel,
  };
}
const initial = await fetchInitial(api, config.boardId);

if (initial.board) start(initial);
else showLoadError(initial.error);

function showLoadError(error) {
  let text = t('Impossibile caricare la lavagna: il server non risponde.');
  if (error && error.status === 401) text = t('La sessione è scaduta.');
  else if (error && error.status === 404) text = t('Lavagna non trovata, oppure non hai accesso.');
  $('app').replaceChildren(
    h(
      'div',
      { class: 'load-error' },
      h('p', null, text),
      h(
        'a',
        { class: 'btn', href: location.href },
        error && error.status === 401 ? t('Accedi di nuovo') : t('Riprova'),
      ),
      h('a', { class: 'btn', href: config.listUrl }, t('Elenco delle lavagne')),
    ),
  );
}

/** The documentation pages that cite this board, asked again at most every 30 seconds. */
function docsLoader(url) {
  let cached = null;
  let at = 0;
  return {
    load() {
      if (!cached || Date.now() - at > 30000) {
        at = Date.now();
        cached = fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } }).then(
          (response) => {
            if (!response.ok) throw new Error(String(response.status));
            return response.json();
          },
        );
        cached.catch(() => {
          cached = null;
        });
      }
      return cached;
    },
  };
}

function start(initial) {
  const store = new Store(initial.board);
  store.readOnly = !config.canEdit;
  store.boardId = config.boardId;
  store.monitoring = !!scan;
  // Network boards: every device is also in the inventory (the "Inventario" section of the inspector).
  store.inventory =
    config.kind === 'network' && config.inventoryBase
      ? { api: new InventoryApi(config.inventoryBase), dashboardUrl: config.dashboardUrl || '' }
      : null;
  // This board is a sub-project: the board one level up (the copies of its nodes are edited there too).
  const up = (initial.ancestors || [])[(initial.ancestors || []).length - 1];
  store.parent = up ? { id: up.id, name: up.name, node: up.node, canEdit: !!up.can_edit } : null;
  store.boardHref = (id, nodeId = '') =>
    `${config.boardUrl.replace('__ID__', encodeURIComponent(id))}${nodeId ? `#node=${encodeURIComponent(nodeId)}` : ''}`;
  store.refUrl = (ref) =>
    `${config.boardUrl.replace('__ID__', encodeURIComponent(ref.board))}${ref.node ? `#node=${encodeURIComponent(ref.node)}` : ''}`;
  document.body.classList.toggle('readonly', store.readOnly);

  // The calendar only makes sense for backup schemas (it is built from job schedules).
  const hasCalendar = KINDS[store.state.kind].calendar;
  if (!hasCalendar) $('tabCal').hidden = true;
  document.title = `${store.state.name} · ${config.appName}`;

  // Opened from a link in another board (#node=<id>): show that node instead of fitting the whole board.
  const target = /^#node=([\w-]+)$/.exec(location.hash || '');
  if (target && store.node(target[1])) {
    store.initialFocus = target[1];
    store.select({ kind: 'node', id: target[1] });
  }

  const { viewport, renderer } = initBoard({ store });
  const inspector = createInspector({
    el: $('inspector'),
    store,
    focusNode: (id) => viewport.focus(id),
    api,
    docs: config.docsUrl ? docsLoader(config.docsUrl) : null,
  });

  // ---- views -------------------------------------------------------------

  const boardView = $('boardView');
  const calView = $('calView');
  let currentTab = 'board';

  const calendar = createCalendar({
    el: calView,
    store,
    openJob: (id) => {
      header.showTab('board');
      store.select({ kind: 'node', id });
      viewport.focus(id);
    },
  });

  const header = createHeader({
    store,
    onTab: (tab) => {
      currentTab = tab;
      boardView.hidden = tab !== 'board';
      calView.hidden = tab !== 'calendar';
      if (tab === 'calendar') calendar.render();
    },
  });

  const search = createSearch({ container: $('searchBox'), store, focusNode: (id) => viewport.focus(id) });
  installShortcuts({
    store,
    isBoardVisible: () => currentTab === 'board',
    focusSearch: () => search.focus(),
    notify: (message) => notify(message),
  });

  // ---- messages ----------------------------------------------------------

  let lastStatus = store.readOnly ? 'readonly' : initial.status;
  let noticeTimer = null;
  function notify(message) {
    $('status').textContent = message;
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => header.setStatus(lastStatus), 4000);
  }

  createFileMenu({ store, notify });
  if (store.readOnly) {
    for (const id of ['mImport', 'mNew', 'mSample']) $(id).hidden = true;
    $('fileMenu').querySelector('hr').hidden = true;
  }

  // ---- saving ------------------------------------------------------------

  const conflictBar = $('conflictBar');
  const persistence = new Persistence(store, api, {
    boardId: config.boardId,
    rev: initial.rev,
    onStatus: (status, detail) => {
      lastStatus = status;
      if (status === 'saved') refreshSubprojects();
      if (status === 'rejected' && detail) notify(detail);
      header.setStatus(status);
      conflictBar.hidden = status !== 'conflict';
    },
  });
  header.setStatus(lastStatus);
  renderCrumbs($('crumbs'), initial.ancestors || [], store.boardHref);

  // Status of the boards that sub-project nodes point to: name, access, or "no longer exists".
  async function refreshSubprojects() {
    if (!store.hasSubprojects) {
      store.setSubInfo({});
      return;
    }
    try {
      store.setSubInfo(await api.getSubprojects(config.boardId));
    } catch {
      /* the nodes keep showing "loading" */
    }
  }
  refreshSubprojects();

  // Double click on a sub-project node opens its board (after saving what is pending).
  store.openSub = async (id) => {
    const node = store.node(id);
    const info = node && node.sub ? store.subInfo.get(node.sub.board) : null;
    if (!info || info.status !== 'ok') {
      notify(
        info && info.status === 'denied'
          ? t('Accesso non consentito a quel sotto-progetto.')
          : t('Questo sotto-progetto non si può aprire.'),
      );
      return;
    }
    try {
      await persistence.flush();
    } catch {
      /* the browser asks before leaving with unsaved changes */
    }
    window.location.assign(store.boardHref(node.sub.board));
  };

  // The bulk-import section is its own page: save what is pending, then go there.
  const bulk = $('mBulk');
  if (bulk && config.importUrl) {
    bulk.addEventListener('click', async () => {
      /** @type {HTMLDetailsElement} */ ($('fileMenu')).open = false;
      try {
        await persistence.flush();
      } catch {
        /* the browser asks before leaving with unsaved changes */
      }
      window.location.assign(config.importUrl);
    });
  }

  // ---- network scan and live status (network boards only) -------------------

  if (store.state.kind === 'network' && scan) {
    const live = scan.startLiveStatus({ store, api: scan.api });
    live.start();
    if (config.canEdit) {
      // The server address the scanner must be given: the page's own origin plus the app's sub-path, if any.
      const apiUrl = new URL(config.apiBase, window.location.href);
      const serverUrl = `${apiUrl.origin}${apiUrl.pathname.replace(/api\/boards\/?$/, '').replace(/\/$/, '')}`;
      const button = $('scanBtn');
      const panel = scan.createScanPanel({
        el: $('scanPanel'),
        store,
        api: scan.api,
        persistence,
        notify,
        serverUrl,
        onToggle: (open) => {
          button.setAttribute('aria-pressed', String(open));
          live.refresh();
        },
      });
      button.hidden = false;
      button.addEventListener('click', () => panel.toggle());
    }
  }

  const history = createHistory({ store, api, persistence, notify });
  $('mHistory').addEventListener('click', () => {
    /** @type {HTMLDetailsElement} */ ($('fileMenu')).open = false;
    history.open();
  });
  if (!store.readOnly) persistence.start();

  $('conflictReload').addEventListener('click', () =>
    persistence.reloadFromServer().catch(() => notify(t('Impossibile ricaricare dal server.'))),
  );
  $('conflictOverwrite').addEventListener('click', () => persistence.overwrite());

  // ---- fonts -------------------------------------------------------------

  // Text widths are measured with the web fonts, so measure again once they are loaded.
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => {
      clearTextCache();
      renderer.renderAll();
    });
  }

  // Handy in the browser console while developing.
  window.nodeatlas = { store, persistence, inspector };
}
