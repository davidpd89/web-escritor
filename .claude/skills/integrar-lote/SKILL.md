---
name: integrar-lote
description: "Usar al juntar varias PR en una rama lote/* para pasar una sola CI. Comprobar dependencias y requirements contra la unión de las PR, una CI, fusionar y cerrar las originales."
---

# Integrar PR en lote

Sirve para ahorrar CI cuando hay varias PR verdes o casi verdes que no se pisan. La merge queue nativa no existe
en repos personales (ADR `docs/decisiones/0001-metodo-de-trabajo.md`).

1. **Elegir.** Solo PR sin veto (`config/agente.json` → `no_fusionar`), sin la etiqueta `congelada-por-carga` y que
   no sean PR de datos de la carga. Nunca PR en conflicto entre sí: si dos tocan el mismo fichero, va solo una.
2. **Rama** `lote/<fecha>-<tema>` desde `origin/main`; `git merge --no-ff` de cada PR por orden de antigüedad.
   Conflictos: resolver por bloque con un script, no a ojo.
3. **Dependencias por unión.** `scripts/requirements.txt`, `package.json` y los `.lock` del lote deben contener
   todo lo que añade cada PR original. Si una regeneró el lock, regenerarlo otra vez en el lote con la unión
   (lote del 04/12: se perdió una dependencia). Comprobar con
   `python scripts/lote_union.py <PR> <PR> ...` desde la rama del lote (código 1 = falta algo). También marca las
   páginas en git con un `?v=` distinto del declarado (lote del 08/12): se arreglan con `--sync-refs`.
4. **Tests de lo tocado** en local; la CI completa en Actions sobre la PR del lote, abierta sin borrador.
5. **Fusionar** solo con todo verde (UNSTABLE no vale). Una carga en curso no frena la fusión: lo generado no va
   en git (#1934).
6. **Cerrar las originales** con un comentario que enlace la PR del lote, y borrar sus ramas.

Si la CI del lote falla: identificar qué PR lo causa, sacarla del lote y seguir con el resto; la sacada se arregla
aparte (skill `causa-raiz`).
