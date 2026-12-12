# Avisos ntfy · 12/12/2026

- Hecho: configuración de Pulso sin avisos de recuperación ni del agregado «main en rojo» (trabajo de agentes); ambos siguen en registro y estado. Se mantienen los fallos operativos, producción, cupo y avisos de inicio de sesión Meta. No se modifican tareas Windows, workflows ni el repositorio RRSS.
- Corrección de entrega: si ntfy rechaza/falla el envío, no se marca como entregado durante 24 h; se reintenta en la siguiente pasada.
- Comprobado: 37 pruebas de `test_pulso.py` aprobadas, incluidas conservación de fallos silenciados, recuperación sin envío y reintento de entrega fallida. No se enviaron notificaciones de prueba.
- Estado local leído: publicación textos fallida, main en rojo (dos QA) y smoke antiguo; el resto figuraba correcto. Es estado guardado, no una nueva ejecución de todas las sondas.
- Historial accesible de ntfy, consulta de lectura de últimas 24 h: un mensaje «Novedad 2026-12-11: 1 red(es) sin publicar»; ninguno de Pulso. El aviso procede de RRSS fuera del ámbito autorizado. No se comprueba recepción en el teléfono ni otros temas.
- Aplicación: `night-autorepair.cmd` ya toma `scripts/pulso.py` y `config/pulso.json` de origin/main en cada pasada. El cambio estará activo tras fusión y siguiente pasada habitual; no se fuerza una tarea.
- RAM: [informe](ram-trabajadores-2026-12-12.md), PR https://github.com/davidpd89/web-escritor/pull/2140. La RAM y ntfy van en PR separadas.
- Pendiente: verificar la siguiente pasada habitual tras fusión; identificar perfiles exclusivos de trabajadores antes de liberar RAM. CI congelada hasta 18/12: ningún workflow modificado.
- Procesos: aplicación RAM terminó, 0 cierres; ningún navegador propio iniciado. Instant cerró su pestaña tras timeout; el Edge compartido 9263 sigue activo, junto con servicios de David.
- Continuar: «Lee norma-corta.md y este informe; comprueba el estado de las PR de RAM/ntfy y la siguiente pasada habitual de Pulso, sin relanzar tareas ni tocar perfiles compartidos».
