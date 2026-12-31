"""«¿Está en castellano o en español latino?»: el dato va por el código del enlace, y sin dato no se dice nada."""
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audiolibros_idioma  # noqa: E402
from test_book_jsonld_formatos_saga import HOY, builder, ficha, formato  # noqa: E402


class AcentoAudiolibro(unittest.TestCase):
    def libro(self):
        return ficha('audio', [formato('tapa-blanda', 2, 1995), formato('audiolibro', 1, 1299)])

    def codigo(self, libro):
        return re.search(r'/dp/([A-Z0-9]{10})', builder.digital_offer(libro, 'audiolibro')['url'])[1]

    def textos(self, datos):
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, '_acentos_audiolibro', lambda: datos):
            return ' '.join(map(str, builder.book_faq(self.libro()))), dict(builder.amazon_edition_rows(self.libro()))

    def test_dice_el_acento_de_la_grabacion_enlazada(self):
        faq, filas = self.textos({self.codigo(self.libro()): 'latino'})
        self.assertIn('está en español latino, según Audible', faq)
        self.assertEqual(filas['Voz del audiolibro'], 'Español latino')

    def test_otra_grabacion_o_sin_dato_no_dice_nada(self):
        for datos in ({}, {'B000000000': 'castellano'}):
            faq, filas = self.textos(datos)
            self.assertNotIn('en español latino', faq)
            self.assertNotIn('Voz del audiolibro', filas)

    def test_la_grabacion_en_otra_lengua_no_se_ofrece(self):
        libro = {**self.libro(), 'narradores': ['Jonathan Davis'], 'duracion_audiolibro_min': 816}
        with mock.patch.object(builder, '_acentos_audiolibro', lambda: {self.codigo(libro): 'en'}):
            builder.sin_audiolibros_de_otra_lengua([libro])
        self.assertEqual([o['formato'] for o in libro['formatos_compra']], ['tapa-blanda'])
        self.assertNotIn('narradores', libro)

    def test_la_pagina_del_acento_lista_cada_grabacion_una_vez(self):
        libro = self.libro()
        with mock.patch.object(builder, '_acentos_audiolibro', lambda: {self.codigo(libro): 'latino'}):
            self.assertEqual([b['id'] for b in builder.accent_books([libro, {**libro, 'id': 'otra-edicion'}], 'latino')], [libro['id']])
            self.assertEqual(builder.accent_books([libro], 'castellano'), [])
            self.assertIn('/audiolibros/en-espanol-latino/', builder.acento_enlazado(libro, 'Español latino'))

    def test_el_boton_de_audible_dice_el_acento(self):
        libro = self.libro()
        with mock.patch.object(builder, '_acentos_audiolibro', lambda: {self.codigo(libro): 'castellano'}):
            self.assertIn('En castellano, con la prueba gratis', builder.trial_links(libro, {}))
        with mock.patch.object(builder, '_acentos_audiolibro', dict):
            self.assertIn('Escúchalo con la prueba gratis', builder.trial_links(libro, {}))

    def test_ofrece_la_grabacion_castellana_si_enlazamos_la_latina(self):
        libro = self.libro()
        codigo = self.codigo(libro)
        otra = {codigo: {'codigo': 'B0CASTELLA', 'voces': ['Emma Vilarasau', 'Daniel Muelas', 'Otra'], 'minutos': 101}}
        with mock.patch.object(builder, '_audiolibros_castellanos', lambda: otra):
            faq, filas = self.textos({codigo: 'latino'})
            self.assertIn('También hay una en castellano, con la voz de Emma Vilarasau y Daniel Muelas.', faq)
            self.assertEqual(filas['Audiolibro en castellano'], 'Con la voz de Emma Vilarasau y Daniel Muelas (1 h 41 min)')
            with mock.patch.object(builder, '_acentos_audiolibro', lambda: {codigo: 'latino'}):
                self.assertIn('/dp/B0CASTELLA?tag=', builder.castellano_enlazado(libro, 'x'))
            faq, filas = self.textos({codigo: 'castellano'})  # si ya enlazamos la castellana, sobra
            self.assertNotIn('También hay una en castellano', faq)
            self.assertNotIn('Audiolibro en castellano', filas)

    def test_los_castellanos_guardados_estan_completos(self):
        # 31/12: el acento lo reescribe la carga cada noche; si reclasifica una grabación, el builder la descarta
        # (test_la_castellana_reclasificada_no_se_ofrece) en vez de poner main en rojo. Aquí, solo la forma.
        ruta = builder.ROOT / 'data/reading-audiolibros-castellanos.json'
        for latino, otra in json.loads(ruta.read_text(encoding='utf-8')).items():
            self.assertTrue(re.fullmatch(r'[A-Z0-9]{10}', latino), latino)
            self.assertTrue(re.fullmatch(r'[A-Z0-9]{10}', otra['codigo']) and otra['voces'] and otra['minutos'] > 0, otra)

    def test_la_castellana_reclasificada_no_se_ofrece(self):
        libro = self.libro()
        codigo = self.codigo(libro)
        otra = {codigo: {'codigo': 'B0CASTELLA', 'voces': ['Jorge González'], 'minutos': 267}}
        with mock.patch.object(builder, '_audiolibros_castellanos', lambda: otra):
            with mock.patch.object(builder, '_acentos_audiolibro', lambda: {codigo: 'latino', 'B0CASTELLA': 'latino'}):
                self.assertIsNone(builder.audiolibro_castellano(libro))
            faq, filas = self.textos({codigo: 'latino', 'B0CASTELLA': 'latino'})
            self.assertNotIn('También hay una en castellano', faq)
            self.assertNotIn('Audiolibro en castellano', filas)
            with mock.patch.object(builder, '_acentos_audiolibro', lambda: {codigo: 'latino'}):
                self.assertEqual(builder.audiolibro_castellano(libro)['codigo'], 'B0CASTELLA')

    def test_el_fichero_solo_tiene_acentos_conocidos(self):
        datos = json.loads((builder.ROOT / 'data/reading-audiolibros.json').read_text(encoding='utf-8'))
        self.assertTrue(datos)
        self.assertLessEqual(set(datos.values()), set(builder.ACENTOS_AUDIOLIBRO) | set(audiolibros_idioma.LENGUAS.values()) | {audiolibros_idioma.OTRA})
        self.assertTrue(all(re.fullmatch(r'[A-Z0-9]{10}', k) for k in datos))


if __name__ == '__main__':
    unittest.main()
