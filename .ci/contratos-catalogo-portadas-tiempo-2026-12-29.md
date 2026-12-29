# Contratos del catálogo en rojo por tiempo: portadas relacionadas (29/12/2026)

## Problema
`contratos-catalogo.yml` falló dos veces seguidas en main (runs 52477742945 en 8a04b98c0 y 52498750877 en 5145b0427).
No había ningún dato mal: `check-reading-data.py` cortó por tiempo (`sin terminar en 900 s`) dos contratos en script:
`tests/test-pwa-related-cover-loading.py` (en los dos runs) y `tests/test-public-semantic-references.py` (en el segundo).
En los runs verdes ya iban al límite: portadas 822 s de 900 (run 52470895653) y 532 s en 52503982628.
El commit del primer rojo (#3388, tildes sueltas) no toca nada de esto. Basta con que el runner vaya algo más lento.

## Causa
#3280 (27/12) metió la caché de eventos compartida (`HTML_EVENTOS_DIR`, scripts/html_eventos.py) y, a la vez, hizo
que este contrato le pasara al parser solo `html[inicio:]` (desde la primera sección relacionada). La clave de la
caché es el texto que se trocea, y los demás contratos trocean la página entera. Por eso el trozo nunca acertaba en
la caché: cada una de las ~71.000 fichas se tokenizaba en frío y se grababa en caché sin volver a leerse. Además,
la regex `SECCION.finditer` recorría la página entera con retroceso en cada etiqueta (unos 7 ms por ficha en local).

## Arreglo (tests/test-pwa-related-cover-loading.py)
- `imagenes_conformes(html)`: busca la primera marca de sección (`catalogue-related` / `related-books`) con `str.find`.
  Una imagen de una sección relacionada no puede ir antes de esa marca. Desde ahí, cada `<img>` se recorta con
  una regex que respeta comillas y sus atributos los lee el HTMLParser real (sobre la etiqueta sola). Si todas
  llevan `loading="lazy"` y ninguna lleva `fetchpriority="high"`, la ficha pasa sin trocearse.
- Si hay alguna duda (no cumple, o el número de `<img` no cuadra con lo recortado), la ficha va a `ImageParser`
  con la página entera, que sí acierta en la caché. Los mensajes de fallo son los de antes.
- Test nuevo `test_atajo_solo_aprueba_lo_que_aprobaria_el_parser`: 9 casos (atributos duplicados, mayúsculas,
  comillas sin cerrar) que comprueban que el atajo solo aprueba lo que también aprueba el parser.

## Verificado (local, máquina cargada, 2.241 fichas del checkout principal)
- Contrato viejo con la caché fría: 161 s. Con la caché caliente de la página entera: 104 s. Contrato nuevo con la
  caché vacía: 34,8 s, con 0 fichas dudosas y en verde.
- `pytest tests/test-pwa-related-cover-loading.py -k "not are_lazy"`: 3 pasan, 12 subtests.
- Puerta rápida (test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_git_rutas_nul): 62 pasan.

## Pendiente
- Run de `contratos-catalogo.yml` en la rama y verde en main tras fusionar. La URL de la PR y la del run van en la
  salida del trabajador.
- `test-public-semantic-references.py` (747 a 886 s) no se toca: ya corre en paralelo con `cpu_count` procesos, y
  ahora tiene libre el núcleo que ocupaba este contrato. Si vuelve a cortarse por tiempo, toca otra tarea.
- Fila en `.ci/pendientes/actions/2026-12-29-contratos-del-catalogo-test-pwa-related.md` ([x] con main en verde).
