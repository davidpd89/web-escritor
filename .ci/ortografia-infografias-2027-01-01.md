# Ortografía roja en main: «infografías» (01/01/2027)

## Problema
- `ortografia.yml` en failure desde c6d93d910 (run 53196972380); último rojo a56a4087d (run 53198988331). Último verde 9767aa230 (run 53189570672).
- Commit que lo rompió: c6d93d910 «Piktochart: más visible, guía ampliada y contacto para dudas (#3661)». Añade al menú común el enlace «Carteles e infografías (Piktochart)», que aparece en todas las páginas; cspell (dict-es-es@3) no conoce «infografías».

## Arreglo en origen
- La palabra es correcta (RAE: infografía). Se añaden `infografía` e `infografías` a `qa/cspell-propios.txt` (en orden alfabético), como indica el propio workflow para palabras correctas. No se toca el workflow ni las exclusiones.

## Verificado en local
- cspell@8 + @cspell/dict-es-es@3 con `qa/cspell.json` sobre los 148 HTML del rango: solo salía «infografías» (45 apariciones en la muestra).
- Tras el cambio, la misma orden que el workflow (`"**/*.html"`): exit 0, 0 palabras desconocidas.
- Tests previos al push (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 62 passed. `puerta_previa.py` sin salida relevante.

## Pendiente
- Veredicto del run despachado sobre la rama y del auto-merge: lo sigue el jefe.
