---
estado: "[ ]"
prioridad: "normal"
tarea: "Ficha: histograma de estrellas, idioma, peso y dimensiones, precio de segunda mano y disponibilidad por formato"
pr: "#2822"
---
Campos visibles en la ficha que aún no se leen (ver docs/amazon-campos.md §3). Disponibilidad: marcar formatos solo de terceros para no enlazar a ellos.
  - Triaje 23/12: peso, medidas e idioma en código (#2702). Faltan histograma, segunda mano y disponibilidad por formato. Lo visible: diseño, con David.
  - 23/12 (histograma-disponibilidad): se leen histograma 5★…1★ (si está pintado), segunda mano «desde» y estado por formato (amazon/terceros/agotado/preventa). Los de solo terceros quedan en libro.formatos_solo_terceros y no se enlazan (purchase_formats y amazon_destination); su precio no entra. Pendiente: lo visible (diseño, con David), retirar enlace de agotados y verificar en real tras la próxima auditoría.
  - 24/12 (conciliación): #2822 fusionada (código en main). La parte visible está en la lista de David. Falta verlo en datos tras la próxima publicación de la auditoría: el registro de main no tiene esos campos.
