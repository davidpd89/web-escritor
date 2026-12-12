# Regeneración de portadas tipográficas antiguas por lotes (diseño crema A)

Plan de origen: `.ci/ia-audit-plan-portadas-2026-12-12.md` (PR #2146). Primer lote: 12/12/2026, 75 portadas.

## Procedimiento (repetible, una PR por lote)
1. Worktree propio desde `origin/main` (`git worktree add -b portadas/lote-N <ruta> origin/main`).
2. Clon del almacén activo: `gh variable get READING_COVERS_STORE_REPO` (hoy `web-escritor-portadas-2`) →
   `git clone --depth 1 https://github.com/davidpd89/web-escritor-portadas-2 <dir>`.
3. Ensayo: `PYTHONIOENCODING=utf-8 python scripts/regenerar_portadas_provisionales.py --tam 75` (con `--contar` da el total
   pendiente; tarda ~3 min porque renderiza todo). Candidata = libro provisional (`es_provisional`) cuya huella en
   `data/reading-covers-store.json` no es la del render actual. Tras aplicar un lote la huella coincide, así que el
   siguiente lote sale solo, sin estado aparte.
4. Aplicar: `... --tam 75 --aplicar --almacen <dir> --url https://davidpd89.github.io/web-escritor-portadas-2`.
   Escribe imagen y miniatura con nombre versionado (`isbn-X-v<sha8>.webp`, `-320`), las registra en el manifiesto, sube el
   almacén (`flush`) y cambia `portada_local` del libro. Los objetos antiguos no se tocan (URLs inmutables).
   Deja el checkpoint (isbn, ruta anterior, nueva, sha256) en `.ci/portadas-lote-ultimo.json`: renombrarlo a
   `.ci/portadas-lote-NN.json` y commitearlo.
5. Verificar que Pages sirve cada fichero nuevo con 200 y el SHA-256 del manifiesto (`almacen_portadas._responde`);
   Pages tarda ~1 min en publicar: reintentar antes de dar un fallo por bueno.
6. Muestra visual: comparar 4-8 portadas antiguas (URL antigua) frente a las nuevas.
7. PR solo con `data/reading-catalogue/libros/*.json`, `data/reading-covers-store.json` y el checkpoint; auto-merge.
8. Rollback: revertir la PR (las referencias antiguas siguen en el almacén). Si falla un lote, parar y no seguir.

## Límites conocidos
- La web pinta la portada provisional con HTML/CSS (`pcover`); estas imágenes alimentan Telegram, OG e ingesta.
- Cada lote añade ~2 MB al almacén (≈15 KB por imagen+miniatura); cupo del activo al empezar: ~385 MB de 900 MB.
- No se actualizan los mensajes antiguos de Telegram (caché del cliente).
- `build-reading-catalogue.py --check` local supera 10 min en esta máquina; la validación completa la hace la CI.
