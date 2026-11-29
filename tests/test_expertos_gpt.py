"""expertos_gpt: responde las preguntas de los runs de main y no da por hecho lo que no se publicó."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import expertos_gpt as eg  # noqa: E402

VALIDA = ('ChatGPT dijo:\njson\n{"issues": [{"titulo": "t", "evidencia": "e", "impacto": "i", "arreglo": "a", '
          '"comprobar": "c"}]}')


class ExpertosGptTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        (self.dir / 'consulta.mjs').write_text('', encoding='utf-8')
        for objeto, k, v in ((eg, 'ESTADO', self.dir / 'e' / 'hechos.json'), (eg, 'CONSULTA', self.dir / 'consulta.mjs'),
                             (eg.emp, 'DATOS', self.dir.resolve())):
            p = mock.patch.object(objeto, k, v)
            p.start()
            self.addCleanup(p.stop)

    def gh(self, *args):
        if args[:2] == ('run', 'list'):
            if 'main' in args:
                return '[{"databaseId": 2}, {"databaseId": 1}]'
            return '[{"databaseId": 7}, {"databaseId": 2}]'   # 7: de otra rama, solo con --run
        if args[0] == 'api':
            return '{"artifacts": [{"id": 1, "name": "empleados-seo", "expired": false}]}'
        if args[:2] == ('run', 'download'):
            (Path(args[-1]) / 'pregunta.txt').write_text('pregunta', encoding='utf-8')
        return ''

    def pasar(self, respuesta, *argv):
        efecto = {'side_effect': respuesta} if isinstance(respuesta, Exception) else {'return_value': respuesta}
        with mock.patch.object(eg, 'gh', self.gh), mock.patch.object(eg, 'consultar', **efecto) as c, \
                mock.patch.object(eg.emp, 'publicar', return_value=['seo: t']) as p:
            return eg.main(list(argv)), c, p

    def test_responde_y_no_repite(self):
        codigo, c, p = self.pasar(VALIDA)
        self.assertEqual((codigo, c.call_count, p.call_count), (0, 2, 2))
        codigo, c, _ = self.pasar(VALIDA)
        self.assertEqual((codigo, c.call_count), (0, 0))

    def test_respuesta_sin_json_se_reintenta(self):
        for mala in ('OK', 'ChatGPT dijo:\nno puedo', '{"otra": 1}', RuntimeError('Edge cerrado')):
            codigo, _, p = self.pasar(mala)
            self.assertEqual((codigo, p.call_count), (1, 0), mala)
        self.assertFalse(eg.ESTADO.exists())
        self.assertEqual(self.pasar(VALIDA)[0], 0)

    def test_lista_vacia_es_respuesta(self):
        codigo, _, p = self.pasar('{"issues": []}')
        self.assertEqual((codigo, p.call_args.args[0]), (0, []))

    def test_issue_no_creada_no_marca(self):
        def gh(*args):
            if args[:2] == ('issue', 'list'):
                return '[]'
            if 'POST' in args:
                raise RuntimeError('gh api -X: 502')
            return self.gh(*args)
        with mock.patch.object(eg.emp, '_gh', gh), mock.patch.object(eg, 'consultar', return_value=VALIDA):
            self.assertEqual(eg.main([]), 1)
        self.assertFalse(eg.ESTADO.exists())

    def test_publicacion_a_medias_reusa_la_respuesta(self):
        argv = ['--run', '7']
        with mock.patch.object(eg, 'gh', self.gh), \
                mock.patch.object(eg, 'consultar', side_effect=[VALIDA, AssertionError('no se pregunta otra vez')]), \
                mock.patch.object(eg.emp, 'publicar', side_effect=[RuntimeError('502'), ['seo: t']]) as p:
            self.assertEqual([eg.main(argv), eg.main(argv)], [1, 0])
        self.assertEqual(p.call_args_list[0].args[0], p.call_args_list[1].args[0])
        self.assertEqual([f.name for f in eg.ESTADO.parent.iterdir()], ['hechos.json'])

    def test_sin_run_pedido_solo_main(self):
        _, c, _ = self.pasar(VALIDA)
        self.assertEqual(c.call_count, 2)
        self.assertNotIn('7', eg.ESTADO.read_text(encoding='utf-8'))

    def test_run_ajeno_al_workflow_no_se_lee(self):
        with self.assertRaises(SystemExit):
            self.pasar(VALIDA, '--run', '99')

    def test_dry_no_marca(self):
        self.pasar(VALIDA, '--dry', '--run', '7')
        self.assertFalse(eg.ESTADO.exists())

    def test_sin_conductor_no_hace_nada(self):
        eg.CONSULTA.unlink()
        codigo, c, _ = self.pasar(VALIDA)
        self.assertEqual((codigo, c.call_count), (0, 0))

    def test_artefacto_ajeno_o_caducado(self):
        for cuerpo in ('{"artifacts": [{"id": 1, "name": "empleados-otro", "expired": false}]}',
                       '{"artifacts": [{"id": 1, "name": "empleados-seo", "expired": true}]}', '{"artifacts": []}'):
            with mock.patch.object(eg, 'gh', return_value=cuerpo):
                self.assertIsNone(eg.rol_del_artefacto(1))


if __name__ == '__main__':
    unittest.main()
