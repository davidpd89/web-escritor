---
estado: "[ ]"
prioridad: "alta"
tarea: "Web: distintivo «Más vendido» (con su categoría) y «Edición especial» en tarjeta y ficha, con nuestros colores"
pr: ""
---
Pedido por David 21/12. El dato ya llega en amazon-listados.json (insignia, insignia_tipo BEST_SELLER, insignia_en «Misterio violento», edicion). Falta: pasarlo al catálogo (campo con fecha de visto, caduca a los 7 días sin verlo) y pintarlo. Es visual: propuesta a David antes de publicar.
  - diseño, con David. En main: insignia Más vendido sin categoría en tarjeta (#2622) y BEST_SELLER del listado a mas_vendidos_amazon (#2721).
  - 24/12 (conciliación): David 23/12 SÍ a ediciones especiales: en producción /recomendaciones/ ya pinta catalogue-badge--edition. «Más vendido»: 0 en la página y mas_vendidos_amazon = 0 en data/ de main, falta el dato. Fusionada aquí «Barrer Más vendidos por departamento» (#2792 fusionada el 23/12, código en main; sin dato en el catálogo todavía). La categoría junto a «Más vendido» está en la lista de David.
