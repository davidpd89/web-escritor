"""Una QA que pulsa «Filtrar» en el móvil lo hace como una persona: si el botón está retirado, antes sube un poco.

Desde #3415 los botones flotantes se ocultan al bajar (`data-bajando`). Las QA que lo pulsaban a pelo fallaban o daban en
el enlace de debajo, y salía como si la web no abriera los filtros (29/12: Atlas, perfiles de usuario).
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOTON = "data-catalogue-refine-toggle"


def pulsaciones_a_pelo(texto: str) -> list[str]:
    """Líneas que pulsan el botón «Filtrar», directamente o por una variable, sin subir antes."""
    directa = re.compile(r"""locator\((['"`])\[%s\]\1\)(?:\.first\(\))?\.(?:tap|click)\(""" % BOTON)
    malas = []
    variables: set[str] = set()
    for linea in texto.splitlines():
        for nombre, valor in re.findall(r"(?:const|let)\s+(\w+)\s*=\s*(?=([^;]*))", linea):  # sin consumir: hay funciones enteras en una línea
            (variables.add if BOTON in valor and "locator(" in valor else variables.discard)(nombre)
        por_variable = any(
            re.search(r"(?<![\w.])%s\.(?:tap|click)\(" % v, linea)
            or (re.search(r"\btap\(\w+, %s\)" % v, linea) and "mostrarFlotantes(" not in linea)
            for v in variables
        )
        if directa.search(linea) or por_variable:
            malas.append(linea.strip())
    return malas


class QaFlotantes(unittest.TestCase):
    def test_ninguna_qa_pulsa_filtrar_a_pelo(self):
        malas = {
            p.relative_to(ROOT).as_posix(): encontradas
            for p in sorted((ROOT / "qa").rglob("*.mjs"))
            if (encontradas := pulsaciones_a_pelo(p.read_text(encoding="utf-8")))
        }
        self.assertEqual(malas, {}, "usa pulsarFlotante de qa/lib/flotantes.mjs")

    def test_el_control_detecta_las_formas_conocidas(self):
        for mala in (
            "await page.locator('[%s]').click();" % BOTON,
            "await page.locator('[%s]').first().tap({timeout: 5});" % BOTON,
            "const t = page.locator('[%s]').first(); if (x) await tap(page, t);" % BOTON,
            "const toggle = page.locator('[%s]');\nif (y) await toggle.click();" % BOTON,
            "const abrir=async page=>{const toggle=page.locator('[%s]');if(await toggle.isVisible())await toggle.click();" % BOTON,
        ):
            self.assertTrue(pulsaciones_a_pelo(mala), mala)
        for buena in (
            "await pulsarFlotante(page.locator('[%s]'), { gesto: 'tap' });" % BOTON,
            "const t = page.locator('[%s]'); { await mostrarFlotantes(page); await tap(page, t); }" % BOTON,
        ):
            self.assertFalse(pulsaciones_a_pelo(buena), buena)


if __name__ == "__main__":
    unittest.main()
