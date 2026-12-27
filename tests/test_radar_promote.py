#!/usr/bin/env python3
"""radar_promote: solo da de alta lo que la página oficial confirma; nada se deduce ni se inventa."""
import copy
import importlib.util
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('radar_promote', ROOT / 'scripts' / 'radar_promote.py')
rp = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rp
spec.loader.exec_module(rp)
builder_spec = importlib.util.spec_from_file_location('radar_builder_promote', ROOT / 'scripts' / 'build-radar-opportunities.py')
builder = importlib.util.module_from_spec(builder_spec)
sys.modules[builder_spec.name] = builder
builder_spec.loader.exec_module(builder)

fails = []


def check(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)


HOY = date(2026, 12, 10)
PAGINA = ('<html><body><h1>XXIII Certamen de Relato Breve Gerald Brenan</h1>'
          '<p>Plazo de presentación: hasta el 15 de enero de 2027.</p>' + 'texto ' * 80 + '</body></html>')


def cand(**over):
    base = {'origin': 'convoca', 'title': 'XXIII Certamen de Relato Breve «Gerald Brenan»',
            'organizer': 'Ayuntamiento de Alhaurín el Grande', 'country': 'España', 'deadline': '2027-01-15',
            'official_url': 'https://alhauringr.example/bases.pdf', 'discovery_url': 'https://convocaliteraria.com/x',
            'fee': 'no consta', 'genres': ['cuento'], 'restricted': False, 'tier': 'revisar',
            'flags': ['gratuidad sin acreditar']}
    base.update(over)
    return base


def fetch_ok(url):
    return PAGINA


def data_vacia():
    return {'schema_version': 1, 'items': [], 'watchlist': []}


# Alta confirmada: campos solo de la candidata y de la página; pasa el contrato público del builder.
d = data_vacia()
inf = rp.promover(d, [cand()], HOY, fetch=fetch_ok, hilos=1)
check(len(inf['altas']) == 1, 'candidata confirmada entra')
f = d['items'][0] if d['items'] else {}
check(f.get('fee_eur') is None, 'cuota «no consta» queda null, no 0')
check(f.get('verified_at') == '2026-12-10' and f.get('published') is True, 'verificada hoy y publicada')
check(not {'eligibility', 'prize', 'submission_mode'} & set(f), 'no deduce requisitos, premio ni forma de envío')
check(f.get('id') == 'relato-breve-gerald-brenan-2027', f'id estable sin ordinales: {f.get("id")}')
try:
    builder.validate(f)
    check(True, 'la ficha cumple el contrato del builder')
except ValueError as e:
    check(False, f'contrato del builder: {e}')

# Gratuidad: solo si la fuente la declara y las bases no piden pago.
d = data_vacia()
rp.promover(d, [cand(fee='gratis')], HOY, fetch=fetch_ok, hilos=1)
check(d['items'][0]['fee_eur'] == 0, 'fuente «gratis» -> 0')
d = data_vacia()
inf = rp.promover(d, [cand(fee='gratis')], HOY, hilos=1,
                  fetch=lambda u: PAGINA.replace('</p>', ' Cuota de inscripción: 10 euros.</p>'))
check(not d['items'] and inf['descartes'][0]['motivo'] == 'las bases piden cuota', 'bases con cuota -> fuera')

# La página oficial tiene que confirmar plazo y título.
d = data_vacia()
inf = rp.promover(d, [cand(deadline='2027-01-16')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'plazo que la página no muestra -> fuera')
# Edición anterior en la misma URL: día y mes sin año, o con el año pasado.
for vieja in ('hasta el 15 de enero.', 'hasta el 15 de enero de 2026.'):
    d = data_vacia()
    inf = rp.promover(d, [cand()], HOY, fetch=lambda u, v=vieja: PAGINA.replace('hasta el 15 de enero de 2027.', v),
                      hilos=1)
    check(not d['items'], f'«{vieja}» sin el año del plazo -> fuera')
d = data_vacia()
inf = rp.promover(d, [cand(title='Premio de Novela Corta Ciudad de Nadie')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'] and 'no nombra' in inf['descartes'][0]['motivo'], 'título ausente en la página -> fuera')

# Palabra completa: «arte» no se confirma con «artesanía» (sí con plurales).
check(not rp.titulo_confirmado('Premio Arte Joven', 'premio de artesanía joven'), 'subcadena no confirma el título')
check(rp.titulo_confirmado('Premio Relato Joven', 'premios de relatos jóvenes joven'), 'plural confirma el título')

# Cuota con otras formas; importe cero no es cuota.
for frase in ('Para participar deberá realizarse una transferencia de 15 €.', 'Inscripción: 20 EUR.',
              'Inscripción con un coste de 12 €.', 'CUOTA DE INSCRIPCIÓN: 10 EUROS.'):
    check(bool(rp.PAGO.search(frase)), f'cuota detectada: «{frase}»')
check(not rp.PAGO.search('la cuota de inscripción es de 0 euros.'), 'cuota de 0 euros no es pago')

# Convocatoria anulada o suspendida con el plazo aún en la página.
for aviso in ('La presente convocatoria queda sin efecto.', 'El certamen ha sido suspendido.'):
    d = data_vacia()
    inf = rp.promover(d, [cand()], HOY, hilos=1, fetch=lambda u, a=aviso: PAGINA.replace('</p>', f' {a}</p>'))
    check(not d['items'] and 'anulada' in inf['descartes'][0]['motivo'], f'«{aviso}» -> fuera')

# La fecha de la candidata es la del fallo o de la entrega, no la del cierre (T01 de la revisión GPT).
for frase, fuera in (('El plazo de presentación finaliza el 30 de noviembre de 2026. El fallo del jurado se '
                      'publicará el 15 de enero de 2027.', True),
                     ('La entrega de premios tendrá lugar el 15 de enero de 2027.', True),
                     ('Fallo del jurado: 15 de enero de 2027.', True),
                     ('El fallo se conocerá en marzo; el plazo de presentación termina el 15 de enero de 2027.', False),
                     ('Plazo de presentación: hasta el 15 de enero de 2027.', False),
                     ('Fecha límite: 15 de enero de 2027.', False)):
    check(rp.plazo_es_de_otra_cosa(frase.lower(), '2027-01-15') is fuera, f'rol de la fecha ({fuera}): «{frase[:60]}»')
d = data_vacia()
inf = rp.promover(d, [cand()], HOY, hilos=1, fetch=lambda u: PAGINA.replace(
    'Plazo de presentación: hasta el 15 de enero de 2027.', 'Entrega de premios: 15 de enero de 2027.'))
check(not d['items'] and 'fallo' in inf['descartes'][0]['motivo'], 'fecha de la ceremonia como plazo -> fuera')

# Una candidata mal formada no tumba la ejecución: las demás entran.
d = data_vacia()
inf = rp.promover(d, [cand(deadline='31/01/2027'), cand(title=None), cand()], HOY, fetch=fetch_ok, hilos=2)
check(len(inf['altas']) == 1 and any(x['motivo'].startswith('error interno') for x in inf['descartes']),
      'plazo mal formado -> error interno, el resto sigue')


def red_caida(url):
    raise OSError('timeout')


d = data_vacia()
inf = rp.promover(d, [cand()], HOY, fetch=red_caida, hilos=1)
check(not d['items'] and inf['descartes'][0]['motivo'].startswith('fuente inaccesible'), 'red caída -> fuera')

# Banderas que impiden el alta automática.
for flag in ('solo agregador', 'posible vanity: coedición',
             'cesión de derechos: leer alcance', 'cuota de inscripción', 'plazo en las bases'):
    d = data_vacia()
    rp.promover(d, [cand(flags=[flag])], HOY, fetch=fetch_ok, hilos=1)
    check(not d['items'], f'bandera «{flag}» -> fuera')
d = data_vacia()
rp.promover(d, [cand(official_url='https://convocaliteraria.com/premios/x')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'agregador como URL oficial -> fuera')
d = data_vacia()
rp.promover(d, [cand(official_url='http://alhauringr.example/bases')], HOY, fetch=fetch_ok, hilos=1)
check(d['items'] and d['items'][0]['source_url'] == 'https://alhauringr.example/bases', 'URL http -> se prueba y se enlaza por HTTPS')
d = data_vacia()
rp.promover(d, [cand(official_url='ftp://alhauringr.example/bases')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'otro protocolo -> fuera (el contrato lo rechazaría)')
d = data_vacia()
rp.promover(d, [cand(deadline='2026-12-14')], HOY, fetch=lambda u: PAGINA.replace('15 de enero de 2027', '14 de diciembre de 2026'), hilos=1)
check(not d['items'], 'cierra en menos de una semana -> fuera')
d = data_vacia()
rp.promover(d, [cand(genres=['otro'], title='XXIII Certamen «Gerald Brenan»')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'sin género literario -> fuera')

# Lo ya conocido no se duplica; dos candidatas del mismo premio entran una vez; ids únicos.
d = data_vacia()
rp.promover(d, [cand(), cand(discovery_url='https://otro.example/x')], HOY, fetch=fetch_ok, hilos=1)
check(len(d['items']) == 1, 'misma convocatoria dos veces -> una ficha')
antes = copy.deepcopy(d)
rp.promover(d, [cand()], HOY, fetch=fetch_ok, hilos=1)
check(d == antes, 'segunda ejecución no duplica')

# Residencia/edad: entra, con «Quién puede participar» de la página o el aviso genérico; nunca inventado.
RESTR = ['gratuidad sin acreditar', 'requisitos de residencia/edad']
d = data_vacia()
pag = PAGINA.replace('</p>', '</p><p>Bases. Podrán participar las personas empadronadas en Alhaurín el Grande '
                     'mayores de 16 años. Cada autor enviará un relato.</p>')
rp.promover(d, [cand(flags=RESTR, restricted=True)], HOY, fetch=lambda u: pag, hilos=1)
el = d['items'][0].get('eligibility', '') if d['items'] else ''
check(el == 'Podrán participar las personas empadronadas en Alhaurín el Grande mayores de 16 años.',
      f'requisito sacado de la página: {el!r}')
builder.validate(d['items'][0])
d = data_vacia()
rp.promover(d, [cand(flags=RESTR, restricted=True)], HOY, fetch=fetch_ok, hilos=1)
check(d['items'] and d['items'][0]['eligibility'] == rp.ELEGIBILIDAD_GENERICA, 'sin frase en la página -> aviso genérico')
largo = rp.requisitos('<p>Residentes en ' + 'la comarca y alrededores ' * 30 + '.</p>')
check(len(largo) <= rp.ELEGIBILIDAD_MAX and largo.endswith('…'), f'requisito largo recortado: {len(largo)}')
check(rp.requisitos('<script>var residentes en = 1</script><p>Abierto a todo el mundo.</p>') == '',
      'el código de la página no cuenta como requisito')
check(rp.requisitos('Requisitos: tener entre 18 y 35 años') == 'Requisitos: tener entre 18 y 35 años',
      'frase sin punto final completa')
check(rp.requisitos('<h2>REQUISITOS DEL PARTICIPANTE</h2><p>Podrán tomar parte las personas residentes en España.</p>')
      == 'Podrán tomar parte las personas residentes en España.', 'sin el título del apartado')
check(rp.requisitos('<li>2- Pueden participar alumnos matriculados en secundaria.</li>')
      == 'Pueden participar alumnos matriculados en secundaria.', 'sin el número de la base')

# Premio, requisitos y envío: los que da la fuente, y nada más (27/12).
d = data_vacia()
rp.promover(d, [cand(prize='600 € y diploma', eligibility='Mayores de 18 años', submission_mode='Obra inédita')], HOY, fetch=fetch_ok, hilos=1)
check([d['items'][0].get(k) for k in rp.CAMPOS_FUENTE] == ['600 € y diploma', 'Mayores de 18 años', 'Obra inédita'], 'datos de la fuente en la ficha')
builder.validate(d['items'][0])
CONVOCA = {'title': 'XXIII Certamen de Relato Breve Gerald Brenan', 'deadline': '2027-01-15', 'prize_text': 'Primer premio de 600 €.',
           'eligibility': {'open_to': 'mayores 18 años', 'unpublished_work': True},
           'length': {'min': None, 'max': 4000, 'unit': 'palabras'}, 'submission': {'by_email': True, 'anonymous': True}}
d['items'][0].pop('submission_mode')
check(rp.completar(d, {'contests': [CONVOCA]}, HOY) == 1 and d['items'][0]['prize'] == '600 € y diploma',
      'completar rellena lo que falta y no pisa lo escrito')
check(d['items'][0]['submission_mode'] == 'Hasta 4.000 palabras; se envía por correo electrónico; con seudónimo o plica; obra inédita',
      f"envío: {d['items'][0]['submission_mode']}")
d['items'][0].pop('prize')
check(rp.completar(d, {'contests': [{**CONVOCA, 'deadline': '2027-02-15'}]}, HOY) == 0, 'otra edición no completa')
check('prize' not in rp.disc.datos_convoca({'prize_text': '300 € al primer premi, 200 € al segon'}), 'texto en catalán no se copia')

# Género desde el título o repetido en las bases; una mención suelta no basta.
check(rp.generos(cand(genres=[], title='PREMIO DE POESIA BLAS DE OTERO')) == ['poesía'], 'género desde el título')
check(rp.generos(cand(genres=[], title='Concurso de microrrelatos Villa de Canet')) == ['microrrelato'], 'microrrelato no es además relato')
check(rp.generos_del_texto('un relato. Los relatos serán inéditos. Cada relato… y un poema', rp.CITAS_MIN) == ['relato'], 'género repetido en las bases')

check(rp.requisitos('C: 175 € - Premio juvenil: autores mayores de 16 años.') == '', 'trozo suelto de una tabla no es un requisito')

# Microrrelato y tipos.
check(rp.generos(cand(title='Concurso de microrrelatos Abracadabra')) == ['microrrelato'], 'microrrelato desde el título')
check(rp.tipo(cand(title='4.º Premio Internacional de Poesía')) == 'premio', 'ordinal + Premio -> premio')
check(rp.tipo(cand(title='Convocatoria del número 1 de la revista dequerusa')) == 'manuscritos', 'revista -> manuscritos')
check(rp.tipo(cand(title='Concurso literario de la revista X')) == 'concurso', 'concurso de una revista -> concurso')
usados = {'poesia-vicuna-2026'}
check(rp.slug('4.º Premio de Poesía Vicuña', '2026', usados) == 'poesia-vicuna-2026-2', 'id repetido -> sufijo')
check(all(builder.slug_ok(rp.slug(t, '2027', set())) for t in ('«»', 'Premio', 'XI', 'Ñandú & Cía. ' * 20)),
      'cualquier título da un id válido para el contrato')

# Sin confirmar (David, 27/12): solo lo que Convoca da abierto sin página oficial, y nunca lo que pide cuota.
SOLO = {**CONVOCA, 'id': 1, 'title': 'Concurso de Cuentos Villa del Prado Verde', 'entity': 'Ayuntamiento de Villa', 'status': 'open',
        'language_codes': ['es'], 'deadline': '2027-01-20', 'genre': ['cuento'], 'fee': {}, 'sources': [], 'official_record': None,
        'bases_reading': None, 'source_url': 'https://convocaliteraria.com/premios/villa/', 'convoca_url': 'https://convocaliteraria.com/premios/villa/'}
lista = rp.sin_confirmar(data_vacia(), {'contests': [SOLO]}, HOY)
check(len(lista) == 1 and lista[0]['source_url'].startswith('https://convocaliteraria.com/'), 'la que solo conoce Convoca sale sin confirmar')
builder.validate(lista[0])
for motivo, cambio in {'con página oficial': {'source_url': 'https://villa.example/bases'}, 'con cuota': {'fee': {'amount_eur': 10}},
                       'cerrada': {'deadline': '2026-12-01'}, 'retirada': {'status': 'closed'}, 'sin organizador': {'entity': ''}}.items():
    check(rp.sin_confirmar(data_vacia(), {'contests': [{**SOLO, **cambio}]}, HOY) == [], f'{motivo}: no entra sin confirmar')
check(len(rp.sin_confirmar(data_vacia(), {'contests': [SOLO, {**SOLO, 'id': 2}]}, HOY)) == 1, 'el mismo premio dos veces en Convoca sale una')
check(rp.sin_confirmar({'items': [{**lista[0]}], 'watchlist': []}, {'contests': [SOLO]}, HOY) == [], 'dada de alta con sus bases, deja de estar sin confirmar')
tarjeta = builder.card(lista[0], unconfirmed=True)
check('Sin confirmar' in tarjeta and 'Ver en Convoca' in tarjeta and 'Ver bases' not in tarjeta, 'la tarjeta lo dice y no promete bases')
pagina = builder.render_page_body([], HOY, [], lista)
check('"numberOfItems":0' in pagina and lista[0]['title'] not in builder.build_ics([], HOY), 'ni en los datos para Google ni en el calendario')

if fails:
    print(f'\n{len(fails)} fallos')
    sys.exit(1)
print('\nOK radar_promote')
