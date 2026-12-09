// A minimal PDF writer: one page with a title and one JPEG image scaled to fit.
// Enough to print or archive a board; no dependency, runs in browsers and in Node.

/** The PDF is written byte for byte as Latin-1 (accented letters stay one byte each). */
const latin1 = (text) => Uint8Array.from(text, (c) => c.charCodeAt(0) & 0xff);

/** Latin-1 text safe inside a PDF string literal. */
function pdfText(text) {
  return String(text)
    .replace(/[\u2013\u2014]/g, '-')
    .replace(/[\u2018\u2019]/g, "'")
    .replace(/[\u201C\u201D]/g, '"')
    .replace(/[^\x20-\x7E\xA0-\xFF]/g, '?')
    .replace(/[\\()]/g, (c) => `\\${c}`);
}

/**
 * @param {{ jpeg: Uint8Array, width: number, height: number, title: string, subtitle?: string }} spec
 *   width/height are the pixel size of the image. Returns the PDF as a Uint8Array.
 */
export function buildPdf({ jpeg, width, height, title, subtitle = '' }) {
  const landscape = width >= height;
  const pageW = landscape ? 842 : 595; // A4 in points
  const pageH = landscape ? 595 : 842;
  const margin = 28;
  const headerH = 40;
  const boxW = pageW - margin * 2;
  const boxH = pageH - margin * 2 - headerH;
  const scale = Math.min(boxW / width, boxH / height);
  const w = width * scale;
  const h = height * scale;
  const x = margin + (boxW - w) / 2;
  const y = margin + (boxH - h) / 2;

  const content = [
    'BT /F1 14 Tf',
    `${margin} ${pageH - margin - 14} Td`,
    `(${pdfText(title)}) Tj`,
    'ET',
    subtitle ? `BT /F1 9 Tf ${margin} ${pageH - margin - 30} Td (${pdfText(subtitle)}) Tj ET` : '',
    'q',
    `${w.toFixed(2)} 0 0 ${h.toFixed(2)} ${x.toFixed(2)} ${y.toFixed(2)} cm`,
    '/Im1 Do',
    'Q',
  ]
    .filter(Boolean)
    .join('\n');

  const parts = [];
  const offsets = [];
  let length = 0;
  const push = (chunk) => {
    const bytes = typeof chunk === 'string' ? latin1(chunk) : chunk;
    parts.push(bytes);
    length += bytes.length;
  };
  const object = (n, body) => {
    offsets[n] = length;
    push(`${n} 0 obj\n`);
    push(body);
    push('\nendobj\n');
  };

  push('%PDF-1.4\n%\xE2\xE3\xCF\xD3\n');
  object(1, '<< /Type /Catalog /Pages 2 0 R >>');
  object(2, '<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
  object(
    3,
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pageW} ${pageH}] /Resources << /Font << /F1 5 0 R >> /XObject << /Im1 6 0 R >> >> /Contents 4 0 R >>`,
  );
  object(4, `<< /Length ${latin1(content).length} >>\nstream\n${content}\nendstream`);
  object(5, '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>');
  offsets[6] = length;
  push(
    `6 0 obj\n<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`,
  );
  push(jpeg);
  push('\nendstream\nendobj\n');

  const xref = length;
  let table = 'xref\n0 7\n0000000000 65535 f \n';
  for (let n = 1; n <= 6; n += 1) table += `${String(offsets[n]).padStart(10, '0')} 00000 n \n`;
  push(`${table}trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);

  const out = new Uint8Array(length);
  let at = 0;
  for (const chunk of parts) {
    out.set(chunk, at);
    at += chunk.length;
  }
  return out;
}
