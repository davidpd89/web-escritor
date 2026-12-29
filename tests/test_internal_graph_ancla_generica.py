"""Contrato: ninguna página enlaza una página nuestra solo con un texto genérico («Ver ficha», «Leer más»).

Clase del fallo (29/12/2026): en tarjetas y listas el título abre Amazon y la ficha quedaba enlazada solo como
«Ver ficha», con el nombre del libro en aria-label, que Google no cita como texto del enlace."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
from test_internal_graph_mayusculas import DOMAIN, correr, pagina, sitio  # noqa: E402


def modulo(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


grafo = modulo('grafo_ancla', 'check-internal-graph.py')
brc = modulo('brc_ancla', 'build-reading-catalogue.py')
FICHA = '/recomendaciones/libros/x/'


class SinAnclasGenericas(unittest.TestCase):
    def genericos(self, html):
        return [link for link, _ in grafo.generic_only_links(html)]

    def test_la_puerta_falla_y_nombra_pagina_y_destino(self):
        mala = pagina(DOMAIN + '/').replace('>x</a>', '>Ver ficha</a>')
        codigo, salida = correr(sitio(**{'index.html': mala}))
        self.assertEqual(codigo, 2, salida)
        self.assertIn('[generic-anchor] index.html -> /a/ solo como «Ver ficha»', salida)

    def test_un_libro_que_se_titula_como_un_texto_generico_pasa(self):
        """«Aquí» (Coetzee) paró la puerta en 57.716 páginas: el texto era el nombre exacto del libro enlazado."""
        portada = pagina(DOMAIN + '/').replace('>x</a>', '>Aquí</a>')
        for titulo, esperado in (('Aquí', 0), ('<span>AQUÍ</span>', 0), ('Aquí y ahora', 2), ('Coraline', 2)):
            destino = pagina(DOMAIN + '/a/', href='/').replace('<body>', f'<body><h1 class="t">{titulo}</h1>')
            codigo, salida = correr(sitio(**{'index.html': portada, 'a/index.html': destino}))
            self.assertEqual(codigo, esperado, titulo + salida)

    def test_marcado_antiguo_y_variantes_fallan(self):
        for enlace in (f'<a class="c" href="{FICHA}" aria-label="Ver ficha de Coraline (otra pestaña)">Ver ficha</a>',
                       f'<a href="{DOMAIN}{FICHA}#x">Ver ficha<span class="sr-only"> (otra pestaña)</span></a>',
                       f'<a href="{FICHA}"><span>Leer&nbsp;más</span> →</a>'):
            self.assertEqual(self.genericos(enlace), [FICHA], enlace)

    def test_otro_enlace_descriptivo_al_mismo_destino_basta(self):
        ver = f'<a href="{FICHA}">Ver ficha</a>'
        self.assertEqual(self.genericos(ver + f'<a href="{FICHA}">Coraline</a>'), [])
        self.assertEqual(self.genericos(ver + f'<a href="{FICHA}"><img src="x.webp" alt="Portada de Coraline"></a>'), [])

    def test_externos_recursos_y_plantillas_no_cuentan(self):
        self.assertEqual(self.genericos('<a href="https://www.amazon.es/dp/B0">Ver</a><a href="/assets/x.pdf">Abrir</a>'
                                        f'<template><a href="{FICHA}">Ver ficha</a></template>'), [])

    def test_el_componente_nombra_el_libro(self):
        for pestana in (True, False):
            html = brc.ficha_link('catalogue-card__ficha', FICHA, 'Más & <menos>', pestana)
            self.assertEqual(self.genericos(html), [], html)
            self.assertIn('>Ver ficha<span class="sr-only"> de Más &amp; &lt;menos&gt;</span>', html)
            self.assertNotIn('aria-label', html)
            self.assertEqual('(otra pestaña)' in html, pestana)


if __name__ == '__main__':
    unittest.main()
