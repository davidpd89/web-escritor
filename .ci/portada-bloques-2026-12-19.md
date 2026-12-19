# Portada por caminos y carriles Copilot (19/12/2026)

## 1. Portada por caminos — PR #2552
https://github.com/davidpd89/web-escritor/pull/2552 (rama `feat/portada-caminos`, worktree `.worktrees/portada-bloques`; auto-merge squash).

### Cambios
- Portada: solo «Elige tu camino» con tres tarjetas (Soy escritor · Busco libros para leer · David Porto Díaz), dos chips por tarjeta y visita guiada de 7 pasos («¿No sabes por dónde empezar? Te lo explico en un minuto»).
- La portada antigua pasa a `/david-porto-diaz/`, con los cambios de main: CSP, enlaces limpios, v1-shell.js?v=54. Alta en `data/content-registry.json` (`author-portal`) y en mapa-del-sitio.
- Menú de cabecera: el panel de dos grupos mide 500 px; los otros miden 737-983 px (desde 768 px de ancho).
- Cajón:
  - caminos, iconos y Telegram/Discord, sin rayas;
  - «Contacto» abre el selector Gmail/Outlook/app/copiar.
- prensa: botón «Contactar por email».
- Fotos en blanco y negro:
  - Pexels 6143830, de cottonbro studio;
  - Pexels 7381555, de Francesco Ungaro;
  - recorte de hero-tinta-final.
- Versiones de assets: v1-shell.js 54, v1-shell.css 22, v1-shell-base.css 15, más TRACKED_ASSETS y el test de contrato.
- Baselines visuales de home (mobile/tablet/desktop) recapturados con el workflow manual. Run 50529431997, commit bbf70f8e6fe.

### Verificado
- Local, todo PASS:
  - build-site-shell --check;
  - check-asset-versions;
  - check-global-discoverability y navigation-coverage;
  - test-home-header-navigation;
  - paridad de navegación, CSP y breadcrumb;
  - mw-0080;
  - build-public-dist;
  - sitemap con david-porto-diaz/.
- Batería Playwright en 10 anchos (320-1920):
  - 59 enlaces;
  - sin errores de JS;
  - sin scroll horizontal;
  - paneles dentro de pantalla;
  - visita guiada de 7 pasos.
- Los 7 «enlaces rotos» locales son URL limpias que el http.server no resuelve. En producción dan 200.
- CI: «Compare against committed baselines» falló solo por home (cambio esperado); se arregló con los baselines nuevos.

### Pendiente
- mw-0083 no se probó en local porque falta el navegador Playwright de Node. Queda para la CI.
- Tras la fusión, comprobar en producción /, /david-porto-diaz/, /prensa, los menús y sitemap.xml.

## 2. Carriles de textos Copilot — #2551 fusionada
- PingID: aviso ntfy «PING ID pc personal» y espera larga hasta que se meta el código.
- Edge y pestaña persistentes. Varios lotes por chat (MAX_TURNOS_CHAT=24, TURNOS_LOTE=4); chat nuevo solo al llenarse.
- Relanzados desde `.worktrees/textos-agrupar-20261213` (origin/main con #2551):
  - 9264: bucle con PID 6308, log `copilot-servicio.log`;
  - 9266: bucle con PID 19168, `--desde-final`, log `copilot2-servicio.log`.
- Verificado en los logs: aviso PingID enviado; varios «Lote de 6» seguidos en el mismo chat (9266: 4 lotes en unos 4 min).

## Procesos
- Cerrado el http.server de 8777, que era mío.
- Siguen activos:
  - los dos carriles Copilot;
  - review_app (PID 744, de David).
