# Calidad editorial de los relacionados nuevos de #2185 (13/12/2026)

Sin workflows, sin noindex, sin secretos, sin ChatGPT. Muestra: 30 de 19.512 enlaces nuevos (host -> reforzado) entre el carrusel base y el final de `related_reciprocal`, tomados a intervalos regulares (determinista). Juicio manual con título, autor, categorías compartidas y público.

## Resultado (30)
- Afines claros 16 (53 %): p. ej. Diario de un peregrino -> San Juan de la Cruz; Paradise Kiss -> Nana; Cthulhu 33 -> El niño gusano; Gobernar la extranjería <-> Leyes de Reforma.
- Dudosos 6: comparten categoría amplia pero otro tono (tin can -> Fate Rewinder, Cookids -> Enzo Brown, Bolchoi -> Contigo bajo la lluvia...).
- Malos 6 (20 %): Coraline (infantil) -> La era de Drácula; Condenada (adulto) -> SUPERTATO (infantil); Eclipse en Shadow City -> Lethem (solo «Humor»); Biblioteca Superman -> Hasta el último suspiro; La causa bética -> boxeo; A propósito de la palabra -> Alquimia.
- Misma serie con otro tomo: 2 (Princess Jellyfish 8 -> 9, Fire Force 22 -> 20). Misma obra (`related_work`): 0, como exige el test.
- Métricas: 7/30 con autor común; Jaccard medio de categorías 0,77; público coincide en 26/30 (los 4 restantes, 2 con salto infantil <-> adulto).

## Lectura
Alrededor de la mitad es afín y un 20 % claramente flojo; las causas son categorías muy amplias («Humor», «Ocio», «Religión») y que el público `None` (sin dato) no bloquea un salto a infantil. Es mejora de enlazado a costa de algo de calidad.

## Pendiente (propuestas, no hechas)
- Al reforzar, exigir que no se mezcle público infantil/juvenil con adulto, y exigir ≥2 categorías compartidas o mismo autor.
- Tratar tomos de la misma serie como misma obra para el reparto.
- Muestra de 30 revisada por un solo evaluador (yo); no hay segunda opinión ni métrica de clics.
