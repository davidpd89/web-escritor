# samuel85 · bugs en herramientas interactivas (2026-12-16)

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Contador: «a - b» y «- Hola» contaban el guion suelto como palabra | Pegar `- Hola\n- Adiós` → 4 palabras | regex `[\p{L}\p{N}'’-]+` admitía solo guiones | filtro: al menos letra o cifra | tests/test-contador-palabras.mjs |
| Contador: un emoji contaba 2 caracteres | `😀😀 hi` → 7 | `.length` UTF-16 | recuento por grafemas (Intl.Segmenter) | ídem |
| Contador: texto largo sin punto congelaba la página | 200.000 caracteres sin `.` | regex de frases con backtracking cuadrático | patrón lineal | ídem |
| Contador: «1 palabras contadas» | Escribir «Hola» | plural fijo | singular/plural | qa/herramientas-recorrido.mjs |
| Legibilidad: decimales con punto (89.8) | Cualquier texto de 20+ palabras | números sin formato es-ES | `num()` con toLocaleString('es-ES') | qa/herramientas-recorrido.mjs |
| Limpiador: rachas largas de espacios tardaban segundos | 60.000 espacios entre palabras | regex con lookahead reintentando por posición | recorrido lineal | tests/test-limpiador-manuscritos.mjs |

Verificado: tests del contador y del limpiador, pytest previo al push, recorrido Playwright de 14 herramientas (falla sin el arreglo, pasa con él; 0 errores de consola/4xx).
No cubierto: json-ld, eventos ics, tarjeta, metadatos y atlas (sondeos hechos en la sesión anterior sin fallos confirmados, sin informe detallado); recorrido de 60 fichas y atlas pendientes.
Zonas de otras PR (no tocadas): ninguna coincide.
