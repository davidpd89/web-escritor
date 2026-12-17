// Comprobación de una ruta inexistente en producción: 404 real con noindex.
// Separa tres casos para que el fallo diga de quién es:
//  - INFRA: la plataforma no sirvió la web (429, error 1027/1015 de Cloudflare por cupo o límite).
//  - fallo de la web: estado distinto de 404 o sin noindex (meta robots o cabecera X-Robots-Tag).
//  - correcto.
// Al fallar devuelve un diagnóstico con lo necesario para no repetir la petición a mano (06/12: la 404 vacía
// del proxy y el 1027 por cupo agotado se confundían con «la web no declara noindex»).

const CF_ERROR = /error code:\s*(1015|1027)\b/i;

export function directivasRobots(r) {
  const body = String(r?.body || '');
  const meta = body.match(/<meta\b[^>]*name=["']robots["'][^>]*>/i)?.[0] || '';
  const deMeta = meta.match(/content=["']([^"']*)/i)?.[1] || '';
  const deCabecera = r?.headers?.get?.('x-robots-tag') || '';
  return [deMeta, deCabecera].join(',').toLowerCase().split(',').map(x => x.trim().replace(/^[\w-]+:\s*/, '')).filter(Boolean);
}

export function causaInfra(r) {
  if (!r || r.status === undefined) return 'sin respuesta';
  const cf = String(r.body || '').match(CF_ERROR)?.[1];
  if (cf) return 'Cloudflare ' + cf + (cf === '1027' ? ' (cupo diario de Workers agotado)' : ' (límite de peticiones)');
  if (r.status === 429) return '429 tras reintentos';
  return '';
}

export function diagnostico(r) {
  const h = n => r?.headers?.get?.(n) ?? '-';
  const body = String(r?.body || '');
  const titulo = body.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i)?.[1]?.trim() || '-';
  const meta = body.match(/<meta\b[^>]*name=["']robots["'][^>]*>/i)?.[0] || '-';
  return [
    'status=' + r?.status, 'url=' + (r?.url || '-'), 'content-type=' + h('content-type'),
    'x-robots-tag=' + h('x-robots-tag'), 'cf-ray=' + h('cf-ray'), 'cf-cache-status=' + h('cf-cache-status'),
    'age=' + h('age'), 'title=' + titulo, 'meta-robots=' + meta, 'len=' + body.length,
    'inicio=' + JSON.stringify(body.slice(0, 300)),
  ].join(' | ');
}

// Devuelve {infra, error}: infra = causa de plataforma (no es fallo de la web); error = fallo de la web.
export function comprobar404(ruta, r) {
  const infra = causaInfra(r);
  if (infra) return { infra: 'INFRA ' + ruta + ': ' + infra + ' — ' + diagnostico(r), error: '' };
  const d = directivasRobots(r);
  let error = '';
  if (r.status !== 404) error = 'must be a real 404';
  else if (!d.includes('noindex')) error = '404 must declare noindex (meta robots o X-Robots-Tag)';
  else if (d.includes('index')) error = '404 must not declare index';
  return { infra: '', error: error ? ruta + ' ' + error + ' — ' + diagnostico(r) : '' };
}
