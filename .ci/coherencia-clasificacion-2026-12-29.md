# Coherencia de la clasificación — 2026-12-29

**Encargo:** que un libro no salga en una categoría que no es la suya, como método y sin excepciones por título.

**Causa:** la respuesta correcta ya estaba guardada (veredicto o segunda opinión), pero solo la usaban los canales. La
web, las páginas de categoría y los relacionados usaban la categoría de Amazon sin contrastar.

**Cambios** (ADR 0013)
- `scripts/coherencia_clasificacion.py`: corrige lo incompatible al construir, en todas las salidas a la vez.
- Relacionados de otro autor: género común y mismo formato (cómic o no).
- Los dudosos pasan al principio de la cola diaria de veredictos. No bloquean la carga.

**Medido en local** (45.887 libros): 2.700 corregidos, 848 dudosos, 0 sin categoría, idempotente. En 202 fichas de
muestra, todas conservan 6 relacionados y cambian 11.

**No probado en local** por la copia ligera (faltan portadas y HTML): test_catalogo_movil_decidido,
test_catalogue_index, test_filtros_fila_arriba y un caso de test_generos_jerarquia y otro de
test_materializar_generados. Los cubre Actions.

**Pendiente**
- PR, CI, despliegue y comprobación en la web de isbn-9791388495410 e isbn-9788439748533.
- Los géneros propios de esos libros (tema «Arte y diseño») se recalculan en la próxima carga o publicación de
  veredictos; hasta entonces sus relacionados son cómics, pero poco afines.
- Las cargas siguen pausadas; este trabajo no las reactiva.
