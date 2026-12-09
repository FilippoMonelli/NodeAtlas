// Lists string literals in web/js that look Italian and are not wrapped in t()/tn().
// Usage: node tools/find-italian.mjs [file ...]   (default: all of web/js)
// It is a review aid, not a proof: it can miss texts and flag technical strings.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const ROOT = new URL('../web/js/', import.meta.url).pathname;
const WORDS =
  /\b(il|lo|la|le|gli|di|del|della|dei|delle|per|con|non|che|una|uno|un|nodo|nodi|aggiungi|scegli|nessun[ao]?|collegament[oi]|lavagn[ae]|porta|porte|sposta|elimina|rimuovi|apri|chiudi|salva|errore|impossibile|devi|sono|è|già|più|dalla|sulla|nella|tra|senza|ogni|anche|solo|nome|tipo|note|dati|copia|incolla|annulla|conferma|carico|cerca|nuov[oa])\b/i;
const ACCENT = /[àèéìòù]/i;

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (name === 'i18n') return [];
    return statSync(p).isDirectory() ? files(p) : p.endsWith('.js') ? [p] : [];
  });
}

const targets = process.argv.length > 2 ? process.argv.slice(2) : files(ROOT);
let count = 0;
for (const file of targets) {
  const lines = readFileSync(file, 'utf8').split('\n');
  lines.forEach((line, i) => {
    const trimmed = line.trim();
    if (
      trimmed.startsWith('//') ||
      trimmed.startsWith('*') ||
      trimmed.startsWith('/*') ||
      trimmed.startsWith('import ')
    )
      return;
    const code = line.replace(/\/\/.*$/, (m) => (/['"`]/.test(line.slice(0, line.indexOf(m))) ? m : ''));
    const re = /(['"`])((?:\\.|(?!\1)[^\\])*)\1/g;
    let m;
    while ((m = re.exec(code))) {
      const text = m[2];
      if (text.length < 3 || !/[a-zàèéìòù]/i.test(text)) continue;
      if (!(ACCENT.test(text) || (WORDS.test(text) && /\s/.test(text)))) continue;
      const before = code.slice(0, m.index).replace(/\s+$/, '');
      if (/\b(t|tn)\($/.test(before) || /\b(tn)\([^)]*,\s*$/.test(before)) continue;
      console.log(`${file.replace(ROOT, '')}:${i + 1}: ${text.slice(0, 90)}`);
      count += 1;
    }
  });
}
console.log(`\n${count} candidate(s)`);
