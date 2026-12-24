---
estado: "nota"
prioridad: "normal"
tarea: "Post-deploy deep audit sin ningún run completado en main desde 23/12 09:26 (51297690354): desde entonces solo skipped/cancelled pese a 14 Deploy Pages verdes. Medir por qué se salta y que el despliegue lo deje correr al menos una vez por día."
pr: "#2859"
---
Post-deploy deep audit sin ningún run completado en main desde 23/12 09:26 (51297690354): desde entonces solo skipped/cancelled pese a 14 Deploy Pages verdes. Medir por qué se salta y que el despliegue lo deje correr al menos una vez por día.
  - PR #2859: cron de respaldo 13:41 + job ventana; falta dispatch en main tras fusionar
  - run 51534340351: static-regression >60 min (17 de 23 contratos repetidos en release-readiness); partido en 4 trozos en paralelo (PR de deep-audit-partida); se cierra con el dispatch verde
