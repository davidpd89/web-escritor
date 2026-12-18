#!/usr/bin/env python3
"""Un <form> sin method se envía por GET: si el script que lo ata no llega a cargar, el email acaba en la URL.

test-newsletter-forms-no-get.py cubre el HTML estático; este cubre los formularios de newsletter que crea JavaScript
(p. ej. la franja «Novedades» de la home, ronda 90). Cualquier JS que asigne dataset.newsletterSource sobre un form
creado ahí debe fijar method post.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CREA_FORM = r"\s*=\s*(?:make\(\s*['\"]form['\"]|document\.createElement\(\s*['\"]form['\"])"


def revisar(nombre: str, texto: str) -> tuple[int, list[str]]:
    revisados, errores = 0, []
    for m in re.finditer(r"(\w+)\.dataset\.newsletterSource\s*=", texto):
        var = re.escape(m.group(1))
        if not re.search(rf"\b{var}{CREA_FORM}", texto):
            continue
        revisados += 1
        fija_post = re.search(rf"\b{var}\.method\s*=\s*['\"]post['\"]", texto, re.I) or re.search(
            rf"\b{var}\.setAttribute\(\s*['\"]method['\"]\s*,\s*['\"]post['\"]", texto, re.I)
        if not fija_post:
            errores.append(f"{nombre}: formulario de newsletter creado por JS sin method=post (filtraría el email por GET)")
    return revisados, errores


# Control del propio test: sin method falla, con method pasa.
assert revisar("x.js", "const f = make('form','a'); f.dataset.newsletterSource = 'home';")[1]
assert not revisar("x.js", "const f = make('form','a'); f.method = 'post'; f.dataset.newsletterSource = 'home';")[1]

total, errores = 0, []
for js in sorted((ROOT / "assets").glob("*.js")) + [ROOT / "script.js"]:
    n, e = revisar(js.name, js.read_text(encoding="utf-8", errors="replace"))
    total += n
    errores += e
assert total, "No se encontró ningún formulario de newsletter creado por JS (el test dejó de cubrir nada)"
if errores:
    print("\n".join(errores[:50]))
    sys.exit(1)
print(f"PASS newsletter creado por JS con method=post: {total} formulario(s)")
