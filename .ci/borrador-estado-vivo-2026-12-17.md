# Borrador: estado vivo de la PR (17/12/2026)

**Defecto (#2412):** push 06:52:39, `gh pr ready` 06:53:10; la ejecución de `ready_for_review` (06:53:14) la canceló la de `synchronize` (06:53:15, mismo grupo de concurrency) con payload `draft=true`. «Comprobaciones previas» falló en «Borrador sin CI pesada» con la PR ya lista; un rerun reutiliza el payload.

**Cambios**
- `required-merge-gate.yml`: «Borrador sin CI pesada» consulta `gh api repos/<repo>/pulls/<n> --jq .draft`; si la API falla usa el payload y lo avisa (`::warning::`). Job `previa` con `pull-requests: read`.
- `ci-plan.yml` (único otro uso de `pull_request.draft`; lo usan las 5 suites de navegador y content-index-check): mismo criterio. Los pasos posteriores pasan de `outcome != 'success'` a `outputs.borrador != 'true'`. No se añade `pull-requests: read` porque los llamadores solo dan `contents: read` y un workflow reutilizable no puede pedir más que su llamador; el repo es público, la lectura funciona y, si no, hay respaldo.
- Los demás «Borrador sin CI pesada» (lighthouse, pa11y, reflow, visual, content-index) leen `needs.plan.outputs.borrador`, ya vivo.
- Contrato nuevo: `tests/test_ci_borradores.py` (fusiona el antiguo test-workflows-borrador-estado-vivo; ningún workflow usa `pull_request.draft` salvo como respaldo `DRAFT_PAYLOAD` junto a la consulta viva).

**Comprobado en local:** contrato nuevo pasa con el cambio y falla sin él; YAML válido; `test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`, `test_gate_espera` (54 ok); `test-required-merge-gate-coverage`. «Contratos en main tras fusionar» del último main: success.

**Pendiente:** ver que la CI de la PR queda verde tras `ready` (lo sigue el jefe). No se probó la rama de fallo de la API en Actions.
