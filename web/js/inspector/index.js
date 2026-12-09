// The side panel: shows the summary, or the details of the selected node or link.

import { renderEdgeInspector } from './edge.js';
import { renderMultiInspector } from './multi.js';
import { renderNodeInspector } from './node.js';
import { renderSummary } from './summary.js';
import { renderZoneInspector } from './zone.js';

export function createInspector({ el, store, focusNode, api, docs = null }) {
  // `render` is also handed to the sub-panels so they can redraw after structural edits.
  // Text edits do not redraw the panel: that would steal the focus while typing.
  const ctx = { store, focusNode, render, api, docs };

  let rendering = false;
  function render() {
    if (rendering) return; // removing a focused field fires blur/change handlers that may ask for a redraw
    rendering = true;
    try {
      draw();
    } finally {
      rendering = false;
    }
  }

  function draw() {
    const active = document.activeElement;
    if (active instanceof HTMLElement && el.contains(active)) active.blur();
    el.replaceChildren();
    const selection = store.selection;
    const node = selection && selection.kind === 'node' ? store.node(selection.id) : null;
    const edge = selection && selection.kind === 'edge' ? store.edge(selection.id) : null;

    const zone = selection && selection.kind === 'zone' ? store.zone(selection.id) : null;

    if (selection && selection.kind === 'multi') renderMultiInspector(el, selection.ids, ctx);
    else if (zone) renderZoneInspector(el, zone, ctx);
    else if (node) renderNodeInspector(el, node, ctx);
    else if (edge) renderEdgeInspector(el, edge, ctx);
    else renderSummary(el, ctx);

    if (store.readOnly) {
      // Viewers can read every field but not change it.
      el.querySelectorAll('input, textarea, select').forEach((field) => {
        field.disabled = true;
      });
      el.querySelectorAll('.actions, .sec button:not(.issue):not(.lk-name):not(.link)').forEach((node) => {
        node.hidden = true;
      });
    }
  }

  store.on('select', render);
  store.on('restore', render);
  store.on('commit', () => {
    if (!store.selection) render(); // the summary shows counts and checks
  });

  render();
  return { render };
}
