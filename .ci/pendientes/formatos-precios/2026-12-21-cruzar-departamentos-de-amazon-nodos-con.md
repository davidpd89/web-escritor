---
estado: "nota"
prioridad: "normal"
tarea: "Cruzar departamentos de Amazon (nodos) con nuestras categorías"
pr: ""
---
Cada fila trae los nodos en que apareció (se suman entre pasadas). Tabla nodo -> categoría propia, revisada con GPT; los libros sin categoría la toman del nodo más específico.
  - Árbol de departamentos con nombres y padres ya se publica (amazon-categorias.json); falta la tabla de cruce con nuestras categorías
  - Tabla departamento -> género en reading_taxonomy.department_genre; GenreFallback la usa para libros sin género. Falta: subdepartamentos a temáticas.
