"""El marcado limpiable y los descartes ya reparados no consumen lotes indefinidamente."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('rt_reencolado', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


class ReencoladoTest(unittest.TestCase):
    def setUp(self):
        self.payload = {'id': 'libro', 'familia': 'residual', 'afines_ids': {},
                        'modulos_permitidos': [{'modulo': 'para_quien'}],
                        'evidencias': {'titulo': 'Libro', 'autores': [], 'categorias': ['adultos'],
                                       'sinopsis_editorial': 'Un relato sobre un viaje y sus consecuencias.'}}
        self.block = {'modulo': 'para_quien', 'evidencias': ['categorias', 'sinopsis_editorial'],
                      'texto': 'Para lectores adultos que buscan una historia sobre decisiones personales. El viaje avanza hacia sus consecuencias, así que encaja con quien prefiere tramas de causa y efecto (no solo en Kindle).'}

    def record(self, block, errors):
        return {'id': 'libro', 'bloques': [block], 'version': rt.VERSION, 'encargo': rt.ENCARGO,
                'fuente_hash': rt.source_hash(self.payload), 'descartados': errors}

    def pending(self, out):
        book = {'id': 'libro', 'estado': 'publicado', 'fecha_publicacion': '', 'sinopsis_breve': 'Una historia.'}
        with mock.patch.object(rt, 'published', return_value=[book]), \
             mock.patch.object(rt, 'payload', return_value=self.payload), \
             mock.patch.object(rt.catalogue, 'index_categories'), \
             mock.patch.object(rt.catalogue, 'amazon_destination', return_value=None):
            return rt.pending({}, out=out)

    def test_marcado_seguro_no_reencola_pero_irreparable_si(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            dirty = {**self.block, 'texto': self.block['texto'].replace('Kindle', '【entity-Kindle¦canonical_name=Kindle】')}
            rt.write_json(out / 'libro.json', self.record(dirty, []))
            self.assertEqual(self.pending(out), [])
            dirty['texto'] += ' Ver afines_catalogo.'
            rt.write_json(out / 'libro.json', self.record(dirty, []))
            self.assertEqual(len(self.pending(out)), 1)

    def test_reparacion_sin_mas_bloques_borra_descartes_y_sale_de_cola(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rt.write_json(out / 'libro.json', self.record(self.block, ['para_quien: repite otro bloque']))
            self.assertEqual(len(self.pending(out)), 1)
            rows = [{'id': 'libro', 'bloques': [self.block]}]
            self.assertEqual(rt.save_results([self.payload], rows, {}, out=out), (1, 0))
            self.assertEqual(rt.read_json(out / 'libro.json')['descartados'], [])
            self.assertEqual(self.pending(out), [])
            self.assertEqual(rt.save_results([self.payload], rows, {}, out=out), (0, 1))


    def test_el_encargo_anterior_se_rehace_y_solo_lo_sustituye_una_ficha_completa(self):
        """26/12: 17.971 fichas al día en datos se habrían quedado para siempre con el encargo antiguo."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            vieja = {**self.record(self.block, []), 'encargo': None}
            rt.write_json(out / 'libro.json', vieja)
            self.assertEqual(len(self.pending(out)), 1)
            self.assertEqual(rt.save_results([self.payload], [], {}, out=out), (0, 1))  # sin respuesta: queda la de antes
            self.assertEqual(rt.read_json(out / 'libro.json'), vieja)
            rows = [{'id': 'libro', 'bloques': [self.block]}]
            self.assertEqual(rt.save_results([self.payload], rows, {}, out=out), (1, 0))
            self.assertEqual(rt.read_json(out / 'libro.json')['encargo'], rt.ENCARGO)
            self.assertEqual(self.pending(out), [])

    def test_lo_guardado_en_telegrama_se_queda_hasta_que_llega_uno_bueno(self):
        """26/12 (David): ~7.300 fichas de Meta sin artículos; se rehacen al final de la cola, sin retirarlas antes."""
        mala = {**self.block, 'texto': 'Para lectores adultos interesados en viajes, decisiones personales, consecuencias familiares, tramas causales, ritmo pausado, conflictos íntimos, paisajes lejanos y personajes maduros enfrentados a cambios vitales profundos.'}
        self.assertTrue(rt.telegrama(mala['texto'], rt.TELEGRAMA_BLOQUE))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rt.write_json(out / 'libro.json', self.record(mala, []))
            cola = self.pending(out)
            self.assertEqual([b.get('solo_encargo') for b in cola], [True])
            self.assertEqual(rt.save_results([self.payload], [{'id': 'libro', 'bloques': [mala]}], {}, out=out), (0, 1))
            self.assertEqual(rt.read_json(out / 'libro.json')['bloques'], [mala])
            self.assertEqual(rt.save_results([self.payload], [{'id': 'libro', 'bloques': [self.block]}], {}, out=out), (1, 0))
            self.assertEqual(rt.read_json(out / 'libro.json')['bloques'][0]['texto'], self.block['texto'])
            self.assertEqual(self.pending(out), [])

    def test_el_validador_no_deja_entrar_telegrama_pero_no_borra_lo_guardado(self):
        mala = 'Republicanismo transmoderno busca política emancipadora entre conquistas decoloniales y filosofía europea para sostener universalismo crítico frente a nacionalismos excluyentes, populismos autoritarios y liberalismo globalizador.'
        buena = 'El republicanismo que defiende el autor busca una política emancipadora entre las conquistas decoloniales y la filosofía europea.'
        self.assertTrue(rt.telegrama(mala, rt.TELEGRAMA_BLOQUE))
        self.assertFalse(rt.telegrama(buena, rt.TELEGRAMA_BLOQUE))
        self.assertFalse(rt.telegrama('Novela negra nórdica con giros psicológicos.', rt.TELEGRAMA_BLOQUE))  # corta: no se juzga
        bloque = {**self.block, 'texto': mala}
        self.assertTrue([e for e in rt.validate_block(self.payload, bloque) if e.startswith('telegrama')])
        self.assertFalse([e for e in rt.validate_block(self.payload, bloque, legado=True) if e.startswith('telegrama')])

    def test_el_encargo_anterior_va_detras_de_lo_que_no_tiene_ficha(self):
        hoy = rt.datetime.now(rt.ZoneInfo('Europe/Madrid')).date().isoformat()
        books = [{'id': i, 'estado': 'publicado', 'fecha_publicacion': f, 'sinopsis_breve': s}
                 for i, f, s in (('viejo_encargo', hoy, 'Una historia.'), ('sin_ficha', '1990-01-01', 'Una historia.'))]
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(rt, 'published', return_value=books), \
             mock.patch.object(rt, 'payload', side_effect=lambda d, b, **k: {**self.payload, 'id': b['id']}), \
             mock.patch.object(rt.catalogue, 'index_categories'), \
             mock.patch.object(rt.catalogue, 'amazon_destination', return_value=None):
            h = rt.source_hash({**self.payload, 'id': 'viejo_encargo'})
            rt.write_json(Path(tmp) / 'viejo_encargo.json',
                          {**self.record(self.block, []), 'id': 'viejo_encargo', 'encargo': None, 'fuente_hash': h})
            cola = rt.pending({}, out=Path(tmp))
            self.assertEqual([b['id'] for b in cola], ['sin_ficha', 'viejo_encargo'])
            for agrupar in (False, True):
                self.assertEqual([b['id'] for b in rt.next_batch(cola[::-1] if agrupar else cola, set(), 1, agrupar_autor=agrupar)],
                                 ['sin_ficha'])

    def test_cambiar_de_afines_no_reencola_ni_retira_el_bloque(self):
        """25/12: la lista de afines se recalcula con cada carga; el texto escrito con la anterior sigue siendo bueno."""
        afin = {'modulo': 'lecturas_afines', 'evidencias': ['afines_catalogo'],
                'texto': 'La isla de Marta, de Julia Ferrer, también parte de un viaje sin vuelta y suma 312 páginas. Aquí pesa más lo que se deja atrás.'}
        def con(titulo, autor):
            return {**self.payload, 'afines_ids': {titulo: 'x'}, 'modulos_permitidos': [{'modulo': 'para_quien'}, {'modulo': 'lecturas_afines'}],
                    'evidencias': {**self.payload['evidencias'], 'afines_catalogo': [f'«{titulo}», de {autor}: 312 páginas']}}
        antes, hoy = con('La isla de Marta', 'Julia Ferrer'), con('El puerto vacío', 'Andrés Solana')
        self.assertEqual(rt.validate_block(antes, afin), [])
        self.assertTrue(rt.validate_block(hoy, afin))  # al entrar se exige nombrar un afín de los que se le dieron
        self.assertEqual(rt.valid_blocks(hoy, [afin]), [afin])
        self.payload = hoy
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rt.write_json(out / 'libro.json', {**self.record(self.block, []), 'bloques': [self.block, afin]})
            self.assertEqual(self.pending(out), [])


    def test_la_clave_de_la_cache_es_la_del_codigo_que_corre(self):
        """25/12: cambiar los ficheros con un turno en marcha no puede darle la clave del código nuevo."""
        clave = rt.pending_key({'libros': []})
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(rt, 'ROOT', Path(tmp)):
            self.assertEqual(rt.pending_key({'libros': []}), clave)
        with mock.patch.object(rt, 'CODIGO_AL_ARRANCAR', [b'otro']):
            self.assertNotEqual(rt.pending_key({'libros': []}), clave)


    def test_para_quien_admite_cualquier_oficio_y_no_la_trama(self):
        """25/12: la regla rechazaba «Para abogados que defienden patentes» y daba por malos los textos más concretos."""
        for bien in ('Para abogados y asesores que defienden patentes en España, esta monografía ordena todas las vías.',
                     'Dibujantes que trabajan la figura humana encontrarán aquí ese método con una sola modelo.',
                     'Alumnado del CFGM de Peluquería tiene aquí el módulo de cosmética ordenado por usos.',
                     'Conviene a juristas que litigan sobre patentes.', 'Se recomienda a abogados especializados en patentes.',
                     'Reúne a holmesianos y especialistas en Conan Doyle.', 'Plantea otra pregunta a comités de dirección.',
                     # 26/12: devueltos por la regla en una noche, 60 de 234 textos distintos.
                     'Juristas de derecho internacional tienen aquí 518 páginas.', 'Mujeres en menopausia preocupadas por hueso y músculo.',
                     'Obra de consulta para abogados, técnicos y responsables de cumplimiento ambiental.',
                     'A partir de 6 años, abre Detectives del recreo con misterio y portales en el patio.',
                     'Memento Cierre Fiscal está destinado a asesores fiscales.'):
            self.assertTrue(rt.NOMBRA_LECTOR.search(bien), bien)
        for trama in ('De 9 a 12 años, Laura Moreno pasa de fan a protagonista.', 'Para salvar a su hermana, Marta cruza el bosque.',
                      'Para Laura, volver al pueblo es una derrota.', 'Para vengarse de Drago, Ana entra en palacio.',
                      'Una casa vacía guarda el secreto de tres generaciones.', 'Desde los 12 años, Grid pasa de novato a heredero.',
                      'Dos médicos y un abogado encubren un crimen.'):
            self.assertIsNone(rt.NOMBRA_LECTOR.search(trama), trama)


if __name__ == '__main__':
    unittest.main()
