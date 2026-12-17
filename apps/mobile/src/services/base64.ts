const TABLE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';

/**
 * base64url sin btoa/atob (no existen en Hermes/RN). Solo para payloads
 * ASCII del mock (cursor keyset y token): nunca se usa para datos binarios.
 */

export function base64UrlEncode(text: string): string {
  const bytes: number[] = [];
  for (let i = 0; i < text.length; i += 1) {
    bytes.push(text.charCodeAt(i));
  }
  let out = '';
  for (let i = 0; i < bytes.length; i += 3) {
    const b0 = bytes[i];
    const b1 = i + 1 < bytes.length ? bytes[i + 1] : undefined;
    const b2 = i + 2 < bytes.length ? bytes[i + 2] : undefined;
    out += TABLE[b0 >> 2];
    out += TABLE[((b0 & 3) << 4) | ((b1 ?? 0) >> 4)];
    if (b1 === undefined) break;
    out += TABLE[((b1 & 15) << 2) | ((b2 ?? 0) >> 6)];
    if (b2 === undefined) break;
    out += TABLE[b2 & 63];
  }
  return out;
}

export function base64UrlDecode(encoded: string): string {
  let bits = 0;
  let acc = 0;
  let out = '';
  for (const char of encoded) {
    const value = TABLE.indexOf(char);
    if (value === -1) throw new Error('Caracter base64 inválido');
    acc = (acc << 6) | value;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      out += String.fromCharCode((acc >> bits) & 0xff);
    }
  }
  return out;
}
