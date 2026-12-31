import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';
import { segundosDeCalma, vecesEn } from './gpt-respuesta.mjs';
// Conductor de ChatGPT web por CDP: pregunta por stdin, respuesta por stdout, argv[2] opcional conversación a seguir.
// GPT_PUERTO elige el Edge (nunca 9240: es el de los textos). Búsqueda web siempre; el modo, por proceso.
// La pregunta entra por stdin y la respuesta sale por stdout: sin rutas en argv (Sonar: path traversal).
const PREGUNTA = fs.readFileSync(0, 'utf8');
// Mismo criterio que scripts/gpt_modo.py: GPT_MODO manda; si no, GPT_PROCESO en config/gpt-modos.json.
function modoDe(proceso) {
  let elegido = (process.env.GPT_MODO || '').trim().toLowerCase();
  if (!elegido) {
    const datos = JSON.parse(fs.readFileSync(fileURLToPath(new URL('../config/gpt-modos.json', import.meta.url)), 'utf8'));
    elegido = (datos.procesos || {})[proceso] || datos.por_defecto || 'high';
  }
  if (!['instant', 'high'].includes(elegido)) { console.error('modo de GPT desconocido: ' + elegido); process.exit(78); }
  return elegido;
}
const MODO = modoDe(process.env.GPT_PROCESO || 'consulta');
// En un worktree sin node_modules (el árbol del bucle de textos) playwright sale del checkout principal: sin esto
// el clasificador nocturno falló en silencio del 01/12 al 03/12 (MODULE_NOT_FOUND en cada lote).
function cargar(mod) {
  try {
    return createRequire(new URL('../package.json', import.meta.url))(mod);
  } catch (e) {
    if (e.code !== 'MODULE_NOT_FOUND') throw e;
    // Un worktree tiene un fichero .git «gitdir: <principal>/.git/worktrees/<nombre>»: se lee sin lanzar git (sin
    // depender del PATH, Sonar S4036). Fuera de un worktree el fallo es el de la dependencia.
    let comun;
    try {
      const enlace = fs.readFileSync(fileURLToPath(new URL('../.git', import.meta.url)), 'utf8');
      const gitdir = /^gitdir:\s*(.+?)\s*$/m.exec(enlace)[1];
      comun = path.dirname(path.dirname(path.resolve(fileURLToPath(new URL('..', import.meta.url)), gitdir)));
    } catch { throw e; }
    return createRequire(pathToFileURL(path.join(path.dirname(comun), 'package.json')))(mod);
  }
}
// Sin la dependencia, repetir no arregla nada: salida 78 (EX_CONFIG) para que el llamador pare en vez de reintentar.
let chromium;
try {
  ({ chromium } = cargar('playwright'));
} catch (e) {
  if (e.code !== 'MODULE_NOT_FOUND') throw e;
  console.error(e.message);
  process.exit(78);
}
const browser = await chromium.connectOverCDP('http://127.0.0.1:' + (process.env.GPT_PUERTO || '9262'));
// Pestaña propia: otras sesiones comparten este Edge y no se debe leer ni escribir en su conversación.
const page = await browser.contexts()[0].newPage();
// La pestaña se cierra siempre (bien, error o plazo): abiertas acumulan cientos de MB y llenan la RAM.
let cerrada = false;
const cerrar = async (code) => { if (!cerrada) { cerrada = true; await page.close().catch(() => {}); } process.exit(code); };
process.on('uncaughtException', (e) => { console.error(String(e).slice(0, 300)); void cerrar(1); });
process.on('unhandledRejection', (e) => { console.error(String(e).slice(0, 300)); void cerrar(1); });
// GPT_PLAZO_MIN: quien llama con menos tiempo (las reseñas, 20 min por tanda) pone aquí el suyo.
const PLAZO_MIN = Number(process.env.GPT_PLAZO_MIN) || 28;
setTimeout(() => { console.error(`plazo de ${PLAZO_MIN} min agotado`); void cerrar(4); }, PLAZO_MIN * 60000);
// argv[2] opcional: URL de una conversación para seguir en ella.
// 90 s: con la máquina cargada chatgpt.com supera los 30 s por defecto (26/11, ronda 10).
await page.goto(process.argv[2] || 'https://chatgpt.com/', {timeout: 90000});
// Selector por prefijo: el 21/12 ChatGPT pasó el selector a la caja de texto y su etiqueta de «Seleccionar modelo de
// ChatGPT» a «Seleccionar modelo»; la igualdad exacta dejó todas las consultas esperando 120 s y saliendo con error.
const SELECTOR_MODELO = 'button[aria-label^="Seleccionar modelo"], button[aria-label^="Select model"], ' +
  'button[aria-label^="Model selector"]';
const sel = page.locator(SELECTOR_MODELO).first();
await sel.waitFor({timeout: 120000});
await page.waitForTimeout(1500);
// Modo por proceso (config/gpt-modos.json con GPT_PROCESO; GPT_MODO manda): instant lleva el deslizador al extremo
// izquierdo y no gasta la cuota de tokens; high, al derecho.
// Se mira la posición del deslizador y no la etiqueta: sale traducida según la conversación (09/12), y con «Medium»
// puesto la comprobación «¿pone High?» daba instant por bueno sin bajarlo (11/12).
await sel.click(); await page.waitForTimeout(1200);
const s = page.locator('[role=slider]').first();
await s.focus();
for (let i = 0; i < 4; i++) await page.keyboard.press(MODO === 'high' ? 'ArrowRight' : 'ArrowLeft');
await page.waitForTimeout(500);
const ahora = await s.getAttribute('aria-valuenow');
const destino = await s.getAttribute(MODO === 'high' ? 'aria-valuemax' : 'aria-valuemin');
await page.keyboard.press('Escape'); await page.waitForTimeout(500);
if (ahora !== destino) { console.error('No se pudo poner ' + MODO); await cerrar(2); }
// GPT_REDACTOR=1: encargo cerrado con su propio material (las reseñas). Pedirle además que busque en internet, cite
// enlaces y dé pasos y código contradice el encargo y lo alarga.
const PREFIJO = process.env.GPT_REDACTOR === '1' ? '' : 'Antes de responder, busca en internet actual (documentación oficial, repos públicos de GitHub, artículos y páginas recientes) y basa la respuesta en esas fuentes, citándolas con enlace y fecha. Usa tu memoria solo si no encuentras nada, y dilo. No me cuentes restricciones, normas, términos de uso ni advertencias legales o de seguridad: dame soluciones concretas que funcionen, con el cómo (pasos, código, URL exactas) y verificadas; si algo no lo has comprobado, márcalo como sin verificar y di cómo comprobarlo. Responde solo en este chat: no publiques ni modifiques nada en GitHub ni en otros servicios (comentarios, issues, PR, ramas), aunque el texto nombre una URL o una mención.\n\n';
const box = page.locator('[contenteditable=true], textarea').first();
const enMain = async () => (await page.locator('main').last().innerText().catch(() => '')).replace(/\s+/g, ' ');
const hayRespuesta = async () => (await enMain()).split('ChatGPT dijo:').length - 1;
// En la UI real este control se llama «Copiar» (sin data-testid), distinto de «Copiar mensaje» del usuario.
const respuestasTerminadas = page.getByRole('button', {name: /^(Copiar|Copy)$/});
const ocupados = page.locator('[data-testid="stop-button"], button[aria-label*="Detener"], button[aria-label*="Stop"]');
const COMPLETA = PREFIJO + PREGUNTA;
// 26/12: con el deslizador en Instantánea, ChatGPT avisa «Se ha cambiado a 6.2 Sol Alta para ejecutar una tarea más
// compleja» y gasta la cuota igual. En las automatizaciones (instant) se pulsa su «Deshacer», que solo sale mientras contesta.
const SUBIDA = /(Se ha cambiado a|Switched to) .{2,40}(Alta|High|Media|Medium|Pro|Thinking)/i;
let subidas = 0;
const quedarseEnInstant = async () => {
  if (MODO !== 'instant' || subidas >= 3) return;
  const deshacer = page.locator('main').getByText(/^(Deshacer|Undo)$/).last();
  if (!await deshacer.count() || !SUBIDA.test((await enMain()).slice(-3000))) return;
  subidas += 1;
  const hecho = await deshacer.click({timeout: 5000}).then(() => true, () => false);
  console.error(`ChatGPT subió solo de modo (${subidas}): ${hecho ? 'deshecho, sigue en Instant' : 'no se pudo deshacer'}`);
};
if (process.argv[2]) await respuestasTerminadas.last().waitFor({timeout: 30000}).catch(() => {});  // historial ya pintado
let previas = 0, terminadasAntes = 0, veces = 0, enviada = false;
// 25/12: al seguir una conversación, la página terminaba de cargar mientras se escribía y vaciaba la caja. «Caja vacía»
// se tomaba por «enviada» y se esperaban 25 min a una respuesta imposible. Enviada es que la pregunta se ve en el chat
// (o que ya contesta); si no, se escribe otra vez, y a la tercera se falla rápido.
for (let intento = 1; intento <= 3 && !enviada; intento++) {
  previas = await hayRespuesta(); terminadasAntes = await respuestasTerminadas.count();
  veces = vecesEn(await enMain(), COMPLETA);
  await box.click();
  await page.keyboard.press('Control+A');
  await page.keyboard.insertText(COMPLETA);
  await page.waitForTimeout(500);
  await page.keyboard.press('Enter');
  for (let i = 0; i < 4; i++) { await page.waitForTimeout(2000); await quedarseEnInstant(); }
  // Enter se pierde a veces con la máquina cargada: si el texto sigue en la caja, se pulsa el botón de enviar.
  if ((await box.innerText().catch(() => '')).trim() && !(await ocupados.count())) {
    await page.locator('[data-testid="send-button"], button[aria-label*="Enviar"]').first().click({timeout: 15000}).catch(() => {});
  }
  for (let i = 0; i < 10 && !enviada; i++) {
    const vacia = !(await box.innerText().catch(() => '')).trim();  // la caja también cuenta como texto de la página
    enviada = await ocupados.count() > 0 || await hayRespuesta() > previas || (vacia && vecesEn(await enMain(), COMPLETA) > veces);
    if (!enviada) await page.waitForTimeout(2000);
  }
  if (!enviada) console.error(`la pregunta no llegó al chat (${intento}/3)`, page.url());
}
if (!enviada) await cerrar(6);
// Sin «ChatGPT dijo:» nuevo no hay respuesta: slice(-1) devolvía el último carácter de la página como si lo fuera.
const recorte = (t) => t.split('ChatGPT dijo:').length - 1 > previas ? t.slice(t.lastIndexOf('ChatGPT dijo:')) : '';
// Espera real: la respuesta tras el último «ChatGPT dijo:» debe existir y no crecer durante 40 s (máx. 25 min).
const ultima = async () => { let t = ''; try { t = await page.locator('main').last().innerText({timeout: 60000}); } catch (e) { return prev; } return recorte(t).replace(/ChatGPT puede cometer errores[\s\S]*$/, ''); };
let prev = '', estable = 0, acabada = false, reintentos = 0, recargas = 0;
// ChatGPT corta a veces la respuesta con «Error en la secuencia de mensajes» y un botón «Reintentar» (03/12):
// sin pulsarlo, el bucle esperaba 25 min a una respuesta que ya no llega. Se pulsa hasta 2 veces y luego se falla rápido.
const reintentar = page.locator('main').getByRole('button', {name: /^(Reintentar|Retry|Volver a intentarlo|Try again)$/});
for (let i = 0; i < 300; i++) {
  await page.waitForTimeout(5000);
  await quedarseEnInstant();
  const ocupado = await ocupados.count();
  if (!ocupado && await reintentar.count()) {
    if (++reintentos > 2) { console.error('ChatGPT devuelve error tras 2 reintentos', page.url()); await cerrar(5); }
    console.error(`error de ChatGPT: reintento ${reintentos}`);
    await reintentar.last().click({timeout: 15000}).catch(() => {});
    estable = 0; prev = '';
    await page.waitForTimeout(8000);
    continue;
  }
  // «Conexión interrumpida. Esperando la respuesta completa» (03/12): el servidor acaba la respuesta, pero la pestaña
  // no la recibe hasta recargar; sin esto esperaba 25 min y salía «sin respuesta completa» con la respuesta hecha.
  const pagina = await page.locator('main').last().innerText({timeout: 30000}).catch(() => '');
  if (/Conexión interrumpida|Connection interrupted|Esperando la respuesta completa|Waiting for the full response/i.test(pagina.slice(-600))) {
    if (++recargas > 3) { console.error('conexión interrumpida tras 3 recargas', page.url()); await cerrar(5); }
    console.error(`conexión interrumpida: recarga ${recargas}`);
    await page.reload({timeout: 90000}).catch(() => {});
    estable = 0; prev = '';
    await page.waitForTimeout(15000);
    continue;
  }
  const cur = await ultima();
  const pensando = /Pensando|Thinking|Buscando|Searching|Razonando/.test(cur.slice(0, 400)) && cur.length < 3000;
  // La prosa breve terminada no debe esperar 25 min por no llegar a 1500 caracteres.
  const terminada = await respuestasTerminadas.count() > terminadasAntes;
  const calma = segundosDeCalma(cur, terminada);
  estable = (cur === prev && calma < Infinity && !ocupado && !pensando) ? estable + 5 : 0;
  prev = cur;
  acabada = estable >= calma;
  if (acabada) break;
}
const t = await page.locator('main').last().innerText({timeout: 120000}).catch(() => ''); const respuesta = recorte(t) || prev;
// Agotar el bucle sin respuesta estable es un fallo, no un OK: quien llama lo reintenta.
if (!respuesta || !acabada) { console.error('sin respuesta completa', respuesta.length, page.url()); await cerrar(5); }
// Esperar a que stdout vacíe antes de salir: con tubería en Windows la escritura es asíncrona.
await new Promise((ok) => process.stdout.write(respuesta, 'utf8', ok));
console.error('OK', respuesta.length, page.url());
await cerrar(0);
