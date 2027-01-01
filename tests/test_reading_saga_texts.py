"""Texto propio de las páginas de saga: qué se pide, qué se acepta y dónde se publica."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_saga_texts_test', ROOT / 'scripts/reading-saga-texts.py')
sa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sa)

FRASE = 'La historia sigue a la familia Alder en el pueblo de Lindes y reúne en cada libro a un hermano distinto. '


def libro(n, titulo):
    return {'id': f'isbn-{n}', 'titulo': titulo, 'autores': ['Autora Sintética'], 'sinopsis': FRASE * 6, 'fecha_publicacion': '2024-03-01'}


def saga(*titulos):
    return {'slug': 'los-alder', 'nombre': 'Los Alder', 'autores': ['Autora Sintética'], 'homonima': False,
            'entregas': [{'numero': n, 'libro': (b := libro(n, t)), 'ediciones': [b]} for n, t in enumerate(titulos, 1)]}


def respuesta(**cambios):
    return {'slug': 'los-alder', 'identificado': True,
            'intro': 'Los Alder es una saga familiar de Autora Sintética ambientada en un pueblo de montaña. ' + FRASE,
            'argumento': FRASE * 6, 'orden_lectura': FRASE * 2, 'para_quien': FRASE * 2,
            'entregas': [{'id': 'el-valle', 'texto': 'Clara Alder vuelve al valle para vender la casa y encuentra las cartas de su abuelo.'},
                         {'id': 'inventado', 'texto': FRASE}],
            'faq': [{'pregunta': '¿Dónde transcurre la saga?', 'respuesta': 'Transcurre en Lindes, un pueblo de montaña inventado.'},
                    {'pregunta': '¿Se repiten los protagonistas?', 'respuesta': 'Cada libro sigue a un hermano Alder distinto.'},
                    {'pregunta': '¿Por qué libro empiezo?', 'respuesta': 'Empieza por El valle, que presenta a los hermanos.'}],
            'fuentes': [{'titulo': 'Wikipedia', 'url': 'https://es.wikipedia.org/wiki/Los_Alder'},
                        {'titulo': 'Autora Sintética', 'url': 'https://www.autorasintetica.es/los-alder/'}], **cambios}


class TextosDeSaga(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.saga = saga('El valle', 'La cumbre', 'El río')
        self.p = sa._payload(self.saga)

    def guarda(self, **cambios):
        texto, errores = sa.validate(self.p, respuesta(**cambios))
        self.assertEqual(errores, [])
        carpeta = self.dir / sa.PUBLISHED
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / 'los-alder.json').write_text(json.dumps(texto, ensure_ascii=False), encoding='utf-8')
        return texto

    def test_cada_entrega_tiene_una_clave_que_no_depende_de_la_edicion_ni_se_repite(self):
        self.assertEqual([x['id'] for x in self.p['libros']], ['el-valle', 'la-cumbre', 'el-rio'])
        iguales = sa.catalogue.saga_claves(saga('El valle', 'El valle', 'El río'))
        self.assertEqual(len(set(iguales)), 3)

    def test_se_quedan_solo_las_entregas_de_la_saga_y_las_preguntas_que_no_contesta_ya_la_pagina(self):
        texto, errores = sa.validate(self.p, respuesta())
        self.assertEqual(errores, [])
        self.assertEqual([x['id'] for x in texto['entregas']], ['el-valle'])
        self.assertEqual([x['pregunta'] for x in texto['faq']], ['¿Dónde transcurre la saga?', '¿Se repiten los protagonistas?'])

    def test_rechaza_otra_saga_y_un_texto_sin_fuentes(self):
        self.assertTrue(sa.validate(self.p, respuesta(slug='otra'))[1])
        self.assertTrue(any('fuentes' in e for e in sa.validate(self.p, respuesta(fuentes=[]))[1]))
        self.assertTrue(any('intro' in e for e in sa.validate(self.p, respuesta(intro=FRASE * 3))[1]))

    def test_la_pagina_lee_lo_guardado_e_ignora_lo_roto(self):
        self.guarda()
        (self.dir / sa.PUBLISHED / 'rota.json').write_text('{"slug": "rota"}', encoding='utf-8')
        with mock.patch('builtins.print') as aviso:
            textos = sa.catalogue.load_saga_texts(self.dir)
        self.assertEqual(list(textos), ['los-alder'])
        self.assertIn('rota.json', aviso.call_args[0][0])

    def test_publicar_copia_solo_lo_que_sigue_siendo_de_esa_saga(self):
        out = self.dir / 'out'
        out.mkdir()
        texto, _ = sa.validate(self.p, respuesta())
        base = {**texto, 'fecha_revision': '2026-12-31', 'origen': 'chatgpt-web'}
        (out / 'los-alder.json').write_text(json.dumps({**base, 'fuente_hash': sa.source_hash(self.p)}), encoding='utf-8')
        (out / 'desaparecida.json').write_text(json.dumps({**base, 'slug': 'desaparecida', 'fuente_hash': 'x'}), encoding='utf-8')
        with mock.patch.object(sa, '_sagas', return_value=[self.p]):
            self.assertEqual(sa.copy_valid(self.dir / 'main', out), 1)
        self.assertEqual([r.name for r in (self.dir / 'main' / sa.PUBLISHED).iterdir()], ['los-alder.json'])

    def test_la_lista_de_sagas_se_saca_una_vez_al_dia(self):
        out = self.dir / 'out'
        with mock.patch.object(sa, '_sagas', return_value=[self.p]) as sacar:
            self.assertEqual(sa.candidatas(5, out, self.dir / 'state.json'), [self.p])
            self.assertEqual(sa.candidatas(5, out, self.dir / 'state.json'), [self.p])
        sacar.assert_called_once()

    def test_los_textos_publicados_pasan_el_control_de_hoy(self):
        carpeta = ROOT / sa.PUBLISHED
        with mock.patch('builtins.print') as aviso:
            leidos = sa.catalogue.load_saga_texts(ROOT)
        self.assertEqual(len(leidos), len(list(carpeta.glob('*.json'))), [c.args[0] for c in aviso.call_args_list][:5])


if __name__ == '__main__':
    unittest.main()
