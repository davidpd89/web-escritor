---
estado: "[x]"
prioridad: "normal"
tarea: "16/12 b6: sellos con ficha existente se enlazan aunque su modelo sea «por verificar»/«coe…"
pr: "#2376, #2378, #2407"
---
16/12 b6: sellos con ficha existente se enlazan aunque su modelo sea «por verificar»/«coedición»/«mixto» (include_existing en la carga). Los 102 libros ya publicados se relinkean con la carga/Actions, no a mano. Informe .ci/b6-enlazar-sellos-existentes-2026-12-16.md MEDIDO 17/12 (#2376 y #2378 fusionadas el 16/12): siguen sin enlace 102 libros en main (104 en #2407: +Fragua, +Univ. del País Vasco). relink_published no falla: solo corre dentro de catalogo_amazon.aplicar y la carga 16→17 reanudó datos sin consulta, así que no corrió (sin contador sellos_reenlazados). Se espera 0 tras la primera carga que consulte Amazon; si #2407 sigue abierta, la reanudación vuelve a saltarse el relink.
  - 23/12: explicada. Los 102 libros son de 4 sellos de directorio excluido (Amarante 49, Ápeiron 42, Letra R 8, Vanadis 3; .ci/verificacion-carga-2026-12-17.md), así que no es un fallo del relink. La decisión de incluirlos es de David y queda en fusion-027
