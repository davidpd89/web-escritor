"""Contrato web → publicador de Telegram y Discord: quien cambie algo que ellos leen tiene que cambiarlos aquí.

El publicador no vive de la web desplegada sino de unos ficheros de `data/` en main y corre con un checkout que solo
trae `scripts/`. Un cambio en el catálogo, en las comunidades o en el almacén de portadas no tocaba sus tests y se
descubría a las 11:30 en producción (27/11: sin portadas; 05/12: sin envíos). Este contrato ejecuta el ciclo real,
en seco y sin red, con los datos de la PR y desde una copia aislada de `scripts/`. Corre en la puerta de todas las PR.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Grupos de data/communities.json que puede nombrar el secreto READING_TELEGRAM_CHANNELS_JSON. Renombrar o quitar uno
# rompe el envío entero («unknown community group»): primero se cambia el secreto y después esta lista.
GRUPOS_EN_PRODUCCION = {
    'todos', 'novedades', 'proximos', 'thriller', 'romantica', 'fantasia', 'terror', 'ciencia-ficcion', 'historica',
    'infantil-juvenil', 'ensayo', 'cocina', 'comic', 'poesia', 'religion', 'narrativa', 'desarrollo-personal',
    'aventuras', 'biografias', 'humor', 'economia', 'arte-ocio',
    'juvenil', 'ciencia', 'estudio', 'ocio', 'kindle', 'audiolibros',  # READING_TELEGRAM_CHANNELS_EXTRA_JSON
    'discord-avisos', 'discord-generos', 'discord-recomendaciones', 'discord-club', 'discord-que-lees',
}

# Sustituye la red (raw.githubusercontent de main → data/ de la PR; editoriales → fuera de servicio) y el reloj
# (un lunes a mediodía, dentro de la ventana de envío y con los canales semanales activos).
CONDUCTOR = textwrap.dedent('''
    import json, sys
    from collections import Counter
    from datetime import date, datetime, timedelta
    from pathlib import Path
    sys.path.insert(0, sys.argv[1])
    import reading_telegram as tg
    import reading_telegram_worker as w
    from reading_editorial_sources import SourceError

    datos, raiz = Path(sys.argv[2]), Path(sys.argv[3])

    class Respuesta:
        def __init__(self, ruta):
            self.status_code = 200 if ruta.is_file() else 404
            self.content = ruta.read_bytes() if ruta.is_file() else b''
        def json(self):
            return json.loads(self.content)

    def get(url, **_):
        assert url.startswith(w.MAIN), url
        return Respuesta(datos / url[len(w.MAIN):])

    def sin_red(*_, **__):
        raise SourceError('Respuesta editorial incompleta')

    fechas = Counter(b.get('fecha_publicacion', '') for b in w.catalogue_store.join(
        lambda rel: (datos / 'reading-catalogue' / rel).read_text(encoding='utf-8'),
        sorted({w.catalogue_store.shard_name(i) for i in json.loads(
            (datos / 'reading-catalogue' / w.catalogue_store.META).read_text(encoding='utf-8'))['troceado']['orden']})
    )['libros'] if b.get('estado') == 'publicado')
    lunes = max((f for f in fechas if len(f) == 10 and date.fromisoformat(f).weekday() == 0), key=fechas.__getitem__)

    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            d = date.fromisoformat(lunes)
            return cls(d.year, d.month, d.day, 12, 0, tzinfo=tz)

    w.requests.get = get
    w.CachedHTTP.get = sin_red
    w.datetime = Reloj
    informe = w.cycle(raiz, live=False)

    # El ciclo descarta lo que no puede verificar sin red: el render se prueba además con el catálogo sin filtrar.
    grupos = {g['id']: g for g in w.main_json('communities.json')['groups']}
    completo = w.main_catalogue()
    # Sin editoriales no hay ASIN: se toma el de las ofertas del propio catálogo, como haría la verificación.
    vistos = set()
    for libro in completo['libros']:
        for oferta in libro.get('formatos_compra') or []:
            asin = w.asin_from_url(oferta.get('fuente_url') or oferta.get('url') or '')
            if asin and asin not in vistos:
                vistos.add(asin)
                libro['url_amazon_afiliada'] = w.amazon_url(asin, 'davidporto-21')
                break
        else:
            libro['url_amazon_afiliada'] = ''
    w.atomic_json(raiz / 'completo.json', completo)
    catalogo = tg.from_reading_catalogue(raiz / 'completo.json', raiz / 'channels.json', grupos,
                                         cover_root=raiz / 'covers', rutas=w.main_json('reading-amazon-rutas.json'),
                                         today=date.fromisoformat(lunes), tag='davidporto-21',
                                         comunidades=w.main_json('communities.json'))
    catalogo['digests'] = tg.digest_candidate_keys(catalogo, date.fromisoformat(lunes))
    envios = tg.run(catalogo, date.fromisoformat(lunes), raiz / 'render.db', False, now=Reloj.now())
    # Libros de todo el catálogo que el reparto real lleva a cada canal temático (su canal «de casa»): un canal con
    # cero se ha quedado sin libros aunque sus categorías existan (géneros reasignados o reclasificados).
    por_canal = Counter(tg.home_chat(b, catalogo['channels'], 'telegram') for b in catalogo['books'])
    vacios = sorted(c.get('group') for c in catalogo['channels']
                    if c.get('categories') and c.get('platform', 'telegram') == 'telegram'
                    and not por_canal.get(c['chat_id']))
    sin_canal = sorted(b['title'] for b in catalogo['books'] if not tg.home_chat(b, catalogo['channels'], 'telegram'))
    print(json.dumps({'sin_canal': len(sin_canal), 'ejemplos': sin_canal[:5], 'libros': len(catalogo['books']), 'estado': informe['status'], 'elegibles': informe.get('eligible', 0),
                      'envios': len(envios), 'grupos': sorted(grupos), 'canales_vacios': vacios,
                      'libros_por_canal': {c.get('group'): por_canal.get(c['chat_id'], 0)
                                           for c in catalogo['channels'] if c.get('categories')},
                      'sin_categoria': sorted({c for g in grupos.values() for c in g.get('categories', [])}
                                              - {c['id'] for c in completo.get('categorias', [])})}))
''')


class ContratoTelegram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Ejecuta una vez el ciclo en seco desde una copia aislada de scripts/."""
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        shutil.copytree(ROOT / 'scripts', tmp / 'scripts', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'config', tmp / 'config')  # el checkout del workflow trae scripts/ y config/
        canales = [{'chat_id': f'@prueba_{g}', 'token_env': 'READING_TELEGRAM_BOT_TOKEN', 'group': g}
                   for g in sorted(GRUPOS_EN_PRODUCCION) if not g.startswith('discord-')]
        canales.append({'chat_id': 'discord-prueba', 'platform': 'discord', 'group': 'discord-avisos',
                        'webhook': 'https://discord.com/api/webhooks/1/' + 'x' * 68})
        (tmp / 'run').mkdir()
        (tmp / 'run/channels.json').write_text(json.dumps({'enabled': True, 'demo': True, 'channels': canales}),
                                               encoding='utf-8')
        (tmp / 'conductor.py').write_text(CONDUCTOR, encoding='utf-8')
        cls.proceso = subprocess.run(
            [sys.executable, str(tmp / 'conductor.py'), str(tmp / 'scripts'), str(ROOT / 'data'), str(tmp / 'run')],
            cwd=tmp, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600, check=False)

    @classmethod
    def tearDownClass(cls):
        """Borra la copia temporal."""
        cls.tmp.cleanup()

    def resultado(self):
        """Resumen que imprime el conductor; falla con su traza si el ciclo reventó."""
        self.assertEqual(self.proceso.returncode, 0,
                         'El publicador de Telegram/Discord no funciona con este cambio: '
                         'adáptalo en esta misma PR.\n' + self.proceso.stderr[-4000:])
        return json.loads(self.proceso.stdout.strip().splitlines()[-1])

    def test_el_ciclo_completo_corre_con_los_datos_de_la_pr(self):
        """El ciclo real lee catálogo, comunidades, fuentes y portadas y encuentra libros que enviar."""
        r = self.resultado()
        self.assertIn(r['estado'], {'ok', 'needs_attention'})
        self.assertGreater(r['elegibles'], 0)
        self.assertGreater(r['envios'], 0)

    def test_siguen_los_grupos_que_usa_produccion(self):
        """El secreto de canales nombra grupos de data/communities.json."""
        faltan = GRUPOS_EN_PRODUCCION - set(self.resultado()['grupos'])
        self.assertFalse(faltan, f'Faltan grupos {faltan}: actualiza el secreto READING_TELEGRAM_CHANNELS_JSON '
                                 'y GRUPOS_EN_PRODUCCION')

    def test_las_categorias_de_los_grupos_existen_en_el_catalogo(self):
        """Renombrar un género en el catálogo deja ese canal vacío sin ningún error en producción."""
        huerfanas = self.resultado()['sin_categoria']
        self.assertFalse(huerfanas, f'Categorías de data/communities.json que el catálogo no tiene: {huerfanas}')

    def test_casi_todo_libro_tiene_canal_tematico(self):
        """25/12/2026: el reparto por las categorías antiguas dejaba 411 de 7.640 libros sin canal y nadie lo veía. Se
        admite un 0,5 % (libros sin ninguna categoría)."""
        r = self.resultado()
        self.assertLessEqual(r['sin_canal'], r['libros'] * 0.005, r['ejemplos'])

    def test_ningun_canal_tematico_se_queda_sin_libros(self):
        """Un cambio de clasificación (p. ej. géneros desde las categorías de Amazon) puede dejar un canal con sus
        categorías intactas pero sin ningún libro que el reparto le asigne: en producción no da error, solo silencio."""
        r = self.resultado()
        self.assertFalse(r['canales_vacios'],
                         f"Canales temáticos sin ningún libro en el catálogo: {r['canales_vacios']} "
                         f"(reparto: {r['libros_por_canal']}). Revisa sus categorías en data/communities.json.")


if __name__ == '__main__':
    unittest.main()
