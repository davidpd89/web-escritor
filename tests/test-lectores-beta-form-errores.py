#!/usr/bin/env python3
"""Regresion (prueba de formularios 2026-12-24, /lectores-beta/).

1. La casilla de consentimiento colapsaba a 0 px de ancho en WebKit a 390 px
   (13 px en Chromium): la rejilla usaba `auto` y el input solo `width`.
   Debe tener columna fija de 18 px y min-width.
2. Con error de validacion el formulario escribia el mensaje (role=status) pero
   no marcaba aria-invalid ni movia el foco al campo culpable, a diferencia del
   boletin general (assets/newsletter-general.js).

Uso: python tests/test-lectores-beta-form-errores.py
"""
from __future__ import annotations
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
css = (ROOT / "assets/v1-base.css").read_text(encoding="utf-8")
js = (ROOT / "script.js").read_text(encoding="utf-8")
fallos = []

def check(ok, etiqueta):
    print(("  ok   " if ok else "  FALLO ") + etiqueta)
    if not ok:
        fallos.append(etiqueta)

grid = re.search(r"html\.v1 \.form-consent\{[^}]*\}", css)
check(bool(grid) and "grid-template-columns:18px minmax(0,1fr)" in grid.group(0), "form-consent: columna fija de 18px")
inp = re.search(r"html\.v1 \.form-consent input\{[^}]*\}", css)
check(bool(inp) and "min-width:18px" in inp.group(0), "form-consent input: min-width 18px")
i = js.index('getElementById("lectores-beta-form")')
bloque = js[i:i + 4500]
check('culprit.setAttribute("aria-invalid", "true")' in bloque, "lectores-beta: marca aria-invalid en el campo culpable")
check("culprit.focus(" in bloque, "lectores-beta: mueve el foco al campo culpable")
check(bloque.count('removeAttribute("aria-invalid")') >= 4, "lectores-beta: limpia aria-invalid al corregir")
sys.exit(1 if fallos else 0)
