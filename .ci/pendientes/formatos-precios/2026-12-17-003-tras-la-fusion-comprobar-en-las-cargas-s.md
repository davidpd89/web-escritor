---
estado: "[ ]"
prioridad: "normal"
tarea: "Tras la fusión: comprobar en las cargas siguientes cuántos de los 681 ganan su segunda ta…"
pr: "#2407, #2345"
---
Tras la fusión: comprobar en las cargas siguientes cuántos de los 681 ganan su segunda tapa (`python scripts/formatos_perdidos.py` y recuento de libros con tapa blanda y dura con precio; hoy 157 con las dos y precio, 150 con las dos en datos pero una sin precio y por eso oculta). Sin credenciales de Creators aquí no se ha podido medir cuántos tienen realmente la otra edición en Amazon. MEDIDO 17/12 (main e2d8715 y datos de #2407): 0 de los 681 han ganado su segunda tapa (siguen 681 con un solo papel, 307 con las dos tapas en datos, como antes). Causa: la carga 16→17 reanudó #2345 «sin nueva consulta» (0 libros nuevos), así que no hubo relleno de formatos; la última fecha formatos_amazon_buscados en el catálogo es 2026-12-13 y 0 de los 681 se han buscado desde DISCOVERY_METHOD_DAY (15/12). Medir tras la primera carga que consulte Amazon (17→18/12 si #2407 se fusiona; si sigue abierta se reanuda otra vez sin consulta). Nota: formatos_perdidos.py en Windows necesita PYTHONUTF8=1 (falla con «≈»).
