// The SVG element of a link: the curve (coloured by its VLAN), its label and the tag of several VLANs.

import { FONTS } from '../config.js';
import { sv } from '../dom.js';
import { textWidth } from '../text.js';
import { route } from './route.js';

/** Text of the tag drawn on a link that carries two or more VLANs. */
export function vlanTagText(ids) {
  return `VLAN ${ids.join(', ')}`;
}

/** The element of one link; `vlans`: the VLANs it carries; `directed`: draw the arrow. */
export function buildEdge(edge, from, to, onEdgeDown, vlans, directed) {
  // One VLAN: the link takes its colour. Two or more: neutral link plus a text tag.
  const vlan = vlans.length === 1 ? vlans[0] : null;
  const multi = vlans.length > 1;
  const r = route(from, to, edge.fp, edge.tp);
  const d = `M${r.p1.x} ${r.p1.y}C${r.c1.x} ${r.c1.y} ${r.c2.x} ${r.c2.y} ${r.p2.x} ${r.p2.y}`;
  const g = sv('g', { class: edge.auto ? 'edge-g edge-auto' : 'edge-g', 'data-id': edge.id });
  g.append(
    sv('path', { class: 'edge-hit', d }),
    sv('path', {
      class: multi ? 'edge edge-multi' : 'edge',
      d,
      style: vlan ? `stroke:${vlan.color};stroke-width:2.4` : null,
      'marker-end': directed ? 'url(#arr)' : null,
    }),
  );
  if (edge.label) {
    const width = textWidth(edge.label, FONTS.label) + 14;
    g.append(
      sv('rect', { class: 'elabel-bg', x: r.midX - width / 2, y: r.midY - 9, width, height: 18, rx: 3 }),
      sv('text', { class: 'elabel', x: r.midX, y: r.midY }, edge.label),
    );
  }
  if (multi) {
    const text = vlanTagText(vlans.map((v) => v.id));
    const width = textWidth(text, FONTS.label) + 14;
    const y = r.midY + (edge.label ? 20 : 0);
    g.append(
      sv('rect', { class: 'elabel-bg evlan-bg', x: r.midX - width / 2, y: y - 9, width, height: 18, rx: 3 }),
      sv('text', { class: 'elabel evlan', x: r.midX, y }, text),
    );
  }
  g.addEventListener('pointerdown', (event) => {
    event.stopPropagation();
    onEdgeDown(edge.id);
  });
  return g;
}
