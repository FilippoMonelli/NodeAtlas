// Export of the board as a standalone SVG. Styles come from CSS variables and
// classes, so the computed values are copied onto each element.

import { nodeSize } from './geometry.js';
import { SVG_NS } from './dom.js';
import { buildPdf } from './pdf.js';
import { t, locale } from './i18n.js';

const PROPS = [
  'fill',
  'fill-opacity',
  'stroke',
  'stroke-width',
  'stroke-dasharray',
  'stroke-linecap',
  'stroke-linejoin',
  'opacity',
  'font-family',
  'font-size',
  'font-weight',
  'letter-spacing',
  'text-anchor',
  'dominant-baseline',
];

function inlineStyles(source, target) {
  const computed = getComputedStyle(source);
  const style = PROPS.map((p) => `${p}:${computed.getPropertyValue(p)}`).join(';');
  target.setAttribute('style', style);
  target.removeAttribute('class');
  const sourceKids = source.children;
  const targetKids = target.children;
  for (let i = 0; i < sourceKids.length; i += 1) inlineStyles(sourceKids[i], targetKids[i]);
}

/** Returns the SVG markup for the current nodes and edges, or null when the board is empty. */
export function boardToSvg(store) {
  const nodes = store.nodes;
  const zones = store.state.zones || [];
  if (!nodes.length && !zones.length) return null;

  const keepSelection = store.selection;
  store.select(null); // do not export the selection highlight

  try {
    const pad = 40;
    const boxes = [
      ...nodes.map((n) => ({ x0: n.x, y0: n.y, x1: n.x + nodeSize(n).w, y1: n.y + nodeSize(n).h })),
      ...zones.map((z) => ({ x0: z.x, y0: z.y, x1: z.x + z.w, y1: z.y + z.h })),
    ];
    const minX = Math.min(...boxes.map((b) => b.x0)) - pad;
    const minY = Math.min(...boxes.map((b) => b.y0)) - pad;
    const maxX = Math.max(...boxes.map((b) => b.x1)) + pad;
    const maxY = Math.max(...boxes.map((b) => b.y1)) + pad;
    const width = maxX - minX;
    const height = maxY - minY;

    const out = document.createElementNS(SVG_NS, 'svg');
    out.setAttribute('xmlns', SVG_NS);
    out.setAttribute('viewBox', `${minX} ${minY} ${width} ${height}`);
    out.setAttribute('width', String(width));
    out.setAttribute('height', String(height));

    const page = getComputedStyle(document.body).backgroundColor;
    const bg = document.createElementNS(SVG_NS, 'rect');
    bg.setAttribute('x', String(minX));
    bg.setAttribute('y', String(minY));
    bg.setAttribute('width', String(width));
    bg.setAttribute('height', String(height));
    bg.setAttribute('fill', page);
    out.append(bg);

    const defs = document.createElementNS(SVG_NS, 'defs');
    const marker = document.getElementById('arr');
    if (marker) {
      const copy = /** @type {Element} */ (marker.cloneNode(true));
      inlineStyles(marker, copy);
      copy.setAttribute('id', 'arr');
      defs.append(copy);
    }
    out.append(defs);

    for (const id of ['layerZones', 'layerEdges', 'layerNodes']) {
      const layer = document.getElementById(id);
      const clone = /** @type {Element} */ (layer.cloneNode(true));
      inlineStyles(layer, clone);
      clone.removeAttribute('id');
      // hit areas and connection handles are only useful on screen
      clone
        .querySelectorAll('.edge-hit, .handle, .handle-dot, .ring, .zone-edge, .zone-resize, .zone-grip')
        .forEach((el) => el.remove());
      out.append(clone);
    }
    return `<?xml version="1.0" encoding="UTF-8"?>\n${new XMLSerializer().serializeToString(out)}`;
  } finally {
    if (keepSelection) store.select(keepSelection);
  }
}

/** Pixel size declared by an SVG string produced by boardToSvg. */
export function svgSize(svg) {
  const w = /<svg[^>]*\swidth="([\d.]+)"/.exec(svg);
  const h = /<svg[^>]*\sheight="([\d.]+)"/.exec(svg);
  return { width: w ? Number(w[1]) : 0, height: h ? Number(h[1]) : 0 };
}

/**
 * Draw the exported SVG on a canvas. The scale is lowered for very large boards
 * because browsers refuse canvases beyond a few thousand pixels.
 */
export async function svgToCanvas(svg, { scale = 2, maxSide = 8000 } = {}) {
  const { width, height } = svgSize(svg);
  if (!width || !height) throw new Error(t('Dimensioni dello schema non valide.'));
  const k = Math.min(scale, maxSide / Math.max(width, height));
  const image = new Image();
  const loaded = new Promise((resolve, reject) => {
    image.onload = resolve;
    image.onerror = () => reject(new Error(t('Il browser non è riuscito a disegnare lo schema.')));
  });
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await loaded;
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * k);
  canvas.height = Math.round(height * k);
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}

const toBlob = (canvas, type, quality) =>
  new Promise((resolve, reject) => {
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error(t('Esportazione non riuscita.')))), type, quality);
  });

export async function boardToPng(store) {
  const svg = boardToSvg(store);
  if (!svg) return null;
  return toBlob(await svgToCanvas(svg), 'image/png');
}

/** One-page PDF with the board scaled to an A4 sheet. */
export async function boardToPdf(store) {
  const svg = boardToSvg(store);
  if (!svg) return null;
  const canvas = await svgToCanvas(svg, { scale: 2, maxSide: 4000 });
  const jpeg = new Uint8Array(await (await toBlob(canvas, 'image/jpeg', 0.92)).arrayBuffer());
  const date = new Date().toLocaleString(locale(), { dateStyle: 'short', timeStyle: 'short' });
  return new Blob(
    [
      buildPdf({
        jpeg,
        width: canvas.width,
        height: canvas.height,
        title: store.state.name || t('Schema'),
        subtitle: t('Esportato il {date}', { date }),
      }),
    ],
    { type: 'application/pdf' },
  );
}
