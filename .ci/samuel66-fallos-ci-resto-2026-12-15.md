# Fallos de CI que samuel60 dejó «solo agrupados» (samuel66, 15/12/2026)

Solo lectura sobre la caché de logs de samuel60 (`%TEMP%/samuel60-logs`, 192 logs; cero descargas nuevas). Script: `python -X utf8 .ci/samuel66-clasificar-rb.py` (primera línea de error real de Recommendations browser QA, ignorando el aviso de caché). No se ha tocado workflows, Cloudflare ni `.dp-guia-boton` (samuel62, PR #2317). Sin secretos.

## 1. Post-deploy deep audit en `/prensa` (27–29 logs; samuel60 contó 25)

- **Error real**: `AssertionError: /prensa` en `qa/production-professional-resources-audit.mjs` (`exact('/prensa','prensa.html')`). Producción servía los assets con huella (`/assets/v1-base.css?v=e916237218`, `preload` de los CSS de shell) y el auditor esperaba el fuente (`?v=3`, `?v=2`). Es decir: el auditor comparaba contra el repo sin aplicar el versionado por contenido del despliegue (ADR 0006, #2084, 10/12).
- **Ventana**: 11/12 01:49 → 12/12 07:56 (último caso).
- **Qué lo arregló**: `7ab35a97980` «reproducir el versionado transitivo de assets publicados» (#2142, 12/12 08:24, minutos después del último fallo). `readPublished` aplica ahora `fingerprintView`.
- **¿Puede volver?** Solo si `scripts/huella_assets.py` y `qa/lib/cover-store-view.mjs` se desalinean. Ese riesgo ya lo cubre `qa/published-fingerprint-test.mjs`, que compara ambas implementaciones; comprobado hoy: PASS. Sin código nuevo.

## 2. Recommendations browser QA: causa real por caso (85 runs fallidos con log)

El aviso «Unable to reserve cache» aparece en 13 runs y **no es la causa**; su error real es el mismo de los demás.

| Causa (primera línea real) | Casos | Con aviso de caché | Ventana | Clase | Estado / quién lo cerró |
|---|---:|---:|---|---|---|
| `N estrecho: N enlaces de menos de N px` (catalogue-device-matrix, 320 px) | 18 | 0 | 12/12 22:53 → 13/12 18:59 | fallo real de la web (objetivos táctiles <24 px) | no vigente; el siguiente cambio de CSS/JS con enlaces de 24 px es #2260 (14/12 12:25) |
| `N consultas sin paridad` (catalogue-filter-parity; mismos ids en distinto orden) | 12 + 2 | 2 | 10/12 → 14/12 06:54 | oráculo de test desalineado con el motor (desempate de orden) | no vigente; #2238 «el oráculo desempata como el motor» (14/12 09:42) |
| `locator.waitFor` `.dp-guia-boton` en `/recomendaciones/autores/` | 10 + 4 | 4 | 14/12 22:40 → 15/12 12:48 | fallo real de la web (regresión de #2262) | **vigente**, lo lleva samuel62 (#2317); todos los fallos de RB del 15/12 son este |
| `FALLO … /recomendaciones/editoriales/: recorrido de sellos distinto del esperado` | 8 + 2 | 2 | 12/12 07:04 → 13/12 21:59 | fallo real de la web/datos (la ficha de sellos cambió con los lotes de sellos) | no vigente; el mensaje ya no existe en `qa/` |
| `la primera tarjeta empieza a N px (presupuesto N)` / `baja` | 6 + 3 | 0 | 9/12 → 11/12 | test de maquetación sensible a lo que haya sobre la tarjeta | no vigente |
| `strict mode violation: a.catalogue-buy-link resolved to N elements` | 5 + 1 | 1 | 11/12 02:20 → 05:30 | test frágil (selector no único) | no vigente |
| `html{font-size:N%!important}` en `/recomendaciones/` | 2 + 1 | 2 | 9/12 | fallo real de la web | no vigente |
| `getComputedStyle … not of type 'Element'` | 2 + 1 | 1 | 10/12 12:16 → 13:42 | test frágil (elemento ausente en el evaluate) | no vigente |
| `hash de página ≠ página mostrada` (fuzz de secuencias) | 2 + 1 | 0 | 12/12 y 14/12 08:42–09:50 | web/test sin diagnosticar | no vigente |
| Sueltos: `locator.focus` timeout, `locator.click` timeout, «La ficha enlaza a la página de su editorial», `strictly deep-equal`, título de Huachicol | 5 × 1 | 0 | 9–11/12 | mezcla (timeouts de un solo caso, contenido de ficha) | no vigente |

«Casos» = runs de `failure` con esa primera línea; «N + M» separa los que no llevan aviso de caché (N) de los que sí (M, ya incluidos en la columna de aviso). Total: 85 runs; 13 con aviso.

## 3. Decisión sobre PR de código

**No hay PR de código.** De las causas con más de 3 casos: las tres de mayor volumen (estrecho, paridad, sellos) y las dos de maquetación/selector ya dejaron de fallar y tienen su arreglo en main; la única vigente (`.dp-guia-boton`) la lleva samuel62 y se pidió no tocarla. Un test nuevo sin fallo vigente sería ruido. Esta PR lleva solo el informe y el script de clasificación.

## Comprobado

- Error real de `/prensa`, ventana y commit de cierre (#2142): sí, con los logs de la caché; `published-fingerprint-test` PASS hoy.
- Primera línea real de los 85 runs de RB (incluidos los 13 con aviso de caché): sí.
- «Vigente» de cada causa: por la fecha del último caso en la caché (hasta 15/12 15:12) y por el recuento de fallos del 15/12 (13, todos `.dp-guia-boton`).

## Pendiente / no comprobado

- Los commits de cierre de «estrecho» (#2260) y «sellos» son por coincidencia de fechas y de archivos, no por reproducir el fallo antes y después.
- `git log -S` sobre el mensaje de sellos no terminó (repo grande); solo consta que el texto ya no está en `qa/`.
- `release marker 404`, `HTTP→HTTPS`, drift semántico: fuera de esta tarea (workflow/Cloudflare, tras el 18/12).
- Consulta final a la API bloqueada por límite de tasa compartido (403 a las 16:14 UTC): no se pudo ver el estado actual de los últimos runs en vivo ni la lista de PR abiertas completa (las 10 primeras no incluían otra igual).
