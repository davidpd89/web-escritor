"""Contrato de scripts/reading_evidence.py (D4, tarea 1): estado de cada bloque según la evidencia que cita.

Los tres primeros casos son las frases reales del informe .ci/posicionamiento-d4-2026-12-23.md, con las evidencias
que citan en data/reading-texts; las fichas son sintéticas."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_evidence', ROOT / 'scripts' / 'reading_evidence.py')
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

SIN_SINOPSIS = {'id': 'isbn-9788400000001', 'isbn13': '9788400000001', 'estado': 'publicado',
                'descripcion_breve': 'Edición en castellano, en tapa dura. Consta de 176 páginas.'}
CON_SINOPSIS = {**SIN_SINOPSIS, 'sinopsis_tipo': 'extracto_editorial',
                'sinopsis_completa': 'Una nueva traducción de Ana Pérez, con prólogo de la autora y notas de la editora, '
                                     'recupera la novela que cuenta el último verano de dos hermanas en un pueblo del Bierzo.'}


def bloque(modulo, texto, *evidencias):
    return {'modulo': modulo, 'texto': texto, 'evidencias': list(evidencias)}


class ReadingEvidenceTest(unittest.TestCase):
    def test_ejemplos_reales_del_informe_son_suppress(self):
        casos = [
            bloque('para_quien', 'El título identifica Harry Potter y el cáliz de fuego como el n.º 4 de Harry Potter, '
                   'por lo que permite situar esta obra de J.K. Rowling dentro de la serie.', 'titulo', 'autores', 'categorias'),
            bloque('que_formato_elegir', 'La tapa dura protege el lomo para subrayado y consulta repetida como volumen de '
                   'referencia.', 'titulo', 'autores', 'formatos_disponibles', 'editorial', 'numero_paginas', 'idioma'),
            bloque('para_quien', 'Óscar López Aguilera presenta en el subtítulo una guía sin filtros para montar un negocio.',
                   'autores', 'titulo'),
        ]
        for b in casos:
            with self.subTest(texto=b['texto'][:40]):
                self.assertEqual(ev.clasificar(b, SIN_SINOPSIS)[0], 'suppress')

    def test_la_descripcion_de_plantilla_no_cuenta_como_sinopsis(self):
        """reading-texts.py llama «sinopsis_editorial» a la descripción base cuando no hay sinopsis: no es evidencia."""
        b = bloque('para_quien', 'Encaja con lectores que buscan un ensayo breve.', 'sinopsis_editorial', 'numero_paginas')
        self.assertEqual(ev.clasificar(b, SIN_SINOPSIS)[0], 'suppress')

    def test_esta_edicion_con_extra_verificado_es_keep(self):
        b = bloque('esta_edicion', 'Esta edición trae una traducción nueva de Ana Pérez y un prólogo de la autora.',
                   'sinopsis_editorial', 'editorial')
        estado, motivo = ev.clasificar(b, CON_SINOPSIS)
        self.assertEqual(estado, 'keep', motivo)
        self.assertIn('prólogo', motivo)

    def test_esta_edicion_con_extra_que_no_esta_en_la_fuente_no_es_keep(self):
        b = bloque('esta_edicion', 'Esta edición incluye un capítulo extra y cantos tintados.', 'sinopsis_editorial', 'titulo')
        self.assertNotEqual(ev.clasificar(b, CON_SINOPSIS)[0], 'keep')
        self.assertEqual(ev.clasificar(b, SIN_SINOPSIS)[0], 'suppress')

    def test_sinopsis_real_sin_inferencias_es_keep_y_con_inferencia_regenerate(self):
        bueno = bloque('para_quien', 'Encaja con quien busca una novela de verano rural entre hermanas.', 'sinopsis_editorial')
        malo = bloque('para_quien', 'Como anuncia el título, encaja con quien busca una novela rural.', 'sinopsis_editorial')
        self.assertEqual(ev.clasificar(bueno, CON_SINOPSIS)[0], 'keep')
        self.assertEqual(ev.clasificar(malo, CON_SINOPSIS)[0], 'regenerate')

    def test_ficha_con_sinopsis_que_el_bloque_no_usa_es_regenerate(self):
        b = bloque('temas_y_enfoque', 'Trata la vida en el campo.', 'titulo', 'categorias')
        self.assertEqual(ev.clasificar(b, CON_SINOPSIS)[0], 'regenerate')

    def test_datos_verificados_y_afines_son_deterministic(self):
        edad = bloque('edad_y_formato', 'Para lectores de 8 a 10 años.', 'edad_recomendada', 'numero_paginas')
        afines = bloque('lecturas_afines', 'Se compara con otra obra del mismo autor.', 'afines_catalogo', 'autores', 'titulo')
        self.assertEqual(ev.clasificar(edad, SIN_SINOPSIS)[0], 'deterministic')
        self.assertEqual(ev.clasificar(afines, SIN_SINOPSIS)[0], 'deterministic')

    def test_que_formato_elegir_siempre_suppress(self):
        b = bloque('que_formato_elegir', 'Hay tapa blanda y Kindle.', 'formatos_disponibles', 'sinopsis_editorial')
        self.assertEqual(ev.clasificar(b, CON_SINOPSIS)[0], 'suppress')

    def test_auditoria_cuenta_por_modulo_estado_y_cruza_clics(self):
        textos = [{'id': SIN_SINOPSIS['id'], 'bloques': [
            bloque('para_quien', 'El título identifica la obra.', 'titulo'),
            bloque('lecturas_afines', 'Se compara con otra.', 'afines_catalogo')]},
                  {'id': 'isbn-9788400000002', 'bloques': [bloque('para_quien', 'x', 'titulo')]}]  # sin ficha publicada
        por_modulo, _, por_ficha = ev.auditar(textos, {SIN_SINOPSIS['id']: SIN_SINOPSIS}, {'9788400000001': (7, 300)})
        self.assertEqual(por_modulo['para_quien']['suppress'], {'bloques': 1, 'clics': 7, 'impresiones': 300})
        self.assertEqual(por_modulo['lecturas_afines']['deterministic']['bloques'], 1)
        self.assertEqual(list(por_ficha), [SIN_SINOPSIS['id']])
        gsc = ev.gsc_por_isbn({'todas_las_paginas': [
            {'keys': ['https://davidportodiaz.com/recomendaciones/libros/x-9788400000001/'], 'clicks': 2, 'impressions': 9}]})
        self.assertEqual(gsc, {'9788400000001': [2, 9]})


if __name__ == '__main__':
    unittest.main()
