"""Los QA que visitan fichas de libro eligen libros con la regla única de la web (24/12/2026).

Auditoría de producción del 24/12: `qa/enlaces_internos_fichas.py` muestreaba el catálogo con
`estado == 'publicado'` y daba 5 «404» que eran libros de portada provisional, que a propósito no tienen ficha
(`portada_provisional.en_la_web`, David 22/12). Y `qa/enlaces_internos_recorrido.py`, cortado a 3.000 páginas con
cola pendiente, daba 41 /parecidos/ «huérfanas» que sí enlaza su ficha. Este contrato vigila la clase de fallo:

1. Ningún QA que construya rutas /recomendaciones/libros/ filtra el catálogo solo por `estado`: usa
   `en_la_web` (Python) o `enLaWeb` (qa/lib/reading-catalogue.mjs).
2. El muestreo de fichas no devuelve libros de portada provisional, autopublicados ni borradores.
3. Con el recorrido incompleto, una URL de un árbol con páginas en cola (sea la sección que sea) no cuenta como
   huérfana (29/12, #3429: la lista fija libro/autor/parecidos/editorial dejó fuera /en-pantalla/ y /premios/).

24/12: tampoco los QA que comparan con el total del catálogo (`data-catalogue-total`), que el generador cuenta
con `en_la_web`. «Catalogue failure resilience» salió rojo en main (run 51324675811: 26032 !== 28156) porque
contaba `estado === 'publicado'`; #2843 lo pasó a `enLaWeb` y la regla 1 cubre ahora también ese caso.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
QA = RAIZ / 'qa'
FILTRO_ESTADO = re.compile(r"""estado['"]?\s*\)?\s*={2,3}\s*['"]publicado['"]""")
REGLA = re.compile(r'\b(?:en_la_web|enLaWeb)\b')


def _cargar(nombre: str):
    spec = importlib.util.spec_from_file_location(nombre, QA / f'{nombre}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_qa_que_visitan_fichas_usan_la_regla_unica():
    malos = []
    for f in sorted([*QA.glob('*.py'), *QA.glob('*.mjs')]):
        texto = f.read_text(encoding='utf-8', errors='replace')
        if 'recomendaciones/libros/' not in texto and 'catalogue-total' not in texto:
            continue
        for n, linea in enumerate(texto.splitlines(), 1):
            if FILTRO_ESTADO.search(linea) and not REGLA.search(linea):
                malos.append(f'{f.relative_to(RAIZ).as_posix()}:{n}: {linea.strip()[:120]}')
    assert not malos, ('Estos QA visitan fichas de libro o comparan con data-catalogue-total pero eligen libros por '
                       'estado; usa '
                       'portada_provisional.en_la_web / enLaWeb (los provisionales no tienen ficha):\n'
                       + '\n'.join(malos))


def test_muestra_de_fichas_solo_libros_con_ficha(tmp_path, monkeypatch):
    base = {'estado': 'publicado', 'titulo': 'Libro', 'portada_fuente_url': 'https://www.amazon.es/dp/X'}
    libros = [
        {**base, 'slug': 'con-ficha'},
        {**base, 'slug': 'provisional', 'autorizacion_o_base_uso': 'Portada tipográfica propia generada'},
        {**base, 'slug': 'autopublicado', 'autopublicado': True},
        {**base, 'slug': 'borrador', 'estado': 'borrador'},
    ]
    carpeta = tmp_path / 'data' / 'reading-catalogue' / 'libros'
    carpeta.mkdir(parents=True)
    (carpeta / '01.json').write_text(json.dumps(libros), encoding='utf-8')
    mod = _cargar('enlaces_internos_fichas')
    monkeypatch.setattr(mod, 'RAIZ', tmp_path)
    assert {b['slug'] for _, b in mod.muestra(60, 1)} == {'con-ficha', 'autopublicado'}


def test_mas_del_autor_espera_al_contador_y_no_a_un_tiempo_fijo():
    """24/12: «Más del autor» salía vacío porque el contador se leía a los 400 ms, antes de filtrar."""
    mod = _cargar('enlaces_internos_fichas')

    class Pagina:
        def __init__(self, llega):
            self.llega, self.llamadas = llega, []

        def wait_for_function(self, js, timeout):
            self.llamadas.append((js, timeout))
            if not self.llega:
                raise TimeoutError('contador en 0')

    assert mod.autores_encontrados(Pagina(True)) is True
    assert mod.autores_encontrados(Pagina(False)) is False
    pagina = Pagina(True)
    mod.autores_encontrados(pagina)
    js, timeout = pagina.llamadas[0]
    assert 'data-catalogue-count' in js and timeout >= 5000
    fuente = (QA / 'enlaces_internos_fichas.py').read_text(encoding='utf-8')
    assert 'wait_for_timeout(400)' not in fuente


def test_recorrido_incompleto_no_da_huerfanas_en_arbol_con_cola():
    """#3429 (29/12): la lista fija de secciones profundas no seguía a las nuevas (/en-pantalla/, /premios/) y
    cada una salía entera como huérfana. La regla no depende del nombre de la sección: cualquier URL de un árbol
    con páginas pendientes en la cola queda sin evaluar, sea la sección que sea."""
    mod = _cargar('enlaces_internos_recorrido')
    b = 'https://davidportodiaz.com'
    secciones = ('libros', 'autores', 'parecidos', 'editoriales', 'en-pantalla', 'premios', 'seccion-que-no-existe-aun')
    sitemap = {f'{b}/recomendaciones/{s}/x/' for s in secciones} | {f'{b}/recomendaciones/en-pantalla/',
                                                                    f'{b}/herramientas/olvidada/'}
    pendientes = {f'{b}/recomendaciones/libros/otra-9788400000000/'}
    huerfanas, sin_evaluar = mod.huerfanas_sitemap(sitemap, alcanzadas={f'{b}/'}, enlazadas={}, pendientes=pendientes)
    assert huerfanas == [f'{b}/herramientas/olvidada/']          # su árbol no tiene cola: sí es huérfana
    assert sin_evaluar == {'recomendaciones': len(secciones) + 1}  # visible en el informe, no como hallazgo
    # Recorrido completo: nada pendiente, toda URL del sitemap no alcanzada ni enlazada es huérfana.
    huerfanas, sin_evaluar = mod.huerfanas_sitemap(sitemap, alcanzadas=set(), enlazadas={}, pendientes=set())
    assert huerfanas == sorted(sitemap) and sin_evaluar == {}
    # Alcanzada o enlazada nunca es huérfana.
    u = f'{b}/herramientas/olvidada/'
    assert mod.huerfanas_sitemap({u}, alcanzadas={u}, enlazadas={}, pendientes=set())[0] == []
    assert mod.huerfanas_sitemap({u}, alcanzadas=set(), enlazadas={u: [f'{b}/']}, pendientes=set())[0] == []


def test_recorrido_no_lista_secciones_a_mano():
    """La clase: una lista de secciones del catálogo en el QA se queda atrás cuando la web crece."""
    fuente = (QA / 'enlaces_internos_recorrido.py').read_text(encoding='utf-8')
    assert 'PROFUNDA' not in fuente and 'ruta_profunda' not in fuente


if __name__ == '__main__':
    sys.exit(__import__('pytest').main([__file__, '-q']))
