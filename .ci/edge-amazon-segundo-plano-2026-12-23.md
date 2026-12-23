# Edge de Amazon en segundo plano (23/12/2026)

**Cambios** (scripts/amazon_edge.py, usado por barrido 9290, listados 9276 y lector 9275):
- `crear_pestana_fondo()`: Target.createTarget background:true por CDP de navegador; si falla, cae a /json/new.
- `lanzar_edge` arranca con --start-minimized; `minimizar()` (movido desde amazon_barrido) tras abrir la pestaña.
- `limpiar_blancas()`: al abrir cierra about:blank ajenos a Lectores vivos con >30 s en blanco; nunca amazon ni propias.
- Test: tests/test_amazon_edge_segundo_plano.py (CDP simulado, sin red).

**Comprobado**: test_amazon_edge_segundo_plano, test_amazon_edge_ficha, test_amazon_barrido y los 3 de la puerta rápida en local.
**No comprobado**: efecto real en los Edge 9275/9276/9290 (requiere reiniciar los procesos); CI.
**Pendiente**: reiniciar los tres Edge/procesos para que cojan el código y mirar que no saltan al primer plano.
