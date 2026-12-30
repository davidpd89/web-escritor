"""Ningún job que necesita el sitio construido puede cortarse mientras lo espera o lo construye.

09/12: Lighthouse tenía 15 min de timeout y la espera a «construir» de la puerta tenía un plazo de 15 min
(scripts/esperar_cache_main.py). En #2039 y #2040 el job se canceló a mitad de la medición: rojo sin fallo real.
29/12: lo mismo en main. Explore, Atlas, Assistant, Navigation y Recommendations se cancelaron esperando la caché o
construyendo en frío; Radar construía el sitio sin usar la acción y agotaba su plazo.

Mínimo = espera entera (si el job puede esperar) + construir en frío si vence + el trabajo propio del job.
timeout-minutes es un techo: subirlo no gasta minutos salvo que el job se cuelgue.
"""
import functools
import importlib.util
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
SPEC = importlib.util.spec_from_file_location("esperar_cache_main", ROOT / "scripts" / "esperar_cache_main.py")
ESPERA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ESPERA)

ESPERA_MIN = (ESPERA.PLAZO_S + ESPERA.PLAZO_COLA_S) // 60
CONSTRUIR_FRIO_MIN = 35  # «Generados en main» sin caché: 18-33 min el 29/12
CHEQUEOS_MIN = 15        # trabajo propio de un QA normal: 1-7 min medidos en main
# Trabajo propio medido en main por encima de lo normal (29/12), con margen.
PROPIO_MIN = {
    ("editorial-facts-check.yml", "editorial-facts"): 25,             # 13 + Manecillas
    ("atlas-directory-sync.yml", "sync"): 35,                         # 20-25
    ("content-index-check.yml", "grupo"): 30,                         # hasta 24 (catálogo)
    ("contratos-catalogo.yml", "contratos"): 45,                      # 29-39
    ("eventos-browser-qa.yml", "browser-qa"): 25,                     # 4, y 24 una vez
    ("findability-browser-qa.yml", "findability-qa"): 30,             # hasta 26
    ("main-contratos.yml", "contratos"): 70,                          # hasta 65
    ("pa11y-baseline.yml", "pa11y-shard"): 30,                        # 12-14, y 28 en la vía completa
    ("reading-intake-qa.yml", "offline-tests"): 20,                   # 12-17
    ("recommendations-browser-qa.yml", "recommendations"): 25,        # 10-22
    ("sitewide-console-errors-qa.yml", "sitewide-console-errors"): 25,  # 15-23
    ("sitewide-reflow-qa.yml", "reflow-shard"): 80,                   # 27-35 y 73 en el barrido completo
}
# La acción no espera en estos flujos: uno es el productor y el otro construye para los demás.
SIN_ESPERA = {"Generados en main", "Required merge gate"}
ACCION = re.compile(r"actions/(materializar|construir-como-despliegue)\b")

# Construyen el sitio sin la acción porque la caché de main no les sirve. Añadir uno exige el motivo.
SIN_ACCION = {
    ("radar-clock-refresh.yml", "refresh"): "cambia data/** antes de listar el árbol: su huella no está en ninguna caché",
    ("content-index-check.yml", "esperar"): "solo pide la huella (materializar_generados.py --huella), no construye",
}
LISTA_ARBOL = re.compile(r"arbol_publicado|arbol-publicado|listarPublicado")
RUTA_SCRIPT = re.compile(r"(?:scripts|qa|tests)/[\w./-]+\.(?:py|mjs|js|sh)\b")


def disparadores(data):
    on = data.get("on", data.get(True))  # YAML 1.1 lee `on` como True
    return {on} if isinstance(on, str) else set(on or ())


@functools.cache
def jobs():
    return list(_leer_jobs())


def _leer_jobs():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for name, job in (data.get("jobs") or {}).items():
            yield path.name, name, data, job


def pasos_que_materializan(job):
    return [p for p in job.get("steps") or [] if ACCION.search(str(p.get("uses", "")))]


def puede_esperar(data, job):
    """Réplica de la condición del paso «esperar» de .github/actions/materializar/action.yml, por exceso."""
    for paso in pasos_que_materializan(job):
        if str((paso.get("with") or {}).get("esperar-en-pr", "false")).lower() != "false":
            return True
        solo_pr = re.search(r"github\.event_name == 'pull_request'", f"{paso.get('if', '')}")
        if (data.get("name") not in SIN_ESPERA and not solo_pr
                and disparadores(data) & {"push", "schedule", "workflow_dispatch"}):
            return True
    return False


def plazos(job):
    """(menor, mayor) de timeout-minutes; en una expresión, de sus ramas `&& N` y `|| N`. Sin valor: 360 de GitHub."""
    valor = job.get("timeout-minutes", 360)
    numeros = [valor] if isinstance(valor, int) else [int(n) for n in re.findall(r"(?:&&|\|\|)\s*(\d+)\b", str(valor))]
    return (min(numeros), max(numeros)) if numeros else (0, 0)


def scripts_del_job(job):
    for paso in job.get("steps") or []:
        for linea in str(paso.get("run", "")).splitlines():
            if not linea.lstrip().startswith("#"):
                yield from RUTA_SCRIPT.findall(linea)


def lista_el_arbol(job):
    encontrados = []
    for rel in dict.fromkeys(scripts_del_job(job)):
        ruta = ROOT / rel
        if ruta.is_file() and LISTA_ARBOL.search(ruta.read_text(encoding="utf-8", errors="replace")):
            encontrados.append(rel)
    return encontrados


class TimeoutCubreEspera(unittest.TestCase):
    def test_hay_jobs_que_esperan(self):
        con_espera = [f"{f}:{j}" for f, j, data, job in jobs() if puede_esperar(data, job)]
        self.assertGreater(len(con_espera), 40, "la detección ha dejado de encontrar los QA de main")
        self.assertIn("lighthouse-ci.yml:lighthouse", con_espera)
        self.assertIn("explore-territories-qa.yml:territories-qa", con_espera)

    def test_el_plazo_cubre_esperar_construir_y_lo_propio(self):
        cortos = []
        for fichero, name, data, job in jobs():
            if not pasos_que_materializan(job):
                continue
            minimo = CONSTRUIR_FRIO_MIN + PROPIO_MIN.get((fichero, name), CHEQUEOS_MIN)
            menor, mayor = plazos(job)
            if menor < CONSTRUIR_FRIO_MIN + CHEQUEOS_MIN:
                cortos.append(f"{fichero}:{name} tiene {menor} min; construir en frío exige "
                              f"{CONSTRUIR_FRIO_MIN + CHEQUEOS_MIN}")
            if puede_esperar(data, job):
                minimo += ESPERA_MIN
            if mayor < minimo:
                cortos.append(f"{fichero}:{name} tiene {mayor} min y necesita {minimo}")
        self.assertEqual(cortos, [], "sube timeout-minutes (es un techo, no gasta minutos)")

    def test_quien_lista_el_arbol_publicado_usa_la_accion(self):
        """arbol_publicado construye el sitio sin caché ni aviso de plazo si nadie lo ha materializado antes."""
        sin_accion = [f"{fichero}:{name} ({', '.join(scripts)})"
                      for fichero, name, _data, job in jobs()
                      if not pasos_que_materializan(job) and (fichero, name) not in SIN_ACCION
                      and (scripts := lista_el_arbol(job))]
        self.assertEqual(sin_accion, [], "añade el paso «Materializar generados» antes de esos scripts")

    def test_las_excepciones_existen_y_caben_construyendo(self):
        por_clave = {(f, n): job for f, n, _d, job in jobs()}
        for clave in SIN_ACCION:
            with self.subTest(job=clave):
                self.assertTrue(lista_el_arbol(por_clave[clave]), "ya no lista el árbol: quita la excepción")
                self.assertGreaterEqual(plazos(por_clave[clave])[0], CONSTRUIR_FRIO_MIN + CHEQUEOS_MIN)
        for clave in PROPIO_MIN:
            with self.subTest(job=clave):
                self.assertTrue(pasos_que_materializan(por_clave[clave]))

    def test_quien_puede_esperar_puede_consultar_la_cache(self):
        """Sin `actions: read` esperar_cache_main.py no ve al productor y cada job construye el sitio entero."""
        sin_permiso = []
        for fichero, name, data, job in jobs():
            permisos = job.get("permissions", data.get("permissions"))
            if puede_esperar(data, job) and permisos not in ("read-all", "write-all") \
                    and (permisos or {}).get("actions") not in ("read", "write"):
                sin_permiso.append(f"{fichero}:{name}")
        self.assertEqual(sin_permiso, [])

    def test_third_party_materializa_antes_que_sus_pruebas(self):
        job = next(j for f, _n, _d, j in jobs() if f == "third-party-integrations-qa.yml")
        pasos = job["steps"]
        accion = next(i for i, p in enumerate(pasos) if ACCION.search(str(p.get("uses", ""))))
        prueba = next(i for i, p in enumerate(pasos) if "test-third-party-integrations.py" in str(p.get("run", "")))
        self.assertLess(accion, prueba)

    def test_el_job_que_solo_espera_cabe_en_su_plazo(self):
        """content-index-check/esperar no materializa, pero alarga la espera en cola con PLAZO_COLA_S."""
        vistos = 0
        for fichero, name, _data, job in jobs():
            for paso in job.get("steps") or []:
                if "scripts/esperar_cache_main.py" in str(paso.get("run", "")):
                    vistos += 1
                    cola = int((paso.get("env") or {}).get("PLAZO_COLA_S", ESPERA.PLAZO_COLA_S))
                    with self.subTest(job=f"{fichero}:{name}"):
                        self.assertGreaterEqual(plazos(job)[0], (ESPERA.PLAZO_S + cola) // 60 + 5)
        self.assertGreater(vistos, 0)


if __name__ == "__main__":
    unittest.main()
