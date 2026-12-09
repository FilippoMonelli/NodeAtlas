// IPv4 helpers for the network checks. Pure functions.

/** "192.168.1.10" -> 32-bit number, or null when it is not a valid IPv4 address. */
export function parseIPv4(text) {
  const match = /^\s*(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\s*$/.exec(String(text || ''));
  if (!match) return null;
  const parts = match.slice(1).map(Number);
  if (parts.some((p) => p > 255)) return null;
  return ((parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]) >>> 0;
}

/** "192.168.10.0/24" -> { base, mask, bits } or null. */
export function parseCidr(text) {
  const match = /^\s*([\d.]+)\s*\/\s*(\d{1,2})\s*$/.exec(String(text || ''));
  if (!match) return null;
  const base = parseIPv4(match[1]);
  const bits = Number(match[2]);
  if (base === null || bits > 32) return null;
  const mask = bits === 0 ? 0 : (0xffffffff << (32 - bits)) >>> 0;
  return { base: (base & mask) >>> 0, mask, bits };
}

export function inSubnet(ip, cidr) {
  const address = parseIPv4(ip);
  const net = parseCidr(cidr);
  return address !== null && net !== null && (address & net.mask) >>> 0 === net.base;
}
