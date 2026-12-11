# Limpieza de worktrees 2026-12-11
- Quitados 18 (git worktree remove sin --force): 2 bridge-cse_*, apex, assets-raiz, atlas3, audible, bump-ligero, dsfix, esperar-cancel, hash-carrera, hubs1733, limpieza-qa, llm-claves, movil-ficha, portada-bloques, pulso-rojo, textos-api, guias2.
- Criterio: limpios, sin ficheros sin seguimiento, HEAD en remoto (o PR fusionada #2081 audible; guias2 #2071 con arbol neto = merge-base). Sin informes .ci/ que rescatar. Ramas intactas.
- Libre en C: 27,03 -> 34,26 GB (+7,2 GB).
- Con trabajo sin subir (no tocados): atlaslugar, cajon, ci025, ci030, ci031, ci032, ci036, compacto, comunidad, diurna, editoriales, menus, pa11yscope, prueba-codex, radar, rediseno, reverif, saga, seo1859, tx1902, d5fix, diseno2, noUsadas, wt-textos-meta, mejoras-web/estado/{src,vista/src}.
- Sin tocar por regla/uso: informe, ia-*, wt-textos*, wt-autorepair-* (autorepair en marcha), wt-amazon-audit, web-escritor-qa-gpt, wt-repro-2087 (1 log sin seguimiento).
- Pendiente: las ramas NOPUSH con PR fusionada por nombre (cajon #2040, diurna #1925, editoriales #2042) tienen commits posteriores al head del PR: revisar si hay que subirlos.
