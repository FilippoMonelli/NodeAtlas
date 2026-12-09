// The SVG element of a node: body, icon, texts, ports or link handle, badges; embedded nodes as rows.

import { FONTS, GLYPHS, TYPES } from '../config.js';
import { sv } from '../dom.js';
import {
  HOSTED_PAD,
  PORT_SIZE,
  ROW_H,
  baseHeight,
  hasPorts,
  hostedHeight,
  isEmbedded,
  nodeSize,
  portCell,
  portCount,
} from '../geometry.js';
import { fitText } from '../text.js';
import { t, tn } from '../i18n.js';
import { displayName, insideText, subState, subtitle, summary } from './node-text.js';

const CORNER_RADIUS = {
  source: 3,
  job: 16,
  repo: 3,
  offsite: 3,
  client: 8,
  switch: 3,
  firewall: 3,
  ap: 16,
  radiolink: 12,
  internet: 44,
  router: 8,
  server: 3,
  patchpanel: 2,
  phone: 8,
  subproject: 6,
  uplink: 20,
  vm: 8,
  container: 8,
  service: 14,
};

/** The "Hosted" area at the bottom of a host: its guests are drawn on top of it, as rows. */
function hostedArea(g, node, W) {
  const height = hostedHeight(node);
  if (!height) return;
  const top = baseHeight(node);
  g.append(
    sv('rect', {
      class: 'hosted-area',
      x: HOSTED_PAD / 2,
      y: top,
      width: W - HOSTED_PAD,
      height: height - HOSTED_PAD / 2,
      rx: 6,
    }),
  );
  g.append(sv('text', { class: 't-hosted', x: HOSTED_PAD + 4, y: top + 17 }, t('OSPITATI')));
}

/** An embedded node (a VM in its server): a compact row, with everything a node has in the inspector. */
function buildEmbedded(node, onNodeDown, live = false) {
  const type = TYPES[node.type];
  const { w: W } = nodeSize(node);
  const g = sv('g', {
    class: `node embedded ty-${node.type}`,
    'data-id': node.id,
    transform: `translate(${node.x} ${node.y})`,
    tabindex: '0',
    role: 'button',
    'aria-label': `${type.label} (${t('ospitato')}): ${node.name || t('senza nome')}`,
  });
  g.append(sv('rect', { class: 'body', width: W, height: nodeSize(node).h, rx: 7 }));
  g.append(sv('rect', { class: 'ring', x: -3, y: -3, width: W + 6, height: nodeSize(node).h + 6, rx: 9 }));
  g.append(sv('rect', { class: 'ico-sq', x: 8, y: 8, width: 28, height: 28, rx: 3 }));
  const glyph = sv('g', { class: 'glyph', transform: 'translate(11 11) scale(0.92)' });
  glyph.innerHTML = GLYPHS[node.type];
  g.append(glyph);
  const kind = node.type === 'server' ? t('Server virtuale') : type.label;
  g.append(sv('text', { class: 't-name', x: 44, y: 20 }, fitText(displayName(node), W - 64, FONTS.name)));
  g.append(
    sv(
      'text',
      { class: 't-meta', x: 44, y: 36 },
      fitText([kind, subtitle(node, null), (node.fields || {}).ip].filter(Boolean).join(' · '), W - 64, FONTS.meta),
    ),
  );
  hostedArea(g, node, W);
  g.append(sv('circle', { class: 'handle', cx: W, cy: ROW_H / 2, r: 12 }));
  g.append(sv('circle', { class: 'handle-dot', cx: W, cy: ROW_H / 2, r: 4.5 }));
  if (node.monitor && live) {
    g.append(
      sv(
        'circle',
        { class: 'live-dot unknown', cx: W - 14, cy: 12, r: 4.5 },
        sv('title', null, t('In attesa del primo controllo')),
      ),
    );
  }
  g.addEventListener('pointerdown', (event) => onNodeDown(event, node.id));
  g.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onNodeDown(event, node.id);
    }
  });
  return g;
}

/**
 * The element of one node. `usedPorts`: port -> number of links; `info`: what the server says about the board a
 * sub-project stands for; `live`: draw the status dot of the monitored nodes (only where the scan feature checks them).
 */
export function buildNode(node, onNodeDown, usedPorts, info = null, onNodeOpen = null, live = false) {
  if (isEmbedded(node)) return buildEmbedded(node, onNodeDown, live);
  const type = TYPES[node.type];
  const { w: W, h: H } = nodeSize(node);
  const radius = CORNER_RADIUS[node.type];
  const g = sv('g', {
    class: `node ty-${node.type}${node.mirror ? ' is-copy' : ''}`,
    'data-id': node.id,
    transform: `translate(${node.x} ${node.y})`,
    tabindex: '0',
    role: 'button',
    'aria-label': `${type.label}${node.mirror ? ` (${t('copia')})` : ''}: ${node.name || t('senza nome')}`,
  });

  let sub = null;
  if (node.type === 'subproject') {
    // its own outline: a dashed frame around the node, red when the board it points to is gone
    sub = subState(node, info);
    g.classList.add(`sub-${sub.state}`);
    g.append(sv('rect', { class: 'sub-frame', x: -6, y: -6, width: W + 12, height: H + 12, rx: radius + 5 }));
  }
  if (node.type === 'repo') g.append(sv('rect', { class: 'stack', x: 5, y: 5, width: W, height: H, rx: radius }));
  g.append(sv('rect', { class: 'body', width: W, height: H, rx: radius }));
  g.append(sv('rect', { class: 'ring', x: -4, y: -4, width: W + 8, height: H + 8, rx: radius + 4 }));
  g.append(sv('rect', { class: 'ico-sq', x: 12, y: 12, width: 32, height: 32, rx: 3 }));

  const glyph = sv('g', { class: 'glyph', transform: 'translate(16 16)' });
  glyph.innerHTML = GLYPHS[node.type];
  g.append(glyph);

  // a copy of a node of the parent board says so next to its type
  g.append(
    sv(
      'text',
      { class: 't-kind', x: 56, y: 23 },
      node.mirror ? `${type.label.toUpperCase()} · ${t('copia').toUpperCase()}` : type.label.toUpperCase(),
    ),
  );
  g.append(sv('text', { class: 't-name', x: 56, y: 43 }, fitText(displayName(node), W - 68, FONTS.name)));
  g.append(sv('text', { class: 't-sub', x: 56, y: 60 }, fitText(subtitle(node, info), W - 68, FONTS.sub)));
  g.append(sv('line', { class: 'sep', x1: 14, x2: W - 14, y1: 68, y2: 68 }));
  g.append(sv('text', { class: 't-meta', x: 14, y: 82 }, fitText(summary(node, info), W - 28, FONTS.meta)));
  hostedArea(g, node, W);

  if (hasPorts(node)) {
    // numbered ports: dragging from one starts a link, dropping on one picks the port
    const labels = node.portLabels || [];
    for (let port = 1; port <= portCount(node); port += 1) {
      const cell = portCell(node, port);
      const label = labels[port - 1];
      const used = usedPorts.get(port) || 0;
      const inside = sub ? insideText(info, port) : '';
      const el = sv(
        'g',
        { class: `port${used ? ' used' : ''}`, 'data-port': port, transform: `translate(${cell.x} ${cell.y})` },
        sv(
          'title',
          null,
          `${t('Porta {n}', { n: port })}${label ? ` · ${label}` : ''}${used ? ` · ${tn('{n} collegamento', '{n} collegamenti', used)}` : ''}${inside ? ` · ${t('dentro: {peers}', { peers: inside })}` : ''}`,
        ),
        sv('rect', { class: 'port-box', width: PORT_SIZE, height: PORT_SIZE, rx: 2 }),
        sv('text', { class: 'port-no', x: PORT_SIZE / 2, y: PORT_SIZE / 2 + 0.5 }, String(port)),
      );
      g.append(el);
    }
  } else {
    // handle used to start a new link: dragged from the right edge of the node
    g.append(sv('circle', { class: 'handle', cx: W, cy: baseHeight(node) / 2, r: 16 }));
    g.append(sv('circle', { class: 'handle-dot', cx: W, cy: baseHeight(node) / 2, r: 6 }));
  }

  if (node.ref) {
    g.append(
      sv(
        'g',
        { class: 'ref-badge', transform: `translate(${W - 26} 8)` },
        sv('title', null, t('Apre: {name}', { name: node.ref.name || t('altra lavagna') })),
        sv('rect', { width: 20, height: 20, rx: 10 }),
        sv('path', { d: 'M6.5 13.5L13.5 6.5M8 6.5h5.5V12' }),
      ),
    );
  }

  if (node.monitor && live) {
    // live status: the colour comes from the store (updateStatus), drawn beside the link badge
    g.append(
      sv(
        'circle',
        { class: 'live-dot unknown', cx: W - (node.ref ? 38 : 16), cy: 18, r: 5 },
        sv('title', null, t('In attesa del primo controllo')),
      ),
    );
  }

  if (sub && onNodeOpen) g.addEventListener('dblclick', () => onNodeOpen(node.id));
  g.addEventListener('pointerdown', (event) => onNodeDown(event, node.id));
  g.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onNodeDown(event, node.id);
    }
  });
  return g;
}
