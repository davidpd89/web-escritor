# Monetización de la web: plan vivo (abierto el 10/12/2026)

Encargo de David (10/12): meter monetización por toda la web, **cosa a cosa y poco a poco**. Todo lo que se pueda
configurar para ganar dinero se hace. Las altas en sitios las hace David: aquí queda qué hay que registrar, dónde y
qué hago yo después.

## Fuentes

| Fichero | Qué es |
|---|---|
| `radar-ingresos-2026-12-05.md` | Documento maestro, 3 083 líneas. Programas con sus condiciones verificadas, un mapa de integración por sección (§9), un plan P0/P1/P2 (§11) y una auditoría de la web (§14). |
| `radar-oportunidades-2026-12-04.csv` | 388 oportunidades: ID M.., comisión, cookie, pago, encaje, integración, prioridad, estado y fuente oficial. Por prioridad: 17 P0, 171 P1 y 200 P2. |
| `altas.md` | Lista de altas generada del CSV (P0 y P1), para ir marcando. Se regenera con `python .ci/monetizacion/altas_monetizacion.py .ci/monetizacion` (machaca las marcas: copiarlas antes). |

## Primero: Amazon (lo que ya da dinero)

- [ ] **Plan de comisiones de Afiliados:** https://afiliados.amazon.es/ratePlan (requiere sesión de David).
  - Revisar qué plan tiene la cuenta `davidporto-21`, si hay planes o bonificaciones elegibles y si conviene cambiar.
  - Anotar aquí las tarifas por categoría que salgan en el panel.
- [ ] Cruzar ese plan con lo que vende la web: libros y Kindle al 7 % según el radar (M01). Mirar si Kindle Unlimited, Audible o Prime dan pago fijo por alta (bounties) y en qué páginas encajarían.

## Método (igual para cada vía)

1. **Elegir una vía.** Orden: P0 de `altas.md`, primero lo que cubre lo que Amazon no cubre (Fnac, Casa del Libro, AbeBooks, Kobo). Después el Atlas (Civitatis, Tiqets, izi.TRAVEL), herramientas (software para escritores) y productos propios.
2. **David da de alta la cuenta.** Credenciales en `.env.local` o en secretos de GitHub, nunca en el repo. Se anota abajo, en «Registro de altas».
3. **Integrar en un grupo pequeño de páginas**, no en todo el catálogo a la vez (radar §11, punto 4), con un evento de clic propio en `data/analytics-events.json`.
4. **Medir 2–4 semanas:** clics, ventas aprobadas y comisión. Si funciona, extender; si no, quitar.
5. **Cerrar la línea** en `altas.md` y en `.ci/PENDIENTES.md`.

## Reglas que ya están decididas

- **Amazon se queda.** Las tiendas nuevas se añaden como alternativa cuando coinciden edición y formato. No se sustituye nada sin datos.
- **No se cobra al lector beta** (radar §14). El dinero puede venir, como mucho, de un servicio opcional para autores.
- **Ko-fi y PayPal ya existen** en `/apoyar/`. No hace falta abrir otra plataforma de donaciones.
- **Cosas de la web que dan pie a ingresos** (radar §14):
  - talleres y visitas a clubes en `eventos.html`: falta poner formato y precio;
  - las 21 herramientas: software y plantillas;
  - las 18 páginas del Atlas: visitas, entradas y audioguías.
- **Publicidad display:** AdSense, Mediavine Journey o Raptive. Primero hace falta tráfico medido. Raptive pide GA4 y la web usa GoatCounter, Metricool y Clarity.
- **Sin previsiones de ingresos inventadas:** solo cifras de panel.

## Registro de altas

| Fecha | Programa | Cuenta / ID (sin secreto) | Dónde vive la credencial | Integrado en | Estado |
|---|---|---|---|---|---|
| (antes) | Amazon Afiliados ES | davidporto-21 | — | fichas, ofertas, cabecera | activo |
