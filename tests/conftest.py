"""Las pruebas crean repositorios de juguete: nunca deben heredar el repositorio de quien las lanza.

Git exporta GIT_DIR a los ganchos. El 25/12 un `git init` de una prueba, lanzado desde pre-push, reinicializó el
repositorio real y lo dejó como «bare»: git dejó de responder en todos los árboles.
"""
import os

for _variable in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX', 'GIT_COMMON_DIR', 'GIT_OBJECT_DIRECTORY'):
    os.environ.pop(_variable, None)
