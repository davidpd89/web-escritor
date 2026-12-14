# Medición del índice JSON del catálogo (#2241), móvil 390x844, 14/12/2026

Método: `node scripts/medir-catalogo-movil.mjs https://davidportodiaz.com [--sin-indice]` (Chromium headless, UA móvil, sin
caché). El «antes» es la misma producción con `indice-catalogo.json` bloqueado (el JS cae a la ruta anterior de ~260 páginas);
el «después» es producción con el índice (desplegado 14/12 ~06:45).

| Acción | Antes | Después |
|---|---|---|
| Buscar «quijote» (1 clic + escribir) | 3,6–6,6 s, 11,8 MB, 265 peticiones (261 páginas HTML) | 1,1 s, 1,6 MB, 18–19 peticiones (17 páginas) |
| Género «historia» (2 clics) | 0,17–0,38 s | 0,15 s |
| Formato Kindle (1 clic) | 0,22 s | 0,15 s |
| Publicado desde 2024-01-01 | 0,30 s | 0,19–0,21 s |
| Orden «más antiguos» | 0,22–0,28 s | 0,21 s |
| Página siguiente | 0,8 s, 52 KB, 42 peticiones | 0,5 s, 3 KB, 45 peticiones |
| Sesión completa | 12,8 MB, 372 peticiones | 2,5–2,7 MB, 126–140 peticiones |
| Carga de la página / filtros listos | 0,5–3,0 s | 0,3–2,7 s (sin cambio relevante) |

Resultados idénticos antes y después: quijote 19, historia 1845, Kindle 5343, desde 2024 18962; 0 errores JS.
El total inicial estático es 25.127 y el filtrable 23.258: la diferencia (1.869) son libros con fecha futura, ocultos en la
vista por defecto «publicados» (comportamiento previsto, igual antes y después).

Conclusión: sin regresión funcional; el primer filtro baja ~4–6x en tiempo y ~7x en bytes.
Pendiente menor: la búsqueda de texto aún pide una página HTML por resultado mostrado (17 para 19 libros).
