"""Caso 2 de la revisión GPT (25/11): con main en rojo, la carga gastaba ~2 h para caer en la puerta con el mismo test.

scripts/main_verde.py espera a main-contratos.yml si está en curso y, si está rojo y el fallo se repite sobre el HEAD
de la carga, para antes de consultar las fuentes con la firma anotada para el libro de la noche.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import main_verde as mv  # noqa: E402
import noche  # noqa: E402


def run(i, status='completed', conclusion='success', creado=None):
    return {'databaseId': i, 'status': status, 'conclusion': conclusion, 'headSha': f'{i:040d}',
            'createdAt': creado or f'2026-11-25T0{i}:00:00Z'}


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


class MainVerdeTest(unittest.TestCase):
    def comprobar(self, secuencia, firmas=(), rcs=None, entorno=None, existen=None, tarda=0):
        self.plazos = []
        reloj, salida, llamadas = Reloj(), [], []
        estados = iter(secuencia)
        ultimo = [None]

        def consulta():
            ultimo[0] = next(estados, ultimo[0])
            return ultimo[0]

        def ejecutar(cmd, tiempo):
            llamadas.append(cmd)
            self.plazos.append(tiempo)
            reloj.t += tarda
            return (rcs or {}).get(Path(cmd[-1]).name, 1), 'traza'
        rc = mv.comprobar(consulta, lambda _id: list(firmas), ejecutar, reloj.dormir, reloj, salida.append,
                          entorno if entorno is not None else {},
                          existe=(lambda f: f in existen) if existen is not None else (lambda f: True))
        return rc, '\n'.join(salida), llamadas, reloj.t

    def test_main_rojo_de_verdad_no_para_la_carga_y_deja_apuntados_los_contratos(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc, salida, llamadas, _ = self.comprobar(
                [[run(2, conclusion='failure'), run(1)]], firmas=['tests/test_roto.py', 'tests/test-inestable.py'],
                rcs={'test-inestable.py': 0}, entorno={'RUNNER_TEMP': tmp})
            self.assertEqual(rc, 0, '24/12: cuatro cargas perdidas por contratos rotos en main ajenos a los libros')
            self.assertEqual(len(llamadas), 2, 'solo repite los contratos rojos, no la suite')
            self.assertEqual(json.loads(Path(tmp, mv.ROJOS).read_text(encoding='utf-8')), ['tests/test_roto.py'])
            self.assertFalse(Path(tmp, noche.FALLO).exists(), 'sin firma: ni el libro ni los relojes la dan por fallida')
            self.assertIn('Main en rojo', salida)

    def test_un_contrato_renombrado_no_para_la_carga(self):
        """Caso 8 de la ronda 2: el rojo era de tests/test-viejo.py, que en este HEAD ya no existe."""
        rc, salida, llamadas, _ = self.comprobar([[run(2, conclusion='failure')]], firmas=['tests/test-viejo.py'],
                                                 existen=set())
        self.assertEqual(rc, 0)
        self.assertEqual(llamadas, [], 'no se ejecuta un fichero que no está')
        self.assertIn('ya no existen', salida)

    def test_el_que_sigue_existiendo_se_repite(self):
        rc, _, llamadas, _ = self.comprobar([[run(2, conclusion='failure')]],
                                            firmas=['tests/test-viejo.py', 'tests/test_roto.py'],
                                            existen={'tests/test_roto.py'})
        self.assertEqual(rc, 0)
        self.assertEqual(len(llamadas), 1)

    def test_si_ya_pasa_sobre_este_head_sigue(self):
        rc, salida, _, _ = self.comprobar([[run(2, conclusion='failure')]], firmas=['tests/test_roto.py'],
                                          rcs={'test_roto.py': 0})
        self.assertEqual(rc, 0)
        self.assertIn('ya pasan', salida)

    def test_un_contrato_que_no_termina_al_repetirlo_no_para_la_carga(self):
        """Carga 51485990753 (24/12): el repetido venció el plazo; se apunta con lo último que se sabe, rojo en main."""
        with tempfile.TemporaryDirectory() as tmp:
            rc, salida, _, _ = self.comprobar([[run(2, conclusion='failure')]], firmas=['tests/test-lento.py'],
                                              rcs={'test-lento.py': 124}, entorno={'RUNNER_TEMP': tmp})
            self.assertEqual(rc, 0)
            self.assertIn('no terminó al repetirlo', salida)
            rc, _, _, _ = self.comprobar([[run(2, conclusion='failure')]],
                                         firmas=['tests/test-lento.py', 'tests/test_roto.py'],
                                         rcs={'test-lento.py': 124}, entorno={'RUNNER_TEMP': tmp})
            self.assertEqual(rc, 0)
            self.assertEqual(set(json.loads(Path(tmp, mv.ROJOS).read_text(encoding='utf-8'))),
                             {'tests/test-lento.py', 'tests/test_roto.py'})

    def test_repetir_los_rojos_de_main_tiene_un_tope_para_todos_juntos(self):
        """Cargas del 28/12: 14 contratos rojos repetidos uno a uno costaron 48 y 51 min antes de mirar un solo libro."""
        firmas = [f'tests/test_roto{i}.py' for i in range(14)]
        with tempfile.TemporaryDirectory() as tmp:
            rc, _, llamadas, t = self.comprobar([[run(2, conclusion='failure')]], firmas=firmas, tarda=120,
                                                entorno={'RUNNER_TEMP': tmp})
            self.assertEqual((rc, len(llamadas)), (0, 3))
            self.assertEqual(self.plazos, [300, 180, 60], 'cada uno recibe solo lo que queda del tope')
            self.assertEqual(json.loads(Path(tmp, mv.ROJOS).read_text(encoding='utf-8')), firmas,
                             'los que no dio tiempo a repetir siguen sin atribuirse a los libros')

    def test_espera_a_la_comprobacion_en_curso(self):
        rc, _, llamadas, t = self.comprobar([[run(3, status='in_progress', conclusion=''), run(2, conclusion='failure')],
                                             [run(3, status='in_progress', conclusion='')],
                                             [run(3), run(2, conclusion='failure')]], firmas=['tests/test_roto.py'])
        self.assertEqual((rc, llamadas, t), (0, [], 2 * mv.CADA_S), 'la reparación en curso salió verde')

    def test_la_espera_tiene_tope(self):
        rc, salida, _, t = self.comprobar([[run(3, status='queued', conclusion='')]])
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(t, mv.ESPERA_MIN * 60)
        self.assertLess(t, mv.ESPERA_MIN * 60 + 2 * mv.CADA_S)

    def test_con_la_espera_hecha_en_contratos_no_vuelve_a_esperar(self):
        # r29 (02/12): el job `contratos` ya esperó; dentro de intake una sola consulta, sin dormir.
        rc, salida, _, t = self.comprobar([[run(3, status='queued', conclusion='')]],
                                          entorno={'MAIN_VERDE_YA_ESPERADO': 'true'})
        self.assertEqual((rc, t), (0, 0))
        self.assertIn('tras 0 min', salida)
        rc, _, llamadas, t = self.comprobar([[run(2, conclusion='failure')]], firmas=['tests/test_roto.py'],
                                            entorno={'MAIN_VERDE_YA_ESPERADO': 'true'})
        self.assertEqual((rc, t), (0, 0), 'un main rojo no para la carga')

    def test_en_curso_con_la_anterior_roja_repite_sus_contratos(self):
        """Carga 51485895680 (24/12): otra comprobación en curso no tapa el rojo de la anterior terminada."""
        en_curso = [run(3, status='in_progress', conclusion=''), run(2, conclusion='failure'), run(1)]
        rc, salida, llamadas, _ = self.comprobar([en_curso], firmas=['tests/test_roto.py'],
                                                 entorno={'MAIN_VERDE_YA_ESPERADO': 'true'})
        self.assertEqual((rc, len(llamadas)), (0, 1))
        self.assertIn('anterior terminada en rojo', salida)
        rc, _, llamadas, _ = self.comprobar([en_curso], firmas=['tests/test_roto.py'], rcs={'test_roto.py': 0},
                                            entorno={'MAIN_VERDE_YA_ESPERADO': 'true'})
        self.assertEqual((rc, len(llamadas)), (0, 1), 'si ya pasa sobre este HEAD, la carga sigue')
        rc, _, llamadas, _ = self.comprobar([[run(3, status='in_progress', conclusion=''), run(2)]],
                                            entorno={'MAIN_VERDE_YA_ESPERADO': 'true'})
        self.assertEqual((rc, llamadas), (0, []), 'con la anterior verde no repite nada')

    def test_el_workflow_pasa_la_espera_hecha(self):
        wf = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        paso = wf.split('name: Main must pass its contracts', 1)[1].split('- name:', 1)[0]
        self.assertIn("MAIN_VERDE_YA_ESPERADO: ${{ needs.contratos.result == 'success'", paso)

    def test_git_colgado_falla_rapido_en_toda_la_carga(self):
        # r31 (02/12): sin esto, un push/fetch atascado se come el límite del job y la carga queda como corte.
        import yaml
        env = yaml.safe_load((ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8'))['env']
        self.assertEqual(env['GIT_TERMINAL_PROMPT'], '0')
        self.assertGreater(int(env['GIT_HTTP_LOW_SPEED_LIMIT']), 0)
        self.assertLessEqual(int(env['GIT_HTTP_LOW_SPEED_TIME']), 300)

    def test_los_restos_de_repetir_contratos_no_llegan_a_la_carga(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)

            def git(*orden):
                return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *orden], cwd=raiz,
                                      check=True, capture_output=True, text=True).stdout
            git('init', '-q')
            (raiz / '.gitignore').write_text('generado/\n', encoding='utf-8')
            (raiz / 'pagina.html').write_text('bien\n', encoding='utf-8')
            git('add', '-A')
            git('commit', '-qm', 'base')
            self.assertEqual(mv.limpiar_arbol(raiz, [].append), [])
            (raiz / 'pagina.html').write_text('a medias\n', encoding='utf-8')
            for carpeta in ('.pagefind.staging-1', 'generado'):
                (raiz / carpeta).mkdir()
                (raiz / carpeta / 'x').write_text('x', encoding='utf-8')
            avisos = []
            self.assertEqual(sorted(mv.limpiar_arbol(raiz, avisos.append)), ['.pagefind.staging-1/', 'pagina.html'])
            self.assertIn('pagina.html', avisos[0])
            self.assertEqual(git('status', '--porcelain'), '')
            self.assertEqual((raiz / 'pagina.html').read_text(encoding='utf-8'), 'bien\n')
            self.assertTrue((raiz / 'generado/x').exists())  # lo ignorado (dependencias, páginas) se queda

    def test_las_canceladas_no_cuentan(self):
        self.assertEqual(mv.estado([run(3, conclusion='cancelled'), run(2, conclusion='failure'), run(1)])[0], 'rojo')
        self.assertEqual(mv.estado([run(3, conclusion='cancelled'), run(2)])[0], 'verde')
        self.assertEqual(mv.estado([])[0], 'desconocido')

    def test_la_ultima_cancelada_avisa_de_que_main_no_esta_comprobado(self):
        rc, salida, _, _ = self.comprobar([[run(3, conclusion='cancelled'), run(2)]])
        self.assertEqual(rc, 0)
        self.assertIn('sin comprobar', salida)
        self.assertNotIn('sin comprobar', self.comprobar([[run(3), run(2, conclusion='cancelled')]])[1])

    def test_cada_orden_de_contratos_tiene_su_job_y_un_limite_holgado(self):
        import yaml
        job = yaml.safe_load((ROOT / '.github/workflows/main-contratos.yml').read_text(encoding='utf-8'))['jobs']['contratos']
        self.assertGreaterEqual(job['timeout-minutes'], 180)
        self.assertFalse(job['strategy']['fail-fast'])
        self.assertEqual(len(job['strategy']['matrix']['orden']), 3)
        self.assertEqual(sum('run-' in p.get('run', '') or 'matrix.orden' in p.get('run', '') for p in job['steps']), 1)

    def test_falla_abierto(self):
        def rota():
            raise RuntimeError('gh caído')
        self.assertEqual(mv.comprobar(rota, imprimir=lambda *_: None, entorno={}), 0)
        self.assertEqual(self.comprobar([[run(2, conclusion='failure')]], firmas=[])[0], 0, 'sin FALLA legible')
        self.assertEqual(self.comprobar([[]])[0], 0, 'sin el flujo')

    def test_modos(self):
        self.assertEqual([mv.modo_de(f) for f in ('tests/test-a.py', 'tests/test_b.py', 'tests/c.mjs')],
                         ['script', 'unittest', 'node'])

    def test_la_firma_bloquea_el_reintento_con_el_mismo_codigo(self):
        """La firma de un fallo determinista la lee `cerrar` y la respeta el reintento."""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, noche.FALLO).write_text(json.dumps(
                {'clase': noche.DETERMINISTA, 'firma': 'main rojo: tests/test_roto.py'}), encoding='utf-8')
            import os
            viejo = os.environ.get('RUNNER_TEMP')
            os.environ['RUNNER_TEMP'] = tmp
            try:
                clase, firma = noche._fallo_anotado()
            finally:
                if viejo is None:
                    os.environ.pop('RUNNER_TEMP')
                else:
                    os.environ['RUNNER_TEMP'] = viejo
        self.assertEqual((clase, firma), (noche.DETERMINISTA, 'main rojo: tests/test_roto.py'))

    def test_la_espera_no_gasta_el_tiempo_de_la_carga(self):
        sync = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        espera, carga = sync.split('\n  contratos:\n', 1)[1].split('\n  intake:\n', 1)
        self.assertIn('main_verde.py --esperar', espera)
        self.assertIn('continue-on-error: true', espera)
        self.assertNotIn('PUBLICAR_HASTA', espera)
        self.assertIn('needs: [clock, contratos]', carga)
        # Sin !cancelled(), un ensayo (contratos saltado) dejaría intake saltado.
        self.assertRegex(carga, r'if: \$\{\{ !cancelled\(\) && needs\.clock')

    def test_comprobacion_vieja_de_otro_commit_se_relanza(self):
        """23/12: el cron de las 21:20 no saltó y la carga dio por buena la verde de las 17:10 (#2811, #2796)."""
        ahora = datetime(2026, 12, 23, 22, 20, tzinfo=timezone.utc)
        vieja = [run(1, creado='2026-12-23T17:10:58Z')]
        despachos = []
        refrescar = lambda runs, cabeza: mv.refrescar(runs, cabeza, lambda: despachos.append(1), lambda *_: None, ahora)
        self.assertTrue(refrescar(vieja, 'f' * 40))
        self.assertFalse(refrescar(vieja, run(1)['headSha']))  # ya comprobado este commit
        self.assertFalse(refrescar([run(1, creado='2026-12-23T20:30:00Z')], 'f' * 40))  # reciente: vale
        self.assertFalse(refrescar([run(2, status='in_progress', conclusion='')] + vieja, 'f' * 40))  # ya en curso
        self.assertTrue(refrescar([], 'f' * 40))  # ninguna terminada
        self.assertFalse(refrescar(vieja, ''))  # sin HEAD conocido no decide
        self.assertEqual(len(despachos), 2)

        def sin_permiso():
            raise RuntimeError('403')
        self.assertFalse(mv.refrescar(vieja, 'f' * 40, sin_permiso, lambda *_: None, ahora))

    def test_el_job_de_espera_puede_relanzar_los_contratos(self):
        sync = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        espera = sync.split('\n  contratos:\n', 1)[1].split('\n  intake:\n', 1)[0]
        self.assertIn('actions: write', espera)

    def test_esperar_no_decide(self):
        rojo = [dict(databaseId=1, status='completed', conclusion='failure', createdAt='a')]
        curso = [dict(databaseId=1, status='in_progress', conclusion='', createdAt='a')]
        dormido, lecturas = [], [curso, rojo]
        self.assertEqual(mv.esperar(lambda: lecturas.pop(0), dormido.append, lambda: 0, lambda *_: None)[0], 'rojo')
        self.assertEqual(dormido, [mv.CADA_S])

        def caido():
            raise OSError('gh')
        self.assertIsNone(mv.esperar(caido, dormido.append, lambda: 0, lambda *_: None))

    def test_cableado_antes_de_consultar_las_fuentes(self):
        sync = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        self.assertIn('python scripts/main_verde.py', sync)
        orden = [sync.index(x) for x in ('noche.py abrir', 'npm ci', 'main_verde.py\n', 'refresh-reading-catalogue.py --publish')]
        self.assertEqual(orden, sorted(orden))
        paso = sync.split('name: Main must pass its contracts', 1)[1].split('- name:', 1)[0]
        self.assertIn("steps.libro.outputs.cargar == 'true'", paso)
        self.assertIn('!inputs.dry_run', paso)
        self.assertIn('GH_TOKEN', paso)


class CargaDiferidaTest(unittest.TestCase):
    """CI-026: con main sin comprobar y otro reloj detrás esta noche, la carga se difiere en vez de fallar abierta."""

    def comprobar(self, lecturas, reloj_cron='17 22 * * *', evento='schedule', firmas=(), rc_test=1,
                  ahora=datetime(2026, 12, 6, 22, 40, tzinfo=timezone.utc)):
        with tempfile.TemporaryDirectory() as tmp:
            salida_gh = Path(tmp, 'out')
            entorno = {'RUNNER_TEMP': tmp, 'GITHUB_OUTPUT': str(salida_gh), 'EVENTO': evento, 'RELOJ': reloj_cron,
                       'MAIN_VERDE_YA_ESPERADO': 'true'}
            salida = []
            rc = mv.comprobar(lecturas, lambda _id: list(firmas), lambda cmd, _tiempo: (rc_test, 'traza'), lambda _s: None,
                              lambda: 0, salida.append, entorno, existe=lambda f: True, ahora=ahora)
            diferida = Path(tmp, mv.DIFERIDA).is_file()
            out = salida_gh.read_text(encoding='utf-8') if salida_gh.exists() else ''
            return rc, diferida, out, '\n'.join(salida)

    def test_main_sin_comprobar_con_otro_reloj_difiere(self):
        def caido():
            raise RuntimeError('gh caído')
        casos = {'en curso': lambda: [run(3, status='in_progress', conclusion='')],
                 'gh caído': caido,
                 'sin ejecuciones': lambda: [],
                 'cancelada sin sustituta': lambda: [run(3, conclusion='cancelled'), run(2)]}
        for nombre, lectura in casos.items():
            with self.subTest(nombre):
                rc, diferida, out, salida = self.comprobar(lectura)
                self.assertEqual((rc, diferida), (0, True))
                self.assertIn('diferida=true', out)
                self.assertIn('Carga diferida', salida)

    def test_verde_o_rojo_no_difieren(self):
        rc, diferida, out, _ = self.comprobar(lambda: [run(3), run(2, conclusion='cancelled')])
        self.assertEqual((rc, diferida, out), (0, False, ''))
        rc, diferida, _, _ = self.comprobar(lambda: [run(3, conclusion='failure')], firmas=['tests/test_roto.py'])
        self.assertEqual((rc, diferida), (0, False), 'main rojo ni para ni difiere la carga')

    def test_en_curso_con_una_anterior_terminada_no_difiere(self):
        # 25/12: con fusiones seguidas siempre hay una comprobación en curso; diferir dejaba la noche sin carga.
        for previa in ('success', 'failure'):
            with self.subTest(previa):
                rc, diferida, out, _ = self.comprobar(
                    lambda previa=previa: [run(3, status='in_progress', conclusion=''), run(2, conclusion=previa)],
                    firmas=['tests/test_roto.py'])
                self.assertEqual((rc, diferida, out), (0, False, ''))

    def test_ultimo_reloj_respaldo_y_despachos_no_difieren(self):
        en_curso = lambda: [run(3, status='in_progress', conclusion='')]  # noqa: E731
        for reloj_cron, evento in (('17 1 * * *', 'schedule'), ('', 'workflow_dispatch'), ('17 22 * * *', 'push')):
            with self.subTest(reloj_cron=reloj_cron, evento=evento):
                rc, diferida, out, _ = self.comprobar(en_curso, reloj_cron, evento)
                self.assertEqual((rc, diferida, out), (0, False, ''), 'sin otro reloj: falla abierto como antes')

    def test_reloj_retrasado_mas_alla_del_siguiente_no_difiere(self):
        # Codex P2 en #1900: un 00:17 que arranca tarde (pasadas las 03:17) es ya la última oportunidad.
        en_curso = lambda: [run(3, status='in_progress', conclusion='')]  # noqa: E731
        # La noche cruza la medianoche UTC (21/12): un 23:47 que arranca a las 00:30 aún tiene detrás el 01:17.
        casos = (('17 22 * * *', datetime(2026, 12, 7, 23, 46, tzinfo=timezone.utc), True),
                 ('17 22 * * *', datetime(2026, 12, 7, 23, 47, tzinfo=timezone.utc), False),
                 ('17 22 * * *', datetime(2026, 12, 8, 1, 30, tzinfo=timezone.utc), False),
                 ('47 23 * * *', datetime(2026, 12, 7, 23, 50, tzinfo=timezone.utc), True),
                 ('47 23 * * *', datetime(2026, 12, 8, 0, 30, tzinfo=timezone.utc), True),
                 ('47 23 * * *', datetime(2026, 12, 8, 1, 17, tzinfo=timezone.utc), False),
                 ('47 23 * * *', datetime(2026, 12, 8, 8, 28, tzinfo=timezone.utc), False))
        for reloj_cron, ahora, difiere in casos:
            with self.subTest(reloj_cron=reloj_cron, ahora=ahora.time()):
                rc, diferida, _, _ = self.comprobar(en_curso, reloj_cron, ahora=ahora)
                self.assertEqual((rc, diferida), (0, difiere))

    def test_reloj_con_siguiente_son_todos_los_crons_menos_el_ultimo(self):
        import yaml
        wf = yaml.safe_load((ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8'))
        # La de mediodía no es un reloj de la noche: carga siempre y nunca difiere.
        crons = [c['cron'] for c in wf[True]['schedule'] if c['cron'] != '17 11 * * *']
        por_hora = sorted(crons, key=lambda c: mv.minuto_de_noche(int(c.split()[1]), int(c.split()[0])))
        self.assertEqual(sorted(mv.RELOJ_CON_SIGUIENTE), sorted(por_hora[:-1]))
        for actual, siguiente in zip(por_hora, por_hora[1:]):
            minuto, hora = siguiente.split()[:2]
            self.assertEqual(mv.RELOJ_CON_SIGUIENTE[actual], (int(hora), int(minuto)))

    def test_salida_ilegible_no_deja_marca_de_aplazada(self):
        # CodeRabbit en #1900: si falla la salida tras escribir la marca, la carga sigue y no puede quedar «aplazada».
        with tempfile.TemporaryDirectory() as tmp:
            entorno = {'RUNNER_TEMP': tmp, 'GITHUB_OUTPUT': tmp}  # un directorio: open() da OSError
            self.assertFalse(mv.diferir('prueba', entorno, lambda _s: None))
            self.assertFalse(Path(tmp, mv.DIFERIDA).exists())

    def test_el_libro_apunta_aplazada_la_carga_diferida(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            viejo = os.environ.get('RUNNER_TEMP')
            os.environ['RUNNER_TEMP'] = tmp
            try:
                informe = Path(tmp, 'no-hay.json')
                self.assertFalse(noche._aplazada(informe))
                Path(tmp, noche.DIFERIDA).write_text('{}', encoding='utf-8')
                self.assertTrue(noche._aplazada(informe))
            finally:
                if viejo is None:
                    os.environ.pop('RUNNER_TEMP')
                else:
                    os.environ['RUNNER_TEMP'] = viejo
        self.assertEqual(noche.DIFERIDA, mv.DIFERIDA)

    def test_aplazada_no_cuenta_como_fallida_y_el_siguiente_reloj_carga(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 7, 0, 30, tzinfo=timezone.utc)
        cargar, _, libro = noche.abrir(None, now, 10, 1, 'a' * 40, 'cron')
        self.assertTrue(cargar)
        libro = noche.cerrar(libro, now, 10, 1, 'aplazado')
        cargar, porque = noche.decidir(libro, now.replace(hour=1, minute=50))
        self.assertTrue(cargar, porque)
        self.assertEqual(noche.resumen(libro, now)['fallidos'], 0)

    def test_cableado_en_el_workflow(self):
        sync = (ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8')
        espera = sync.split('\n  contratos:\n', 1)[1].split('\n  intake:\n', 1)[0]
        paso = sync.split('name: Main must pass its contracts', 1)[1].split('- name:', 1)[0]
        carga = sync.split('name: Discover, validate and publish through protected main', 1)[1].split('- name:', 1)[0]
        for bloque in (espera, paso):
            self.assertIn('EVENTO: ${{ github.event_name }}', bloque)
            self.assertIn('RELOJ: ${{ github.event.schedule }}', bloque)
        self.assertIn('id: main', paso)
        self.assertIn("steps.main.outputs.diferida != 'true'", carga)


if __name__ == '__main__':
    unittest.main()
