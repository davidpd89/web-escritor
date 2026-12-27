"""Las convocatorias de la BDNS se leen por su API: plazo, bases y nombre del premio. Datos sintéticos, sin red."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import radar_bdns  # noqa: E402
import reverify_radar  # noqa: E402

URL = 'https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/938125'
FICHA = {'descripcion': 'CONVOCATORIA PREMIO " JUAN VALERA " 2027 NOVELA', 'organo': {'nivel3': 'AYUNTAMIENTO DE CABRA'},
         'fechaFinSolicitud': None, 'textFin': 'EL 8 DE ENERO DE 2027',
         'documentos': [{'id': 1, 'descripcion': 'declaracion responsable'}, {'id': 2, 'descripcion': 'Convocatoria en español'}]}


class BdnsTest(unittest.TestCase):
    def test_solo_reconoce_sus_paginas(self):
        self.assertEqual(radar_bdns.numero(URL), '938125')
        self.assertEqual(radar_bdns.numero('https://ejemplo.es/convocatorias/938125'), '')

    def test_plazo_de_la_ficha_o_de_su_texto_sin_calcular_dias(self):
        self.assertEqual(radar_bdns.fecha_fin(FICHA), '2027-01-08')
        self.assertEqual(radar_bdns.fecha_fin({'fechaFinSolicitud': '2027-05-30', 'textFin': '1 de enero de 2028'}), '2027-05-30')
        for texto in ('20 días hábiles desde la publicación', 'Del 1 de enero de 2027 al 5 de febrero de 2027', 'el 31 de febrero de 2027', None):
            self.assertEqual(radar_bdns.fecha_fin({'textFin': texto}), '', texto)

    def test_nombre_del_premio_sin_expediente_ni_gritos(self):
        for crudo, limpio in (
                ('PREMIO DE POESIA BLAS DE OTERO-ANGELA FIGUERA 2027', 'Premio de Poesía Blas de Otero-Ángela Figuera 2027'),
                ('BASES: XXXV Certamen Literario “Helénides de Salamina” de Casar', 'XXXV Certamen Literario “Helénides de Salamina” de Casar'),
                ('ANUNCIO BASES CONCURSO LITERARIO RELATOS CORTOS', 'Concurso Literario Relatos Cortos'),
                ('Convocatoria y bases del VII premio de novela', 'VII premio de novela'),
                ('Subvenciones a la creación literaria', '')):
            self.assertEqual(radar_bdns.titulo(crudo), limpio)

    def test_la_verificacion_lee_la_ficha_y_las_bases(self):
        def abrir(url):
            if 'numConv=938125' in url:
                return json.dumps(FICHA).encode()
            self.assertTrue(url.endswith('idDocumento=2'), 'no se leen las declaraciones responsables')
            return b'%PDF-'

        texto = radar_bdns.en_texto('938125', abrir, lambda _: 'Bases del premio de novela.')
        self.assertIn('Bases del premio de novela.', texto)
        self.assertTrue(reverify_radar.fecha_en_texto(texto, '2027-01-08'))


if __name__ == '__main__':
    unittest.main()
