"""Emociones del catálogo (scripts/reading-mood-verdicts.py, D5 09/12).

Cubre lo que no necesita ChatGPT: validación literal de las respuestas, huella de la ficha, umbrales por emoción,
reglas de categoría corroboradas y publicación idempotente."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('mood_verdicts', ROOT / 'scripts/reading-mood-verdicts.py')
mv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mv)
import reading_moods as rm  # noqa: E402

CFG = mv.config()
TAGS = set(CFG['emociones'])
SINOPSIS = 'Una detective persigue a un asesino por las calles de Bilbao mientras la ciudad contiene la respiración.'


def libro(i, texto=SINOPSIS, tipo='extracto_editorial', **kw):
    return {'id': i, 'estado': 'publicado', 'titulo': 'T' + i, 'sinopsis_breve': texto, 'sinopsis_tipo': tipo,
            'descripcion_breve': f'T{i}, de A. Edición de E.', **kw}


def ficha(tid, *moods):
    return {'id': tid, 'moods': [{'tag': t, 'evidencia': ev} for t, ev in moods]}


def resp(*fichas):
    return 'Aquí tienes:\n' + json.dumps({'fichas': list(fichas)}, ensure_ascii=False) + '\nFuentes: {x}'


EV = 'persigue a un asesino por las calles'


class Validacion(unittest.TestCase):
    mapa = {'b01': (libro('1'), 'a'), 'b02': (libro('2'), 'j')}

    def test_ficha_valida_y_abstencion(self):
        r = mv.validar(resp(ficha('b01', ('tension', EV)), ficha('b02')), self.mapa, TAGS)
        self.assertEqual(r, {'b01': {'tension': EV}, 'b02': {}})

    def test_ids_repetidos_ajenos_y_ausentes_quedan_fuera(self):
        r = mv.validar(resp(ficha('b01', ('tension', EV)), ficha('b01'), ficha('b99', ('tension', EV))),
                       self.mapa, TAGS)
        self.assertEqual(r, {})

    def test_cita_inventada_descarta_la_ficha_entera(self):
        r = mv.validar(resp(ficha('b01', ('tension', EV), ('pensar', 'una reflexión profunda sobre la culpa'))),
                       self.mapa, TAGS)
        self.assertNotIn('b01', r)

    def test_cita_con_comillas_y_mayusculas_distintas_vale(self):
        m = {'b01': (libro('1', texto='Dijo: «nadie saldrá vivo de esta casa» y cerró la puerta.'), 'a')}
        r = mv.validar(resp(ficha('b01', ('miedo', '"Nadie saldrá vivo de esta casa"'))), m, TAGS)
        self.assertEqual(list(r['b01']), ['miedo'])

    def test_cita_demasiado_corta_no_vale(self):
        self.assertFalse(mv.evidencia_literal('un', SINOPSIS))

    def test_etiqueta_desconocida_y_cuarta_etiqueta(self):
        self.assertNotIn('b01', mv.validar(resp(ficha('b01', ('desconectar', EV))), self.mapa, TAGS))
        cuatro = ficha('b01', ('tension', EV), ('miedo', EV), ('pensar', EV), ('emocionarte', EV))
        self.assertNotIn('b01', mv.validar(resp(cuatro), self.mapa, TAGS))
        self.assertNotIn('b01', mv.validar(resp(ficha('b01', ('tension', EV), ('tension', EV))), self.mapa, TAGS))

    def test_miedo_solo_en_adultos(self):
        self.assertNotIn('b02', mv.validar(resp(ficha('b02', ('miedo', EV))), self.mapa, TAGS))
        m = {'b01': (libro('1'), None)}  # público desconocido: nunca se da por adulto
        self.assertNotIn('b01', mv.validar(resp(ficha('b01', ('miedo', EV))), m, TAGS))

    def test_sinopsis_de_plantilla_no_se_pregunta_ni_se_acepta(self):
        b = libro('3', tipo=None)
        self.assertFalse(mv.tiene_sinopsis(b))
        self.assertEqual(mv.validar(resp(ficha('b01')), {'b01': (b, 'a')}, TAGS), {})

    def test_sin_json(self):
        self.assertEqual(mv.validar('no sé', self.mapa, TAGS), {})
        self.assertIsNone(mv.extraer('{"libros": []}'))


class Publico(unittest.TestCase):
    def test_publico_por_categorias(self):
        self.assertIsNone(mv.publico(set()))
        self.assertEqual(mv.publico({'infantil', 'humor'}), 'i')
        self.assertEqual(mv.publico({'juvenil', 'terror'}), 'j')
        self.assertEqual(mv.publico({'terror'}), 'a')


def catalogo(n_romance=60, n_humor=60):
    """Libros con sinopsis (romance y humor) y uno sin sinopsis de cada categoría."""
    libros, rels = [], []
    for k in range(n_romance):
        libros.append(libro(f'r{k:02d}'))
        rels.append(('r%02d' % k, 'romance'))
    for k in range(n_humor):
        libros.append(libro(f'h{k:02d}'))
        rels.append(('h%02d' % k, 'humor'))
    libros += [libro('xr', tipo=None), libro('xh', tipo=None), libro('xt', tipo=None), libro('xj', tipo=None)]
    rels += [('xr', 'romance'), ('xh', 'humor'), ('xt', 'terror'), ('xj', 'terror'), ('xj', 'juvenil')]
    return {'categorias': [], 'libros': libros,
            'libro_categorias': [{'libro_id': i, 'categoria_id': c} for i, c in rels]}


def leer_todo(ctx, estado, r2, r3):
    """r2/r3: función id -> {tag: ev}."""
    mv.sincronizar(estado, ctx, CFG)
    for i, (b, _c) in ctx.items():
        if mv.tiene_sinopsis(b):
            estado[i]['r2'], estado[i]['r3'] = r2(i), r3(i)


class Decision(unittest.TestCase):
    def setUp(self):
        self.ctx = mv.contexto(catalogo())
        self.estado = {}

    def lecturas(self, desacuerdo_humor=0):
        def r2(i):
            return {'enamorarte': EV} if i.startswith('r') else {'reir': EV}

        def r3(i):
            if i.startswith('h') and int(i[1:]) < desacuerdo_humor:
                return {}
            return r2(i)
        leer_todo(self.ctx, self.estado, r2, r3)

    def test_acuerdo_alto_habilita_y_valida_reglas(self):
        self.lecturas()
        inf = mv.informe(self.estado, self.ctx, CFG)
        self.assertTrue(inf['emociones']['enamorarte']['habilitada'])
        self.assertTrue(inf['emociones']['reir']['habilitada'])
        self.assertFalse(inf['emociones']['miedo']['habilitada'])  # 0 positivos
        validas = {r['emocion'] for r in inf['reglas'] if r['valida']}
        self.assertEqual(validas, {'enamorarte', 'reir'})
        pub = mv.publicacion(self.estado, self.ctx, CFG)
        self.assertEqual(pub['libros']['xr']['moods'], ['enamorarte'])  # sin sinopsis: regla corroborada
        self.assertEqual(pub['libros']['xh']['moods'], ['reir'])
        self.assertNotIn('xt', pub['libros'])  # terror: emoción no habilitada
        self.assertEqual(pub['libros']['r00']['moods'], ['enamorarte'])

    def test_emocion_por_debajo_del_umbral_queda_deshabilitada(self):
        self.lecturas(desacuerdo_humor=15)  # J humor = 45/60 = 0,75 < 0,80
        inf = mv.informe(self.estado, self.ctx, CFG)
        self.assertFalse(inf['emociones']['reir']['habilitada'])
        pub = mv.publicacion(self.estado, self.ctx, CFG)
        self.assertNotIn('h30', pub['libros'])
        self.assertNotIn('xh', pub['libros'])
        self.assertIn('xr', pub['libros'])

    def test_regla_poco_corroborada_no_vale_aunque_la_emocion_si(self):
        def r2(i):
            return {'enamorarte': EV} if i.startswith('r') else {'reir': EV}
        leer_todo(self.ctx, self.estado, r2, r2)
        for k in range(7):  # 7 de 60 romances sin «enamorarte»: 88 % < 90 %
            self.estado[f'r{k:02d}']['r2'] = self.estado[f'r{k:02d}']['r3'] = {}
        inf = mv.informe(self.estado, self.ctx, CFG)
        regla = next(r for r in inf['reglas'] if r['emocion'] == 'enamorarte')
        self.assertFalse(regla['valida'])
        self.assertNotIn('xr', mv.publicacion(self.estado, self.ctx, CFG)['libros'])

    def test_miedo_se_quita_al_pasar_de_adulto_a_juvenil(self):
        b, cats = libro('z'), {'terror'}
        e = {'r2': {'miedo': EV}, 'r3': {'miedo': EV}}
        self.assertEqual(mv.resolver(b, cats, e, {'miedo'}, [])['moods'], ['miedo'])
        self.assertEqual(mv.resolver(b, {'terror', 'juvenil'}, e, {'miedo'}, [])['moods'], [])
        self.assertNotEqual(mv.huella(b, cats, CFG), mv.huella(b, {'terror', 'juvenil'}, CFG))

    def test_estados(self):
        b = libro('z')
        self.assertEqual(mv.resolver(b, {'romance'}, {'r2': {}}, TAGS, [])['status'], 'pendiente')
        self.assertEqual(mv.resolver(b, {'romance'}, {'r2': {}, 'r3': {}}, TAGS, [])['status'], 'abstenido')
        self.assertEqual(mv.resolver(libro('y', tipo=None), {'ensayo'}, None, TAGS, [])['status'], 'bloqueado')

    def test_veredicto_caducado_vuelve_a_la_cola(self):
        self.lecturas()
        self.ctx['r00'][0]['sinopsis_breve'] = 'Otra sinopsis distinta de la que se leyó en su día, más larga.'
        mv.sincronizar(self.estado, self.ctx, CFG)
        self.assertEqual(set(self.estado['r00']), {'h'})
        self.assertIn('r00', mv.pendientes(self.estado, self.ctx)['r2'])
        self.assertNotIn('r00', mv.publicacion(self.estado, self.ctx, CFG)['libros'])

    def test_cambiar_las_reglas_invalida_las_lecturas(self):
        otra = json.loads(json.dumps(CFG))
        otra['reglas'][0]['categorias'].append('relatos')
        b, cats = libro('z'), {'humor'}
        self.assertNotEqual(mv.huella(b, cats, CFG), mv.huella(b, cats, otra))

    def test_publicacion_idempotente(self):
        self.lecturas()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'out.json'
            mv.escribir_publicacion(p, mv.publicacion(self.estado, self.ctx, CFG))
            primero = p.read_bytes()
            mv.escribir_publicacion(p, mv.publicacion(self.estado, self.ctx, CFG))
            self.assertEqual(primero, p.read_bytes())
            self.assertEqual(json.loads(primero)['meta']['habilitadas'], ['enamorarte', 'reir'])

    def test_la_web_ensena_lo_publicado_y_apaga_lo_caducado(self):
        """scripts/reading_moods.publicadas (lo que lee build-reading-catalogue.py) da las mismas emociones que la
        publicación mientras la ficha no cambie; con otra sinopsis, otra lista de habilitadas o sin fichero, no."""
        self.lecturas()
        data, emociones = catalogo(), CFG['emociones']
        pub = json.loads(json.dumps(mv.publicacion(self.estado, self.ctx, CFG)))
        self.assertEqual(rm.publicadas(data, pub, emociones), {i: v['moods'] for i, v in pub['libros'].items()})
        cambiado = data['libros'][0]['id']
        data['libros'][0]['sinopsis_breve'] = 'Otra sinopsis que GPT no ha leído todavía.'
        self.assertNotIn(cambiado, rm.publicadas(data, pub, emociones))
        pub['meta']['habilitadas'] = ['reir']
        self.assertEqual({m for ms in rm.publicadas(data, pub, emociones).values() for m in ms}, {'reir'})
        self.assertEqual(rm.publicadas(data, None, emociones), {})
        self.assertEqual(rm.publicadas(data, {'meta': {}, 'libros': pub['libros']}, emociones), {})

    def test_la_web_nunca_ensena_miedo_fuera_de_adultos(self):
        data = catalogo()
        cats = rm.categorias_por_libro(data)
        xj = next(b for b in data['libros'] if b['id'] == 'xj')
        pub = {'meta': {'prompt': 'p', 'reglas_v': 'r', 'habilitadas': ['miedo']},
               'libros': {'xj': {'moods': ['miedo'], 'h': rm.huella_con(xj, cats['xj'], 'p', 'r')}}}
        self.assertEqual(rm.publicadas(data, pub, CFG['emociones']), {})

    def test_sin_lecturas_no_publica_nada(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'out.json'
            mv.escribir_publicacion(p, mv.publicacion({}, self.ctx, CFG))
            self.assertEqual(json.loads(p.read_text(encoding='utf-8'))['libros'], {})


class Config(unittest.TestCase):
    def test_taxonomia_y_reglas_de_lista_blanca(self):
        self.assertEqual(TAGS, {'reir', 'emocionarte', 'miedo', 'pensar', 'reconfortar', 'enamorarte', 'tension'})
        cats = {c for r in CFG['reglas'] for c in r['categorias']}
        self.assertEqual(cats, {'humor', 'terror', 'romance', 'misterio-y-thriller'})
        miedo = next(r for r in CFG['reglas'] if r['emocion'] == 'miedo')
        self.assertEqual(miedo['publicos'], ['a'])
        self.assertTrue(all(r['emocion'] in TAGS for r in CFG['reglas']))


if __name__ == '__main__':
    unittest.main()
