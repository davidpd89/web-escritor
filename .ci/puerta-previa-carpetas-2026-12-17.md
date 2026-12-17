# puerta_previa por carpetas (2026-12-17)

Cambios: scripts/puerta_previa.py (+ tests/test_puerta_previa.py) elige los contratos que recorren la carpeta del fichero tocado.

Verificaciones: pytest test_puerta_previa + test_reparar_en_origen + test_check_reading_data_cobertura + test_gh_listas = 52 passed (con --basetemp local; el temporal por defecto daba PermissionError en pytest-of-DP, entorno).
Puerta completa local omitida por memoria; la cubre Actions.
data/content-registry.json modificado por los tests: revertido, no se incluye.

Hallazgo: cuando el diff toca scripts/, puerta_previa elige decenas de contratos y deja de ser rapida (>10 min).
Propuesta (sin implementar): tope por numero (p. ej. 8) o por tiempo, y para scripts/ elegir solo los contratos que importan o referencian el fichero tocado (grep del nombre del modulo en tests/); el resto, a Actions.

Pendiente: seguimiento de CI y merge por el jefe.

- rojo CI-027: subprocess sin -z en puerta_previa.py; corregido (ls-tree -z + git_estado.partir).
