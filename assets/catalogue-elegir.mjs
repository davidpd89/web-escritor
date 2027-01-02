// Test «¿Qué leo?» y panel «Quita lo que NO quieras ver» del catálogo (David, 02/01). Se descarga al abrirlo.
// Cuenta y filtra con el motor del catálogo (window.catalogueElegir): una opción solo sale si tiene libros.

const EDAD = /^edad-([0-9]|sin|juvenil)/;
const EDADES = [['De 0 a 2 años', 'edad-0-2'], ['De 3 a 5 años', 'edad-3-5'], ['De 6 a 8 años', 'edad-6-8'], ['De 9 a 12 años', 'edad-9-12']];
const GRUPOS = [
  ['Novela', ['novela']], ['Cómic y manga', ['comic']], ['Peques y juvenil', ['infantil', 'juvenil']],
  ['Poesía o teatro', ['poesia']], ['Algo para estudiar', ['manuales']], ['Historia y memorias', ['historia']],
  ['Ensayo y divulgación', ['ensayo']], ['Bienestar, motivación y psicología', ['crecimiento', 'psicologia']],
  ['Religión y espiritualidad', ['religion']], ['Cocina', ['cocina']], ['Ocio, deporte y viajes', ['ocio', 'viajes', 'videojuegos']],
];
const NOMBRE = {novela: 'Novela', comic: 'Cómic y manga', infantil: 'Infantil', juvenil: 'Juvenil', poesia: 'Poesía y teatro',
  manuales: 'Manuales, economía y derecho', historia: 'Historia y memorias', ensayo: 'Ensayo y divulgación',
  crecimiento: 'Crecimiento personal', psicologia: 'Psicología', religion: 'Religión y espiritualidad', cocina: 'Cocina',
  ocio: 'Ocio, deporte y aficiones', viajes: 'Viajes', videojuegos: 'Videojuegos'};
const PREGUNTA_GENERO = {
  novela: '¿Dónde quieres meterte?', comic: '¿Qué viñetas te apetecen?', infantil: '¿Qué le hace abrir los ojos?',
  juvenil: '¿Qué te haría leer un capítulo más?', historia: '¿Hacia dónde abrimos la ventana?',
  ensayo: '¿De qué te quedarías hablando en la sobremesa?', poesia: '¿Qué rincón quieres explorar?',
  manuales: '¿Qué quieres dominar?', cocina: '¿Qué te abre el apetito?', religion: '¿Qué camino te interesa?',
  crecimiento: '¿Qué quieres cuidar?', psicologia: '¿Qué parte de la mente te intriga?', ocio: '¿Qué harías con una tarde libre?',
  viajes: '¿Qué tipo de viaje?', videojuegos: '¿Qué hay detrás de la pantalla?',
};
const PAPEL = ['tapa-blanda', 'tapa-dura', 'bolsillo'];

const api = () => window.catalogueElegir;

// Cada ficha está en varias secciones de Amazon: sus géneros son los de la sección de su tipo de libro (sin esto
// Cocina ofrecía «Universitarios»). Las edades valen de cualquiera.
const SECCION = {novela: ['novela'], comic: ['comic-y-manga'], infantil: ['infantil-y-juvenil'], juvenil: ['infantil-y-juvenil'],
  poesia: ['poesia', 'teatro'], ensayo: ['historia-y-ensayo'], historia: ['historia-y-ensayo'], crecimiento: ['salud-y-crecimiento'],
  psicologia: ['salud-y-crecimiento'], cocina: ['cocina'], ocio: ['ocio-y-viajes'], viajes: ['ocio-y-viajes'], manuales: ['estudio-y-trabajo']};
function info(card) {
  const {grupo, rutas} = api().ficha(card), own = SECCION[grupo];
  const de = k => uniq(rutas.flatMap(r => !own || r.grande.some(x => own.includes(x)) ? r[k] : r[k].filter(x => x.startsWith('edad-'))));
  return {grupo, tipos: de('tipo'), gens: de('gen')};
}
const contarValores = list => { const out = new Map(); for (const x of list) out.set(x, (out.get(x) || 0) + 1); return out; };
function tiposConLibros() {
  const n = contarValores(api().libros({}).map(card => api().ficha(card).grupo));
  return api().tiposDeLibro().map(id => ({id, n: n.get(id) || 0})).filter(g => g.n).sort((a, b) => b.n - a.n);
}
function generosDe(g) {
  const list = api().libros({grupo: [g]});
  return [...contarValores(list.flatMap(card => info(card).tipos))].filter(([id, n]) => id !== 'universitarios' && n >= list.length * .01)
    .map(([id, n]) => ({id, n, nombre: api().nombre('tipo', id)})).sort((a, b) => b.n - a.n);
}

// Los estilos viajan con este fichero: quien no abre nada no los descarga.
const ESTILOS = "html.v1 .elegir-hoja{box-sizing:border-box;flex-direction:column;width:min(34rem,100%);max-width:100%;max-height:90dvh;margin:auto;padding:1rem;border:0;border-radius:16px;background:#fff;color:var(--catalogue-deep,#14294a);overflow:hidden;}\nhtml.v1 .elegir-hoja[open]{display:flex;}\nhtml.v1 .elegir-hoja::backdrop{background:rgba(10,20,40,.55);}\n@media (max-width:600px){html.v1 .elegir-hoja{width:100%;margin:auto 0 0;border-radius:18px 18px 0 0;}html.v1 .elegir-hoja--test{height:100dvh;max-height:100dvh;margin:0;border-radius:0;}}\nhtml.v1 .elegir-hoja h2{margin:.6rem 0 .7rem;font:700 1.3rem/1.3 var(--font-ui);letter-spacing:0;text-transform:none;color:inherit;}\nhtml.v1 .elegir-hoja h2:focus{outline:0;}\nhtml.v1 .elegir-hoja h3{margin:.8rem 0 .4rem;font:700 .8rem/1.3 var(--font-ui);text-transform:uppercase;color:#5f646d;}\nhtml.v1 .elegir-no{color:#b3261e;}\nhtml.v1 .elegir-barra{display:flex;align-items:center;justify-content:space-between;gap:.5rem;font:500 .85rem/1.3 var(--font-ui);}\nhtml.v1 .elegir-linea{display:block;width:100%;height:5px;margin:.4rem 0 0;border:0;border-radius:9px;background:#e3e9f3;overflow:hidden;appearance:none;-webkit-appearance:none;}\nhtml.v1 .elegir-linea::-webkit-progress-bar{background:#e3e9f3;}\nhtml.v1 .elegir-linea::-webkit-progress-value{background:var(--catalogue-blue,#1d4f96);}\nhtml.v1 .elegir-linea::-moz-progress-bar{background:var(--catalogue-blue,#1d4f96);}\nhtml.v1 .elegir-cuerpo{flex:1 1 auto;min-height:0;overflow:auto;overscroll-behavior:contain;padding:2px;}\nhtml.v1 .elegir-op{display:flex;align-items:center;gap:.65rem;width:auto;min-height:48px;margin:0 0 .45rem;padding:.55rem .75rem;border:1px solid #c9d3e3;border-radius:10px;background:#fff;color:inherit;font:500 1rem/1.3 var(--font-ui);letter-spacing:0;text-transform:none;cursor:pointer;}\nhtml.v1 .elegir-op input{flex:0 0 20px;width:20px;height:20px;min-height:0;margin:0;accent-color:var(--catalogue-blue,#1d4f96);}\nhtml.v1 .elegir-op small{margin-left:auto;color:#5f646d;font-size:.8rem;}\nhtml.v1 .elegir-op.es-marcada{background:#eaf1fb;border-color:var(--catalogue-blue,#1d4f96);}\nhtml.v1 .elegir-op.es-oculta{background:#eeeff1;color:#5f646d;}\nhtml.v1 .elegir-op:has(input:disabled){opacity:.45;cursor:default;}\nhtml.v1 .elegir-pie{display:flex;flex-direction:column;gap:.2rem;padding-top:.6rem;}\nhtml.v1 .elegir-hoja button{min-height:44px;margin:0;box-shadow:none;letter-spacing:0;text-transform:none;cursor:pointer;}\nhtml.v1 .elegir-hoja button:disabled{opacity:.45;cursor:default;}\nhtml.v1 .elegir-hoja button.elegir-boton{width:100%;border:0;border-radius:10px;background:var(--catalogue-blue,#1d4f96);color:#fff;font:600 1rem/1.3 var(--font-ui);}\nhtml.v1 .elegir-hoja button.elegir-sec{width:100%;border:0;background:none;color:var(--catalogue-blue,#1d4f96);font:500 .95rem/1.3 var(--font-ui);text-decoration:underline;}\nhtml.v1 .elegir-hoja button.elegir-txt{min-width:44px;padding:0 .4rem;border:0;background:none;color:inherit;font:500 .9rem/1.3 var(--font-ui);}";
let puestos = false;
function estilos() {
  if (puestos) return;
  puestos = true;
  try {
    const hojaCss = new CSSStyleSheet();
    hojaCss.replaceSync(ESTILOS);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, hojaCss];
  } catch {
    document.head.append(el('style', '', ESTILOS));
  }
}
const miles = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
const libros = n => miles(n) + (n === 1 ? ' libro' : ' libros');
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const join = list => list.join('|');
const uniq = list => [...new Set(list)];

// Respuestas -> filtros del catálogo.
export function criterios(r) {
  const c = {grupo: uniq(r.grupos || []), formato: [], pantalla: r.pantalla || [], saga: [], edicion: (r.subedicion?.length ? r.subedicion : r.edicion) || [],
    suscripcion: r.ku ? ['kindle-unlimited'] : [], paginas: r.paginas || '', precio_max: r.precio || '', desde: r.desde || '',
    sin: '', solo: ''};
  const medios = r.medios || [];
  if (medios.includes('papel')) c.formato.push(...(r.tapas?.length ? r.tapas : PAPEL));
  if (medios.includes('kindle')) c.formato.push('ebook');
  if (medios.includes('audio')) c.formato.push('audiolibro');
  if (r.saga === 'si') c.saga = ['de-saga'];
  const sin = [...(r.sin || [])];
  if (r.saga === 'no') sin.push('saga');
  c.sin = join(uniq(sin));
  c.solo = join(uniq(r.solo || []));
  return c;
}

// Cada pregunta: sus opciones y cómo se guarda lo marcado. `base` son las respuestas sin esta pregunta.
function preguntas(r) {
  const list = [{id: 'que', titulo: '¿Qué te traes entre manos?', clave: ['grupos', 'edicion'], opciones: () => [
    ...GRUPOS.map(([label, g]) => ({label, add: x => { x.grupos = uniq([...(x.grupos || []), ...g]); }})),
    {label: 'Una edición especial', add: x => { x.edicion = ['edicion-especial']; }},
  ]}];
  const grupos = r.grupos || [];
  const ninos = grupos.filter(g => g === 'infantil' || g === 'juvenil');
  if (ninos.length) list.push({id: 'edad', titulo: '¿Cuántas velas sopla?', clave: ['edades'], opciones: () => [
    ...EDADES.map(([label, t]) => ({label, add: x => { x.edades = [...(x.edades || []), 'infantil@' + t]; }})),
    {label: 'Juvenil, desde 12', add: x => { x.edades = [...(x.edades || []), 'juvenil']; }},
  ]});
  list.push({id: 'medio', titulo: '¿Cómo lo quieres disfrutar?', clave: ['medios', 'pantalla'], opciones: () => [
    ...[['En papel', 'papel'], ['En Kindle', 'kindle'], ['En audiolibro', 'audio']].map(([label, m]) => ({label, add: x => { x.medios = [...(x.medios || []), m]; }})),
    ...[['Con película o serie', 'con-adaptacion'], ['Con música', 'con-banda-sonora']].map(([label, p]) => ({label, add: x => { x.pantalla = [...(x.pantalla || []), p]; }})),
  ]});
  if ((r.medios || []).includes('papel')) list.push({id: 'tapa', titulo: '¿Qué tipo de tapa?', clave: ['tapas'], opciones: () =>
    [['Tapa blanda', 'tapa-blanda'], ['Tapa dura', 'tapa-dura'], ['Bolsillo', 'bolsillo']].map(([label, f]) => ({label, add: x => { x.tapas = [...(x.tapas || []), f]; }}))});
  if ((r.edicion || []).length) list.push({id: 'edicion', titulo: '¿Qué edición especial?', clave: ['subedicion'], unica: true, opciones: () =>
    [['Limitada', 'edicion-limitada'], ['Ilustrada', 'edicion-ilustrada'], ['Coleccionista', 'edicion-coleccionista']].map(([label, e]) => ({label, add: x => { x.subedicion = [e]; }}))});
  for (const g of grupos) {
    const suyo = grupos.length > 1 ? NOMBRE[g] + ': ' : '';
    const dim = (id, titulo, signo, campo) => list.push({id: id + '-' + g, titulo: suyo + titulo, clave: ['solo'], signo: g + signo, dinamica: {g, campo}});
    if (g === 'comic') dim('edad', '¿Para quién son las viñetas?', '@', 'edades');
    if (g !== 'infantil' || !ninos.length) dim('tipo', PREGUNTA_GENERO[g], ':', 'tipos');
    else dim('gen', PREGUNTA_GENERO[g], '>', 'gens');
    if (g !== 'infantil') dim('gen', g === 'comic' ? '¿Qué estantería miras primero?' : 'Afinemos un poco más', '>', 'gens');
    if (g === 'novela' || g === 'comic' || g === 'juvenil') list.push({id: 'no-' + g, titulo: suyo + '¿Hay algo que NO quieras encontrar?', negativa: true, clave: ['sin'], signo: g + ':', dinamica: {g, campo: 'tipos'}});
  }
  list.push(
    {id: 'saga', titulo: '¿Una historia o una saga entera?', clave: ['saga'], unica: true, opciones: () => [
      {label: 'Que forme parte de una saga', add: x => { x.saga = 'si'; }}, {label: 'Un libro que empiece y acabe', add: x => { x.saga = 'no'; }}]},
    {id: 'paginas', titulo: '¿Cuánto te apetece leer?', clave: ['paginas'], unica: true, opciones: () =>
      api().opciones('paginas').map(o => ({label: o.label, add: x => { x.paginas = o.value; }}))},
    {id: 'precio', titulo: '¿Cuánto quieres gastar?', clave: ['precio'], unica: true, opciones: () =>
      [10, 15, 20, 30].map(p => ({label: 'Hasta ' + p + ' €', add: x => { x.precio = String(p); }}))},
  );
  if ((r.medios || []).includes('kindle')) list.push({id: 'ku', titulo: '¿Tienes Kindle Unlimited?', clave: ['ku'], unica: true, opciones: () =>
    [{label: 'Sí, enséñame los incluidos', add: x => { x.ku = true; }}]});
  list.push({id: 'novedad', titulo: '¿Algo recién salido?', clave: ['desde'], unica: true, opciones: () =>
    [['Del último mes', 30], ['De los últimos seis meses', 183], ['Del último año', 365]].map(([label, d]) => ({label, add: x => { x.desde = api().haceDias(d); }}))});
  return list;
}

// Opciones de género y edad: salen de los libros que quedan, así que nunca hay una vacía.
function dinamicas(p, base, cards) {
  const {g, campo} = p.dinamica, cuenta = new Map();
  let total = 0;
  for (const card of cards) {
    const ficha = info(card);
    if (ficha.grupo !== g) continue;
    total++;
    const values = campo === 'gens' ? ficha.gens : ficha.tipos.filter(t => EDAD.test(t) === (campo === 'edades'));
    for (const v of values) cuenta.set(v, (cuenta.get(v) || 0) + 1);
  }
  const minimo = p.negativa ? total * .03 : Math.min(3, total);
  return [...cuenta].filter(([v, n]) => n >= minimo && n < total && !(campo !== 'edades' && v === 'universitarios' && g !== 'manuales'))
    .sort((a, b) => b[1] - a[1]).slice(0, p.negativa ? 6 : 10)
    .map(([v]) => ({label: api().nombre(campo === 'gens' ? 'gen' : 'tipo', v), value: p.signo + v, add: x => { const k = p.negativa ? 'sin' : 'solo'; x[k] = [...(x[k] || []), p.signo + v]; }}));
}

// Respuestas sin lo que puso esta pregunta.
function sinPregunta(r, p) {
  const x = structuredClone(r);
  for (const k of p.clave) {
    if (k === 'solo' || k === 'sin') x[k] = (x[k] || []).filter(t => !(p.signo && t.startsWith(p.signo)));
    else delete x[k];
  }
  return x;
}

// La edad marcada decide qué grupos siguen (peques, juvenil o ambos).
function conEdades(x) {
  if (!x.edades?.length) return x;
  const y = structuredClone(x);
  const quiere = {infantil: y.edades.some(e => e.startsWith('infantil@')), juvenil: y.edades.includes('juvenil')};
  y.grupos = y.grupos.filter(g => !(g in quiere) || quiere[g]);
  y.solo = [...(y.solo || []), ...y.edades.filter(e => e.startsWith('infantil@'))];
  return y;
}

const contar = x => api().contar(criterios(conEdades(x)));

export function opcionesDe(p, respuestas) {
  const base = sinPregunta(respuestas, p);
  const cards = api().libros(criterios(conEdades(base)));
  const todas = p.dinamica ? dinamicas(p, base, cards) : p.opciones();
  return todas.map(o => { const x = structuredClone(base); o.add(x); return {...o, n: contar(x)}; }).filter(o => o.n > 0);
}

export const listaDePreguntas = preguntas;
export {sinPregunta, contar};

// ---- Interfaz ----

function hoja(clase, etiqueta) {
  estilos();
  const d = el('dialog', 'elegir-hoja ' + clase);
  d.setAttribute('aria-label', etiqueta);
  d.addEventListener('close', () => d.remove());
  document.body.append(d);
  d.showModal();
  return d;
}

function casilla(label, checked, onChange, detalle) {
  const row = el('label', 'elegir-op'), box = el('input'), text = el('span', '', label);
  box.type = 'checkbox'; box.checked = checked;
  box.addEventListener('change', () => onChange(box.checked, box));
  row.append(box, text);
  if (detalle !== undefined) row.append(el('small', '', detalle));
  return {row, box};
}

const titulo = (text, negativa) => {
  const h = el('h2');
  const parts = negativa ? text.split('NO') : [text];
  parts.forEach((part, i) => { if (i) h.append(el('b', 'elegir-no', 'NO')); h.append(part); });
  h.tabIndex = -1;
  return h;
};

export function abrirTest(listo) {
  const d = hoja('elegir-hoja--test', 'Test: qué leer');
  let respuestas = {}, indice = 0;
  const pasos = [];
  let cerrandoPorHistoria = false;
  // El «atrás» del móvil vuelve a la pregunta anterior y, en la primera, cierra el test.
  history.pushState({...history.state, elegir: 1}, '');
  const atrasNavegador = () => {
    if (pasos.length) { history.pushState({...history.state, elegir: 1}, ''); volver(); return; }
    cerrandoPorHistoria = true; d.close();
  };
  window.addEventListener('popstate', atrasNavegador);
  d.addEventListener('close', () => { window.removeEventListener('popstate', atrasNavegador); if (!cerrandoPorHistoria && history.state?.elegir) history.back(); });

  const terminar = () => {
    const x = conEdades(respuestas), c = criterios(x);
    const aplicar = () => api().aplicar(c);
    cerrandoPorHistoria = true;
    window.removeEventListener('popstate', atrasNavegador);
    window.addEventListener('popstate', () => aplicar(), {once: true});
    d.close();
    if (history.state?.elegir) history.back(); else aplicar();
  };
  const volver = () => { const prev = pasos.pop(); if (!prev) return; respuestas = prev.respuestas; indice = prev.indice; pintar(prev.marcas); };

  function siguienteUtil() {
    for (; indice < preguntas(respuestas).length; indice++) {
      const p = preguntas(respuestas)[indice];
      if (p.id !== 'que' && contar(respuestas) <= 12) return null;
      const opciones = opcionesDe(p, respuestas);
      if (opciones.length >= (p.negativa || p.unica || p.id === 'que' ? 1 : 2)) return {p, opciones};
    }
    return null;
  }

  function pintar(previas) {
    const total = preguntas(respuestas).length;
    const actual = siguienteUtil();
    const barra = el('div', 'elegir-barra'), atras = el('button', 'elegir-txt', '← Volver'), cerrar = el('button', 'elegir-txt', '✕');
    atras.type = cerrar.type = 'button';
    atras.disabled = !pasos.length;
    atras.addEventListener('click', volver);
    cerrar.setAttribute('aria-label', 'Cerrar el test');
    cerrar.addEventListener('click', () => d.close());
    barra.append(atras, el('span', '', actual ? 'Pregunta ' + (pasos.length + 1) : 'Listo'), cerrar);
    const linea = el('progress', 'elegir-linea'); linea.max = total; linea.value = actual ? indice : total;
    const cuerpo = el('div', 'elegir-cuerpo'), pie = el('div', 'elegir-pie');
    const ver = el('button', 'elegir-sec'); ver.type = 'button'; ver.addEventListener('click', terminar);
    if (!actual) {
      const h = titulo('Aquí tienes tu selección');
      const ir = el('button', 'elegir-boton', 'Ver ' + libros(contar(respuestas))); ir.type = 'button'; ir.addEventListener('click', terminar);
      cuerpo.append(h); pie.append(ir);
      d.replaceChildren(barra, linea, cuerpo, pie); h.focus();
      return;
    }
    const {p, opciones} = actual;
    const base = sinPregunta(respuestas, p);
    const marcadas = new Set();
    let igual = false;
    const conMarcadas = extra => { const x = structuredClone(base); for (const i of marcadas) opciones[i].add(x); if (extra !== undefined) opciones[extra].add(x); return x; };
    const siguiente = el('button', 'elegir-boton', 'Siguiente'); siguiente.type = 'button';
    const filas = [];
    let igualFila;
    const refrescar = () => {
      filas.forEach(({box, row}, i) => {
        box.checked = marcadas.has(i);
        // Marcar dos cosas que no coinciden (audiolibro + con música) no puede dejar la lista vacía.
        box.disabled = !box.checked && !p.unica && !p.negativa && marcadas.size > 0 && contar(conMarcadas(i)) === 0;
        row.classList.toggle('es-marcada', box.checked);
      });
      if (igualFila) { igualFila.box.checked = igual; igualFila.row.classList.toggle('es-marcada', igual); }
      const n = contar(conMarcadas());
      siguiente.disabled = n === 0;
      ver.textContent = n ? 'Ver los resultados hasta aquí (' + miles(n) + ')' : 'Con esa combinación no hay libros';
      ver.disabled = n === 0;
    };
    opciones.forEach((o, i) => {
      const f = casilla(o.label, false, on => {
        if (p.unica) marcadas.clear();
        if (on) marcadas.add(i); else marcadas.delete(i);
        igual = false; refrescar();
      });
      filas.push(f); cuerpo.append(f.row);
    });
    igualFila = casilla(p.negativa ? 'Nada, me vale todo' : 'Me da igual', false, on => { igual = on; if (on) marcadas.clear(); refrescar(); });
    cuerpo.append(igualFila.row);
    // Lo marcado mientras llegaban los libros sigue marcado.
    if (previas) { opciones.forEach((o, i) => { if (previas.has(o.label)) marcadas.add(i); }); igual = previas.has(igualFila.row.textContent); }
    const guardar = () => {
      const marcas = new Set([...marcadas].map(i => opciones[i].label));
      if (igual) marcas.add(igualFila.row.textContent);
      pasos.push({respuestas: structuredClone(respuestas), indice, marcas}); respuestas = conMarcadas();
    };
    siguiente.addEventListener('click', () => { guardar(); indice++; pintar(); });
    ver.onclick = null;
    ver.addEventListener('click', () => { respuestas = conMarcadas(); }, {capture: true});
    pie.append(siguiente, ver);
    const h = titulo(p.titulo, p.negativa);
    d.replaceChildren(barra, linea, h, cuerpo, pie);
    refrescar(); h.focus();
  }

  // La primera pregunta no necesita datos: se enseña ya y se cuenta cuando estén los libros.
  const marcadas = new Set();
  const barra = el('div', 'elegir-barra'), cerrar = el('button', 'elegir-txt', '✕'), cuerpo = el('div', 'elegir-cuerpo'), pie = el('div', 'elegir-pie');
  cerrar.type = 'button'; cerrar.setAttribute('aria-label', 'Cerrar el test'); cerrar.addEventListener('click', () => d.close());
  barra.append(el('span'), el('span', '', 'Pregunta 1'), cerrar);
  const primera = preguntas({})[0];
  for (const label of [...primera.opciones().map(o => o.label), 'Me da igual']) {
    const f = casilla(label, false, on => { if (on) marcadas.add(label); else marcadas.delete(label); f.row.classList.toggle('es-marcada', on); });
    cuerpo.append(f.row);
  }
  const espera = el('button', 'elegir-boton', 'Cargando los libros…'); espera.type = 'button'; espera.disabled = true;
  pie.append(espera);
  const h = titulo(primera.titulo);
  const vacia = el('progress', 'elegir-linea'); vacia.value = 0;
  d.replaceChildren(barra, vacia, h, cuerpo, pie);
  h.focus();
  listo.then(() => { if (d.open) pintar(marcadas); }, () => { espera.textContent = 'No se pudo cargar. Cierra y vuelve a probar.'; });
}

export async function abrirOcultar(listo) {
  const d = hoja('elegir-hoja--ocultar', 'Quita lo que no quieras ver');
  const aviso = el('p', '', 'Cargando los libros…'), fuera = el('button', 'elegir-sec', 'Cerrar');
  fuera.type = 'button'; fuera.addEventListener('click', () => d.close());
  d.replaceChildren(titulo('Quita lo que NO quieras ver', true), aviso, fuera);
  try { await listo; } catch { aviso.textContent = 'No se pudo cargar. Cierra y vuelve a probar.'; return; }
  if (!d.open) return;
  const actual = api().actual();
  const ocultos = new Set((actual.sin || '').split('|').filter(Boolean));
  const grupos = tiposConLibros();
  const aplicar = () => { d.close(); api().aplicar({...actual, sin: join([...ocultos])}); };
  function pintar(paso) {
    const cabeza = el('div', 'elegir-barra'), cerrar = el('button', 'elegir-txt', '✕'), atras = el('button', 'elegir-txt', '← Volver');
    cerrar.type = atras.type = 'button';
    cerrar.setAttribute('aria-label', 'Cerrar');
    cerrar.addEventListener('click', () => d.close());
    atras.disabled = paso === 1;
    atras.addEventListener('click', () => pintar(1));
    cabeza.append(atras, el('span', '', paso === 1 ? 'Tipos de libro' : 'Géneros'), cerrar);
    const h = titulo('Quita lo que NO quieras ver', true);
    const cuerpo = el('div', 'elegir-cuerpo'), pie = el('div', 'elegir-pie');
    const ver = el('button', 'elegir-boton'); ver.type = 'button'; ver.addEventListener('click', aplicar);
    const refrescar = () => {
      const n = api().contar({...actual, sin: join([...ocultos])});
      ver.textContent = n ? 'Aplicar (' + libros(n) + ')' : 'Deja algo marcado';
      ver.disabled = !n;
    };
    const fila = (label, token, detalle) => {
      const f = casilla(label, !ocultos.has(token), on => { if (on) ocultos.delete(token); else ocultos.add(token); f.row.classList.toggle('es-oculta', !on); refrescar(); }, detalle);
      f.row.classList.toggle('es-oculta', ocultos.has(token));
      cuerpo.append(f.row);
    };
    const visibles = grupos.filter(g => !ocultos.has(g.id));
    if (paso === 1) for (const g of grupos) fila(NOMBRE[g.id] || g.id, g.id, miles(g.n));
    else for (const g of visibles) {
      cuerpo.append(el('h3', '', NOMBRE[g.id] || g.id));
      for (const t of generosDe(g.id).slice(0, visibles.length > 1 ? 12 : 24)) fila(t.nombre, g.id + ':' + t.id, miles(t.n));
    }
    pie.append(ver);
    if (paso === 1) {
      const sigue = el('button', 'elegir-sec', 'Siguiente: quitar géneros'); sigue.type = 'button';
      sigue.addEventListener('click', () => pintar(2));
      pie.append(sigue);
    }
    d.replaceChildren(cabeza, h, cuerpo, pie);
    refrescar(); h.focus();
  }
  pintar(1);
}
