"""La guía por zonas de los índices de autores y editoriales apunta a lo que emite el componente común
(render_hub_index). Desde #2262 el índice de editoriales ya no tiene header.catalogue-author-hero,
form[data-index-filters] ni section[aria-labelledby=publishers-list]: la guía se quedaba sin pasos, no ponía el
botón «?» y qa/guia-web-browser.mjs fallaba (sin nombrar la página). Se exige que cada selector de ambas zonas
exista en el constructor único."""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
GUIA = (RAIZ / 'assets' / 'guia-web.js').read_text(encoding='utf-8')
BUILD = (RAIZ / 'scripts' / 'build-reading-catalogue.py').read_text(encoding='utf-8')
# 26/12: buscador, fechas, vistas y orden son piezas comunes con el catálogo (search_box … sort_select), que el índice llama.
HUB = (BUILD[BUILD.index('def render_hub_filters'):BUILD.index('def hub_facet_counts')] + BUILD[BUILD.index('def render_hub_index'):BUILD.index('def hub_facet_counts')]
       + BUILD[BUILD.index('def search_box'):BUILD.index('def filter_section')])
# selector de la guía -> fragmento que render_hub_index tiene que emitir
EMITE = {
    'header.catalogue-heading': 'catalogue-heading',
    '[data-filter="q"]': 'data-filter="q"',
    '[data-filter="estado"]': 'data-filter="estado"',
    # desde #2526 el estado se elige con el conmutador visible; el select queda oculto
    '[data-catalogue-views]': 'data-catalogue-views',
    '[data-filter="orden"]': 'data-filter="orden"',
    '[data-catalogue-count]': 'data-catalogue-count',
    '.catalogue-grid': 'catalogue-grid',
}


def selectores(zona):
    resto = GUIA[GUIA.index(f"id: '{zona}'"):]
    resto = resto[resto.index('pasos: ['):]
    resto = resto[:resto.index('\n      ],')]
    return re.findall(r"^\s*\['([^']+)',", resto, flags=re.M)


class GuiaIndicesComponenteComun(unittest.TestCase):
    def test_zonas_autores_y_sellos_apuntan_a_lo_que_emite_el_componente(self):
        for zona in ('autores', 'sellos'):
            sel = selectores(zona)
            self.assertGreaterEqual(len(sel), 3, zona)
            for s in sel:
                self.assertIn(s, EMITE, f'{zona}: selector {s!r} no previsto para el componente común')
                self.assertIn(EMITE[s], HUB, f'{zona}: render_hub_index no emite {EMITE[s]!r}')


if __name__ == '__main__':
    unittest.main()
