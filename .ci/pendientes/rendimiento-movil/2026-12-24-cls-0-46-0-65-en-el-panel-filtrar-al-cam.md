---
estado: "[ ]"
prioridad: "baja"
tarea: "CLS 0,46-0,65 en el panel Filtrar al cambiar fechas desde/hasta (móvil)"
pr: ""
---
24/12 recorrido-bugs-movil (CLS ya como Core Web Vitals, peor ventana): el dialog#catalogue-refine cambia de alto y se recoloca tras escribir desde/hasta (0,157 Pixel 7, 0,243 iPhone 13 por salto) y tras paginas=muy-larga. El arreglo toca la maqueta del panel (anclarlo arriba/abajo o reservar alto): es diseño, consultar a David antes.
  - 24/12 fix/panel-filtrar-cls: alto fijo 86dvh aplicado (aprobado). El panel ya no salta (CLS del dialog 0,19-0,24 -> 0,000; alto constante). Queda CLS 0,14-0,27 DENTRO del panel: al poner hasta=1926 el JS oculta 4 grupos sin libros (Tipo, Género, Subgénero, Edición) y Fechas sube 188 px. Arreglarlo es diseño (dejar los grupos vacíos desactivados en su sitio o reservar su hueco): consultar a David. QA: qa/panel-filtrar-cls.mjs (QA_ESTRICTO=1 lo cuenta como fallo).
