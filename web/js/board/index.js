// Wires the board view: SVG rendering, pan/zoom, interactions and the panels around it.

import { H, W } from '../config.js';
import { emptyBoard } from '../model.js';
import { snap } from '../util.js';
import { t } from '../i18n.js';
import { createInteractions } from './interactions.js';
import { renderPalette, renderTitleBlock } from './chrome.js';
import { BoardRenderer } from './render.js';
import { createViewport } from './viewport.js';

export function initBoard({ store }) {
  const $ = (id) => document.getElementById(id);
  const svg = $('svg');
  const layerOver = $('layerOver');

  const viewport = createViewport({
    svg,
    world: $('world'),
    dotPattern: $('dots'),
    dot: $('dotc'),
    getNodes: () => store.nodes,
  });

  // The renderer and the interactions need each other's callbacks.
  let interactions = null;
  const renderer = new BoardRenderer({
    store,
    layerZones: $('layerZones'),
    layerEdges: $('layerEdges'),
    layerNodes: $('layerNodes'),
    onNodeDown: (event, id) => interactions.onNodeDown(event, id),
    onEdgeDown: (id) => store.select({ kind: 'edge', id }),
    onZoneDown: (event, id) => interactions.onZoneDown(event, id),
    onZoneResize: (event, id) => interactions.onZoneResize(event, id),
  });
  interactions = createInteractions({ store, viewport, renderer, layerOver });

  // Node and zone presses keep the browser from moving the focus (they start drags): a field of the side panel
  // would keep it, and Delete or Ctrl+Z would then edit its text instead of the board.
  svg.addEventListener(
    'pointerdown',
    () => {
      const field = document.activeElement;
      if (field instanceof HTMLElement && !svg.contains(field) && field.matches('input, textarea, select'))
        field.blur();
    },
    true,
  );

  viewport.installGestures({
    onBackgroundTap: () => store.select(null),
    onShiftDown: (event) => interactions.onBoxSelect(event),
  });

  // ---- panels ----------------------------------------------------------

  const boardView = $('boardView');
  /** The title block drops its legend when the palette and the whole block do not fit one above the other. */
  function fitLeftColumn() {
    const column = $('boardLeft');
    const palette = $('palette');
    const block = $('titleblock');
    block.classList.remove('tb-compact');
    const gap = parseFloat(getComputedStyle(column).rowGap) || 0;
    const paletteHeight = palette.offsetHeight ? palette.scrollHeight + palette.offsetHeight - palette.clientHeight : 0;
    const needed = paletteHeight + (block.offsetHeight ? gap + block.offsetHeight : 0);
    block.classList.toggle('tb-compact', needed > column.clientHeight);
    // on a narrow screen the search box and the banner are placed below the palette (responsive.css)
    boardView.style.setProperty('--palette-h', `${palette.offsetHeight}px`);
  }

  function refreshChrome() {
    renderTitleBlock($('titleblock'), store.state);
    fitLeftColumn();
    $('emptyHint').hidden = store.nodes.length > 0 || (store.state.zones || []).length > 0;
    $('emptyHint').firstElementChild.textContent =
      store.state.kind === 'network'
        ? t(
            'Lo schema è vuoto. Aggiungi un firewall, uno switch, un access point o dei client dal pannello a sinistra.',
          )
        : t('La lavagna è vuota. Aggiungi una sorgente, un job o un repository dal pannello a sinistra.');
    $('banner').hidden = !store.example;
  }

  /** New nodes appear in the middle of what is currently visible. */
  function addNodeAtCenter(type) {
    const r = svg.getBoundingClientRect();
    const center = viewport.toWorld(r.left + r.width / 2, r.top + r.height / 2);
    let x = snap(center.x - W / 2);
    let y = snap(center.y - H / 2);
    while (store.nodes.some((n) => Math.abs(n.x - x) < 24 && Math.abs(n.y - y) < 24)) {
      x += 24;
      y += 24;
    }
    store.addNode(type, x, y);
    if (window.matchMedia && window.matchMedia('(pointer:fine)').matches) {
      const nameField = $('f-name');
      if (nameField instanceof HTMLInputElement) {
        nameField.focus();
        nameField.select();
      }
    }
  }

  function addZoneAtCenter() {
    const r = svg.getBoundingClientRect();
    const center = viewport.toWorld(r.left + r.width / 2, r.top + r.height / 2);
    store.addZone(snap(center.x - 180), snap(center.y - 120));
  }

  renderPalette($('palette'), addNodeAtCenter, store.state.kind, addZoneAtCenter);
  $('bannerNew').addEventListener('click', () => store.replace(emptyBoard(store.state.kind)));
  $('zIn').addEventListener('click', () => viewport.zoomBy(1.25));
  $('zOut').addEventListener('click', () => viewport.zoomBy(0.8));
  $('zFit').addEventListener('click', () => viewport.fit());

  // ---- react to the store ----------------------------------------------

  store.on('restore', ({ fit }) => {
    renderer.renderAll();
    refreshChrome();
    if (fit) viewport.fit();
  });
  store.on('nodes', () => {
    renderer.renderAll();
    refreshChrome();
  });
  store.on('node', ({ id }) => renderer.refreshNode(id));
  store.on('move', ({ id }) => renderer.setPosition(id));
  store.on('status', () => renderer.updateStatus());
  store.on('edges', () => renderer.renderEdges());
  store.on('zones', () => renderer.renderZones());
  store.on('nodes-moved', (moved) => renderer.refreshPositions(moved && moved.ids));
  store.on('meta', refreshChrome);
  store.on('commit', refreshChrome);
  store.on('select', (selection) => {
    renderer.applySelection();
    boardView.classList.toggle('has-sel', !!selection);
  });

  // ---- first draw ------------------------------------------------------

  viewport.apply();
  renderer.renderAll();
  refreshChrome();

  if (window.ResizeObserver) new ResizeObserver(fitLeftColumn).observe($('boardLeft'));

  // fit once the SVG has a real size
  if (window.ResizeObserver) {
    let fitted = false;
    new ResizeObserver(() => {
      if (!fitted && svg.getBoundingClientRect().width > 0) {
        fitted = true;
        if (store.initialFocus) viewport.focus(store.initialFocus);
        else viewport.fit();
      }
    }).observe(svg);
  } else {
    requestAnimationFrame(() => viewport.fit());
  }

  return { viewport, renderer };
}
