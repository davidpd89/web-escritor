"""Contrato D4, tarea 2 (23/12/2026): retirada de los bloques «suppress» en el grupo de tratamiento.

Ninguna ficha del grupo tratamiento de la fase vigente (seo_grupos) pinta un bloque que reading_evidence.clasificar da
por suppress, ni en la ficha (que indexa Pagefind), ni en la metadescripción (y la descripción del WebPage en el
JSON-LD), ni en la tarjeta, ni en llms.txt. El control no cambia, los datos de data/reading-texts no se tocan y lo que
se retira no deja cabeceras vacías. Fichas y textos sintéticos: ningún libro fijo del catálogo.
"""
import contextlib
import importlib.util
import inspect
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_reading_catalogue_d4', ROOT / 'scripts' / 'build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
seo = builder.seo_grupos
ev = builder.reading_evidence

TABLAS = ('OWN_TEXTS', 'RETIRADOS', 'AUTHOR_TEXTS', 'PUBLISHER_TEXTS', 'SAGA_TEXTS')


def ids_del_grupo(grupo, n, desde=0):
    """Ids sintéticos (fichas sueltas, sin obra) que caen en `grupo` en la fase vigente."""
    out, i = [], desde
    while len(out) < n:
        bid = f'isbn-97800{i:08d}'
        if seo.grupo_libro(bid, {}) == grupo:
            out.append(bid)
        i += 1
    return out


def ficha(bid, titulo, sinopsis=None):
    b = {'id': bid, 'isbn13': bid.removeprefix('isbn-'), 'estado': 'publicado', 'titulo': titulo,
         'autores': ['Autora de prueba'], 'formato_edicion': 'tapa-blanda', 'numero_paginas': 240,
         'edicion': 'Editorial de prueba · 2026',
         'descripcion_breve': f'{titulo}, de Autora de prueba. Edición en castellano, en tapa blanda. Consta de 240 páginas.'}
    if sinopsis:
        b.update(sinopsis_tipo='extracto_editorial', sinopsis_completa=sinopsis)
    return b


def bloque(modulo, texto, *evidencias):
    return {'modulo': modulo, 'texto': texto, 'evidencias': list(evidencias)}


SINOPSIS = ('Dos hermanas pasan el último verano en un pueblo del Bierzo mientras cierran la casa familiar y '
            'descubren las cartas que su madre nunca envió.')
# Solo título y formato: suppress (el primero es uno de los ejemplos reales del informe D4).
INFIERE = bloque('para_quien', 'El título identifica esta novela como una historia de verano para lectores pacientes.',
                 'titulo', 'formato_edicion')
FORMATO = bloque('que_formato_elegir', 'La tapa blanda pesa poco y acompaña bien en los viajes largos de vacaciones.',
                 'formato_edicion', 'numero_paginas')
# Con evidencia: keep (cita la sinopsis real) y deterministic (dato verificado), que se quedan.
CON_SINOPSIS = bloque('para_quien', 'Para quien busque una novela de hermanas, duelo y cartas sin enviar en un pueblo del Bierzo.',
                      'sinopsis_editorial')
EDAD = bloque('edad_y_sensibilidad', 'La editorial la recomienda a partir de dieciséis años por el tratamiento del duelo.',
              'edad_recomendada')


class ModulosConEvidenciaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guardadas = {n: dict(getattr(builder, n)) for n in TABLAS}
        tratadas = ids_del_grupo('tratamiento', 3)
        control = ids_del_grupo('control', 2)
        cls.mixta, cls.vacia, cls.edicion = tratadas
        cls.control, cls.suelta = control
        # Una edición cuyo hash propio cae en control, pero cuya obra cae en tratamiento: manda la obra.
        cls.obra = next(f'obra-{i}' for i in range(10_000) if seo.grupo(f'obra-{i}') == 'tratamiento')
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        (root / 'data' / 'reading-texts').mkdir(parents=True)
        (root / 'data' / 'reading-works.json').write_text(json.dumps(
            {'obras': {}, 'ediciones': {cls.edicion: cls.obra, cls.suelta: cls.obra}}), encoding='utf-8')
        cls.textos = {
            cls.mixta: [CON_SINOPSIS, FORMATO, EDAD],
            cls.vacia: [INFIERE, FORMATO],
            cls.edicion: [INFIERE, EDAD],
            cls.suelta: [INFIERE, EDAD],
            cls.control: [INFIERE, FORMATO],
        }
        for bid, bloques in cls.textos.items():
            (root / 'data' / 'reading-texts' / f'{bid}.json').write_text(
                json.dumps({'id': bid, 'bloques': bloques}, ensure_ascii=False), encoding='utf-8')
        cls.root = root
        cls.data = {'libros': [ficha(cls.mixta, 'Las cartas del Bierzo', SINOPSIS), ficha(cls.vacia, 'Verano largo'),
                               ficha(cls.edicion, 'Casa cerrada'), ficha(cls.suelta, 'Casa cerrada (bolsillo)'),
                               ficha(cls.control, 'Verano corto')]}
        cls.fichas = {b['id']: b for b in cls.data['libros']}
        builder.OWN_TEXTS.clear()
        builder.OWN_TEXTS.update(builder.load_own_texts(root))
        cls.antes = {b['id']: cls.canales(b) for b in cls.data['libros']}  # sin retirar nada
        cls.copia_datos = {p.name: p.read_bytes() for p in (root / 'data' / 'reading-texts').iterdir()}
        with contextlib.redirect_stderr(io.StringIO()) as cls.aviso:
            builder.load_texts(root, cls.data)
        cls.despues = {b['id']: cls.canales(b) for b in cls.data['libros']}

    @classmethod
    def canales(cls, b):
        return {'ficha': builder.own_text_section(b, cls.data), 'meta': builder.own_meta_description(b, cls.data),
                'tarjeta': builder.card_text(b), 'llms': builder.own_summary(b)}

    @classmethod
    def tearDownClass(cls):
        for n, valor in cls.guardadas.items():
            getattr(builder, n).clear()
            getattr(builder, n).update(valor)
        cls.tmp.cleanup()

    def test_ningun_suppress_del_tratamiento_llega_a_la_pagina(self):
        tratadas = [bid for bid in self.textos if seo.grupo_libro(bid, seo.ediciones_de_obra(self.root)) == 'tratamiento']
        self.assertEqual(sorted(tratadas), sorted([self.mixta, self.vacia, self.edicion, self.suelta]))
        for bid in tratadas:
            pintado = ' '.join(v or '' for v in self.despues[bid].values())
            for x in self.textos[bid]:
                estado, _ = ev.clasificar(x, self.fichas[bid])
                titulo = builder.MODULE_TITLES[x['modulo']]
                if estado == 'suppress':
                    self.assertNotIn(x['texto'], pintado, (bid, x['modulo']))
                    self.assertNotIn(titulo, pintado, (bid, x['modulo']))
                    self.assertNotIn(titulo.lower(), pintado, (bid, x['modulo']))
                else:
                    self.assertIn(x['texto'], self.despues[bid]['ficha'], (bid, x['modulo']))

    def test_los_bloques_con_evidencia_se_quedan(self):
        f = self.despues[self.mixta]
        self.assertIn('<summary>¿Para quién es', f['ficha'])
        self.assertIn('<summary>¿Qué contenido tiene y para qué edad?', f['ficha'])
        self.assertIn('para quién es y edad recomendada y contenido', f['meta'])
        self.assertEqual(f['llms'], CON_SINOPSIS['texto'])

    def test_sin_bloques_no_quedan_huecos_ni_cabeceras_vacias(self):
        f = self.despues[self.vacia]
        self.assertEqual(f['ficha'], '')  # ni «Antes de elegir este libro» ni «Sinopsis de la editorial» suelta
        self.assertIsNone(f['meta'])  # meta de ficha sin textos propios (book_meta_description)
        self.assertEqual(f['llms'], '')
        self.assertEqual(f['tarjeta'], ' '.join(builder.synopsis_paragraphs(self.fichas[self.vacia])))
        self.assertNotIn(self.vacia, builder.OWN_TEXTS)
        self.assertIn(self.vacia, builder.RETIRADOS)  # y fuera del piloto de datos por ISBN
        for bid, f in self.despues.items():
            if f['ficha']:
                self.assertRegex(f['ficha'], r'^<div class="catalogue-own-text"><details class="catalogue-details"><summary>')
                rotulo = ('Sinopsis de la editorial' if builder.has_real_synopsis(self.fichas[bid])
                          else 'Descripción de la edición')  # t22: sin sinopsis no se promete una
                self.assertTrue(f['ficha'].endswith('</details></div>'))
                self.assertIn(f'<h2 class="catalogue-synopsis-heading sr-only">{rotulo}</h2>', builder.synopsis_section(self.fichas[bid]))
                self.assertNotIn('<summary></summary>', f['ficha'])
                self.assertNotRegex(f['ficha'], r'</summary>(?!<p>)')
            if f['meta']:
                self.assertNotIn('Antes de elegirlo: .', f['meta'])

    def test_todas_las_ediciones_de_una_obra_juntas(self):
        self.assertEqual(seo.grupo_libro(self.suelta, {}), 'control')
        for bid in (self.edicion, self.suelta):
            self.assertEqual(self.despues[bid]['ficha'], self.despues[self.edicion]['ficha'])
            self.assertNotIn(INFIERE['texto'], self.despues[bid]['ficha'])
            self.assertIn(EDAD['texto'], self.despues[bid]['ficha'])

    def test_el_control_no_cambia(self):
        self.assertEqual(self.despues[self.control], self.antes[self.control])
        self.assertIn(INFIERE['texto'], self.despues[self.control]['ficha'])
        self.assertNotIn(self.control, builder.RETIRADOS)

    def test_no_se_borran_datos(self):
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / 'data' / 'reading-texts').iterdir()}, self.copia_datos)
        self.assertEqual(set(builder.load_own_texts(self.root)), set(self.textos))

    def test_fase_cero_no_retira_nada(self):
        textos = builder.load_own_texts(self.root)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(builder.retirar_sin_evidencia(textos, self.data, self.root, fase=0), {})
        self.assertEqual(textos, builder.load_own_texts(self.root))

    def test_la_build_aplica_el_filtro_con_el_catalogo(self):
        self.assertIn('[D4 fase', self.aviso.getvalue())
        # La mixta solo tenía FORMATO como suppress, y ese ya no llega a la build en ninguna ficha (MODULOS_FUERA).
        self.assertEqual(set(builder.RETIRADOS), {self.vacia, self.edicion, self.suelta})
        # render_outputs carga los textos con el catálogo (si no, la build real no retiraría nada).
        # Desde el 26/12 (#3151) lo hace preparar_estado, que comparten la build entera y la de trozos.
        self.assertIn('preparar_estado(root, data, books)', inspect.getsource(builder.render_outputs))
        self.assertIn('load_texts(root, data)', inspect.getsource(builder.preparar_estado))


if __name__ == '__main__':
    unittest.main()
