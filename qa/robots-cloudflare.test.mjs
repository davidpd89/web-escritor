import assert from 'node:assert/strict';
import test from 'node:test';
import { sinBloqueCloudflare } from './lib/robots-cloudflare.mjs';

const NUESTRO = 'User-agent: *\nAllow: /\n\nSitemap: https://davidportodiaz.com/sitemap.xml\n';

test('quita el aviso y el bloque gestionado de Cloudflare y deja el robots del repo', () => {
  const prod = '# As a condition of accessing this website...\n# content signals:\n\n'
    + '# BEGIN Cloudflare Managed content\n\nUser-agent: *\nContent-Signal: search=yes,ai-train=no\nAllow: /\n\n'
    + 'User-agent: GPTBot\nDisallow: /\n\n# END Cloudflare Managed Content\n\n' + NUESTRO;
  assert.equal(sinBloqueCloudflare(prod).trim(), NUESTRO.trim());
});

test('sin bloque gestionado no toca nada (también con CRLF)', () => {
  assert.equal(sinBloqueCloudflare(NUESTRO), NUESTRO);
  assert.equal(sinBloqueCloudflare(NUESTRO.replace(/\n/g, '\r\n')), NUESTRO);
});

test('un END suelto sin BEGIN antes no recorta (no esconde un robots ajeno)', () => {
  const raro = '# END Cloudflare Managed Content\n' + NUESTRO;
  assert.equal(sinBloqueCloudflare(raro), raro);
});
