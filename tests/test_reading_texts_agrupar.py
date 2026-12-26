"""Agrupación optativa de lotes; sin red, catálogo real ni navegador."""
import importlib.util
import os
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_texts_agrupar', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


def libro(i, autor=None, **extra):
    return {'id': str(i), 'autores': [autor] if autor else [], **extra}


class AgruparTest(unittest.TestCase):
    def test_autor_completo_y_relleno_del_siguiente(self):
        cola = [libro(i, 'A' if i % 2 == 0 else 'B') for i in range(40)]
        first = rt.next_batch(cola, set(), 20, agrupar_autor=True)
        self.assertEqual([b['id'] for b in first], [str(i) for i in range(0, 40, 2)])
        small = rt.next_batch(cola[:12], set(), 10, agrupar_autor=True)
        self.assertEqual([b['autores'][0] for b in small], ['A'] * 6 + ['B'] * 4)
        self.assertEqual(cola[1]['id'], '1')  # no muta la cola

    def test_lote_se_ajusta_al_limite_del_chat(self):
        payloads = [{'id': str(i), 'sinopsis': 'x' * 1000} for i in range(20)]
        with patch.object(rt, 'build_prompt', side_effect=lambda ps, _s: 'p' * (500 + 1000 * len(ps))):
            self.assertEqual(len(rt.cabe_en_el_chat(payloads, {}, 8000)), 7)
            self.assertEqual(len(rt.cabe_en_el_chat(payloads, {}, None)), 20)
            self.assertEqual(len(rt.cabe_en_el_chat(payloads, {}, 10)), 1)  # nunca vacío: el validador decide
        self.assertEqual(len(payloads), 20)  # no muta el lote

    def test_sin_opcion_conserva_cola_y_tamano(self):
        cola = [libro(i, str(i % 2)) for i in range(12)]
        self.assertEqual(rt.next_batch(cola, set(), 5), cola[:5])

    def test_desde_final_y_parte_conservan_direccion_y_pertenencia(self):
        cola = [libro(i, str(i % 3)) for i in range(90)]
        subset = rt.de_mi_parte(list(reversed(cola)), (1, 3))
        grouped = rt.next_batch(subset, set(), 100, agrupar_autor=True)
        self.assertEqual({b['id'] for b in grouped}, {b['id'] for b in subset})
        self.assertEqual(grouped[0], subset[0])
        for autor in ('0', '1', '2'):
            self.assertEqual([b for b in grouped if b['autores'] == [autor]],
                             [b for b in subset if b['autores'] == [autor]])

    def test_reservas_y_apartados_se_respetan(self):
        cola = [libro('a1', 'A'), libro('b1', 'B'), libro('a2', 'A'), libro('b2', 'B')]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            first = rt.next_batch(cola, {'a1'}, 2, out, agrupar_autor=True)
            second = rt.next_batch(cola, {'a1'}, 2, out, agrupar_autor=True)
            self.assertEqual([b['id'] for b in first], ['b1', 'b2'])
            self.assertEqual([b['id'] for b in second], ['a2'])
            rt.liberar(out, [b['id'] for b in first + second])
            retry = rt.next_batch(cola, {b['id'] for b in cola}, 3, out, agrupar_autor=True)
            self.assertEqual([b['id'] for b in retry], ['a1', 'a2', 'b1'])

    def test_autor_con_reserva_de_otra_ia_no_se_reparte(self):
        cola = [libro('a1', 'Ana'), libro('b1', 'Bea'), libro('a2', 'ana'), libro('c1', 'Carla'),
                libro('s1', coleccion='Serie X'), libro('s2', saga='serie x')]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            otra_ia = rt.next_batch(cola, set(), 1, out)  # p. ej. Meta 9265 con lotes pequeños y sin agrupar
            self.assertEqual([b['id'] for b in otra_ia], ['a1'])
            for agrupar in (False, True):
                with self.subTest(agrupar=agrupar):
                    lote = rt.next_batch(cola, set(), 10, out, agrupar_autor=agrupar)
                    self.assertNotIn('a2', [b['id'] for b in lote])
                    rt.liberar(out, [b['id'] for b in lote])
            otra_serie = rt.next_batch(cola[4:5], set(), 1, out)
            lote = rt.next_batch(cola, set(), 10, out)
            self.assertEqual([b['id'] for b in lote], ['b1', 'c1'])
            rt.liberar(out, ['b1', 'c1', 'a1', 's1'] + [b['id'] for b in otra_serie])
            self.assertEqual(len(rt.next_batch(cola, set(), 10, out)), 6)  # libres otra vez, entra todo

    def test_autor_reservado_fuera_de_mi_cola_tampoco_se_reparte(self):
        # 18/12 14:44: Gemini y Meta escribieron a la vez dos libros de Richard Coles. El autor ajeno se buscaba solo
        # entre los libros de la cola propia sin apartados; si el reservado por la otra IA estaba apartado aquí (o no
        # estaba en esta cola), su autor se colaba. La reserva lleva ahora la clave del autor.
        cola = [libro('a1', 'Ana'), libro('a2', 'Ana'), libro('b1', 'Bea')]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            self.assertEqual([b['id'] for b in rt.next_batch(cola[:1], set(), 1, out)], ['a1'])
            for cola_propia, apartados in ((cola, {'a1'}), (cola[1:], set())):
                for agrupar in (False, True):
                    with self.subTest(apartados=apartados, agrupar=agrupar):
                        lote = rt.next_batch(cola_propia, apartados, 10, out, agrupar_autor=agrupar)
                        self.assertEqual([b['id'] for b in lote], ['b1'])
                        rt.liberar(out, ['b1'])

    def test_una_reserva_que_otro_carril_esta_borrando_no_tumba_al_que_llega(self):
        # 26/12: con la reserva caducada, dos carriles la borraron a la vez; Windows negó el acceso y Copilot cayó.
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            self.assertTrue(rt.reservar(out, 'a1'))
            os.utime(out / '.reservas/a1', (1, 1))
            with patch.object(rt.Path, 'unlink', side_effect=PermissionError(5, 'Acceso denegado')):
                self.assertFalse(rt.reservar(out, 'a1'))
            with patch.object(rt.os, 'open', side_effect=PermissionError(5, 'Acceso denegado')):
                self.assertFalse(rt.reservar(out, 'nuevo'))
            self.assertTrue(rt.reservar(out, 'a1'))

    def test_el_autor_sigue_con_su_ia_al_acabar_el_lote(self):
        # 18/12 noche: 12 de 103 autores con varios libros pasaron por dos IA en relevo (Alice Kellen: Copilot con
        # lote de 2 a las 15:33, ChatGPT el resto a las 15:43). Tras el lote, el autor queda con su IA un rato.
        cola = [libro('b1', 'Bea'), libro('a1', 'Ana'), libro('a2', 'Ana'), libro('a3', 'Ana'), libro('x', None)]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            copilot = rt.next_batch(cola[1:], set(), 1, out, dueno='copilot-web:9264')
            self.assertEqual([b['id'] for b in copilot], ['a1'])
            rt.marcar_afinidad(out, copilot, 'copilot-web:9264')
            rt.liberar(out, ['a1'])
            gpt = rt.next_batch(cola[2:], set(), 5, out, dueno='chatgpt-web:1')
            self.assertEqual([b['id'] for b in gpt], ['x'])  # Ana sigue con Copilot; el libro sin autor no cuenta
            rt.liberar(out, ['x'])
            otra = rt.next_batch([cola[0]] + cola[2:], set(), 2, out, dueno='copilot-web:9264')
            self.assertEqual([b['id'] for b in otra], ['a2', 'a3'])  # su autor primero, antes que la cola
            rt.liberar(out, ['a2', 'a3'])

    def test_la_afinidad_caduca_y_sin_dueno_no_se_marca(self):
        cola = [libro('a1', 'Ana'), libro('a2', 'Ana')]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            rt.marcar_afinidad(out, cola[:1], None)
            self.assertFalse((out / '.afinidad').exists())
            rt.marcar_afinidad(out, cola[:1], 'meta-web:9239')
            marca = next((out / '.afinidad').iterdir())
            self.assertEqual(rt.next_batch(cola[1:], set(), 5, out, dueno='gemini-web:9229'), [])
            viejo = time.time() - rt.AFINIDAD_TTL - 60
            os.utime(marca, (viejo, viejo))
            self.assertEqual([b['id'] for b in rt.next_batch(cola[1:], set(), 5, out, dueno='gemini-web:9229')],
                             ['a2'])
            self.assertFalse(marca.exists())  # la caducada se borra al leer

    def test_normaliza_coautorias_y_no_mezcla_anonimos(self):
        cola = [libro('1', autores=['Ána', 'Luis']), libro('2'),
                libro('3', autores=['luis', 'ana']), libro('4'),
                libro('5', coleccion='Serie X'), libro('6', saga='serie x')]
        self.assertEqual([b['id'] for b in rt.agrupar_por_autor(cola)], ['1', '3', '2', '4', '5', '6'])

    def test_cli_predeterminados_y_override(self):
        for flags, size in [([], 5), (['--agrupar-autor'], 20),
                            (['--agrupar-autor', '--batch', '10'], 10), (['--batch', '30'], 30)]:
            with self.subTest(flags=flags), patch.object(rt.catalogue_store, 'load', return_value={}), \
                 patch.object(rt.catalogue, 'index_categories'), patch.object(rt, 'loop') as run:
                rt.main(['run', '--proveedor', 'gemini-web', '--port', '9229', *flags])
                self.assertEqual(run.call_args.args[0].batch, size)

    def test_prompt_usa_la_misma_seleccion(self):
        cola = [libro('1', 'A'), libro('2', 'B'), libro('3', 'A')]
        with patch.object(rt.catalogue_store, 'load', return_value={}), \
             patch.object(rt.catalogue, 'index_categories'), patch.object(rt, 'pending', return_value=cola), \
             patch.object(rt, 'payload', side_effect=lambda _, b: b), \
             patch.object(rt, 'build_prompt', return_value='prompt') as build, patch('builtins.print'):
            rt.main(['prompt', '--agrupar-autor', '--batch', '2'])
            self.assertEqual([b['id'] for b in build.call_args.args[0]], ['1', '3'])

    def test_el_repaso_va_detras_de_los_libros_sin_cambiar_el_contrato(self):
        payloads = [{'id': str(i), 'afines_ids': [], 'modulos_permitidos': [{'modulo': 'para_quien'}]} for i in range(20)]
        repaso = 'Antes de responder, repasa cada bloque de cada libro'
        self.assertNotIn(repaso, rt.build_prompt(payloads[:1]))
        large = rt.build_prompt(payloads)
        self.assertGreater(large.index(repaso), large.index('"id": "19"'))
        self.assertIn('¿Usa solo sus modulos_permitidos', large)
        self.assertIn('su propio afines_catalogo', large)
        self.assertEqual(rt.VERSION, 3)  # ninguna ficha vigente queda invalidada


class MotivosCorreccionTest(unittest.TestCase):
    def test_resume_los_motivos_sin_modulo_ni_detalle(self):
        modulo = sorted(rt.MODULES)[0]
        mensaje = ('Algunos bloques no pasan el control de calidad. Corrige solo estos:\n'
                   f'- a1: {modulo}: cifras sin respaldo: 3, 7; muletilla: sin duda\n'
                   '- b2: faltan módulos: x, y\n'
                   f'- b2: {modulo}: cifras sin respaldo: 12\n'
                   '- c3: falta la ficha completa\n\nCómo corregirlos:\n- usa solo cifras de las evidencias')
        self.assertEqual(rt.repair_reasons(mensaje),
                         'cifras sin respaldo×2, falta la ficha completa×1, faltan módulos×1, muletilla×1')


if __name__ == '__main__':
    unittest.main()
