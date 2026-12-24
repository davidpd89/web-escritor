---
estado: "[ ]"
prioridad: "alta"
tarea: "Carga sin publicar 22-24/12: pulso relanza, reanuda tras main verde, encarga el arreglo y avisa (carga_publicada, hueco_novedades)"
pr: ""
---
Medido: ultima carga fusionada #2591 (21/12 09:24); las del 22, 23 y 24 guardaron datos en automation/reading-datos-* sin PR; run 51485895680 success con aplazado; 51543633601 paro por main rojo antes de abrir PR y reintento_main_verde no la reanudaba (solo con PR roja). Arreglo: pulso.carga_publicada + hueco_novedades, noche.py main-verde --cabeza sin-pr, ::error CARGA SIN PUBLICAR en cerrar, altas-por-dia con _publicadas. Verificar en real: proxima carga aplazada muestra la anotacion; pulso relanza con >30 h.
