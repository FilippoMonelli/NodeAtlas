// The SVG element of a zone: coloured box, name tab, resize grip.

import { FONTS } from '../config.js';
import { sv } from '../dom.js';
import { VLAN_COLORS } from '../model.js';
import { textWidth } from '../text.js';
import { t } from '../i18n.js';

/** `onDown(event, id)` starts moving the zone, `onResize(event, id)` resizing it (from the bottom right corner). */
export function buildZone(zone, onDown, onResize) {
  const color = VLAN_COLORS[zone.ci % 8];
  const label = zone.name || t('Zona');
  const width = Math.min(zone.w - 16, textWidth(label, FONTS.label) + 24);
  const g = sv(
    'g',
    { class: 'zone', 'data-id': zone.id, transform: `translate(${zone.x} ${zone.y})` },
    sv('rect', {
      class: 'zone-box',
      width: zone.w,
      height: zone.h,
      rx: 10,
      style: `fill:${color};stroke:${color}`,
    }),
    sv('rect', { class: 'zone-head', width: Math.max(40, width), height: 26, rx: 6, style: `fill:${color}` }),
    sv('text', { class: 'zone-name', x: 10, y: 14 }, label),
    sv('rect', { class: 'zone-edge', width: zone.w, height: zone.h, rx: 10 }),
    sv('path', {
      class: 'zone-grip',
      d: `M${zone.w - 4} ${zone.h - 16}L${zone.w - 16} ${zone.h - 4}M${zone.w - 4} ${zone.h - 9}L${zone.w - 9} ${zone.h - 4}`,
      style: `stroke:${color}`,
    }),
    sv('rect', { class: 'zone-resize', x: zone.w - 20, y: zone.h - 20, width: 20, height: 20 }),
  );
  g.addEventListener('pointerdown', (event) => {
    event.stopPropagation();
    if (event.target.classList.contains('zone-resize')) onResize(event, zone.id);
    else onDown(event, zone.id);
  });
  return g;
}
