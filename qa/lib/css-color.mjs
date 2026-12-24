// Colores calculados de CSS en RGBA numérico, para comparar sin depender de la notación que serialice Chromium.
// Con color-mix() o color relativo, getComputedStyle devuelve `color(srgb 0.113725 0.309804 0.588235 / 0.5)` en vez de
// `rgba(29, 79, 150, 0.5)`: es el mismo color (run 51520905332, noveris). Tolerancia por defecto: 1/255 por canal.
import assert from 'node:assert/strict';

const NUM = String.raw`[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?%?`;
const RGB_RE = new RegExp(String.raw`^rgba?\(\s*(${NUM})[\s,]+(${NUM})[\s,]+(${NUM})(?:\s*[,/]\s*(${NUM}))?\s*\)$`, 'i');
const SRGB_RE = new RegExp(String.raw`^color\(\s*srgb\s+(${NUM})\s+(${NUM})\s+(${NUM})(?:\s*/\s*(${NUM}))?\s*\)$`, 'i');

function channel(value, scale) {
  return value.endsWith('%') ? (parseFloat(value) / 100) * scale : parseFloat(value);
}

function alpha(value) {
  if (value === undefined) return 1;
  return value.endsWith('%') ? parseFloat(value) / 100 : parseFloat(value);
}

/** Devuelve {r, g, b, a} con r/g/b en 0-255 y a en 0-1, o null si la notación no es rgb()/rgba()/color(srgb). */
export function parseCssColor(text) {
  const value = String(text ?? '').trim();
  if (value.toLowerCase() === 'transparent') return { r: 0, g: 0, b: 0, a: 0 };
  let m = value.match(RGB_RE);
  if (m) return { r: channel(m[1], 255), g: channel(m[2], 255), b: channel(m[3], 255), a: alpha(m[4]) };
  m = value.match(SRGB_RE);
  if (m) return { r: channel(m[1], 1) * 255, g: channel(m[2], 1) * 255, b: channel(m[3], 1) * 255, a: alpha(m[4]) };
  return null;
}

/** true si ambos colores coinciden canal a canal con tolerancia `tolerance`/255 (también en alfa). */
export function sameCssColor(actual, expected, tolerance = 1) {
  const a = parseCssColor(actual);
  const e = parseCssColor(expected);
  if (!a || !e) return String(actual).trim() === String(expected).trim();
  const eps = tolerance + 1e-6;
  return Math.abs(a.r - e.r) <= eps && Math.abs(a.g - e.g) <= eps && Math.abs(a.b - e.b) <= eps
    && Math.abs(a.a - e.a) * 255 <= eps;
}

export function assertCssColor(actual, expected, message) {
  assert.ok(sameCssColor(actual, expected), `${message} (recibido ${actual}, esperado ${expected})`);
}
