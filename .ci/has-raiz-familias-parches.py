# Parches para scripts/medir-recalculo.mjs: neutralizan los html:has() publicados como en la PR (has-raiz-familias).
# Uso: python .ci/has-raiz-familias-parches.py CARPETA
import sys, os
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
import json
H='[data-editorial-context=herramientas]';S='[data-editorial-context=samuel]'
css=[
 ("editoriales.css",f"html.v1{H}:has(main#contenido[data-editoriales-directory])",f"html.v1{H}[data-editoriales-page]:is(html,html#contenido)"),
 ("editoriales.css",f"html.v1{H}:has(main#contenido[data-family=tool] .tool-findings-block>.spec-ledger)",f"html.v1{H}[data-metodologia-page]:is(html,html#contenido.tool-findings-block.spec-ledger)"),
 ("noveris.css",f"html.v1{S}:has(main[data-family=lore]>#respuesta .lore-figure)",f"html.v1{S}[data-noveris-page]:is(html,html#respuesta.lore-figure)"),
 ("v1-shell.css",f"html.v1{S}:has(main[data-family=lore]>#respuesta .lore-figure)",f"html.v1{S}[data-noveris-page]:is(html,html#respuesta.lore-figure)"),
 ("herramientas-index.css",f"html.v1{H}:has(main[data-family=tools-hub])",f"html.v1{H}[data-herramientas-page]:is(html)"),
 ("clubes-samuel.css",f"html.v1{S}:has(main[data-family=lore]>#guia-rapida)",f"html.v1{S}[data-clubes-samuel-page]:is(html,html#guia-rapida)"),
]
pag={"editoriales":("/editoriales/","herramientas","data-editoriales-page"),
 "metodologia":("/metodologia-editorial/","herramientas","data-metodologia-page"),
 "noveris":("/universo/noveris/","samuel","data-noveris-page"),
 "herramientas":("davidportodiaz.com/herramientas/","herramientas","data-herramientas-page"),
 "clubes":("/samuel-entre-mundos/","samuel","data-clubes-samuel-page")}
for k,(u,c,m) in pag.items():
    p=[{"url":f,"de":d,"a":a} for f,d,a in css]
    p.append({"url":u,"de":f'<html lang="es" class="v1" data-editorial-context="{c}">',"a":f'<html lang="es" class="v1" data-editorial-context="{c}" {m}>'})
    json.dump(p,open(f"{OUT}/{k}.json","w"))
