# Pendientes y decisiones del catálogo de lecturas (22/10/2026)

## Pendiente a futuro
- Nada abierto de esta lista (13/12/2026). Microsoft Clarity se desinstaló de la web y de todos los sitios: no hay nada que hacer. Planeta de Libros como segunda fuente se descartó: Amazon basta. La Creators API de Amazon está activa y se usa cada noche para ofertas y altas (el texto antiguo «bloqueada por umbral de ventas» era del 22/10 y ya no vale).

## Hecho en esta fase
- Calendario de próximos lanzamientos: `/recomendaciones/proximos-lanzamientos.ics`, generado por el constructor del catálogo con fechas de publicación completas posteriores a los datos; enlazado como «Añadir al calendario» desde la ficha de cada libro que aún no ha salido.
- Monitor semanal de fuentes del radar de concursos (`scripts/radar_source_monitor.py`, workflow `radar-source-monitor.yml`): mantiene un único aviso en GitHub con lo que hay que revisar y no publica nada solo.
- Enlaces externos de concursos que fallan por caídas de sus webs (000/500/503) excluidos de la comprobación en `.lycheeignore`.
