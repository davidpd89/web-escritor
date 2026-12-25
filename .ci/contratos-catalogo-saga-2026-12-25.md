# Contratos del catálogo en rojo por «Sagas» (2026-12-25)

- Síntoma: `contratos-catalogo.yml` en rojo en main desde c10ca5b7d (#3133). Run rojo: https://github.com/davidpd89/web-escritor/actions/runs/51847249888
- Causa: #3133 añadió la casilla «Sagas» (`de-saga`) a `data-categories`; `test_reading_catalogue_navigation_ux.py` solo admitía género, edad y los tokens propios (edición especial, Kindle Unlimited, idiomas).
- Arreglo: `builder.DE_SAGA` entra en los tokens propios del panel (sale de `orden_sagas`, no de palabras clave). El contrato sigue bloqueando cualquier otro grupo.
- Comprobado: puerta rápida (62 pruebas) en verde en local. Run del workflow despachado sobre la rama: https://github.com/davidpd89/web-escritor/actions/runs/51851299864
- Continuación: la sesión anterior se quedó parada esperando ese run sin haber abierto la PR; esta sesión abre la PR con auto-merge.
- Pendiente: ver el veredicto del run en la rama (consultar en la salida de la sesión).
