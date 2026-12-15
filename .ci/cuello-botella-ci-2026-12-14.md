# Cuello de botella de CI (14/12, medido, no supuesto)

Datos: 270 ejecuciones completadas desde el 13/12 18:00 UTC (script `medir.py`, `gh run list`) y el log de los 12 fallos de «Required merge gate».

## Dónde se va el tiempo
- 3.514 de 5.025 minutos de ejecución son de CI de PR. Lo más caro: Required merge gate 918 min (22 ejecuciones, 42 min cada una), Reflow QA 793, Check content indexes 691, Pa11y 595.
- **«Required merge gate» falló 12 de 22 veces (55 %).** Cada fallo cuesta ~42 min más el reinicio de toda la CI de esa PR.
- Reflow, Pa11y, Lighthouse y content-indexes: 0 fallos en la ventana. Son coste sin señal ahora mismo, pero no se tocan sin más (CI congelada hasta el 18/12 y no hay prueba de que sobren).

## Por qué falla el gate (12 fallos)
| Causa | Fallos | Detectable en local |
|---|---|---|
| Contrato nuevo sin clasificar (`test_todo_contrato_esta_clasificado`) | 4 | sí, 3 s |
| `test_gh_listas` / `test_check_reading_data_cobertura` | 2 | sí, segundos |
| Main rojo por #2250 y #2255 fusionadas con un minuto de diferencia (verdes por separado, rojas juntas) | 4 PR | no; se arrastra a todas las PR hasta que main se arregla |
| Sonar | 3 (solapan con otros) | parcial |
| Mi PR #2250 (plantilla y contrato de tarjeta) | 1 | sí |

Al menos 6 de 12 se habrían parado antes del push con tres tests que tardan menos de 10 s. El gate local (`scripts/gate-local.py`) existe desde #1205 y **no está en `norma-corta.md` ni en las tareas de los workers**.

## Conclusión
No falta capacidad de CI: sobra trabajo que entra con fallos conocidos. Cada fallo tardío (40 min) reinicia la CI y alimenta la cola. El problema es de flujo (se empuja sin puerta local; se fusiona sin ver si main está rojo), no de infraestructura.

## Cambios hechos (solo proceso, sin tocar workflows)
1. `norma-corta.md`: antes de cada push, `python -m pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py` más los tests de lo tocado.
2. `norma-corta.md`: no fusionar ni empujar rebase si «Contratos en main tras fusionar» del último main no es success; esperar a que se arregle main.
3. Cerrados #2274 y #2271 (duplicados).

## Cómo sabremos si funciona
Métrica: % de fallos de «Required merge gate» (hoy 55 %: 12/22) y minutos de CI de PR por PR fusionada. Medir con `medir.py` el 17/12. Si no baja de ~25 %, la hipótesis era mala y se revisa con estos mismos datos, no con otro parche.

## Después del 18/12 (solo con cifra previa)
Ver por qué el gate tarda 42 min y qué parte es contratos; valorar fusión en cola (merge queue) para el choque #2250/#2255.
