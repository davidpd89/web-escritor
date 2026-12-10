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
d = data_vacia()
inf = rp.promover(d, [cand(title='Premio de Novela Corta Ciudad de Nadie')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'] and 'no nombra' in inf['descartes'][0]['motivo'], 'título ausente en la página -> fuera')


def red_caida(url):
    raise OSError('timeout')


d = data_vacia()
inf = rp.promover(d, [cand()], HOY, fetch=red_caida, hilos=1)
check(not d['items'] and inf['descartes'][0]['motivo'].startswith('fuente inaccesible'), 'red caída -> fuera')

# Banderas que impiden el alta automática.
for flag in ('solo agregador', 'requisitos de residencia/edad', 'posible vanity: coedición',
             'cesión de derechos: leer alcance', 'cuota de inscripción', 'plazo en las bases'):
    d = data_vacia()
    rp.promover(d, [cand(flags=[flag])], HOY, fetch=fetch_ok, hilos=1)
    check(not d['items'], f'bandera «{flag}» -> fuera')
d = data_vacia()
rp.promover(d, [cand(official_url='https://convocaliteraria.com/premios/x')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'agregador como URL oficial -> fuera')
d = data_vacia()
rp.promover(d, [cand(official_url='http://alhauringr.example/bases')], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'URL sin HTTPS -> fuera (el contrato la rechazaría)')
d = data_vacia()
rp.promover(d, [cand(deadline='2026-12-14')], HOY, fetch=lambda u: PAGINA.replace('15 de enero de 2027', '14 de diciembre de 2026'), hilos=1)
check(not d['items'], 'cierra en menos de una semana -> fuera')
d = data_vacia()
rp.promover(d, [cand(genres=['otro'])], HOY, fetch=fetch_ok, hilos=1)
check(not d['items'], 'sin género literario -> fuera')

# Lo ya conocido no se duplica; dos candidatas del mismo premio entran una vez; ids únicos.
d = data_vacia()
rp.promover(d, [cand(), cand(discovery_url='https://otro.example/x')], HOY, fetch=fetch_ok, hilos=1)
check(len(d['items']) == 1, 'misma convocatoria dos veces -> una ficha')
antes = copy.deepcopy(d)
rp.promover(d, [cand()], HOY, fetch=fetch_ok, hilos=1)
check(d == antes, 'segunda ejecución no duplica')

# Microrrelato y tipos.
check(rp.generos(cand(title='Concurso de microrrelatos Abracadabra')) == ['microrrelato'], 'microrrelato desde el título')
check(rp.tipo(cand(title='4.º Premio Internacional de Poesía')) == 'premio', 'ordinal + Premio -> premio')
check(rp.tipo(cand(title='Convocatoria del número 1 de la revista dequerusa')) == 'manuscritos', 'revista -> manuscritos')
check(rp.tipo(cand(title='Concurso literario de la revista X')) == 'concurso', 'concurso de una revista -> concurso')
usados = {'poesia-vicuna-2026'}
check(rp.slug('4.º Premio de Poesía Vicuña', '2026', usados) == 'poesia-vicuna-2026-2', 'id repetido -> sufijo')
check(all(builder.slug_ok(rp.slug(t, '2027', set())) for t in ('«»', 'Premio', 'XI', 'Ñandú & Cía. ' * 20)),
      'cualquier título da un id válido para el contrato')

if fails:
    print(f'\n{len(fails)} fallos')
    sys.exit(1)
print('\nOK radar_promote')
