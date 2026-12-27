"""Fable R4-1 (F1): un solo libro de la noche para el juez de los relojes, el reintento y la cadena.

Antes cada decisión deducía «esta noche» de listas de Actions: el juez desde las 00:00 UTC, el reintento desde la
medianoche de Madrid. Una carga fallida a las 00:30 de Madrid (23:30 UTC) la contaba el reintento y no el juez.
"""
import io
import json
import random
import sys
import unittest.mock  # también enlaza `unittest`
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import noche  # noqa: E402

UTC = timezone.utc


def ida_y_vuelta(libro):
    return json.loads(json.dumps(libro))  # el libro viaja como JSON por la rama catalogo-estado


class MediodiaTest(unittest.TestCase):
    def test_mediodia_carga_siempre_aunque_la_noche_publicara(self):
        # David, 21/12: las novedades del día no esperan a la noche; la de mediodía carga como una manual.
        de_noche = datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)
        libro = noche.cerrar(noche.abrir(None, de_noche, 1, 1, 's', 'cron')[2], de_noche, 1, 1, 'success')
        cargar, porque, _ = noche.abrir(libro, datetime(2026, 12, 21, 11, 20, tzinfo=timezone.utc), 2, 1, 's',
                                        'mediodia')
        self.assertTrue(cargar, porque)


class SimulacionF1Test(unittest.TestCase):
    """60 cargas seguidas de 22:30 UTC a 05:30 UTC (cruza las dos medianoches), en invierno y en verano."""

    def simular(self, inicio):
        rnd = random.Random(1116)
        libro, historia = None, []  # historia: (hora, resultado) de verdad, para contar sin el libro
        ahora = inicio
        for run in range(1, 61):
            ahora += timedelta(minutes=7)
            dia = noche.dia(ahora)
            fallidas = sum(r == 'fallido' and noche.dia(h) == dia for h, r in historia)
            # Las tres decisiones ven la misma noche: la de Madrid, que empieza a las 22:00 (21/12).
            self.assertEqual(noche.resumen(libro, ahora)['fallidos'], fallidas, ahora)
            ultima = next((r for h, r in reversed(historia) if noche.dia(h) == dia), None)
            esperado = fallidas < noche.MAX_FALLIDOS and ultima not in ('publicado',)
            self.assertEqual(noche.decidir(libro, ahora)[0], esperado, (ahora, fallidas, ultima))
            cargar, _, libro = noche.abrir(libro, ahora, run, 1, 'sha', 'cron' if run % 3 else 'manual')
            libro = ida_y_vuelta(libro)
            if not cargar:
                continue
            fin = ahora + timedelta(minutes=5)
            resultado = rnd.choice(['success', 'failure', 'failure', 'cancelled'])
            libro = ida_y_vuelta(noche.cerrar(libro, fin, run, 1, resultado))
            final = noche.RESULTADOS[resultado]
            historia.append((ahora, final))
            dia_fin = noche.dia(fin)
            fallidas_fin = sum(r == 'fallido' and noche.dia(h) == dia_fin for h, r in historia)
            de_noche = not noche.de_dia(fin)
            if final == 'fallido':
                self.assertEqual(noche.toca_reintento(libro, fin)[0], de_noche and fallidas_fin < noche.MAX_FALLIDOS,
                                 (fin, fallidas_fin))
            if final == 'publicado':
                self.assertEqual(noche.toca_cadena(libro, fin, 5)[0], de_noche, fin)
            ahora = fin
        return historia

    def test_invierno_utc_mas_1(self):
        historia = self.simular(datetime(2026, 11, 15, 22, 30, tzinfo=UTC))
        self.assertGreater(len({h.astimezone(UTC).date() for h, _ in historia}), 1, 'cruza la medianoche UTC')

    def test_verano_utc_mas_2(self):
        self.simular(datetime(2026, 7, 15, 21, 30, tzinfo=UTC))

    def test_fallo_entre_medianoches_cuenta_igual_para_todos(self):
        """El caso exacto de F1: fallo a las 00:30 de Madrid (23:30 UTC del día anterior)."""
        t = datetime(2026, 11, 15, 23, 30, tzinfo=UTC)
        libro = noche.abrir(None, t, 1, 1, 's', 'cron')[2]
        libro = noche.cerrar(libro, t + timedelta(minutes=10), 1, 1, 'failure')
        libro = noche.pendiente(libro, t + timedelta(minutes=11), 'reintento')
        libro = noche.abrir(libro, t + timedelta(minutes=20), 2, 1, 's', 'reintento')[2]
        libro = noche.cerrar(libro, t + timedelta(minutes=40), 2, 1, 'failure')
        libro = noche.pendiente(libro, t + timedelta(minutes=41), 'reintento')
        libro = noche.abrir(libro, t + timedelta(minutes=50), 3, 1, 's', 'reintento')[2]
        libro = noche.cerrar(libro, t + timedelta(minutes=70), 3, 1, 'failure')
        despues = t + timedelta(hours=1, minutes=30)  # 00:00 UTC pasadas: el juez viejo empezaba de cero
        self.assertEqual(noche.resumen(libro, despues)['fallidos'], 3)
        self.assertFalse(noche.decidir(libro, despues)[0], 'el reloj no insiste tras 3 fallos de esta noche')
        self.assertFalse(noche.toca_reintento(libro, despues)[0])

    def test_la_noche_de_ayer_no_cuenta(self):
        ayer = datetime(2026, 11, 15, 4, 0, tzinfo=UTC)  # 05:00 Madrid del 15: cola de la noche anterior
        libro = noche.cerrar(noche.abrir(None, ayer, 1, 1, 's', 'cron')[2], ayer + timedelta(minutes=5), 1, 1, 'success')
        hoy = datetime(2026, 11, 15, 22, 17, tzinfo=UTC)  # 23:17 Madrid del 15: empieza la noche del 16
        self.assertTrue(noche.decidir(libro, hoy)[0], 'la carga publicada ayer no cede la noche de hoy')

    def test_la_noche_empieza_antes_de_medianoche(self):
        # David, 21/12: la carga empieza a las 23:17 de Madrid; las 23:17 y las 01:47 son la misma noche.
        once = datetime(2026, 12, 21, 22, 17, tzinfo=UTC)
        self.assertEqual(noche.dia(once), noche.dia(datetime(2026, 12, 22, 0, 47, tzinfo=UTC)))
        self.assertNotEqual(noche.dia(once), noche.dia(datetime(2026, 12, 21, 11, 17, tzinfo=UTC)), 'la de mediodía es otra')
        libro = noche.cerrar(noche.abrir(None, once, 1, 1, 's', 'cron')[2], once + timedelta(minutes=50), 1, 1, 'success')
        self.assertFalse(noche.decidir(libro, datetime(2026, 12, 22, 0, 47, tzinfo=UTC))[0], 'publicada: el respaldo no repite')
        self.assertTrue(noche.toca_cadena(libro, once + timedelta(minutes=51), 5)[0], 'a las 00:08 aún encadena')
        fallo = noche.cerrar(noche.abrir(None, once, 2, 1, 's', 'cron')[2], once + timedelta(minutes=20), 2, 1, 'failure')
        self.assertTrue(noche.toca_reintento(fallo, once + timedelta(minutes=21))[0], 'a las 23:38 se reintenta')
        mediodia = datetime(2026, 12, 21, 11, 17, tzinfo=UTC)
        publicada = noche.cerrar(noche.abrir(None, mediodia, 3, 1, 's', 'mediodia')[2], mediodia + timedelta(hours=1), 3, 1, 'success')
        self.assertTrue(noche.decidir(publicada, once)[0], 'la de mediodía publicada no cede la noche')


class ReglasTest(unittest.TestCase):
    T = datetime(2026, 11, 16, 1, 0, tzinfo=UTC)

    def test_corte_sin_cierre_cuenta_como_fallida_al_coger_el_turno(self):
        libro = noche.abrir(None, self.T, 1, 1, 's', 'cron')[2]
        cargar, _, libro = noche.abrir(ida_y_vuelta(libro), self.T + timedelta(minutes=5), 2, 1, 's', 'respaldo')
        self.assertTrue(cargar, 'el grupo no deja dos a la vez: el en_curso ajeno murió')
        self.assertEqual([(i['run'], i['resultado'], i['clase']) for i in libro['intentos']],
                         [(1, 'fallido', 'corte'), (2, 'en_curso', None)])

    def test_dos_relojes_a_la_vez_cargan_una_vez(self):
        """El segundo coge el turno del grupo de concurrencia después y vuelve a decidir con el libro."""
        libro = noche.abrir(None, self.T, 1, 1, 's', 'cron')[2]
        libro = noche.cerrar(ida_y_vuelta(libro), self.T + timedelta(minutes=20), 1, 1, 'success')
        cargar, porque, _ = noche.abrir(ida_y_vuelta(libro), self.T + timedelta(minutes=21), 2, 1, 's', 'respaldo')
        self.assertFalse(cargar, porque)

    def test_cadena_y_reintento_cargan_aunque_haya_pendiente_y_lo_consumen(self):
        libro = noche.pendiente(None, self.T, 'cadena')
        cargar, _, libro = noche.abrir(libro, self.T + timedelta(minutes=1), 2, 1, 's', 'cadena')
        self.assertTrue(cargar)
        self.assertEqual([i['resultado'] for i in libro['intentos']], ['en_curso'])

    def test_un_reintento_de_actions_es_otro_intento(self):
        libro = noche.cerrar(noche.abrir(None, self.T, 7, 1, 's', 'cron')[2], self.T, 7, 1, 'failure')
        libro = noche.abrir(libro, self.T + timedelta(minutes=1), 7, 2, 's', 'manual')[2]
        libro = noche.cerrar(libro, self.T + timedelta(minutes=2), 7, 2, 'success')
        self.assertEqual([(i['intento'], i['resultado']) for i in libro['intentos']], [(1, 'fallido'), (2, 'publicado')])
        self.assertFalse(noche.decidir(libro, self.T + timedelta(minutes=3))[0])

    def test_de_dia_ni_cadena_ni_reintento(self):
        dia = datetime(2026, 11, 16, 5, 30, tzinfo=UTC)  # 06:30 Madrid
        self.assertFalse(noche.toca_cadena(None, dia, 10)[0])
        self.assertFalse(noche.toca_reintento(None, dia)[0])
        self.assertFalse(noche.toca_cadena(None, self.T, 0)[0], 'sin altas no se encadena')
        self.assertTrue(noche.toca_cadena(None, self.T, 0, 2)[0], 'F8: ramas guardadas encadenan sin altas')
        # 21/11 (carga 44843220015): un lote recuperado sin altas no consultó las fuentes; la noche sigue con la consulta.
        self.assertTrue(noche.toca_cadena(None, self.T, 0, 0, True)[0], 'lote recuperado encadena la consulta')
        self.assertFalse(noche.toca_cadena(None, dia, 0, 0, True)[0], 'de día tampoco con consulta pendiente')

    def test_aplazada_con_datos_guardados_encadena_de_dia(self):
        # 26/12, run 51978026376: 4.126 altas guardadas esperaban a la noche.
        dia = datetime(2026, 12, 26, 20, 38, tzinfo=UTC)  # 21:38 Madrid
        apunte = {'run': 1, 'intento': 1, 'motivo': 'manual', 'inicio': '2026-12-26T16:50:00+00:00',
                  'fin': '2026-12-26T20:37:00+00:00', 'resultado': 'aplazado'}

        def libro(*resultados):
            base = noche.de_hoy(None, dia)
            return {**base, 'intentos': [{**apunte, 'run': n, 'resultado': r} for n, r in enumerate(resultados)]}

        self.assertTrue(noche.toca_cadena(libro('aplazado'), dia, 0, 1)[0])
        self.assertTrue(noche.toca_cadena(libro('publicado', 'aplazado', 'aplazado'), dia, 0, 1)[0])
        self.assertFalse(noche.toca_cadena(libro('aplazado', 'aplazado', 'aplazado'), dia, 0, 1)[0], 'sin bucles')
        self.assertFalse(noche.toca_cadena(libro('aplazado'), dia, 5, 0)[0], 'sin datos guardados no')
        self.assertFalse(noche.toca_cadena(libro('aplazado', 'publicado'), dia, 5, 1)[0], 'ya publicada')
        self.assertFalse(noche.toca_cadena(libro('aplazado', 'fallido'), dia, 0, 1)[0])

    def test_juez_sin_libro_legible_carga(self):
        with unittest.mock.patch.object(noche, 'leer', side_effect=OSError('git')), \
                unittest.mock.patch('sys.stdout') as out, unittest.mock.patch.dict('os.environ', {}, clear=False):
            self.assertEqual(noche.main(['juez']), 0)
        self.assertIn('run=true', ''.join(c.args[0] for c in out.write.call_args_list))


class HilosRevisionTest(unittest.TestCase):
    """Revisión de #1385: casos en los que el libro perdía una carga o autorizaba un reintento de más."""
    T = datetime(2026, 11, 16, 1, 0, tzinfo=UTC)

    def setUp(self):
        # Varios casos llaman a main() con el reloj real: aquí se prueba la noche (el día, en test_noche_pr_abierta).
        parche = unittest.mock.patch.object(noche, 'de_dia', return_value=False)
        parche.start()
        self.addCleanup(parche.stop)

    def test_cierre_tras_medianoche_de_madrid_se_guarda_en_su_noche(self):
        abre = datetime(2026, 11, 15, 22, 50, tzinfo=UTC)  # 23:50 Madrid
        libro = ida_y_vuelta(noche.abrir(None, abre, 1, 1, 's', 'manual')[2])
        cerrado = noche.cerrar(libro, abre + timedelta(minutes=20), 1, 1, 'success')  # 00:10 Madrid
        self.assertEqual(cerrado['dia'], '2026-11-16')  # la noche que empieza a las 22:00 del 15 (21/12)
        self.assertEqual([i['resultado'] for i in cerrado['intentos']], ['publicado'])

    def test_reintento_solo_si_esta_carga_consta_fallida(self):
        libro = noche.abrir(None, self.T, 5, 1, 's', 'cron')[2]
        self.assertFalse(noche.toca_reintento(libro, self.T, 5, 1)[0], 'el cierre no llegó: sigue en curso')
        publicado = noche.cerrar(libro, self.T, 5, 1, 'success')
        self.assertFalse(noche.toca_reintento(publicado, self.T, 5, 1)[0], 'publicó y falló un paso posterior')
        fallido = noche.cerrar(noche.abrir(None, self.T, 5, 1, 's', 'cron')[2], self.T, 5, 1, 'failure')
        self.assertTrue(noche.toca_reintento(fallido, self.T, 5, 1)[0])
        otro = noche.pendiente(fallido, self.T, 'cadena')
        self.assertFalse(noche.toca_reintento(otro, self.T, 5, 1)[0], 'ya hay otra despachada')

    def test_abrir_sin_libro_carga_y_no_ensucia_github_output(self):
        import catalogo_estado

        def escribe(*_a, **_k):
            print('Estado guardado en catalogo-estado@abc')  # lo que imprime catalogo_estado._commit

        for leer, esc in ((OSError('git'), escribe), (None, OSError('push'))):
            with unittest.mock.patch.object(noche, 'leer', side_effect=leer, return_value=None), \
                    unittest.mock.patch.object(catalogo_estado, 'escribir', side_effect=esc), \
                    unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as out, \
                    unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''}):
                self.assertEqual(noche.main(['abrir', '--motivo', 'cron']), 0)
            self.assertEqual(out.getvalue(), 'cargar=true\n')


    def test_abrir_con_libro_ilegible_no_lo_sobrescribe(self):
        import catalogo_estado
        with unittest.mock.patch.object(noche, 'leer', side_effect=OSError('git')), \
                unittest.mock.patch.object(catalogo_estado, 'escribir') as esc, \
                unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as out, \
                unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''}):
            self.assertEqual(noche.main(['abrir', '--motivo', 'cron']), 0)
        self.assertEqual(out.getvalue(), 'cargar=true\n')
        esc.assert_not_called()  # un libro vacío pisaría el historial remoto que no se pudo leer

    def test_abrir_con_libro_de_hoy_con_otra_forma_carga_y_no_lo_pisa(self):
        """R3-05 de GPT (25/11): JSON legible con estructura rota tumbaba el paso abrir (sin carga esa noche)."""
        import catalogo_estado
        hoy = noche.dia(datetime.now(UTC))
        for libro in ({'dia': hoy, 'intentos': None}, {'dia': hoy}, {'dia': hoy, 'intentos': {'a': 1}},
                      {'dia': hoy, 'intentos': [1, 'x', None]}, [], 'x', 3):
            with self.subTest(libro=libro), unittest.mock.patch.object(noche, 'leer', return_value=libro), \
                    unittest.mock.patch.object(catalogo_estado, 'escribir') as esc, \
                    unittest.mock.patch('sys.stdout', new_callable=io.StringIO) as out, \
                    unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''}):
                self.assertEqual(noche.main(['abrir', '--motivo', 'cron']), 0)
                self.assertEqual(out.getvalue(), 'cargar=true\n')
                if isinstance(libro, dict):  # el de hoy, roto: se conserva para diagnosticarlo
                    esc.assert_not_called()


class R59Test(unittest.TestCase):
    """Fable R5-9 (§2.6, hallazgos 1-4 y 13 de #1385): el turno decide todo lo que depende de «hay otra activa»."""
    T = datetime(2026, 11, 16, 1, 0, tzinfo=UTC)

    def test_runner_muerto_no_bloquea_la_noche(self):
        libro = ida_y_vuelta(noche.abrir(None, self.T, 1, 1, 's', 'cron')[2])  # nunca se cierra
        self.assertTrue(noche.decidir(libro, self.T + timedelta(minutes=30))[0], 'el juez no espera 250 min')
        cargar, _, libro = noche.abrir(libro, self.T + timedelta(minutes=30), 2, 1, 's', 'respaldo')
        self.assertTrue(cargar, 'con el turno, un en_curso ajeno está muerto')
        muerto = libro['intentos'][0]
        self.assertEqual((muerto['resultado'], muerto['clase']), ('fallido', 'corte'))
        self.assertEqual(noche.resumen(libro, self.T)['fallidos'], 1)

    def test_despacho_desalojado_lo_hereda_quien_tiene_el_turno(self):
        libro = noche.cerrar(noche.abrir(None, self.T, 1, 1, 's', 'cron')[2], self.T, 1, 1, 'success')
        libro = ida_y_vuelta(noche.pendiente(libro, self.T, 'cadena'))
        cargar, _, libro = noche.abrir(libro, self.T + timedelta(minutes=2), 3, 1, 's', 'respaldo')
        self.assertTrue(cargar, 'GitHub desalojó la cadena: el reloj carga por ella')
        self.assertEqual([(i['motivo'], i['resultado']) for i in libro['intentos']],
                         [('cron', 'publicado'), ('cadena', 'en_curso')])
        # La cadena llega tarde (no la desalojaron): ya no hay pendiente, no carga dos veces.
        libro = noche.cerrar(ida_y_vuelta(libro), self.T + timedelta(minutes=9), 3, 1, 'success')
        cargar, porque, despues = noche.abrir(ida_y_vuelta(libro), self.T + timedelta(minutes=10), 4, 1, 's', 'cadena')
        self.assertFalse(cargar, porque)
        self.assertEqual(despues['intentos'], libro['intentos'], 'quien no carga no toca el libro')

    def test_el_pendiente_no_bloquea_al_juez(self):
        libro = noche.pendiente(None, self.T, 'cadena')
        self.assertTrue(noche.decidir(libro, self.T + timedelta(minutes=1))[0], 'lo decide el job con el turno')

    def test_cierre_que_falla_no_cambia_el_resultado_de_la_carga(self):
        with unittest.mock.patch.object(noche, 'leer', side_effect=OSError('git')), \
                unittest.mock.patch('sys.stdout', new_callable=io.StringIO), \
                unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''}):
            self.assertEqual(noche.main(['cerrar', '--resultado', 'success']), 0)

    def test_despacho_que_falla_no_despacha_ni_rompe_el_paso(self):
        for accion in ('cadena', 'reintento'):
            with unittest.mock.patch.object(noche, 'leer', side_effect=OSError('git')), \
                    unittest.mock.patch('sys.stdout', new_callable=io.StringIO), \
                    unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''}):
                self.assertEqual(noche.main([accion, '--aceptados', '5']), 1, accion)
        import catalogo_estado
        with unittest.mock.patch.object(noche, 'leer', return_value=None), \
                unittest.mock.patch.object(catalogo_estado, 'escribir', side_effect=OSError('push')), \
                unittest.mock.patch.object(noche, 'datetime', wraps=datetime) as dt, \
                unittest.mock.patch('sys.stdout', new_callable=io.StringIO), \
                unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': ''}):
            dt.now.return_value = self.T
            self.assertEqual(noche.main(['cadena', '--aceptados', '5']), 1, 'sin pendiente anotado no se despacha')

    def test_el_sha_es_el_del_codigo_que_corre(self):
        import catalogo_estado
        guardado = {}

        def escribe(_f, data, _m, **_k):
            guardado.update(json.loads(data))

        with unittest.mock.patch.object(noche, 'leer', return_value=None), \
                unittest.mock.patch.object(noche, '_head', return_value='b' * 40), \
                unittest.mock.patch.object(catalogo_estado, 'escribir', side_effect=escribe), \
                unittest.mock.patch('sys.stdout', new_callable=io.StringIO), \
                unittest.mock.patch.dict('os.environ', {'GITHUB_STEP_SUMMARY': '', 'GITHUB_SHA': 'a' * 40}):
            noche.main(['abrir', '--motivo', 'manual'])
        self.assertEqual(guardado['intentos'][0]['sha'], 'b' * 40)

    def test_sin_relojes_por_tiempo(self):
        self.assertFalse(hasattr(noche, 'SIN_CIERRE') or hasattr(noche, 'PENDIENTE_CADUCA'))


class GuardiaTest(unittest.TestCase):
    """Hecho de R4-1: ninguna de esas decisiones vuelve a mirar listas de ejecuciones de Actions."""

    def test_ninguna_decision_lista_ejecuciones(self):
        wf = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        fuentes = {'reading-catalogue-sync.yml': wf,
                   'ci_intake_backup.py': (ROOT / 'scripts/ci_intake_backup.py').read_text(encoding='utf-8'),
                   'noche.py': (ROOT / 'scripts/noche.py').read_text(encoding='utf-8')}
        for nombre, texto in fuentes.items():
            for prohibido in ('gh run list', '/actions/workflows/', '/actions/runs', 'TZ=Europe/Madrid date'):
                self.assertNotIn(prohibido, texto, f'{nombre} decide con {prohibido!r}')

    def test_workflow_abre_y_cierra_el_libro(self):
        wf = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8').replace('\r\n', '\n')
        self.assertIn('python scripts/noche.py abrir --motivo "$MOTIVO" >> "$GITHUB_OUTPUT"', wf)
        self.assertIn("if: ${{ !inputs.dry_run }}", wf, 'un ensayo no escribe en el libro')
        self.assertIn('python scripts/noche.py cerrar --resultado "$RESULTADO"', wf)
        # Un fallo antes de la carga (carga=skipped) cuenta como el job: fallida, con tope de reintentos.
        self.assertIn('then RESULTADO="$JOB"; fi', wf)
        self.assertIn("if: inputs.dry_run || steps.libro.outputs.cargar == 'true'", wf)
        self.assertIn('despachar_carga.sh cadena', wf)
        self.assertIn('despachar_carga.sh reintento', wf)
        # El cierre va antes que el reintento: el reintento cuenta la fallida que acaba de pasar.
        self.assertLess(wf.index('name: Close the night turn'), wf.index('name: Retry a failed night batch'))
        self.assertLess(wf.index('name: Close the night turn'), wf.index('name: Chain the next night batch'))
        # El reloj descarga lo que necesita para leer el libro.
        for script in ('scripts/ci_intake_backup.py', 'scripts/noche.py', 'scripts/catalogo_estado.py'):
            self.assertIn(f'            {script}\n', wf)


class AperturaPerdidaTest(unittest.TestCase):
    def test_si_la_apertura_no_se_escribio_el_cierre_anota_el_fallo(self):
        ahora = noche.datetime(2026, 11, 16, 2, 0, tzinfo=noche.timezone.utc)
        libro = noche.cerrar(None, ahora, 7, 1, 'failure', 'red')
        self.assertEqual(noche.resumen(libro, ahora)['fallidos'], 1)
        self.assertEqual(libro['intentos'][0]['run'], 7)




class CargaMuertaTest(unittest.TestCase):
    """El runner murió con la carga en curso: ni el cierre ni el reintento del propio job corrieron."""

    AHORA = datetime(2026, 11, 21, 2, 30, tzinfo=UTC)  # 03:30 Madrid

    def libro_en_curso(self):
        _, _, libro = noche.abrir(None, self.AHORA - timedelta(hours=2), 77, 1, 'sha', 'cron')
        return ida_y_vuelta(libro)

    def test_cierra_como_corte_y_reintenta(self):
        libro, muerta = noche.huerfana(self.libro_en_curso(), self.AHORA, 77, 1)
        self.assertTrue(muerta)
        self.assertEqual(libro['intentos'][0]['resultado'], 'fallido')
        self.assertEqual(libro['intentos'][0]['clase'], 'corte')
        self.assertTrue(noche.toca_reintento(libro, self.AHORA, 77, 1)[0])

    def noche_de(self, cortes, fallos):
        libro, t, run = None, self.AHORA - timedelta(hours=2), 100
        for clase in ['corte'] * cortes + ['fallo'] * fallos:
            run += 1
            libro = ida_y_vuelta(noche.abrir(libro, t, run, 1, 'sha', 'manual')[2])
            t += timedelta(minutes=5)
            libro = (noche.huerfana(libro, t, run, 1)[0] if clase == 'corte'
                     else noche.cerrar(libro, t, run, 1, 'failure'))
        return ida_y_vuelta(libro)

    def test_una_caida_de_github_no_agota_la_noche(self):
        """r31 (02/12): tres runners muertos (caída o cola de GitHub) gastaban los 3 intentos del código."""
        libro = self.noche_de(cortes=3, fallos=0)
        self.assertEqual(noche.resumen(libro, self.AHORA)['cortes'], 3)
        self.assertTrue(noche.decidir(libro, self.AHORA)[0])
        self.assertTrue(noche.toca_reintento(libro, self.AHORA)[0])
        self.assertTrue(noche.decidir(self.noche_de(cortes=3, fallos=2), self.AHORA)[0])

    def test_los_cortes_tienen_su_tope_y_los_fallos_el_suyo(self):
        self.assertFalse(noche.decidir(self.noche_de(cortes=noche.MAX_CORTES, fallos=0), self.AHORA)[0])
        self.assertFalse(noche.toca_reintento(self.noche_de(cortes=noche.MAX_CORTES, fallos=0), self.AHORA)[0])
        self.assertFalse(noche.decidir(self.noche_de(cortes=2, fallos=noche.MAX_FALLIDOS), self.AHORA)[0])

    def test_repetir_el_cierre_omitido_tras_medianoche_no_vacia_el_libro(self):
        """Hallado por la prueba de propiedades (02/12): el segundo cierre `skipped` devolvía un libro nuevo vacío."""
        t = datetime(2026, 11, 25, 22, 50, tzinfo=UTC)
        _, _, libro = noche.abrir(None, t, 1, 1, 's', 'cron')
        libro = noche.cerrar(libro, t, 1, 1, 'failure')
        libro = ida_y_vuelta(noche.abrir(libro, t + timedelta(minutes=5), 2, 1, 's', 'cron')[2])
        una = noche.cerrar(libro, t + timedelta(minutes=10), 2, 1, 'skipped')
        otra = noche.cerrar(ida_y_vuelta(una), t + timedelta(minutes=15), 2, 1, 'skipped')
        self.assertEqual(otra, una)
        self.assertEqual(len(otra['intentos']), 1)

    def test_un_fallo_normal_ya_cerrado_no_se_recoge(self):
        libro = noche.cerrar(self.libro_en_curso(), self.AHORA, 77, 1, 'failure')
        self.assertFalse(noche.huerfana(libro, self.AHORA, 77, 1)[1])

    def test_otro_intento_u_otra_carga_no_se_toca(self):
        libro = self.libro_en_curso()
        self.assertFalse(noche.huerfana(libro, self.AHORA, 78, 1)[1])
        self.assertFalse(noche.huerfana(libro, self.AHORA, 77, 2)[1])
        self.assertFalse(noche.huerfana(None, self.AHORA, 77, 1)[1])

    def test_el_tope_de_fallidas_corta_el_bucle(self):
        libro = self.libro_en_curso()
        libro['intentos'] += [{'run': n, 'intento': 1, 'resultado': 'fallido', 'inicio': noche.iso(self.AHORA), 'fin': noche.iso(self.AHORA)}
                              for n in (1, 2, 3)]
        libro, _ = noche.huerfana(libro, self.AHORA, 77, 1)
        self.assertFalse(noche.toca_reintento(libro, self.AHORA, 77, 1)[0])
        # r31: dos fallos del código y un corte no agotan la noche; el corte tiene su propio cupo.
        libro = self.libro_en_curso()
        libro['intentos'] += [{'run': n, 'intento': 1, 'resultado': 'fallido', 'inicio': noche.iso(self.AHORA), 'fin': noche.iso(self.AHORA)}
                              for n in (1, 2)]
        libro, _ = noche.huerfana(libro, self.AHORA, 77, 1)
        self.assertTrue(noche.toca_reintento(libro, self.AHORA, 77, 1)[0])

    def test_de_dia_no_reintenta(self):
        tarde = datetime(2026, 11, 21, 10, 0, tzinfo=UTC)
        libro, _ = noche.huerfana(self.libro_en_curso(), tarde, 77, 1)
        self.assertFalse(noche.toca_reintento(libro, tarde, 77, 1)[0])


class EstadoPorFaseTest(unittest.TestCase):
    """Ronda GPT de la carga (05/12): perder las altas y publicar precios no es «publicado»; la noche vuelve a cargar."""
    T = datetime(2026, 11, 16, 1, 0, tzinfo=UTC)

    def degradada(self, libro, run, firma, minuto):
        libro = noche.abrir(libro, self.T + timedelta(minutes=minuto), run, 1, 's', 'cron')[2]
        return noche.cerrar(ida_y_vuelta(libro), self.T + timedelta(minutes=minuto + 5), run, 1, 'degradado',
                            clase='degradado', firma=firma)

    def test_sin_una_fase_esencial_se_vuelve_a_cargar_hasta_el_tope(self):
        for fase in noche.ESENCIALES:
            libro = self.degradada(None, 1, fase, 0)
            cargar, porque = noche.decidir(libro, self.T + timedelta(minutes=10))
            self.assertTrue(cargar, porque)
            for n in range(2, noche.MAX_DEGRADADAS + 1):
                libro = self.degradada(libro, n, fase, 10 * n)
            self.assertFalse(noche.decidir(libro, self.T + timedelta(minutes=99))[0], 'tope por noche')

    def test_sin_sinopsis_la_noche_esta_hecha(self):
        libro = self.degradada(None, 1, 'sinopsis, fichas de autor', 0)
        self.assertFalse(noche.decidir(libro, self.T + timedelta(minutes=10))[0])

    def test_cerrar_lee_las_fases_que_dejo_la_carga(self):
        import tempfile
        libro = noche.abrir(None, datetime.now(UTC), 9, 1, 's', 'cron')[2]
        with tempfile.TemporaryDirectory() as temp:
            Path(temp, noche.DEGRADADA).write_text(json.dumps(['altas de Amazon']), encoding='utf-8')
            with unittest.mock.patch.object(noche, 'leer', return_value=libro), \
                    unittest.mock.patch.object(noche, 'escribir') as escribir, \
                    unittest.mock.patch.object(noche, '_aplazada', return_value=False), \
                    unittest.mock.patch.object(noche, '_head', return_value='s'), \
                    unittest.mock.patch.object(noche, '_codigo', return_value='c'), \
                    unittest.mock.patch('sys.stdout', new_callable=io.StringIO), \
                    unittest.mock.patch.dict('os.environ', {'RUNNER_TEMP': temp, 'GITHUB_RUN_ID': '9',
                                                            'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_STEP_SUMMARY': ''}):
                self.assertEqual(noche.main(['cerrar', '--resultado', 'success']), 0)
        entrada = escribir.call_args.args[0]['intentos'][-1]
        self.assertEqual((entrada['resultado'], entrada['firma']), ('degradado', 'altas de Amazon'))


if __name__ == '__main__':
    unittest.main()
