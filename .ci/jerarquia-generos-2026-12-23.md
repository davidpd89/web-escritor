# Árbol de géneros del catálogo (D6) — 23/12/2026

Rama `feat/jerarquia-generos` (worktree `.worktrees/jerarquia-generos`). ADR `docs/decisiones/0012-arbol-de-generos-del-catalogo.md`.

## Cambios
- `config/generos-jerarquia.json`: único fichero con los tipos (y sus nodos de Amazon), los grupos de primer nivel
  (máx. 12), los sinónimos, los pares que no se unen y los tramos de edad.
- `scripts/generos_jerarquia.py`: lo aplica (sinónimos explícitos y unión automática de plural/género/tildes/orden;
  Poesía y Teatro como tipos; grupos; nivel «transparente» en Cómic; tramo de edad).
- `scripts/amazon_rutas_catalogo.py`: rutas «género|subgénero|subsubs|tipo» con el árbol nuevo; no escribe si
  algún tipo pasa de 12. `data/reading-amazon-rutas.json` regenerado con el barrido local (14.757 casados + 8.404
  aprendidos; antes 8.326).
- `scripts/build-reading-catalogue.py`: Infantil y juvenil con el tramo de edad de cada libro (`edad_recomendada`;
  sin ella, por el departamento), etiquetas «Tipo de libro», fichas con el tipo en el camino, sin atajo «directo».
- `assets/reading-catalogue.js`: sin atajo de Novela; orden fijo para las edades en la cascada.
- Primer nivel: Novela 12, Poesía 7, Teatro 10, Cómic 12, Infantil y juvenil 6 tramos, Historia y ensayo 8,
  Salud 4, Cocina 11, Ocio 4, Estudio 8. El JSON de rutas de la página pasa de 123 KB a 92 KB.

## Verificado (local)
- `tests/test_generos_jerarquia.py` (sintéticos + carga real), `test_amazon_rutas_catalogo_salida`,
  `test_lecciones`, y los 4 de «antes de cada push»: 67 pasan.
- Prueba de humo del builder con el catálogo real: tramos de edad, casillas, chips y etiquetas de ficha.
- Sintaxis del JS (node).

## No verificado / pendiente
- `puerta_previa.py` elige más de 50 contratos: no se corre en local, la cubre Actions. Los 23 que nombran el JS
  hacen builds completos y se pasaron de los 600 s: cortados, sin resultado.
- QA de navegador (`qa/reading-catalogue-browser.mjs`) y CI: sin mirar (tarea sin esperar CI).
- Edad: solo 293 libros traen `edad_recomendada`; 3.062 infantiles quedan en «Infantil (edad sin indicar)».
  Mejora sola cuando el barrido de fichas de Amazon llene la edad.
- Enlaces viejos `#tipo=…` compartidos pueden no casar con los valores nuevos (sale todo el catálogo).

## Fuentes
- GPT (23/12): https://chatgpt.com/c/6b2b301e-f8cc-83eb-818a-bbbf99ae2e87 (Casa del Libro / Pasajes).
