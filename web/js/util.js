// Small helpers with no dependencies.

/** A random id: `prefix` and 7 letters or digits. @type {(prefix: string) => string} */
export const uid = (prefix) => prefix + Math.random().toString(36).slice(2, 9);

/**
 * `value` as a finite number, otherwise `fallback`.
 * @template F
 * @param {unknown} value
 * @param {F} fallback
 * @returns {number | F}
 */
export const num = (value, fallback) => {
  const x = Number(value);
  return Number.isFinite(x) ? x : fallback;
};

/** @type {(value: number, min: number, max: number) => number} */
export const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

/** Snap a coordinate to the 8px grid. @type {(value: number) => number} */
export const snap = (value) => Math.round(value / 8) * 8;

/** @type {(n: number) => string} */
export const pad2 = (n) => (n < 10 ? '0' : '') + n;
