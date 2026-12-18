# Avisos ntfy — 17/12/2026

Evidencia local recogida: 2026-12-17T20:00:39.

- Continuidad: x3 anterior (pid 9328) figura muerto tras reinicio; reanudado a las 19:25. No se encontró worktree/rama ni PR ntfy pendiente de aquella ejecución; fix/ram-ntfy era una tarea anterior distinta. Cambios ajenos de main conservados.
- Ramas propias: fix/ntfy-x3-1217 en web-escritor y rrss-davidporto-CODE; worktrees bajo C:/GIT/web-escritor/.worktrees/. No había commits x3 identificados sin empujar.
- Alcance: rutas solicitadas; web se consultó también en origin/main porque el checkout principal carecía de config/pulso.json. No se leyó el índice de memoria.

| Emisor | Disparador | Frecuencia / evidencia | Texto típico | Criterio y cambio |
|---|---|---|---|---|
| ia: Vigila-Tareas → VNtfy | ia-cola / vigila.ps1; detección de tareas y GitHub | Ver recuentos de detecciones; entregas no confirmadas | Cola: detecciones sin arreglo automático | Filtro común + dedup 3 h; backup .bak-1217x3 |
| ia: Vigila-Cola → VNtfy | cola sin lanzamiento durante varias vueltas | Por episodio; antes evitaba el filtro común | Cola parada; causa: cuentas por encima del tope / disco / capacidad | Cuota temporal y capacidad ocupada → log; bloqueo restante → dedup 3 h |
| web: scripts/pulso.py | night-autorepair.cmd; la tarea Windows figura deshabilitada | Recordatorio 24 h; no se atribuyen envíos al script local antiguo | Pulso: proceso(s) parados / recuperado | Recaída conserva último aviso ≥3 h; internos y cupo diario → log en la PR |
| web: scripts/meta_web.py; meta_bucle.py es consumidor | Meta AI solicita iniciar sesión; tareas Meta activas | Ya limita a 1 aviso/puerto/3 h | Meta AI sin sesión | Se mantiene: David debe iniciar sesión |
| RRSS: tools/notify_cards.py | emisor común; revisión de tarjetas y llamadas de otros scripts | Antes recordaba tarjetas cada 1 h; entregas sin log común | Tarjetas por revisar | Política humana común + SQLite entre procesos, dedup 3 h |
| RRSS: tools/circuit_breaker.py | nueva retención manual / captcha / sesión | Ya excluye rate_limit, timeout y pausas automáticas | Red retenida hasta revisión / pausada (auth) | Mantiene intervención humana; dedup común añadido |
| RRSS: tools/chatgpt_consult.py | sesión ChatGPT realmente cerrada tras recuperación automática | Ya tiene recordatorio de sesión 3 h | RRSS: ChatGPT necesita intervención | Se mantiene detrás de dedup común |
| RRSS: tools/vigilante_noche.py | ALERTA de navegador/cadena/ronda sin actividad | Bucle por defecto 300 s; activación actual no confirmada | RRSS alerta | Anomalía automática → log; una causa humana explícita puede pasar |
| RRSS: tools/novedad_aviso.py y ocho wrappers *.cmd | fallo de publicación, vigilante o resumen programado | Vigilante programado y resumen; detalle en inventario de tareas | La novedad del día NO ha salido / con fallo | Fallos automáticos y resumen → log; sesión/captcha manual → móvil |
| RRSS: tools/resumen_dia.py | informe diario | Tarea RRSS_informe_diario; detalle en inventario | RRSS resumen del dia | Resumen → log |
| RRSS: tools/export_request.py | solicitud o recordatorio de descarga de datos | Según solicitud; entregas no confirmadas | Descarga de datos de una red | Se mantiene: descarga manual; dedup común 3 h |
| RRSS: tools/portatil/descargas_meta.py | renovación manual de exportaciones Facebook/Threads | Tiene recordatorio por días y reintento de entrega 1 h | Renovar datos de Facebook / Threads | Se mantiene: requiere descarga manual; dedup común 3 h |
| RRSS: tools/tiktok_app_export.py | TikTok pide SMS | Espera respuesta 15 min; evita nueva solicitud de SMS 2 h | Código SMS de TikTok | Se mantiene solicitud humana; envío común dedup 3 h |
| RRSS: tools/content_publisher.py | publicación TikTok sin confirmar | Por incidente | TikTok: publicacion sin confirmar | Se mantiene: David revisa el perfil; dedup común 3 h |
| RRSS: tools/amazon_vinted.py | retirada automática de artículo | Por retirada | Amazon retirado | Acción ya ejecutada → log |
| RRSS: tools/vinted_ropa.py | artículo vendido que requiere compra | Por venta | VENDIDO Amazon; Comprar | Se mantiene compra humana; dedup común 3 h |
| RRSS: SISTEMA_PROMO_COMUNIDAD/manuales.py | tarea RRSS Promo avisos ntfy deshabilitada | No activa por tarea Windows | Avisos de promoción | Sin cambio: no se ha activado |
| RRSS: action_catalog.py, mechanical_round.py, round_queue.py, tiktok_publish.py | referencias/opciones/consumidores; sin transporte independiente localizado | A través de los emisores anteriores | No emisor adicional | Cubiertos por la puerta común donde llaman a notify_cards |
| automatizasinhumo | búsqueda de código versionado y archivos de scripts | Sin emisor ntfy de código localizado; coincidencia binaria descartada | — | Sin cambios |
| GitHub Actions de los tres repositorios | búsqueda ntfy en workflows y referencias de scripts web | Sin publicación ntfy directa localizada en los workflows consultados | — | Sin cambios en workflows |

## Recuentos locales

- 29 detecciones en atascos.log durante las últimas 24 h disponibles; NO equivalen a avisos entregados.
- Desglose: {"cola parada": 5, "PR SIN DUENO": 2, "RUN COLGADO": 10}.
- 117 tareas inventariadas con acciones, disparadores, último resultado y estado: tmp/ntfy-x3-tareas.json (copia local sin URLs).

## Avisos de cuenta y atascos

- Ruta localizada para cuentas por encima del tope: Vigila-Cola → VNtfy. No se encontró otro emisor explícito samuel/portodiaz/codex/davidpd en las rutas de código consultadas. La atribución del aviso concreto recibido por David queda sin confirmar sin su título o historial autorizado.
- Además del vigilante ia, pulso avisa de procesos parados y RRSS/vigilante_noche de cadenas sin actividad. Meta y ChatGPT notifican sesión cerrada cuando requieren intervención.
- ia aplica el cambio directo con backup vigilante.ps1.bak-1217x3. Cambios de repositorio: PR; no se han sustituido copias operativas antiguas ni reiniciado servicios del usuario.

## Verificación y límites

- ia: pruebas aisladas aprobadas, repetidas tras retirar la dedup antigua previa al transporte; sin red ni avisos reales. Sintaxis PowerShell válida.
- Web: 67 pruebas pulso/Meta aprobadas. Primera batería: 119 aprobadas; un fallo nuevo corregido y un contrato git_rutas_nul bloqueado por materialización de generados/captura UTF-8. No se declara este contrato aprobado.
- RRSS: 3 pruebas nuevas aprobadas; 39 regresiones aprobadas y 1 fallo en .cmd ajeno al diff (LF en vez de CRLF del checkout de prueba).
- Puerta previa web: 44 contratos seleccionados; ejecución detenida al superar 600 s sin veredicto; no aprobada, la cubre Actions. Último main completado consultado: success, run 50122636283. Sin sondeo de CI.
- ChatGPT Instant: intento en 9263 falló con ECONNREFUSED; este informe es un registro de ejecución y tabla de evidencias. No se abrió navegador.
- Entregas reales 24 h: sin confirmar; consulta privada ntfy pendiente de autorización expresa tras rechazo automático.
- Pendiente: CI/fusión y aplicación de PR en copias operativas; atribución exacta del aviso de cuenta. No se ha esperado CI remota.

## Tareas relacionadas (inventario de cierre)

| Tarea | Estado | Intervalo programado | Acción |
|---|---|---|---|
| ia-cola | Ready | PT5M | powershell.exe |
| ia-vigila | Ready | PT2M | powershell.exe |
| RRSS Novedad resumen | Ready | MSFT_TaskDailyTrigger | C:\Users\pblac\AppData\Local\Programs\Python311\pythonw.exe |
| RRSS Promo avisos ntfy | Disabled | PT1H | C:\Users\pblac\AppData\Local\Programs\Python311\pythonw.exe |
| RRSS Vigilante novedad del dia | Ready | PT15M | C:\Users\pblac\AppData\Local\Programs\Python311\pythonw.exe |
| RRSS_informe_diario | Ready | MSFT_TaskDailyTrigger | C:\Users\pblac\AppData\Local\Programs\Python311\pythonw.exe |
| web-escritor-autorepair | Disabled | PT1H | wscript.exe |
| web-escritor-gemini-meta-9229-9239 | Running | MSFT_TaskDailyTrigger, MSFT_TaskLogonTrigger | C:\Users\pblac\AppData\Local\Programs\Python311\pythonw.exe |
| web-escritor-textos-meta | Running | MSFT_TaskLogonTrigger, MSFT_TaskDailyTrigger | C:\Users\pblac\AppData\Local\Programs\Python311\pythonw.exe |

PR RRSS: https://github.com/davidpd89/rrss-davidporto-CODE/pull/253.

Clasificador: denegó consultar el historial privado ntfy por usar el tema como credencial en la URL; se solicitó autorización explícita y no se ejecutó esa consulta.
