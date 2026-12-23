#!/usr/bin/env python3
"""Gate de regresion (K.2, 2026-08-23): impide reintroducir el nodo
JSON-LD `FAQPage` en la familia `/recomendaciones/` sin una decision
editorial explicita.

La documentacion auditada decidio dejar de mantener ese schema en estas
superficies (no por error de datos, sino por decision de mantenimiento).
El FAQ visible en HTML puede seguir existiendo; lo que no debe reaparecer
es la capa de rich-result FAQPage.

Excepcion acotada (decision de David, 23/12/2026, D4 tarea 7): la ficha de un
libro con 2+ ediciones (`recomendaciones/libros/`) puede llevar un unico
FAQPage con @id `<canonica>#preguntas-ediciones`, el de «Preguntas sobre las
ediciones», con las mismas preguntas que se ven (tests/test_comparador_ediciones.py).

Python standard library only.

Usage:
    python scripts/check-recomendaciones-no-faqpage.py
    python scripts/check-recomendaciones-no-faqpage.py --check
"""
from __future__ import annotations

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked_recomendaciones_html(root: Path) -> list[Path]:
    out = arbol_publicado.run(
        ["git", "ls-files", "-z", "recomendaciones/**/*.html", "recomendaciones/*.html"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout
    return [root / rel for rel in out.split("\0") if rel]


LD_BLOCK = re.compile(r'<script type="application/ld\+json">([\s\S]*?)</script>')
EDITION_FAQ_ID = "#preguntas-ediciones"


def faq_nodes(node):
    """Nodos FAQPage de un JSON-LD, a cualquier profundidad."""
    if isinstance(node, dict):
        types = node.get("@type")
        if types == "FAQPage" or (isinstance(types, list) and "FAQPage" in types):
            yield node
        for value in node.values():
            yield from faq_nodes(value)
    elif isinstance(node, list):
        for value in node:
            yield from faq_nodes(value)


def allowed_faq(rel: str, text: str) -> bool:
    """¿Todos los FAQPage de la página son la excepcion de «Preguntas sobre las ediciones» de una ficha de libro?"""
    if not rel.startswith("recomendaciones/libros/"):
        return False
    nodes = []
    for block in LD_BLOCK.finditer(text):
        try:
            nodes.extend(faq_nodes(json.loads(block.group(1))))
        except json.JSONDecodeError:
            return False
    return len(nodes) == 1 and str(nodes[0].get("@id", "")).endswith(EDITION_FAQ_ID)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve()

    files = tracked_recomendaciones_html(root)
    errors: list[str] = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(root).as_posix()
        if ('"@type":"FAQPage"' in text or '"@type": "FAQPage"' in text) and not allowed_faq(rel, text):
            errors.append(f"{rel}: contiene un nodo JSON-LD FAQPage -- decision editorial vigente es no mantener este schema en /recomendaciones/ (ver docs/PENDIENTE-K-GPT-LINEAS-401-600.md K.2).")

    for e in errors:
        print(f"ERROR {e}")

    print(f"\nRecomendaciones FAQPage check: {len(files)} ficheros revisados, {len(errors)} incumplimiento(s).")
    if args.check and errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
