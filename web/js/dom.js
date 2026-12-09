// Tiny DOM builders: h() for HTML elements, sv() for SVG elements. No other dependency: every page can use them.
// The icons are in icons.js.

export const SVG_NS = 'http://www.w3.org/2000/svg';

function appendKids(el, kids) {
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
}

/**
 * Create an HTML element.
 * attrs: `class`, `html` (innerHTML), `value`, `checked`, `onclick`-style
 * listeners; anything else becomes an attribute. null/false attrs are skipped.
 * Children can be nested arrays; null and false are ignored.
 */
export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  let value;
  if (attrs) {
    for (const [key, val] of Object.entries(attrs)) {
      if (val == null || val === false) continue;
      if (key === 'class') el.className = val;
      else if (key === 'html') el.innerHTML = val;
      else if (key === 'value')
        value = val; // set after children so <select> works
      else if (key === 'checked') el.checked = !!val;
      else if (key.startsWith('on')) el.addEventListener(key.slice(2), val);
      else el.setAttribute(key, val === true ? '' : val);
    }
  }
  appendKids(el, kids);
  if (value !== undefined) el.value = value;
  return el;
}

/** Replace the children of `el` (same child rules as h: nested arrays, null and false are skipped). */
export function setKids(el, ...kids) {
  el.replaceChildren();
  appendKids(el, kids);
  return el;
}

/** Create an SVG element (same child rules as h). */
export function sv(tag, attrs, ...kids) {
  const el = document.createElementNS(SVG_NS, tag);
  if (attrs) {
    for (const [key, val] of Object.entries(attrs)) {
      if (val != null) el.setAttribute(key, val);
    }
  }
  appendKids(el, kids);
  return el;
}
