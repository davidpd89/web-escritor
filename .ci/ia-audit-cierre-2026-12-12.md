# Continuidad — 12/12/2026

Worktrees propios: `C:/GIT/web-escritor/.worktrees/ia-audit` (`fix/audit-autores`) y `ia-audit-huellas` (`docs/plan-portadas-crema-20261212`). Copia principal ajena conservada.

## Hecho y comprobado
- [PR #2142](https://github.com/davidpd89/web-escritor/pull/2142): vista publicada con huellas transitivas tras portadas. Causa: #2084 publicaba SHA en `?v=` y la auditoría esperaba números. [Rojo reproducido](https://github.com/davidpd89/web-escritor/actions/runs/48936261987).
- Prueba nueva fallaba antes; suite `test-production-audits-cover-store.py` y 10 pruebas `test_huella_assets.py` aprobadas. Contraste con transformadores Python, almacén vacío/lleno y CRLF. GET real `/prensa`: igualdad exacta. Commits `5ee18b8f86a`, `16de8c6ec5d`.
- [#2124](https://github.com/davidpd89/web-escritor/pull/2124) queda abierta: mejora diagnóstico semanal, no corrige esta causa y modifica un workflow. No se actualizó ni fusionó.
- [PR #2145](https://github.com/davidpd89/web-escritor/pull/2145): `_split_pair` conserva institución enumerada y separa personas. Reparado `isbn-9788478128846`: una institución y cuatro personas. Lección y smoke por clase con IDs para cuarentena. Commit `d7468e83850`, sobre main `8ca892d9116`.
- Autores: 13 pruebas aprobadas; normalización de 24.223 libros aprobada; smoke reconoce el ISBN del dato anterior. Puerta completa: salida 0, 206 contratos unittest y 28 scripts, `.ci/ia-audit-autores-fallos-completos.json` = `[]`.
- [Plan de portadas](ia-audit-plan-portadas-2026-12-12.md): sin regeneración. Inventario: 2.029 provisionales, 2.027 publicadas, 1.937 principales registradas en dos almacenes. Candidatos; no se ha identificado cuántas ya son crema.
- Diseño y regla futuros en `portada_provisional.py`; nombres nuevos, miniaturas, publicación previa, HTTP+SHA, checkpoint y rollback. `portada_web.py` no existía en el checkout revisado: localizar el punto autorizado antes de implementar.

## Fallos y pendientes
- Preparación local inicial incompleta: faltaban HTML y luego sitemap. Se detuvieron esas puertas y se completó la cadena oficial reutilizando el catálogo, con assets de Git necesarios y tres fuentes manuales. Las 13 pruebas y la puerta final sí aprobaron después.
- CI remota, fusiones por auto-merge y auditoría completa en main pendientes; una ejecución lanzada no acredita verde. Tras fusionar autores, revisar la siguiente carga real, sin lanzar ensayos.
- Revisiones de #2145 solicitadas según [skill revisar-carga](../.claude/skills/revisar-carga/SKILL.md); comprobar comentarios P1/P2 antes de darla por cerrada.
- Ningún workflow modificado; congelación hasta 18/12. Portadas: plan no ejecutado por tamaño.
- Generados y caché local conservados para no repetir la cadena. Sin servicios locales nuevos; conservar Actions y servicios del usuario. Consultas Instant terminadas y pestañas propias cerradas; no se abrió Edge propio.

Continuar: leer norma corta y este informe; revisar CI, comentarios y auto-merge de #2142/#2145 y la PR documental de `docs/plan-portadas-crema-20261212`; confirmar deep audit en main. No ejecutar el plan de portadas.
