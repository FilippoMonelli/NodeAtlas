// Parsing of the free text people type in fields: sizes ("3,2 TB") and durations ("24 h").

import { locale, t } from './i18n.js';

const SIZE_UNITS = { kb: 1e-6, mb: 1e-3, gb: 1, tb: 1000, pb: 1e6, kib: 1e-6, mib: 1e-3, gib: 1.074, tib: 1100 };

/** First "<number> <unit>" found in `text`, in gigabytes (decimal). null when there is none. */
export function parseSizeGb(text) {
  const match = /(\d+(?:[.,]\d+)?)\s*([kmgtp]i?b)\b/i.exec(String(text || ''));
  if (!match) return null;
  const value = Number(match[1].replace(',', '.'));
  const factor = SIZE_UNITS[match[2].toLowerCase()];
  return Number.isFinite(value) && factor ? value * factor : null;
}

export function formatGb(gb) {
  if (gb >= 1000) return `${(gb / 1000).toLocaleString(locale(), { maximumFractionDigits: 1 })} TB`;
  return `${Math.round(gb).toLocaleString(locale())} GB`;
}

/** @type {[RegExp, number][]} unit pattern, minutes */
const DURATION_UNITS = [
  [/^(m|min|minut[oi])$/, 1],
  [/^(h|ore?|ora)$/, 60],
  [/^(g|gg|d|giorn[oi]|day|days)$/, 1440],
  [/^(sett(imane?|imana)?|w|week)$/, 10080],
];

/** "24 h", "4h", "30 min", "1 giorno", "2 gg", "1 settimana" -> minutes. null when not understood. */
export function parseDurationMinutes(text) {
  const match = /(\d+(?:[.,]\d+)?)\s*([a-zà-ù]+)/i.exec(String(text || '').trim());
  if (!match) return null;
  const value = Number(match[1].replace(',', '.'));
  const unit = match[2].toLowerCase();
  for (const [pattern, minutes] of DURATION_UNITS) {
    if (pattern.test(unit)) return Number.isFinite(value) ? Math.round(value * minutes) : null;
  }
  return null;
}

export function formatDuration(minutes) {
  if (minutes < 120) return `${Math.round(minutes)} min`;
  const decimal = (value) => String(value).replace('.', locale() === 'it-IT' ? ',' : '.');
  if (minutes < 2880) return `${decimal(Math.round((minutes / 60) * 10) / 10)} h`;
  return t('{n} giorni', { n: decimal(Math.round((minutes / 1440) * 10) / 10) });
}
