"""Relevo de los carriles de textos (reading-texts.py, 26/12): el carril que espera a la IA no tiene el catálogo.

Un proceso aparte (`preparar`) carga el catálogo, deja en disco la cabeza de la cola y sus payloads y sale. El carril
debe sacar los mismos libros, en el mismo orden y con el mismo source_hash que con el catálogo en memoria; seguir si el
preparador muere a medias; pedir otro relevo cuando main trae otro catálogo, y no cargar nunca dos catálogos a la vez.
"""
import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_texts_relevo', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

AUTORES = ['Ana Ruiz', 'Luis Gil', 'Ana Ruiz', 'Marta Paz', 'Luis Gil', 'Nora Vidal', 'Ana Ruiz', 'Pedro Sanz']


def libro(i, fecha='2020-01-01'):
    return {'id': f'isbn-{i:03d}', 'titulo': f'Título {i}', 'autores': [AUTORES[i % len(AUTORES)] + (f' {i // 16}' if i >= 16 else '')],
            'fecha_publicacion': fecha, 'sinopsis_breve': f'Sinopsis propia del libro {i}.', 'estado': 'publicado'}


def payload_falso(data, b, con_afines=True):
    return {'id': b['id'], 'familia': 'narrativa',
            'modulos_permitidos': [{'modulo': 'para_quien', 'titulo': 'Para quién', 'necesidad': 'n'}],
            'evidencias': {'titulo': b['titulo'], 'autores': b['autores'], 'sinopsis_editorial': b['sinopsis_breve'],
                           'afines_catalogo': [f'afín de {b["id"]} en {data["nombre"]}']},
            'clasificacion_actual': {'generos': [], 'publico': 'adultos'}, 'afines_ids': {},
            'legado': {'modulos': [], 'evidencias': {}, 'textos_afines': {}}}


class Relevo(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.libros = [libro(i, '2099-01-01' if i % 7 == 0 else '2020-01-01') for i in range(40)]
        self.data = {'nombre': 'A', 'libros': self.libros}
        self.seen = 'catalogo-A'
        self.cargas = 0

        def pendientes(data, out=None, state=None, only=None):
            # Orden de prioridad de pending(): el que dé, el relevo tiene que conservarlo. Un texto guardado completo sale.
            return [b for b in data['libros'] if not (Path(out) / (b['id'] + '.json')).exists()
                    and (only is None or b['id'] in only)]

        def catalogo(de_main):
            self.cargas += 1
            return self.data, self.seen
        for nombre, valor in (('pending', pendientes), ('payload', payload_falso), ('catalogo_inicial', catalogo),
                              ('worn_section', lambda **k: ''), ('cabe_en_el_chat', lambda ps, state, tope: ps)):
            p = mock.patch.object(rt, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(rt.catalogue, 'index_categories', lambda data: None)
        p.start()
        self.addCleanup(p.stop)

    def lotes(self, nombre, agrupar=True, batch=3, relevo=True):
        out = self.dir / nombre
        out.mkdir(exist_ok=True)
        args = SimpleNamespace(batch=batch, max_books=10 ** 6, refresh_data=True, send=None, agrupar_autor=agrupar,
                               intercalar=0, autores_si_vacio=False)
        lotes = rt.Lotes(args, out, {}, self.dir / f'{nombre}-estado.json', 'ia', 'ia:1', time.time() + 600)
        if relevo:
            lotes.relevo = rt.Relevo(out, rt.codigo_relevo())
        else:
            lotes.data, lotes.seen = self.data, self.seen
        return lotes

    def preparar(self, out, **kw):
        kw.setdefault('fichas', 0)
        return rt.preparar_relevo(out, rt.codigo_relevo(), True, **kw)

    @staticmethod
    def recorrer(lotes, n):
        vistos = []
        for _ in range(n):
            lote = lotes.tomar()
            if lote is None:
                break
            lotes.books, lotes.payloads, lotes._renovar = lote
            vistos.append([(p['id'], rt.source_hash(p), json.dumps(p, sort_keys=True)) for p in lotes.payloads])
            lotes.guardar([])  # rechazados («sin respuesta»): salen de la cola como en el bucle
        return vistos

    def test_mismos_libros_orden_y_hash_que_con_el_catalogo_en_memoria(self):
        for agrupar in (True, False):
            with self.subTest(agrupar=agrupar):
                clasico = self.recorrer(self.lotes(f'clasico-{agrupar}', agrupar, relevo=False), 12)
                lotes = self.lotes(f'relevo-{agrupar}', agrupar)
                self.preparar(lotes.out)
                self.assertEqual(self.recorrer(lotes, 12), clasico)
                self.assertGreaterEqual(sum(map(len, clasico)), 30)
                self.assertIsNone(lotes.data, 'el carril con relevo no tiene el catálogo')

    def test_la_cabeza_lleva_todos_los_libros_de_sus_autores_y_pide_relevo_antes_de_vaciarse(self):
        lotes = self.lotes('cabeza')
        self.preparar(lotes.out, horizonte=4)
        lotes.relevo.mirar()
        ids = [e['id'] for e in lotes.relevo.cola]
        autores = {tuple(b['autores']) for b in self.libros[:4]}
        self.assertEqual(ids, [b['id'] for b in self.libros if tuple(b['autores']) in autores])
        self.assertLess(len(ids), len(self.libros))
        with mock.patch.object(rt, 'lanzar_preparador') as lanzar, mock.patch.object(rt, 'RELEVO_MINIMO', 100):
            lotes.tomar()
        lanzar.assert_called_once()

    def test_lo_que_otro_carril_guarda_despues_del_relevo_no_se_repite(self):
        lotes = self.lotes('guardado')
        self.preparar(lotes.out)
        primero = self.libros[0]
        p = payload_falso(self.data, primero)
        rt.write_json(lotes.out / (primero['id'] + '.json'), {'id': primero['id'], 'bloques': [], 'descartados': [],
                                                             'version': rt.VERSION, 'encargo': rt.ENCARGO,
                                                             'fuente_hash': rt.source_hash(p)})
        books, payloads, renovar = lotes.tomar()
        lotes.liberar_lote(books, renovar)
        self.assertNotIn(primero['id'], [x['id'] for x in payloads])
        self.assertNotIn(primero['id'], [b['id'] for b in lotes.cola])

    def completa(self, out, libro):
        p = payload_falso(self.data, libro)
        rt.write_json(out / (libro['id'] + '.json'), {'id': libro['id'], 'bloques': [], 'descartados': [], 'version': rt.VERSION,
                                                    'encargo': rt.ENCARGO, 'fuente_hash': rt.source_hash(p)})

    def test_lo_escrito_mientras_se_prepara_no_entra_en_el_relevo(self):
        """26/12: el sello se leía al final y las fichas hechas en esos minutos quedaban en cabeza como pendientes."""
        lotes = self.lotes('durante')
        hechas, pending = self.libros[:5], rt.pending

        def escribe_luego(*args, **kwargs):
            cola = pending(*args, **kwargs)
            for libro in hechas:
                self.completa(lotes.out, libro)
            return cola
        with mock.patch.object(rt, 'pending', side_effect=escribe_luego):
            self.preparar(lotes.out)
        lotes.relevo.mirar()
        ids = {e['id'] for e in lotes.relevo.cola}
        self.assertTrue(ids)
        self.assertFalse(ids & {b['id'] for b in hechas})

    def test_una_cabeza_ya_hecha_no_deja_al_carril_sin_libros(self):
        lotes = self.lotes('cabeza')
        self.preparar(lotes.out)
        lotes.relevo.mirar()
        cola = lotes.relevo.cola
        por_id = {b['id']: b for b in self.libros}
        for e in cola[:-2]:  # hechas, pero con el sello de después: el relevo las da por pendientes sin cambios
            self.completa(lotes.out, por_id[e['id']])
            e['stamp'] = rt._sello(lotes.out / (e['id'] + '.json'))
        tomado = lotes.tomar()
        self.assertIsNotNone(tomado)
        books, payloads, renovar = tomado
        lotes.liberar_lote(books, renovar)
        self.assertLessEqual({p['id'] for p in payloads}, {e['id'] for e in cola[-2:]})

    def test_si_el_preparador_muere_a_medias_el_carril_sigue_con_el_relevo_que_tenia(self):
        lotes = self.lotes('muere')
        self.preparar(lotes.out)
        primero = lotes.tomar()
        lotes.liberar_lote(primero[0], primero[2])
        gen = lotes.relevo.gen
        llamadas = {'n': 0}

        def revienta(data, b, con_afines=True):
            llamadas['n'] += 1
            if llamadas['n'] > 5:
                raise MemoryError('sin memoria a medias')
            return payload_falso(data, b)
        self.data = {'nombre': 'B', 'libros': self.libros}
        with mock.patch.object(rt, 'payload', revienta), self.assertRaises(MemoryError):
            self.preparar(lotes.out)
        carpeta = lotes.out / rt.RELEVO_DIR
        self.assertFalse((carpeta / rt.RELEVO_LOCK).exists(), 'el cerrojo se suelta aunque falle')
        self.assertEqual(len(list(carpeta.glob('*-*.json'))), 1, 'ningún manifiesto a medias a la vista')
        self.assertEqual(len(list(carpeta.glob('*.jsonl.tmp'))), 1)
        books, payloads, renovar = lotes.tomar()
        lotes.liberar_lote(books, renovar)
        self.assertEqual(lotes.relevo.gen, gen)
        self.assertTrue(payloads)
        self.assertIn('en A', payloads[0]['evidencias']['afines_catalogo'][0])

        # Proceso matado (sin finally): el cerrojo queda sin latido. Mientras parece vivo nadie lanza otro; cuando
        # caduca, otro preparador lo toma y la poda se lleva el JSONL a medias.
        (carpeta / rt.RELEVO_LOCK).write_text('999999')
        with mock.patch.object(rt, 'lanzar_preparador') as lanzar:
            lotes.pedir_relevo()
            lanzar.assert_not_called()
            viejo = time.time() - rt.RELEVO_LOCK_STALE_S - 1
            os.utime(carpeta / rt.RELEVO_LOCK, (viejo, viejo))
            for f in carpeta.glob('*.jsonl.tmp'):
                os.utime(f, (viejo, viejo))
            lotes.pedir_relevo()
            lanzar.assert_called_once()
        self.assertEqual(self.preparar(lotes.out), 0)
        self.assertEqual(list(carpeta.glob('*.jsonl.tmp')), [])
        self.assertTrue(lotes.relevo.mirar())
        self.assertFalse((carpeta / rt.RELEVO_LOCK).exists())

    def test_un_preparador_fallido_no_para_el_carril_ni_se_relanza_en_bucle(self):
        lotes = self.lotes('fallido')
        self.preparar(lotes.out)
        lotes.tomar()
        fallido = mock.Mock(**{'poll.return_value': 1})
        with mock.patch.object(rt, 'lanzar_preparador', return_value=fallido) as lanzar:
            lotes.pedir_relevo()
            lotes.vigilar_relevo()
            self.assertIsNone(lotes._preparador)
            lotes.pedir_relevo()
            self.assertEqual(lanzar.call_count, 1, f'no antes de RELEVO_REINTENTO_S ({rt.RELEVO_REINTENTO_S} s)')
        lotes.soltar()
        lotes.cola = []
        self.assertIsNotNone(lotes.tomar())

    def test_si_main_cambia_el_catalogo_pide_otro_relevo_y_rehace_la_cola(self):
        lotes = self.lotes('main')
        self.preparar(lotes.out)
        books, _payloads, renovar = lotes.tomar()
        lotes.liberar_lote(books, renovar)
        with mock.patch.object(rt, 'catalogo_en_main', return_value=('commit', self.seen)), \
                mock.patch.object(rt, 'lanzar_preparador') as lanzar:
            lotes.refrescar()
        lanzar.assert_not_called()
        nuevo = libro(99, '2099-01-01')
        self.seen, self.data = 'catalogo-B', {'nombre': 'B', 'libros': [nuevo, *self.libros[1:]]}
        hijo = mock.Mock(**{'poll.return_value': 0})
        with mock.patch.object(rt, 'catalogo_en_main', return_value=('commit', 'catalogo-B')), \
                mock.patch.object(rt, 'lanzar_preparador', return_value=hijo) as lanzar:
            lotes.refrescar()
        lanzar.assert_called_once()
        self.preparar(lotes.out)  # lo que hace el hijo lanzado
        books, payloads, renovar = lotes.tomar()
        lotes.liberar_lote(books, renovar)
        self.assertEqual(lotes.cola_de, 'catalogo-B')
        # Los autores del lote anterior siguen primero (afinidad); detrás, el libro nuevo, el más urgente.
        self.assertIn(nuevo['id'], [p['id'] for p in payloads])
        self.assertNotIn(self.libros[0]['id'], [b['id'] for b in lotes.cola])
        self.assertTrue(all('en B' in p['evidencias']['afines_catalogo'][0] for p in payloads))

    def test_con_codigo_nuevo_en_disco_el_carril_acaba_su_turno(self):
        self.assertEqual(rt.preparar_relevo(self.dir / 'x', 'otro-codigo', True), rt.SALIDA_CODIGO_NUEVO)
        self.assertEqual(self.cargas, 0, 'sin cargar el catálogo')
        lotes = self.lotes('codigo')
        self.preparar(lotes.out)
        lotes.payloads = [{'id': 'a'}]
        with mock.patch.object(rt, 'lanzar_preparador', return_value=mock.Mock(**{'poll.return_value': rt.SALIDA_CODIGO_NUEVO})):
            lotes.pedir_relevo()
            lotes.vigilar_relevo()
        self.assertTrue(lotes.fin_turno)
        with mock.patch.object(lotes, 'guardar'):
            self.assertIsNone(lotes.siguiente([]))

    def test_tras_un_cambio_de_codigo_se_trabaja_con_el_relevo_anterior_mientras_llega_el_propio(self):
        lotes = self.lotes('prestado')
        self.preparar(lotes.out)
        lotes.relevo = rt.Relevo(lotes.out, 'codigo-nuevo')
        with mock.patch.object(rt, 'lanzar_preparador', return_value=mock.Mock(**{'poll.return_value': None})) as lanzar:
            self.assertEqual(len(lotes.tomar()[0]), 3)  # da libros en el acto, sin esperar
        self.assertEqual(lanzar.call_args.args[1], 'codigo-nuevo')  # y pide el suyo
        viejo = lotes.relevo.gen
        ruta = lotes.relevo.ruta.with_suffix('.json')
        propio = ruta.with_name(f'codigo-nuevo-{viejo + 1}.json')
        propio.write_text(json.dumps({**json.loads(ruta.read_text('utf-8')), 'codigo': 'codigo-nuevo', 'gen': viejo + 1}), encoding='utf-8')
        propio.with_suffix('.jsonl').write_bytes(ruta.with_suffix('.jsonl').read_bytes())
        self.assertTrue(lotes.relevo.mirar())
        self.assertFalse(lotes.relevo.prestado())

    def test_una_descarga_lenta_no_devuelve_un_catalogo_antiguo(self):
        def git(*args, **k):
            if args[0] == 'fetch':
                raise rt.subprocess.TimeoutExpired('git', 300)
            return 'commit-x\n' if args[1] == 'origin/main' else 'arbol-x\n'
        with mock.patch.object(rt, 'git', git), mock.patch.object(rt, 'altas_en_camino', return_value=None):
            self.assertEqual(rt.catalogo_en_main(), ('commit-x', 'arbol-x'))

    def test_un_relevo_prestado_deja_paso_a_otro_prestado_mas_nuevo(self):
        out = self.dir / 'prestado-nuevo'
        self.preparar(out)
        relevo = rt.Relevo(out, 'codigo-nuevo')
        self.assertTrue(relevo.mirar())
        viejo = relevo.gen
        self.preparar(out)
        self.assertTrue(relevo.mirar())
        self.assertGreater(relevo.gen, viejo)
        self.assertTrue(relevo.prestado())

    def test_nadie_borra_ni_quita_el_cerrojo_de_otro_preparador_vivo(self):
        lock = self.dir / rt.RELEVO_LOCK
        lock.write_text('123')
        rt._soltar_cerrojo_relevo(lock)
        self.assertTrue(lock.exists())
        os.utime(lock, (1, 1))
        with mock.patch.object(rt, '_es_preparador', return_value=True):
            self.assertTrue(rt.relevo_ocupado(self.dir))
        with mock.patch.object(rt, '_es_preparador', return_value=False):
            self.assertFalse(rt.relevo_ocupado(self.dir))
        lock.write_text(str(os.getpid()))
        rt._soltar_cerrojo_relevo(lock)
        self.assertFalse(lock.exists())

    def test_retocar_el_carril_no_rehace_los_payloads(self):
        codigo = (ROOT / 'scripts/reading-texts.py').read_bytes()
        huella = rt.codigo_de_payload(codigo)
        for propio in (b'payload', b'_pending_rows', b'saved_summary', b'_affine_positions', b'validate_block'):
            self.assertIn(b"name='" + propio + b"'", huella)
        for ajeno in (b'def esperar(', b'class Relevo', b'class Lotes', b'def loop(', b'def compare_classification('):
            self.assertIn(ajeno, codigo)
            self.assertNotIn(b"name='" + ajeno.split()[1].rstrip(b'(') + b"'", huella)

    def test_solo_rehace_la_cola_el_codigo_que_decide_un_texto(self):
        codigo = (ROOT / 'scripts/reading-texts.py').read_bytes()
        huella = rt.codigo_de_payload(codigo)
        self.assertIn(huella, rt.CODIGO_AL_ARRANCAR)
        self.assertEqual(huella, rt.codigo_de_payload(codigo + b'\n\nFICHA_NUEVA = 1\n'))
        self.assertNotEqual(huella, rt.codigo_de_payload(codigo.replace(b'def validate_block(', b'def validate_block(otro, ', 1)))

    def test_sin_libros_prueba_todas_las_clases_de_ficha_antes_de_esperar(self):
        vistas = []

        def intercalada(args, out, datos=None):
            rt._INTERCALADAS['n'] += 1
            vistas.append(rt.tipo_de_turno(rt._INTERCALADAS['n']))
        with mock.patch.dict(rt._INTERCALADAS, n=1), mock.patch.object(rt, 'ficha_intercalada', intercalada):
            self.assertIsNone(rt.autor_si_vacio(SimpleNamespace(autores_si_vacio=True), self.dir))
        self.assertEqual(set(vistas), set(rt.FICHAS))

    def test_un_relevo_de_otro_codigo_y_viejo_no_se_presta(self):
        out = self.dir / 'viejo'
        self.preparar(out)
        with mock.patch.object(rt, 'RELEVO_PRESTADO_S', -60):
            relevo = rt.Relevo(out, 'codigo-nuevo')
            self.assertFalse(relevo.mirar())
            self.assertIsNone(relevo.actual)

    def test_un_solo_preparador_a_la_vez(self):
        out = self.dir / 'uno'
        (out / rt.RELEVO_DIR).mkdir(parents=True)
        (out / rt.RELEVO_DIR / rt.RELEVO_LOCK).write_text('123')
        self.assertEqual(self.preparar(out), 0)
        self.assertEqual(self.cargas, 0, 'con otro preparador vivo no se carga un segundo catálogo')
        lotes = self.lotes('uno')
        with mock.patch.object(rt, 'lanzar_preparador') as lanzar:
            lotes.pedir_relevo()
        lanzar.assert_not_called()

    def test_el_preparador_escribe_en_el_registro_del_carril(self):
        """En Windows, un hijo sin descriptores explícitos perdía la salida si el carril escribe a fichero (26/12)."""
        with tempfile.TemporaryFile() as log, mock.patch.object(rt.subprocess, 'Popen') as popen, \
                mock.patch.object(rt.sys, 'stdout', open(log.fileno(), 'w', closefd=False)), \
                mock.patch.object(rt.sys, 'stderr', open(log.fileno(), 'w', closefd=False)):
            rt.lanzar_preparador(self.dir, 'codigo', True)
        cmd, kw = popen.call_args.args[0], popen.call_args.kwargs
        self.assertEqual(cmd[-5:], ['--out', str(self.dir), '--codigo', 'codigo', '--refresh-data'])
        self.assertIn('preparar', cmd)
        self.assertIsInstance(kw['stdout'], int)
        self.assertIsInstance(kw['stderr'], int)

    def test_el_carril_no_carga_el_catalogo_al_arrancar(self):
        with mock.patch.object(rt, 'cargar_catalogo', side_effect=AssertionError('catálogo cargado en el carril')), \
                mock.patch.object(rt, 'loop', return_value=None) as loop:
            self.assertEqual(rt.main(['run', '--proveedor=copilot-web', '--port=9999', '--refresh-data']), 0)
        loop.assert_called_once()

    def test_ficha_intercalada_sale_del_relevo_y_nunca_carga_el_catalogo(self):
        lotes = self.lotes('fichas')
        candidatas = [{'slug': f'autor-{i}'} for i in range(3)]
        modulo = mock.Mock(**{'candidatas.return_value': candidatas, 'una_ficha.return_value': True})
        modulo.tomar_candidata.side_effect = lambda p, carpeta, momento: p['slug'] != 'autor-0'  # la 0 la tiene otra IA
        with mock.patch.object(rt, 'modulo_intercalado', return_value=(modulo, self.dir / 'fichas-base')):
            self.preparar(lotes.out, fichas=3)
        lotes.relevo.mirar()
        with mock.patch.dict(rt._AUTORES, dict.fromkeys(rt.FICHAS.values(), modulo)), \
                mock.patch.dict(rt._INTERCALADAS, {'n': 0}), mock.patch.dict(rt._PREPARADAS, clear=True):
            self.assertTrue(rt.ficha_intercalada(SimpleNamespace(send=None), lotes.out, lotes.fuente_fichas))
        kw = modulo.una_ficha.call_args.kwargs
        self.assertEqual(kw['preparada'], {'slug': 'autor-1'})
        self.assertIsNone(kw['datos'])

    def test_las_fichas_libres_del_relevo_anterior_se_reutilizan_con_el_mismo_catalogo(self):
        """Calcular las candidatas son ~5 de los ~6 min del preparador (medido el 26/12)."""
        out = self.dir / 'reuso'
        libres = {'autor-0', 'autor-1'}
        modulo = mock.Mock(**{'candidatas.return_value': [{'slug': f'autor-{i}'} for i in range(3)]})
        modulo.libre.side_effect = lambda p, carpeta, momento: p['slug'] in libres
        with mock.patch.object(rt, 'modulo_intercalado', return_value=(modulo, self.dir / 'fichas-base')):
            self.preparar(out, fichas=3)
            self.preparar(out, fichas=3)
            self.assertEqual(modulo.candidatas.call_count, len(rt.FICHAS), 'una por tipo: el segundo relevo reutiliza las libres')
            relevo = rt.Relevo(out, rt.codigo_relevo())
            relevo.mirar()
            self.assertEqual([relevo.payload(c)['slug'] for c in relevo.actual['fichas']['autor']], ['autor-0', 'autor-1'])
            libres.clear()  # todas tomadas: se calculan de nuevo
            self.preparar(out, fichas=3)
            self.assertEqual(modulo.candidatas.call_count, 2 * len(rt.FICHAS))
            libres.update({'autor-0', 'autor-1', 'autor-2'})
            self.seen = 'catalogo-B'  # catálogo nuevo: también de nuevo, aunque sigan libres
            self.preparar(out, fichas=3)
            self.assertEqual(modulo.candidatas.call_count, 3 * len(rt.FICHAS))


if __name__ == '__main__':
    unittest.main()
