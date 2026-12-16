# Cuarentena 3 ISBN y cuota Codex (16/12/2026)

## Comprobado
- origin/main `data/reading-quarantine.json` (fichero del 15/12): siguen isbn-9788470749919 y isbn-9788413197845 (título repetido) e isbn-9781329655430 (título «A»).
- Causa: #2345 (datos 15→16/12) abierta, no fusionada. Los dos primeros ya no chocan con `book_title` de main (#2269, reproducido en el informe de #2386) y salen al fusionarla. El tercero lo cubre #2386 (abierta, BLOQUEADA a la espera de checks): `repair_normalizar` pasaba `reparar()` sin recuperadores. Sin código nuevo.
- Codex: `~/.codex/sessions` solo tiene sesiones hasta el 14/12; su `rate_limits` da `credits.balance` 0 y primary/secondary null: sin cuota.

## Cambios
- `.ci/PENDIENTES.md` líneas 69 y 76: notas con el estado; ambas siguen abiertas (no resueltas).

## Pendiente
- Fusionar #2345 y #2386 y comprobar que el fichero de main queda sin esas 3 entradas (el 9781329655430 solo si todostuslibros devuelve título válido).
- Repetir lectura de sesiones de Codex cuando haya una posterior al 14/12.
