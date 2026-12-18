# PR #2441 cerrojo-build-pesado: dos contratos rojos (2026-12-18)

Cambios
- scripts/materializar_generados.py: `scripts/cerrojo_build_pesado.py` añadido a FUENTES (los builders lo importan; el test exige FUENTES = cierre de imports).
- scripts/cerrojo_build_pesado.py: sin `time.time()`/`time.strftime()`; `_ahora()` toma la hora del sistema de ficheros (touch + utime + stat). Se quita el campo `hora` del cerrojo (el aviso dice "desde hace N s").

Verificado en local: test_materializar_generados, test_reading_dia_despliegue, test_cerrojo_build_pesado y los 4 de ANTES DE CADA PUSH: 107 passed.
puerta_previa: lista 312 contratos, no se ejecuta en local; la cubre Actions.
Pendiente: veredicto de Actions (lo sigue el jefe). Run original fallido: 50178556911.
