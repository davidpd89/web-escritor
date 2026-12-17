# Sinopsis larga repetida en libros de autores distintos (16/12/2026)

Origen: `.ci/datos-catalogo-2026-12-16.md` (PR #2395), apartado «Sinopsis idénticas».

## Cambios
- `scripts/reparar_en_origen.py`: regla de lote `sinopsis_repetida` (en `REGLAS_DE_LOTE`).
  - Detector único `sinopsis_repetida_entre_autores(libros)` → `{id: motivo}`. Lo comparten el reparador y el contrato.
  - Sinopsis larga = `sinopsis_completa` de ≥ 200 caracteres, libros publicados. Dos libros son del mismo autor si comparten una
    palabra de firma (sin tildes; «Hyuganatsu» ≈ «Nekokurage Hyuganatsu»): ediciones y series del mismo autor no se tocan.
  - Dueño: la autoría cuya URL de sinopsis nombra su título (≥ mitad de las palabras). Si hay uno solo, conserva el texto y se
    acusa a las demás; si ninguno lo prueba (o varios) no hay dueño demostrable y se acusa a todas.
  - Reparador `repara_sinopsis_repetida`: quita los cuatro campos (`sinopsis_completa/_breve/_fuente_url/_tipo`); el libro sigue
    publicado sin sinopsis (nunca tumba el lote). `reparar()` lo llama tras las reglas por libro; es idempotente.
- Contrato `tests/test_sinopsis_repetida_smoke.py` (lo recoge la puerta por `test_*_smoke.py`), con los ids 9791388495380 y
  9791387593391 nombrados. Clasificado en `FAMILIAS_ESPECIFICAS`.
- Datos (salida del reparador, no a mano): 3 libros sin sinopsis ajena.
  - `isbn-9791388495380` (La nobleza de las flores 21): llevaba la de Hirayasumi 10 (que la conserva: su URL nombra su título).
  - `isbn-9791387593391` (Old knight, new post 1) e `isbn-9791387593414` (Persona 5 vol. 2): ambas URLs son coherentes con su
    título, no hay dueño demostrable → las dos pierden el texto. Persona 5 perdía un texto que probablemente era suyo: el
    dato no permite distinguirlo; la auditoría de Amazon (`reading-amazon-audit`) los vuelve a pedir al no tener sinopsis.

## Verificación local
- 128 tests pasan: test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_sinopsis_repetida_smoke,
  test_cuarentena_titulo_repetido, test_reading_quarantine, test_reading_sinopsis_cortada, test_reading_normalizar,
  test_basura_fuente_smoke.
- Tests nuevos: `SinopsisRepetidaEntreAutores` (3: dueño/sin dueño, reparación + idempotencia, lo legítimo no se toca).
- Detector sobre el catálogo real: exactamente esos 3 libros (los otros 14 grupos son ediciones del mismo autor).
- No ejecutado en local (worktree ligero, sin páginas generadas): `check-reading-data.py` completo y páginas regeneradas; los da la CI.

## Pendiente
- CI de la PR y auto-merge los sigue el jefe.
