// Interface language. The source language is Italian: the Italian text itself is the key, and
// English comes from the dictionary in i18n/en.js. Italian is returned as written.
//
//   t('Aggiungi nodo')                       -> 'Add node' in English
//   t('{n} nodi', { n })                     -> placeholders in {braces}
//   tn('{n} nodo', '{n} nodi', count)        -> singular / plural (both forms are dictionary keys)
//
// The language is fixed for the whole page: the server writes it into <html lang>, the page is
// reloaded when the user changes it. Module-level constants may therefore call t() safely.

import EN from './i18n/en.js';

/** @type {Record<string, Record<string, string>>} language -> Italian text -> translation */
const DICTS = { en: { ...EN } };

function initialLanguage() {
  const forced = /** @type {{ NODEATLAS_LANG?: string }} */ (globalThis).NODEATLAS_LANG; // tests
  const fromPage = typeof document !== 'undefined' && document.documentElement ? document.documentElement.lang : '';
  return String(forced || fromPage || 'it')
    .toLowerCase()
    .startsWith('en')
    ? 'en'
    : 'it';
}

let language = initialLanguage();

/**
 * Adds the texts of an optional feature (i18n/en-<feature>.js): its modules import that file before using t().
 * @param {string} lang
 * @param {Record<string, string>} texts
 */
export function addTranslations(lang, texts) {
  DICTS[lang] = Object.assign(DICTS[lang] || {}, texts);
}

export function getLanguage() {
  return language;
}

/**
 * For tests; the app never switches language without reloading.
 * @param {string} value
 */
export function setLanguage(value) {
  language = String(value).toLowerCase().startsWith('en') ? 'en' : 'it';
}

/** BCP 47 tag for Intl / toLocaleString. */
export function locale() {
  return language === 'en' ? 'en-GB' : 'it-IT';
}

/** @typedef {Record<string, string | number>} Params values of the {placeholders} */

/**
 * @param {string} text
 * @param {Params} [params]
 */
function fill(text, params) {
  if (!params) return text;
  return text.replace(/\{(\w+)\}/g, (whole, /** @type {string} */ key) =>
    key in params ? String(params[key]) : whole,
  );
}

/**
 * The text in the page's language.
 * @param {string} message the Italian text
 * @param {Params} [params]
 * @returns {string}
 */
export function t(message, params) {
  const dict = DICTS[language];
  const found = dict && Object.prototype.hasOwnProperty.call(dict, message) ? dict[message] : message;
  return fill(found, params);
}

/**
 * `one` and `other` are two dictionary keys; {n} is filled in automatically.
 * @param {string} one
 * @param {string} other
 * @param {number} count
 * @param {Params} [params]
 */
export function tn(one, other, count, params) {
  return t(count === 1 ? one : other, { n: count, ...(params || {}) });
}
