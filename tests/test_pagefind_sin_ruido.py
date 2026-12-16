"""Los extractos de la búsqueda no llevan texto de interfaz (ronda samuel76, 15/12).

Pagefind indexa todo el texto de la página, también el oculto. En producción los resultados de las fichas
empezaban por «contenido Novedad8 de abril de 2027Añadir al calendario» (enlace de salto, etiqueta «Novedad»
oculta pegada a la fecha, enlace de calendario) y los de autores llevaban « (otra pestaña)» de lectores de pantalla.
Clase de fallo: texto de interfaz que el generador emite en una clase conocida y que build-pagefind-index.py no excluye.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bpi_sin_ruido", ROOT / "scripts" / "build-pagefind-index.py")
bpi = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bpi)

# (selector excluido, dónde lo emite el generador, marca que debe seguir existiendo allí)
EMISORES = [
    ("a.skip-link", "404.html", 'class="skip-link"'),
    ("[data-release-label]", "scripts/build-reading-catalogue.py", "data-release-label"),
    ("a.catalogue-calendar", "scripts/build-reading-catalogue.py", "catalogue-calendar"),
    ("a .sr-only", "scripts/build-reading-catalogue.py", 'class="sr-only"'),
]


def test_el_ruido_conocido_esta_excluido():
    excluidos = [s.strip() for s in bpi.EXCLUDE_SELECTORS.split(",")]
    for selector, _, _ in EMISORES:
        assert selector in excluidos, f"Pagefind indexaría «{selector}» y saldría en los extractos"


def test_lo_que_ya_se_excluia_sigue_excluido():
    for selector in ("header.site-header", "dialog.explore-dialog", "footer.site-footer", "ul.catalogue-author-books"):
        assert selector in bpi.EXCLUDE_SELECTORS


def test_los_selectores_no_quedan_obsoletos():
    # Si el generador cambia la clase, el selector deja de excluir nada sin que nadie se entere.
    for selector, fichero, marca in EMISORES:
        texto = (ROOT / fichero).read_text(encoding="utf-8")
        assert marca in texto, f"{fichero} ya no emite «{marca}»: revisar el selector «{selector}»"
