// Text measuring for the SVG board, where text does not wrap by itself.

let context = null;
try {
  context = document.createElement('canvas').getContext('2d');
} catch {
  context = null; // e.g. test environments without canvas
}

const cache = new Map();

export function textWidth(text, font) {
  const key = `${font}|${text}`;
  let width = cache.get(key);
  if (width == null) {
    if (context) {
      context.font = font;
      width = context.measureText(text).width;
    } else {
      const size = Number((/(\d+(?:\.\d+)?)px/.exec(font) || [])[1]) || 12;
      width = text.length * size * 0.56;
    }
    cache.set(key, width);
  }
  return width;
}

/** Truncate `text` with an ellipsis so it fits in `maxWidth` pixels. */
export function fitText(text, maxWidth, font) {
  text = String(text || '');
  if (textWidth(text, font) <= maxWidth) return text;
  let lo = 0;
  let hi = text.length;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (textWidth(`${text.slice(0, mid)}…`, font) <= maxWidth) lo = mid;
    else hi = mid - 1;
  }
  return `${text.slice(0, lo).replace(/\s+$/, '')}…`;
}

/** Call after web fonts load: earlier measurements used fallback fonts. */
export function clearTextCache() {
  cache.clear();
}
