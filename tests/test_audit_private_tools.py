"""Contrato de scripts/audit-private-tools.py con las guías editoriales.

Las guías enumeradas en EDITORIAL_GUIDES viven bajo herramientas/ pero no
son herramientas de manuscrito: quedan fuera del contrato de privacidad
solo mientras no acepten texto del usuario. El resto de páginas sigue
auditándose igual.
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("audit_private_tools", ROOT / "scripts" / "audit-private-tools.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

GUIA = "herramientas/piktochart/index.html"
PAGINA_SITIO = (
    '<html><head><meta http-equiv="Content-Security-Policy" content="default-src \'self\'"></head>'
    '<body><script src="/script.js"></script></body></html>'
)


class AuditPrivateToolsGuias(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _escribe(self, rel: str, html: str) -> Path:
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(html, encoding="utf-8")
        return path

    def test_guia_editorial_sin_entrada_no_se_audita_como_herramienta(self) -> None:
        self.assertEqual(audit.audit_path(self._escribe(GUIA, PAGINA_SITIO)), [])

    def test_guia_editorial_con_textarea_vuelve_al_contrato(self) -> None:
        html = PAGINA_SITIO.replace("<body>", "<body><textarea></textarea>")
        fallos = audit.audit_path(self._escribe(GUIA, html))
        self.assertTrue(fallos)
        self.assertIn("accepts user text", fallos[0])

    def test_herramienta_no_listada_sigue_auditada(self) -> None:
        fallos = audit.audit_path(self._escribe("herramientas/otra/index.html", PAGINA_SITIO))
        self.assertTrue(any("connect-src 'none'" in f for f in fallos), fallos)
        self.assertTrue(any("/script.js" in f for f in fallos), fallos)

    def test_guias_listadas_existen_y_no_aceptan_texto(self) -> None:
        for rel in audit.EDITORIAL_GUIDES:
            path = ROOT / rel
            self.assertTrue(path.exists(), rel)
            self.assertIsNone(audit.USER_TEXT_INPUT.search(path.read_text(encoding="utf-8")), rel)


if __name__ == "__main__":
    unittest.main()
