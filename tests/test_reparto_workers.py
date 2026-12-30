"""Reparto del sitio en Workers Static Assets: cada URL la atiende un Worker que tiene su fichero."""
import json
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reparto_workers as rw  # noqa: E402

BASE = {'host': 'h.example.com', 'zona': 'example.com', 'nucleo': 'core', 'prefijo_worker': 'frag',
        'compatibility_date': '2026-11-27', 'noindex': True, 'bloqueante': False,
        'objetivo_ficheros': 4, 'umbral_ficheros': 6, 'maximo_ficheros': 8, 'fragmentos': []}


def sitio(slugs, extra=()):
    rels = ['index.html', '404.html', 'recomendaciones/libros/index.html']
    rels += [f'recomendaciones/libros/{s}/index.html' for s in slugs]
    return sorted(rels + list(extra))


def servido_por(rel_url, plan):
    return rw.worker_de_url(rel_url, rw.indice_prefijos(plan), plan['nucleo'])


class Asignar(unittest.TestCase):
    def test_every_url_of_every_file_is_served_by_a_worker_that_has_the_file(self):
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['recomendaciones/libros/a']},
                                      {'worker': 'frag-02', 'prefijos': ['recomendaciones/libros/i']}])
        rels = sitio(['abeja', 'ana', 'coraline']) + ['recomendaciones/libros/indice.html']
        asignacion = rw.asignar(rels, plan)
        for rel in rels:
            for url in rw.urls_de(rel):
                self.assertIn(rel, asignacion[servido_por(url, plan)], f'{url} -> {rel}')

    def test_listing_index_stays_in_core_even_if_a_prefix_matches_its_filename(self):
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['recomendaciones/libros/i']}])
        asignacion = rw.asignar(sitio(['ines']), plan)
        self.assertIn('recomendaciones/libros/index.html', asignacion['core'])        # sirve /libros/ y /libros
        self.assertIn('recomendaciones/libros/index.html', asignacion['frag-01'])     # sirve /libros/index.html
        self.assertNotIn('recomendaciones/libros/ines/index.html', asignacion['core'])

    def test_longest_prefix_wins_like_cloudflare_routes(self):
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['recomendaciones/libros/c']},
                                      {'worker': 'frag-02', 'prefijos': ['recomendaciones/libros/co']}])
        self.assertEqual(servido_por('recomendaciones/libros/coraline/', plan), 'frag-02')
        self.assertEqual(servido_por('recomendaciones/libros/cielo/', plan), 'frag-01')

    def test_control_files_are_not_uploaded(self):
        self.assertNotIn('_headers', rw.asignar(['_headers', 'index.html'], BASE)['core'])


class Comprobar(unittest.TestCase):
    def test_warns_over_threshold_and_fails_over_maximum(self):
        plan = dict(BASE)
        _, avisos = rw.comprobar(plan, {'core': ['x'] * 7})
        self.assertTrue(avisos)
        errores, _ = rw.comprobar(plan, {'core': ['x'] * 9})
        self.assertTrue(errores)

    def test_rejects_empty_repeated_or_wildcard_prefixes(self):
        for prefijos in ([''], ['a*'], ['/a']):
            plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': prefijos}])
            self.assertTrue(rw.comprobar(plan, {'core': [], 'frag-01': ['a']})[0], prefijos)
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['a']}, {'worker': 'frag-02', 'prefijos': ['a']}])
        self.assertTrue(rw.comprobar(plan, {'core': [], 'frag-01': ['a'], 'frag-02': []})[0])


class Planificar(unittest.TestCase):
    def test_splits_the_widest_folder_until_every_worker_fits(self):
        slugs = ['abeja', 'ana', 'arco', 'boca', 'bruma', 'cielo', 'coraline', 'duna', 'eco', 'faro']
        rels = sitio(slugs)
        plan = rw.planificar(rels, BASE)
        self.assertTrue(plan['fragmentos'])
        asignacion = rw.asignar(rels, plan)
        self.assertEqual(rw.comprobar(plan, asignacion), ([], []))
        self.assertLessEqual(len(asignacion['core']), BASE['objetivo_ficheros'])
        for f in plan['fragmentos']:
            for p in f['prefijos']:
                self.assertTrue(p.startswith('recomendaciones/libros/') and len(p) > len('recomendaciones/libros/'))
        for rel in rels:
            for url in rw.urls_de(rel):
                self.assertIn(rel, asignacion[servido_por(url, plan)])

    def test_small_site_needs_no_fragments(self):
        self.assertEqual(rw.planificar(sitio(['a']), BASE)['fragmentos'], [])


class Repartir(unittest.TestCase):
    def test_writes_one_wrangler_project_per_worker_with_404_and_noindex(self):
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['recomendaciones/libros/a']}])
        with tempfile.TemporaryDirectory() as tmp:
            dist, out = Path(tmp) / 'dist', Path(tmp) / 'out'
            for rel in sitio(['ana', 'coraline']):
                (dist / rel).parent.mkdir(parents=True, exist_ok=True)
                (dist / rel).write_text(rel, encoding='utf-8')
            _, errores, _ = rw.repartir(dist, out, plan)
            self.assertEqual(errores, [])
            core = json.loads((out / 'core/wrangler.jsonc').read_text(encoding='utf-8'))
            frag = json.loads((out / 'frag-01/wrangler.jsonc').read_text(encoding='utf-8'))
            self.assertEqual(core['routes'], [{'pattern': 'h.example.com', 'custom_domain': True}])
            self.assertNotIn('routes', frag)  # las rutas las sincroniza la API: un PUT cambia de Worker sin hueco
            self.assertTrue((out / 'frag-01/dist/404.html').exists())
            self.assertTrue((out / 'frag-01/dist/recomendaciones/libros/ana/index.html').exists())
            self.assertFalse((out / 'core/dist/recomendaciones/libros/ana').exists())
            cabeceras = (out / 'frag-01/dist/_headers').read_text(encoding='utf-8')
            # Un segundo bloque `/*` sustituye al primero en Cloudflare: HSTS y noindex van en el mismo.
            self.assertEqual(cabeceras.splitlines().count('/*'), 1)
            general = cabeceras.split('\n/*\n')[1]
            self.assertIn('noindex', general)
            self.assertIn('Strict-Transport-Security', general)
            for cabecera in ('X-Content-Type-Options', 'X-Frame-Options', 'Referrer-Policy', 'Permissions-Policy',
                             "Content-Security-Policy: frame-ancestors 'self'"):
                self.assertIn(cabecera, general)
            resumen = json.loads((out / 'reparto.json').read_text(encoding='utf-8'))
            self.assertEqual(resumen['rutas'], {'h.example.com/recomendaciones/libros/a*': 'frag-01'})

    def test_cabeceras_de_cache_y_juego_de_caracteres(self):
        reglas, ruta = {}, None
        for linea in rw.CABECERAS_SITIO.splitlines():
            if linea.startswith('/'):
                ruta = linea
                self.assertNotIn(ruta, reglas)
                self.assertLessEqual(ruta.count('*'), 1)  # Cloudflare admite un comodín por regla
                reglas[ruta] = {}
            elif linea.strip():
                nombre, valor = linea.strip().split(': ', 1)
                reglas[ruta][nombre] = valor
        self.assertIn('max-age=31556952', reglas['/*']['Strict-Transport-Security'])
        self.assertNotIn('Cache-Control', reglas['/*'])  # el HTML se revalida siempre: enlaza la versión de cada estilo
        fijas = {'/assets/*.css', '/assets/fonts/*', '/recomendaciones/tarjetas/*', '/recomendaciones/menu.json', *(f'/assets/*.{e}' for e in ('webp', 'png', 'jpg', 'svg'))}
        self.assertEqual({r for r in reglas if 'Cache-Control' in reglas[r]}, fijas | set(rw.JS_CON_VERSION))
        self.assertEqual(reglas['/*']['Speculation-Rules'], f'"{rw.REGLAS_PRECARGA}"')
        self.assertEqual(reglas[rw.REGLAS_PRECARGA]['Content-Type'], 'application/speculationrules+json')
        for ruta in ('/*.txt', '/*.md', '/*.ics'):
            self.assertIn('charset=utf-8', reglas[ruta]['Content-Type'])

    def test_el_js_guardado_no_mezcla_versiones(self):
        """Solo se guarda el JS clásico: un módulo importa a otros sin versión y quedaría uno nuevo con otro viejo."""
        for ruta in rw.JS_CON_VERSION:
            codigo = (rw.ROOT / ruta[1:]).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r'^\s*(import|export)\b(?!\s*\()', codigo, re.M), ruta)

    def test_reglas_de_precarga(self):
        reglas = json.loads((rw.ROOT / rw.REGLAS_PRECARGA[1:]).read_text(encoding='utf-8'))
        self.assertEqual([r['eagerness'] for r in reglas['prefetch']], ['moderate'])
        self.assertIn({'not': {'href_matches': '/api/*'}}, reglas['prefetch'][0]['where']['and'])

    def test_workers_have_no_script_so_they_cannot_spend_quota(self):
        """Protocolo de cupo (a): un Worker con `main` gasta invocaciones (100.000/día en el plan Free, después 1027 en
        todo el host: 06/12 y 07/12). Solo assets = cero invocaciones por diseño."""
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['recomendaciones/libros/a']}])
        with tempfile.TemporaryDirectory() as tmp:
            dist, out = Path(tmp) / 'dist', Path(tmp) / 'out'
            for rel in sitio(['ana'], extra=['autor.html', 'prensa.html', 'lab/x/v.html']):
                (dist / rel).parent.mkdir(parents=True, exist_ok=True)
                (dist / rel).write_text(rel, encoding='utf-8')
            (dist / '_redirects').write_text('/viejo /nuevo 301\n', encoding='utf-8')  # el del repo no se sube
            _, errores, _ = rw.repartir(dist, out, plan)
            self.assertEqual(errores, [])
            for w in ('core', 'frag-01'):
                cfg = json.loads((out / w / 'wrangler.jsonc').read_text(encoding='utf-8'))
                self.assertNotIn('main', cfg, f'{w}: un script vuelve a gastar cupo de Workers')
                self.assertNotIn('binding', cfg['assets'])
                self.assertEqual(cfg['assets']['html_handling'], 'auto-trailing-slash')
                self.assertEqual(cfg['assets']['not_found_handling'], '404-page')
                self.assertEqual([f.name for f in (out / w).iterdir() if f.suffix in ('.js', '.mjs', '.ts')], [])
            reglas = [r for r in (out / 'core/dist/_redirects').read_text(encoding='utf-8').splitlines()
                      if r and not r.startswith('#')]
            self.assertEqual(sorted(reglas), sorted([
                '/autor.html /autor 301',
                '/prensa.html /prensa 301',
                '/404.html /404 200', '/404 /404.html 301',
                '/lab/x/v.html /lab/x/v 301']))
            frag = (out / 'frag-01/dist/_redirects').read_text(encoding='utf-8')
            self.assertNotIn('/viejo', frag)

    def test_html_next_to_a_directory_leaves_the_bare_path_to_the_directory(self):
        # x.html y x/index.html: /x debe ir a /x/ (auto-trailing-slash), no a /x.html.
        reglas = rw.reglas_redirects(['x.html'], ['x.html', 'x/index.html'])
        self.assertEqual(reglas, ['/x.html /x 200'])

    def test_canonical_without_extension_never_redirects(self):
        # 08/12: la canónica /privacidad (rutas_publicas, #1936) respondía 301 a /privacidad.html.
        sys.path.insert(0, str(ROOT / 'scripts'))
        import rutas_publicas as rp
        rels = ['privacidad.html', 'offline.html', 'asistente/embed.html']
        reglas = rw.reglas_redirects(rels, rels)
        origenes = {r.split()[0] for r in reglas if r.split()[2].startswith('30')}
        for rel in rels:
            x = rel[:-len('.html')]
            canonica = f'/{rel}' if x in rp.CON_EXTENSION else rp.ruta_de_fichero(rel)
            self.assertNotIn(canonica, origenes, f'{canonica} es canónica y redirige')
        self.assertIn('/privacidad.html /privacidad 301', reglas)
        self.assertIn('/offline.html /offline 200', reglas)

    def test_too_many_rules_is_an_error_not_a_silent_truncation(self):
        plan = dict(BASE, maximo_ficheros=5000, umbral_ficheros=5000)
        with tempfile.TemporaryDirectory() as tmp:
            dist, out = Path(tmp) / 'dist', Path(tmp) / 'out'
            for rel in sitio([], extra=[f'p{i}.html' for i in range(rw.MAX_REGLAS_ESTATICAS + 1)]):
                (dist / rel).parent.mkdir(parents=True, exist_ok=True)
                (dist / rel).write_text(rel, encoding='utf-8')
            _, errores, _ = rw.repartir(dist, out, plan)
            self.assertTrue(any('_redirects' in e for e in errores), errores)

    def test_las_reglas_con_comodin_van_al_final(self):
        # 25/12: Cloudflare cuenta como dinámica toda regla tras la primera con `*`; 132 de autores tumbaron el despliegue.
        fijas = [f'/recomendaciones/autores/a{i}/ /recomendaciones/autores/ 301' for i in range(150)]
        comodin = '/recomendaciones/generos/* /recomendaciones/categorias/ 301'
        mal = [comodin, *fijas]
        self.assertTrue(any('dinámicas' in e for e in rw.errores_de_reglas('core', mal)))
        bien = rw.ordenar_reglas(mal)
        self.assertEqual(bien, [*fijas, comodin])
        self.assertEqual(rw.errores_de_reglas('core', bien), [])

    def test_una_url_retirada_redirige_desde_el_worker_que_la_atiende(self):
        plan = {'nucleo': 'n', 'fragmentos': [{'worker': 'f', 'prefijos': ['recomendaciones/autores/a']}]}
        a, b = '/recomendaciones/autores/ana/ /x/ 301', '/recomendaciones/autores/bea /x/ 301'
        g = '/recomendaciones/generos/* /recomendaciones/ 301'
        self.assertEqual(rw.reglas_por_worker([a, b, g], plan), {'f': [a], 'n': [b, g]})

    def test_las_reglas_reales_del_nucleo_caben(self):
        retiradas = json.loads(rw.AUTORES_RETIRADOS.read_text(encoding='utf-8'))['retiradas']
        vivas = {h.strip('/') + '/index.html' for r in retiradas for h in r.get('sustituidaPor', [])}
        todos = vivas | {'recomendaciones/index.html', 'recomendaciones/autores/index.html',
                         'recomendaciones/categorias/index.html', 'recomendaciones/novedades.xml'}
        reglas = rw.ordenar_reglas(rw.reglas_generos(todos) + rw.reglas_autores(todos))
        self.assertGreater(len(reglas), rw.MAX_REGLAS_DINAMICAS)
        self.assertEqual(rw.errores_de_reglas('core', reglas), [])

    def test_fragment_without_files_still_gets_its_404(self):
        plan = dict(BASE, fragmentos=[{'worker': 'frag-01', 'prefijos': ['recomendaciones/libros/q']}])
        with tempfile.TemporaryDirectory() as tmp:
            dist, out = Path(tmp) / 'dist', Path(tmp) / 'out'
            for rel in sitio(['ana']):
                (dist / rel).parent.mkdir(parents=True, exist_ok=True)
                (dist / rel).write_text(rel, encoding='utf-8')
            plan['noindex'] = False
            _, errores, _ = rw.repartir(dist, out, plan)
            self.assertEqual(errores, [])
            self.assertTrue((out / 'frag-01/dist/404.html').exists())

    def test_growing_past_the_maximum_replans_instead_of_stopping_the_deploy(self):
        # La carga crece de noche: 12 fichas no caben en un núcleo de 8. El despliegue replanifica y avisa.
        slugs = [f'{c}{i}' for c in 'abcdef' for i in range(2)]
        with tempfile.TemporaryDirectory() as tmp:
            dist, out = Path(tmp) / 'dist', Path(tmp) / 'out'
            for rel in sitio(slugs):
                (dist / rel).parent.mkdir(parents=True, exist_ok=True)
                (dist / rel).write_text(rel, encoding='utf-8')
            asignacion, errores, avisos = rw.repartir(dist, out, dict(BASE))
            self.assertEqual(errores, [])
            self.assertTrue(any('replanificado' in a for a in avisos), avisos)
            self.assertTrue(all(len(r) <= BASE['maximo_ficheros'] for r in asignacion.values()), asignacion)
            resumen = json.loads((out / 'reparto.json').read_text(encoding='utf-8'))
            self.assertTrue(resumen['rutas'])
            for rel in sitio(slugs):
                w = next((w for w, rs in asignacion.items() if rel in rs), None)
                self.assertTrue((out / w / 'dist' / rel).exists())


class SincronizarRutas(unittest.TestCase):
    def test_moves_creates_and_deletes_only_routes_of_its_host(self):
        llamadas = []
        actuales = [{'id': '1', 'pattern': 'h.example.com/x/a*', 'script': 'frag-02'},
                    {'id': '2', 'pattern': 'h.example.com/x/z*', 'script': 'frag-01'},
                    {'id': '3', 'pattern': 'otro.example.com/*', 'script': 'ajeno'}]

        def api(metodo, ruta, token, cuerpo=None):
            llamadas.append((metodo, ruta, cuerpo))
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            return actuales if metodo == 'GET' else {}

        resumen = {'zona': 'example.com', 'host': 'h.example.com', 'nucleo': 'nucleo', 'prefijo_worker': 'frag',
                   'rutas': {'h.example.com/x/a*': 'frag-01', 'h.example.com/x/b*': 'frag-01'}}
        rw.sincronizar_rutas(resumen, 't', api=api)
        cambios = [(m, r, c) for m, r, c in llamadas if m != 'GET']
        self.assertIn(('PUT', '/zones/Z/workers/routes/1', {'pattern': 'h.example.com/x/a*', 'script': 'frag-01'}), cambios)
        self.assertIn(('DELETE', '/zones/Z/workers/routes/2', None), cambios)
        self.assertIn(('POST', '/zones/Z/workers/routes', {'pattern': 'h.example.com/x/b*', 'script': 'frag-01'}), cambios)
        self.assertFalse([c for c in cambios if c[1].endswith('/3')])
        metodos = [m for m, _, _ in cambios]
        self.assertGreater(metodos.index('DELETE'), metodos.index('POST'))  # sin hueco: crear antes de borrar

    def test_phases_split_creation_from_deletion(self):
        def api_con(llamadas):
            def api(metodo, ruta, token, cuerpo=None):
                llamadas.append(metodo)
                if ruta.startswith('/zones?'):
                    return [{'id': 'Z'}]
                return [{'id': '2', 'pattern': 'h.example.com/x/z*', 'script': 'frag-01'}] if metodo == 'GET' else {}
            return api
        resumen = {'zona': 'example.com', 'host': 'h.example.com', 'nucleo': 'nucleo', 'prefijo_worker': 'frag',
                   'rutas': {'h.example.com/x/b*': 'frag-01'}}
        crear, borrar = [], []
        rw.sincronizar_rutas(resumen, 't', api=api_con(crear), fase='crear')
        rw.sincronizar_rutas(resumen, 't', api=api_con(borrar), fase='borrar')
        self.assertEqual([m for m in crear if m != 'GET'], ['POST'])
        self.assertEqual([m for m in borrar if m != 'GET'], ['DELETE'])


    def test_routes_of_other_workers_on_the_same_host_are_kept(self):
        # r26 T04: el host del corte es el apex; otro Worker (medición de clics) puede tener rutas en él.
        llamadas = []
        actuales = [{'id': '7', 'pattern': 'h.example.com/clic*', 'script': 'medir-clics'},
                    {'id': '8', 'pattern': 'h.example.com/viejo*', 'script': 'frag-99'}]

        def api(metodo, ruta, token, cuerpo=None):
            llamadas.append((metodo, ruta))
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            return actuales if metodo == 'GET' else {}
        resumen = {'zona': 'example.com', 'host': 'h.example.com', 'nucleo': 'nucleo', 'prefijo_worker': 'frag',
                   'rutas': {}}
        rw.sincronizar_rutas(resumen, 't', api=api)
        borradas = [r for m, r in llamadas if m == 'DELETE']
        self.assertEqual(borradas, ['/zones/Z/workers/routes/8'])


class LiberarHost(unittest.TestCase):
    def test_deletes_external_records_of_its_host_and_restores_them(self):
        llamadas = []
        registros = {'A': [{'id': 'a1', 'type': 'A', 'name': 'example.com', 'content': '185.199.108.153',
                            'proxied': False, 'ttl': 1}],
                     'AAAA': [{'id': 'w1', 'type': 'AAAA', 'name': 'example.com', 'content': '100::',
                               'meta': {'origin_worker_id': 'x'}}],
                     'CNAME': [{'id': 'c1', 'type': 'CNAME', 'name': 'www.example.com', 'content': 'gh.io'}]}

        def api(metodo, ruta, token, cuerpo=None):
            llamadas.append((metodo, ruta, cuerpo))
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if metodo == 'GET':
                return registros[ruta.split('type=')[1].split('&')[0]]
            return {}

        resumen = {'zona': 'example.com', 'host': 'example.com'}
        with tempfile.TemporaryDirectory() as tmp:
            registro = Path(tmp) / rw.REGISTRO_DNS
            rw.liberar_host(resumen, 't', registro, api=api)
            cambios = [(m, r) for m, r, _ in llamadas if m != 'GET']
            self.assertEqual(cambios, [('DELETE', '/zones/Z/dns_records/a1')])  # ni el del Worker ni otro host
            self.assertTrue(registro.exists())  # la vuelta atrás sobrevive al proceso
            self.assertEqual(rw.reponer_host(resumen, 't', registro, api=api), [])
            self.assertEqual(llamadas[-1], ('POST', '/zones/Z/dns_records', {'type': 'A', 'name': 'example.com',
                                            'content': '185.199.108.153', 'proxied': False, 'ttl': 1}))
            self.assertFalse(registro.exists())

    def test_record_is_written_before_the_first_delete(self):
        visto = {}

        def api(metodo, ruta, token, cuerpo=None):
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if metodo == 'GET':
                return [{'id': 'a1', 'type': 'A', 'name': 'example.com', 'content': '1.1.1.1'}] if 'type=A&' in ruta else []
            visto['registro_al_borrar'] = registro.exists()
            return {}

        with tempfile.TemporaryDirectory() as tmp:
            registro = Path(tmp) / rw.REGISTRO_DNS
            rw.liberar_host({'zona': 'example.com', 'host': 'example.com'}, 't', registro, api=api)
            self.assertTrue(visto['registro_al_borrar'])

    def test_partial_release_restores_what_it_already_deleted(self):
        posts = []

        def api(metodo, ruta, token, cuerpo=None):
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if metodo == 'GET':
                if 'type=A&' not in ruta:
                    return []
                return [{'id': f'a{i}', 'type': 'A', 'name': 'example.com', 'content': f'1.1.1.{i}'} for i in (1, 2)]
            if metodo == 'DELETE' and ruta.endswith('/a2'):
                raise OSError('red caída')
            if metodo == 'POST':
                posts.append(cuerpo['content'])
            return {}

        with tempfile.TemporaryDirectory() as tmp:
            registro = Path(tmp) / rw.REGISTRO_DNS
            with self.assertRaises(OSError):
                rw.liberar_host({'zona': 'example.com', 'host': 'example.com'}, 't', registro, api=api)
            self.assertEqual(posts, ['1.1.1.1'])  # solo lo borrado; a2 sigue en su sitio
            self.assertFalse(registro.exists())

    def test_restore_tries_every_record_and_keeps_the_failed_ones(self):
        def api(metodo, ruta, token, cuerpo=None):
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if cuerpo['content'] == '1.1.1.1':
                raise OSError('429')
            return {}

        entradas = [{'id': f'a{i}', 'borrado': True, 'registro': {'type': 'A', 'name': 'example.com',
                                                                    'content': f'1.1.1.{i}'}} for i in (1, 2, 3)]
        with tempfile.TemporaryDirectory() as tmp:
            registro = Path(tmp) / rw.REGISTRO_DNS
            registro.write_text(json.dumps(entradas), encoding='utf-8')
            errores = rw.reponer_host({'zona': 'example.com', 'host': 'example.com'}, 't', registro, api=api)
            self.assertEqual(len(errores), 1)
            quedan = json.loads(registro.read_text(encoding='utf-8'))
            self.assertEqual([e['registro']['content'] for e in quedan], ['1.1.1.1'])


class Desplegar(unittest.TestCase):
    """Orden sin hueco y vuelta atrás del DNS ante cualquier interrupción del núcleo."""

    @staticmethod
    def _repartido(tmp):
        resumen = {'host': 'example.com', 'zona': 'example.com', 'nucleo': 'core', 'prefijo_worker': 'frag',
                   'workers': {'frag-01': 1, 'core': 1}, 'rutas': {'example.com/x/a*': 'frag-01'}, 'muestras': {}}
        (Path(tmp) / 'reparto.json').write_text(json.dumps(resumen), encoding='utf-8')
        return Path(tmp)

    @staticmethod
    def _api(eventos):
        def api(metodo, ruta, token, cuerpo=None):
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if ruta.endswith('/workers/routes') and metodo == 'GET':
                return [{'id': 'r9', 'pattern': 'example.com/viejo*', 'script': 'frag-00'}]
            if 'dns_records?type=A&' in ruta:
                return [{'id': 'a1', 'type': 'A', 'name': 'example.com', 'content': '1.1.1.1'}]
            if metodo == 'GET':
                return []
            eventos.append(f'{metodo} {ruta.split("/")[-1] if metodo != "POST" else ruta.split("/")[-1] + ":" + str(cuerpo.get("content") or cuerpo.get("pattern"))}')
            return {}
        return api

    def test_new_routes_before_core_and_stale_routes_after(self):
        eventos = []
        with tempfile.TemporaryDirectory() as tmp, \
                unittest.mock.patch.dict(rw.os.environ, {'CLOUDFLARE_ACCOUNT_ID': 'A'}):
            rep = self._repartido(tmp)
            rw.desplegar(rep, 't', api=self._api(eventos), wrangler=lambda r, w, res: eventos.append(f'deploy {w}'))
            self.assertFalse((rep / rw.REGISTRO_DNS).exists())
        orden = [e for e in eventos if not e.startswith('DELETE frag')]
        self.assertLess(orden.index('deploy frag-01'), orden.index('POST routes:example.com/x/a*'))
        self.assertLess(orden.index('POST routes:example.com/x/a*'), orden.index('deploy core'))
        self.assertLess(orden.index('deploy core'), orden.index('DELETE r9'))

    def test_todos_los_ficheros_suben_antes_de_activar_el_primero(self):
        """26/12: fichas nuevas cinco minutos sin su hoja de estilos, que salía con el núcleo, el último."""
        eventos = []
        with tempfile.TemporaryDirectory() as tmp, \
                unittest.mock.patch.dict(rw.os.environ, {'CLOUDFLARE_ACCOUNT_ID': 'A'}):
            def subir(_r, w, _res):
                eventos.append(f'sube {w}')
                if w == 'frag-01':  # un Worker que aún no existe no tiene versiones: lo sube el despliegue
                    raise rw.subprocess.CalledProcessError(1, 'wrangler')
            rw.desplegar(self._repartido(tmp), 't', api=self._api(eventos), subir=subir,
                         wrangler=lambda r, w, res: eventos.append(f'deploy {w}'))
        self.assertEqual({e for e in eventos[:2]}, {'sube frag-01', 'sube core'})
        self.assertEqual([e for e in eventos if e.startswith('deploy')], ['deploy frag-01', 'deploy core'])

    def test_un_fragmento_que_falla_no_deja_salir_el_nucleo(self):
        hechos = []

        def wrangler(_r, w, _res):
            hechos.append(w)
            if w == 'f3':
                raise OSError('sin red')
        with tempfile.TemporaryDirectory() as tmp:
            rep = self._repartido(tmp)
            resumen = json.loads((rep / 'reparto.json').read_text(encoding='utf-8'))
            resumen['workers'] = {**{f'f{n}': 1 for n in range(1, 7)}, 'core': 1}
            resumen['rutas'] = {}
            (rep / 'reparto.json').write_text(json.dumps(resumen), encoding='utf-8')
            with unittest.mock.patch.object(rw, 'validar_resumen', side_effect=lambda r: r), self.assertRaises(OSError):
                rw.desplegar(rep, 't', api=self._api([]), wrangler=wrangler)
        self.assertIn('f3', hechos)
        self.assertNotIn('core', hechos)

    def test_any_interruption_of_the_core_restores_dns(self):
        for error in (KeyboardInterrupt(), OSError('npx no existe')):
            eventos = []

            def wrangler(r, w, res, error=error):
                if w == 'core':
                    raise error
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(type(error)):
                rw.desplegar(self._repartido(tmp), 't', api=self._api(eventos), wrangler=wrangler)
            self.assertIn('POST dns_records:1.1.1.1', eventos)
            self.assertNotIn('DELETE r9', eventos)  # las rutas viejas siguen: el núcleo anterior manda


class AsegurarHttps(unittest.TestCase):
    """http:// solo sube a https con el ajuste de zona: cada despliegue lo enciende si está apagado."""

    @staticmethod
    def _api(valor, llamadas, error=None):
        def api(metodo, ruta, token, cuerpo=None):
            llamadas.append((metodo, ruta, cuerpo))
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if error:
                raise error
            return {'id': 'always_use_https', 'value': valor} if metodo == 'GET' else {}
        return api

    def test_turns_on_when_off_and_leaves_alone_when_on(self):
        resumen = {'zona': 'example.com'}
        llamadas = []
        self.assertIn('encendido', rw.asegurar_https(resumen, 't', api=self._api('off', llamadas)))
        self.assertIn(('PATCH', '/zones/Z/settings/always_use_https', {'value': 'on'}), llamadas)
        llamadas = []
        self.assertEqual(rw.asegurar_https(resumen, 't', api=self._api('on', llamadas)), 'always_use_https: on')
        self.assertFalse([m for m, _, _ in llamadas if m != 'GET'])

    def test_missing_permission_warns_without_failing(self):
        error = rw.urllib.error.HTTPError('u', 403, 'Forbidden', {}, None)
        aviso = rw.asegurar_https({'zona': 'example.com'}, 't', api=self._api('off', [], error=error))
        self.assertTrue(aviso.startswith('::warning::'))
        self.assertIn('403', aviso)


class Huerfanos(unittest.TestCase):
    def test_deletes_only_old_fragments_without_routes(self):
        borrados = []

        def api(metodo, ruta, token, cuerpo=None):
            if ruta.startswith('/zones?'):
                return [{'id': 'Z'}]
            if ruta.endswith('/workers/routes'):
                return [{'pattern': 'h/x*', 'script': 'frag-viejo-con-ruta'}]
            if metodo == 'GET':
                return [{'id': n} for n in ('frag-aaaa', 'frag-viejo', 'frag-viejo-con-ruta', 'core', 'ajeno')]
            borrados.append(ruta)
            return None

        resumen = {'zona': 'example.com', 'prefijo_worker': 'frag', 'workers': {'core': 1, 'frag-aaaa': 1}}
        self.assertEqual(rw.borrar_huerfanos(resumen, 't', 'A', api=api), ['frag-viejo'])
        self.assertEqual(borrados, ['/accounts/A/workers/scripts/frag-viejo'])

    def test_fragment_name_depends_only_on_its_prefixes(self):
        nombre = rw.nombre_fragmento(BASE, ['a', 'b'])
        self.assertEqual(nombre, rw.nombre_fragmento(dict(BASE, host='otro.example.com'), ['a', 'b']))
        self.assertRegex(nombre, rw.NOMBRE_WORKER)
        self.assertNotEqual(rw.nombre_fragmento(BASE, ['a', 'b']), rw.nombre_fragmento(BASE, ['a']))


class Validar(unittest.TestCase):
    def test_rejects_names_that_could_become_command_options_or_other_hosts(self):
        bueno = {'workers': {'core': 1, 'frag-ab12': 1}, 'host': 'h.example.com', 'zona': 'example.com'}
        self.assertIs(rw.validar_resumen(bueno), bueno)
        for malo in (dict(bueno, workers={'--config=x': 1}), dict(bueno, host='evil.com/x?'), dict(bueno, zona='a b')):
            with self.assertRaises(ValueError):
                rw.validar_resumen(malo)


class SinCredenciales(unittest.TestCase):
    def test_missing_credentials_only_fail_once_workers_is_production(self):
        import os
        mock = unittest.mock
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {}, clear=True):
            for bloqueante, esperado in ((False, 0), (True, 1)):
                ruta = Path(tmp) / 'plan.json'
                ruta.write_text(json.dumps(dict(BASE, bloqueante=bloqueante)), encoding='utf-8')
                self.assertEqual(rw.main(['desplegar', '--repartido', tmp, '--plan', str(ruta)]), esperado)


class PlanVersionado(unittest.TestCase):
    def test_repo_plan_is_valid(self):
        plan = rw.leer_plan()
        for clave in ('host', 'zona', 'nucleo', 'umbral_ficheros', 'maximo_ficheros', 'fragmentos'):
            self.assertIn(clave, plan)
        self.assertLess(plan['umbral_ficheros'], plan['maximo_ficheros'])
        self.assertLessEqual(plan['maximo_ficheros'], 20000)  # tope de ficheros por versión en Workers Free


class RutasCli(unittest.TestCase):
    def test_acota_rutas_de_argv(self):
        # Sonar S8707: rutas de la línea de órdenes solo dentro del repo o de un temporal
        self.assertEqual(Path(rw.ruta_cli(ROOT / 'config')), (ROOT / 'config').resolve())
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(Path(rw.ruta_cli(tmp)), Path(tmp).resolve())
        fuera = Path(ROOT.anchor) / 'no-es-del-repo'
        with unittest.mock.patch.object(rw.tempfile, 'gettempdir', return_value=str(ROOT / 'tests')), \
                unittest.mock.patch.dict(rw.os.environ, {'RUNNER_TEMP': ''}), self.assertRaises(SystemExit):
            rw.ruta_cli(fuera)


class HumoTrasElCorte(unittest.TestCase):
    """El DNS recién liberado tarda en propagarse: los fallos de red se reintentan, los 4xx no (05/12)."""
    RESUMEN = {'host': 'h.example.com', 'zona': 'example.com', 'workers': {'core': 3, 'frag-01': 2},
               'muestras': {'core': 'index.html', 'frag-01': 'recomendaciones/libros/a/index.html'}}

    @staticmethod
    def respuesta(status=200):
        r = unittest.mock.MagicMock(status=status)
        r.__enter__.return_value = r
        return r

    def abrir_con(self, guion):
        """guion[url] = lista de resultados por intento (excepción o código)."""
        def abrir(req, timeout):
            paso = guion[req.full_url].pop(0)
            if isinstance(paso, Exception):
                raise paso
            return self.respuesta(paso)
        return abrir

    def test_dns_que_tarda_en_propagarse_no_es_fallo(self):
        import urllib.error
        dns = urllib.error.URLError(OSError(-5, 'No address associated with hostname'))
        guion = {'https://h.example.com/': [dns, dns, 200],
                 'https://h.example.com/recomendaciones/libros/a/': [dns, 200]}
        esperas = []
        self.assertEqual(rw.humo(self.RESUMEN, abrir=self.abrir_con(guion), esperar=esperas.append, esperas=(1, 2, 3)), [])
        self.assertEqual(esperas, [1, 2])

    def test_4xx_no_se_reintenta_y_lo_que_no_responde_falla_al_final(self):
        import urllib.error
        caido = urllib.error.URLError('timed out')
        guion = {'https://h.example.com/': [caido] * 3,
                 'https://h.example.com/recomendaciones/libros/a/': [404]}
        fallos = rw.humo(self.RESUMEN, abrir=self.abrir_con(guion), esperar=lambda s: None, esperas=(1, 2))
        self.assertEqual(len(fallos), 2)
        self.assertTrue(any('404' in f for f in fallos) and any('timed out' in f for f in fallos))
        self.assertEqual(guion['https://h.example.com/recomendaciones/libros/a/'], [])


if __name__ == '__main__':
    unittest.main()
