// Cloudflare (AI Crawl Control, «managed robots.txt») antepone al robots.txt del repo su aviso de Content-Signal y
// un bloque «# BEGIN Cloudflare Managed content … # END Cloudflare Managed Content»; lo nuestro va intacto detrás.
// Para comparar producción con el repo se quita solo eso (deep audit rojo 05-06/12 tras pasar a Workers, #1825).
const FIN = /^# END Cloudflare Managed Content[^\n]*(?:\n|$)/im;
const INICIO = /^# BEGIN Cloudflare Managed content/im;

export function sinBloqueCloudflare(texto) {
  const t = String(texto || '').replace(/\r\n?/g, '\n');
  const fin = FIN.exec(t);
  if (!fin || !INICIO.test(t.slice(0, fin.index))) return t;
  return t.slice(fin.index + fin[0].length);
}
