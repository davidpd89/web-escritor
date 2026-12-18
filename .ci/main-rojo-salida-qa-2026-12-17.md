# Main rojo: tres scripts qa/ usan salida-qa.mjs (17/12/2026)

## Causa
#2396 (73c05a71117) añadió `tests/test_salida_qa_js.py`, que exige `qa/lib/salida-qa.mjs` a los scripts qa/ que leen
argumentos y escriben, y prohíbe validar el nombre con `['', '.', '..']` a mano. Tres scripts entraron antes por otras
PR y no lo cumplían: `compartir-metadatos-browser.mjs` (#2343), `pwa-formularios-recorrido.mjs` (#2351),
`recorrido-listas-tematicas.mjs` (#2340). Resultado: Contratos Python (3/3) rojo en main y en todas las PR.

## Cambios
- Los tres usan `rutaInforme(process.argv[3], <nombre por defecto>)`; se quita la validación manual y el `mkdir`.
- pwa y listas-temáticas usan `DIR_QA` para las capturas (antes `'qa-artifacts'` relativo al cwd).
- Mismos nombres por defecto y misma carpeta (`qa-artifacts/`); no cambia lo que miden.
- Sin tocar el test.

## Verificaciones
- `python -m pytest tests/test_salida_qa_js.py`: 4 passed (antes 2 failed).
- `node --check` de los tres scripts: OK.
- Ningún test ni workflow referencia esos scripts. No se ejecutaron los recorridos contra un sitio (necesitan navegador/servidor).

## Método: dónde pudo pasar un test que escanea todo el repo
Un test nuevo que recorre todo `qa/` (aquí `rglob('*.mjs')`) pasa en su PR si la rama es vieja: no ve los scripts que
entraron a main después de la rama. Fue el caso de #2396 frente a #2340, #2343 y #2351. Cualquier test de contrato que
escanee ficheros del repo tiene el mismo hueco hasta que la PR se actualice contra main. No se arregla aquí
(ya existe `main-contratos.yml`).
