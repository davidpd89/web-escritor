"""Canales por categoría de la web, canales de formato (Kindle y audiolibros) y selección local de Kindle gratis.

Libros sintéticos: ninguna prueba depende de un libro concreto del catálogo."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import canales_comunidad as cc  # noqa: E402
import reading_telegram as tg  # noqa: E402
import telegram_kindle as tk  # noqa: E402
from reading_amazon_market import asin_from_url  # noqa: E402

HOY = date(2026, 12, 28)
COMUNIDADES = json.loads((ROOT / 'data/communities.json').read_text(encoding='utf-8'))
GRUPOS = {g['id']: g for g in COMUNIDADES['groups']}


def canales(plataforma='telegram'):
    return tg.resolve_groups([{'chat_id': f'@{i}', 'group': i, 'platform': plataforma, 'token_env': 'T'}
                              for i, g in GRUPOS.items() if g['platform'] == 'telegram'], GRUPOS)


def canal(rutas=(), categorias=(), titulo='', gen=None, pub='a'):
    libro = {'rutas': list(rutas), 'categories': list(categorias), 'title': titulo, 'veredicto': gen and {'gen': gen, 'pub': pub}}
    return tg.home_chat(libro, canales(), 'telegram').lstrip('@')


class CanalPorCategoria(unittest.TestCase):
    def test_manda_la_categoria_principal_de_la_web(self):
        self.assertEqual(canal([('novela', 'terror', ''), ('novela', 'fantasia', '')], ['fantasia', 'terror']), 'terror')
        self.assertEqual(canal([('cocina', 'bolleria', '')], ['cocina', 'tema-ocio-y-tiempo-libre']), 'cocina')

    def test_manda_la_categoria_de_amazon(self):
        """David, 27/12/2026: el canal copia la categoría de la web aunque la clasificación propia diga otra cosa."""
        for esperado, ruta, gen in (
            ('biografias', ('historia-y-ensayo', 'biografias-y-memorias', ''), ['historia']),
            ('economia', ('estudio-y-trabajo', 'economia-y-empresa', ''), ['desarrollo-personal']),
            ('ciencia', ('historia-y-ensayo', 'ciencia-y-tecnologia', 'fisica'), ['manuales-y-formacion']),
            ('aventuras', ('novela', 'accion-y-aventura', ''), ['novela-historica', 'aventuras']),
            ('ocio', ('estudio-y-trabajo', 'informatica', cc.VIDEOJUEGOS), ['guias-y-referencia']),
            ('ciencia', ('estudio-y-trabajo', 'informatica', 'redes-y-administracion-de-sistemas'), ['guias-y-referencia']),
        ):
            with self.subTest(esperado, gen=gen):
                self.assertEqual(canal([ruta], gen=gen), esperado)
                self.assertEqual(canal([ruta], gen), esperado, 'sin revisar')
        self.assertEqual((cc.nombre_genero(('estudio-y-trabajo', 'informatica', cc.VIDEOJUEGOS), {})), 'Videojuegos')

    def test_solo_corrige_lo_evidente(self):
        arte = ('historia-y-ensayo', 'arte-y-fotografia', 'diseno-y-moda')
        contemporanea = ('novela', 'contemporanea-y-literaria', 'contemporanea')
        for esperado, ruta, gen, pub, titulo in (
            ('comic', arte, ['comic-y-novela-grafica', 'romance'], 'a', 'Blue Period'),
            ('comic', arte, None, 'a', 'Uno 7 (Manga Shonen)'),
            ('infantil-juvenil', ('novela', 'fantasia', ''), ['fantasia'], 'i', ''),
            ('juvenil', ('infantil-y-juvenil', 'infantil', 'fantasia-y-ciencia-ficcion'), ['fantasia'], 'j', ''),
            ('romantica', ('infantil-y-juvenil', 'juvenil', 'ficcion-literaria'), ['romance'], 'a', ''),
            ('poesia', ('historia-y-ensayo', 'ensayo-y-critica-literaria', ''), ['poesia'], 'a', ''),
            ('thriller', arte, ['misterio-y-thriller'], 'a', 'Una novela mal puesta'),
            ('ensayo', ('novela', 'biografica-y-autoficcion', ''), ['ensayo', 'filosofia'], 'a', ''),
            ('thriller', contemporanea, ['misterio-y-thriller'], 'a', 'La asistenta'),
            ('historica', ('estudio-y-trabajo', 'universitarios', 'humanidades'), ['historia'], 'a', ''),
            ('estudio', ('ocio-y-viajes', 'hogar-y-manualidades', 'jardineria'), ['manuales-y-formacion'], 'a', 'SEA_A_1698_06. Muestreo'),
            ('estudio', ('historia-y-ensayo', 'politica', ''), ['manuales-y-formacion'], 'a', 'Temario 3 Auxiliares'),
            ('ocio', ('estudio-y-trabajo', 'economia-y-empresa', ''), ['ocio-y-aficiones'], 'a', 'Uno | Colección Videojuegos'),
        ):
            with self.subTest(esperado, titulo=titulo, gen=gen):
                self.assertEqual(canal([ruta], titulo=titulo, gen=gen, pub=pub), esperado)
        self.assertEqual(canal([('historia-y-ensayo', 'politica', '')], titulo='La oposición al franquismo'), 'ensayo')

    def test_el_teatro_sin_revisar_va_a_teatro(self):
        """Comedias del Siglo de Oro que las reglas mandaban a Juvenil, Terror, Humor, Arte e Histórica."""
        for otra in ('juvenil', 'terror', 'humor', 'arte-y-diseno', 'historia'):
            with self.subTest(otra):
                self.assertEqual(canal([('novela', 'clasicos', '')], [otra, 'tema-arte-y-diseno', 'teatro'], 'Una comedia'), 'poesia')

    def test_la_correccion_deja_nota_y_lo_de_amazon_no(self):
        tematicos = [g for g in GRUPOS.values() if g.get('rutas') and g['platform'] == 'telegram']
        libro = {'title': 'Uno', 'rutas': [('historia-y-ensayo', 'arte-y-fotografia', '')], 'categories': []}
        self.assertEqual(cc.nota_de(libro, tematicos), '')
        self.assertEqual(cc.nota_de({**libro, 'veredicto': {'gen': ['comic-y-novela-grafica'], 'pub': 'a'}}, tematicos),
                         'Uno: Amazon lo tiene en «Arte, cine y música»; publicado en «Cómic, manga y novela gráfica»')

    def test_cambiar_de_canal_no_repite_lo_ya_publicado(self):
        config = [c for c in canales() if c['group'] in {'ocio', 'estudio'}]
        libro = {'asin': '1234567890', 'title': 'Uno', 'author': 'Autora', 'isbn13': '9780000000002', 'genres': [], 'cover_url': None,
                 'release_date': '2026-12-27', 'categories': ['guias-y-referencia'], 'synopsis': '', 'source_url': 'x',
                 'amazon_url': 'https://www.amazon.es/dp/1234567890', 'rutas': [('estudio-y-trabajo', 'idiomas-y-lengua', '')]}
        with tempfile.TemporaryDirectory() as tmp:
            base, catalogo = Path(tmp) / 'd.db', {'demo': False, 'books': [libro], 'channels': config}
            enviar = Formatos().enviar
            self.assertEqual([c for c, _t in enviar(catalogo, base)], ['@estudio'])
            libro['rutas'] = [('ocio-y-viajes', '', '')]
            self.assertEqual(enviar(catalogo, base), [])
            self.assertEqual([c for c, _t in enviar(catalogo, Path(tmp) / 'nueva.db')], ['@ocio'])

    def test_los_cuadernos_escolares_no_son_ensayo(self):
        """«Refuerzo 3.º de Primaria» salió en Ensayo, política y sociedad el 25/12/2026."""
        ruta = [('historia-y-ensayo', 'sociedad', 'educacion')]
        self.assertEqual(canal(ruta, ['ensayo'], 'Refuerzo 3.º de Primaria. Multiasignatura'), 'infantil-juvenil')
        self.assertEqual(canal(ruta, ['ensayo'], 'Lengua 2.º ESO: cuaderno de repaso'), 'estudio')
        self.assertEqual(canal([('novela', '', '')], ['humor'], 'Una de bachillerato'), 'humor')

    def test_el_rotulo_del_mensaje_es_el_genero_del_canal(self):
        datos = json.loads((ROOT / 'data/reading-amazon-rutas.json').read_text(encoding='utf-8'))
        tematicos = [g for g in GRUPOS.values() if g.get('rutas') and g['platform'] == 'telegram']
        manga = {'rutas': [('historia-y-ensayo', 'arte-y-fotografia', 'diseno-y-moda')], 'categories': [], 'title': 'Blue Period, vol. 19',
                 'veredicto': {'gen': ['comic-y-novela-grafica'], 'pub': 'a'}}
        self.assertEqual(cc.con_genero_web(manga, datos, tematicos, {'comic-y-novela-grafica': 'Cómic y novela gráfica'})['genres'],
                         ['Cómic y novela gráfica'])

    def test_un_libro_infantil_sale_solo_en_infantil(self):
        self.assertEqual(canal([('comic-y-manga', '', '')], ['infantil', 'comic-y-novela-grafica']), 'infantil-juvenil')

    def test_el_subgenero_mas_concreto_gana(self):
        self.assertEqual(canal([('historia-y-ensayo', 'sociedad', 'psicologia')]), 'desarrollo-personal')
        self.assertEqual(canal([('historia-y-ensayo', 'sociedad', 'filosofia')]), 'ensayo')

    def test_solo_novela_se_afina_con_el_genero_propio(self):
        self.assertEqual(canal([('novela', '', '')], ['misterio-y-thriller']), 'thriller')
        self.assertEqual(canal([('novela', '', '')], ['ensayo']), 'narrativa')  # sin revisar no se contradice a Amazon

    def test_sin_categoria_de_la_web_deciden_las_antiguas(self):
        self.assertEqual(canal([], ['poesia']), 'poesia')

    def test_toda_categoria_de_la_web_tiene_canal(self):
        """Un género nuevo en config/generos-jerarquia.json cae al menos en el canal de su tipo."""
        datos = json.loads((ROOT / 'data/reading-amazon-rutas.json').read_text(encoding='utf-8'))
        sin = set()
        for texto in datos['rutas']:
            tipo, gen, _sub, grande = (p.split(',')[0] for p in texto.split('|'))
            if grande:
                if grande == cc.INFANTIL and tipo != 'juvenil':
                    tipo = 'infantil'
                if not canal([(grande, tipo, gen)]):
                    sin.add((grande, tipo))
        self.assertFalse(sin)

    def test_las_rutas_de_los_grupos_existen_y_no_se_repiten(self):
        datos = json.loads((ROOT / 'data/reading-amazon-rutas.json').read_text(encoding='utf-8'))
        validas = {'infantil-y-juvenil/infantil', 'infantil-y-juvenil/juvenil'}
        for texto in datos['rutas'] + list(datos['migas'].values()):
            tipo, gen, _sub, grande = (p.split(',')[0] for p in texto.split('|'))
            validas |= {'/'.join(x) for x in ((grande,), (grande, tipo), (grande, tipo, gen))}
        todas = [r for g in GRUPOS.values() for r in g.get('rutas', ())]
        self.assertEqual(len(todas), len(set(todas)), 'dos canales acogen la misma categoría')
        self.assertFalse(set(todas) - validas)

    def test_discord_publica_en_el_canal_de_libros_y_en_el_de_resumen_del_grupo(self):
        """Los dos son del mismo género: antes solo el primero de la configuración recibía el libro."""
        config = tg.resolve_groups([
            {'chat_id': 'libros', 'group': 'terror', 'platform': 'discord'},
            {'chat_id': 'resumen', 'group': 'terror', 'platform': 'discord', 'mode': 'digest'}], GRUPOS)
        libro = {'asin': '1234567890', 'title': 'Uno', 'author': 'Autora', 'isbn13': '9780000000002', 'genres': [],
                 'release_date': HOY.isoformat(), 'categories': ['terror'], 'rutas': [('novela', 'terror', '')]}
        for c in config:
            self.assertEqual(len(tg.channel_jobs(c, [libro], HOY, '', channels=config)), 1, c['chat_id'])


class Formatos(unittest.TestCase):
    def audio(self, n, **mas):
        asin = f'B0AUDIO{n:03d}'
        return {'titulo': f'Libro {n}', 'autores': ['Autora'], 'fecha_publicacion': '2026-12-20', 'sinopsis_breve': 'Algo <pasa>.',
                'formatos_compra': [{'formato': 'audiolibro', 'url': f'https://www.amazon.es/dp/{asin}?tag=x', 'fecha_verificacion': '2026-12-27',
                                     'precio_centimos': 999}], **mas}

    def lista(self, libros):
        return cc.audiolibros(libros, HOY, lambda b: 'Terror', asin_from_url)

    def seleccion(self, libros):
        return cc.leer_audiolibros(json.dumps({'fecha': HOY.isoformat(), 'libros': [], 'audiolibros': self.lista(libros)}), HOY, 'davidporto-21')

    def test_audiolibros_recientes_y_comprobados(self):
        viejo = self.audio(2, fecha_publicacion='2026-01-10')
        futuro = self.audio(3, fecha_publicacion='2027-01-10')
        sin_comprobar = self.audio(4)
        sin_comprobar['formatos_compra'][0]['fecha_verificacion'] = '2026-12-01'
        self.assertEqual([b['titulo'] for b in self.lista([self.audio(1), viejo, futuro, sin_comprobar])], ['Libro 1'])

    def test_no_salen_audiolibros_eroticos(self):
        libro = {**self.audio(1), 'id': 'x'}
        rutas = {'x': [('novela-y-literatura', 'romantica-y-erotica', 'erotica')]}
        self.assertEqual(cc.audiolibros([libro], HOY, lambda b: '', asin_from_url, rutas), [])
        rutas['x'] = [('novela-y-literatura', 'romantica-y-erotica', '')]
        self.assertEqual(len(cc.audiolibros([libro], HOY, lambda b: '', asin_from_url, rutas)), 1)

    def test_un_comic_no_sale_como_audiolibro(self):
        libro = {**self.audio(1), 'id': 'x'}
        rutas = {'x': [('comic-y-manga', '', 'no-ficcion')]}
        self.assertEqual(cc.audiolibros([libro], HOY, lambda b: '', asin_from_url, rutas), [])
        rutas['x'].insert(0, ('estudio-y-trabajo', 'economia-y-empresa', ''))
        self.assertEqual(len(cc.audiolibros([libro], HOY, lambda b: '', asin_from_url, rutas)), 1)

    def test_texto_del_audiolibro(self):
        texto = cc.texto_audiolibro(self.seleccion([self.audio(1)])[0], tg.euros, tg.shorten)
        self.assertIn('#publicidad', texto)
        self.assertIn('/hz/audible/mlp/mfpdp/B0AUDIO001?actionCode=', texto)
        self.assertIn('tag=davidporto-21', texto)
        self.assertIn('Algo &lt;pasa&gt;.', texto)
        self.assertNotIn('se renueva', texto)
        self.assertTrue(texto.endswith('Escucha este audiolibro</a>'), 'sin coletilla final')
        self.assertLess(texto.index('/hz/audible/mlp/'), texto.index('/dp/B0AUDIO001'), 'primero la prueba')
        self.assertNotIn('9,99', texto)
        self.assertLessEqual(tg.visible_length(texto), tg.CAPTION_LIMIT)

    def enviar(self, catalogo, base):
        """Un ciclo en vivo con envíos simulados; devuelve los textos enviados."""
        enviados = []
        import os
        os.environ['T'] = 'x'
        catalogo['digests'] = tg.digest_candidate_keys(catalogo, HOY)
        gaps = tg.TELEGRAM_GAP, tg.GLOBAL_GAP
        tg.TELEGRAM_GAP = tg.GLOBAL_GAP = 0
        try:
            tg.run(catalogo, HOY, base, True, sender=lambda _t, chat, texto, _f=None, **_x: (enviados.append((chat, texto)), ('sent', 1))[1])
        finally:
            tg.TELEGRAM_GAP, tg.GLOBAL_GAP = gaps
        return enviados

    def test_no_pasa_del_numero_del_dia_ni_repite_aunque_el_ciclo_se_repita(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalogo = {'demo': False, 'books': [], 'channels': [c for c in canales() if c['group'] == 'audiolibros'],
                        'audiolibros': self.seleccion([self.audio(n) for n in range(cc.AUDIO_AL_DIA + 3)])}
            base = Path(tmp) / 'd.db'
            self.assertEqual(len(self.enviar(catalogo, base)), cc.AUDIO_AL_DIA)
            self.assertEqual(self.enviar(catalogo, base), [])

    def test_solo_salen_audiolibros_que_hoy_se_pueden_escuchar_en_espanol(self):
        """27/12/2026: de cinco publicados, uno daba 404 y otro era la edición francesa."""
        libro = self.lista([self.audio(1)])[0]
        datos = {'titulo': 'Libro 1', 'detalles': {'Idioma': 'Español', 'Narrador': 'Ana', 'Fecha de publicación': '8 enero 2026'},
                 'firma': [{'nombre': 'Ana', 'rol': 'Autor Narrador'}], 'portada': 'abc'}

        def ver(**cambios):
            pagina = f'<script type="application/json" id="edge-extract">{json.dumps({**datos, **cambios})}</script>'
            return tk.ficha_audio(libro, HOY, lambda _u: pagina)

        self.assertEqual((ver()['narradores'], ver()['portada']), ('Ana', 'https://m.media-amazon.com/images/I/abc._SL800_.jpg'))
        for detalles in ({'Idioma': 'Francés', 'Narrador': 'Ana'}, {'Idioma': 'Español'},
                         {'Idioma': 'Español', 'Narrador': 'Ana', 'Fecha de publicación': '8 enero 2027'}):
            self.assertIsInstance(ver(detalles=detalles), str, detalles)
        self.assertIsInstance(ver(titulo='Otra cosa distinta'), str)
        with self.assertRaises(OSError):
            ver(captcha=True)

        def caida(codigo):
            def leer(url):
                raise tk.HTTPError(url, codigo, 'x', {}, None)
            return leer
        self.assertEqual(tk.ficha_audio(libro, HOY, caida(404)), 'ya no está en Amazon')
        with self.assertRaises(OSError):
            tk.ficha_audio(libro, HOY, caida(503))

    def test_el_selector_salta_los_enviados_y_los_que_no_valen(self):
        candidatos = [{'asin': f'B0AUDIO{n:03d}'} for n in range(9)]
        libros, fuera = tk.seleccionar_audio({'audio-B0AUDIO000': '2026-12-01'}, candidatos, HOY,
                                             lambda b, _h: 'no está en español' if b['asin'].endswith('1') else b)
        self.assertEqual([b['asin'] for b in libros], [f'B0AUDIO{n:03d}' for n in range(2, 2 + cc.AUDIO_AL_DIA)])
        self.assertEqual(fuera, [('B0AUDIO001', 'no está en español')])

    def test_el_aviso_sale_una_vez_por_canal_y_no_en_los_anunciados(self):
        comunidades = {'groups': [{'id': 'kindle', 'name': 'Kindle', 'description': 'Gratis', 'invite': 'https://t.me/x'}],
                       'anuncios': [{'id': 'a', 'desde': '2026-12-26', 'hasta': '2027-01-10', 'titulo': 'Nuevo', 'grupos': ['kindle']}]}
        with tempfile.TemporaryDirectory() as tmp:
            catalogo = {'demo': False, 'books': [], 'channels': [c for c in canales() if c['group'] in {'kindle', 'terror', 'todos'}],
                        'anuncios': cc.anuncios(comunidades, HOY)}
            base = Path(tmp) / 'd.db'
            self.assertEqual(sorted(c for c, _t in self.enviar(catalogo, base)), ['@terror', '@todos'])
            self.assertEqual(self.enviar(catalogo, base), [])
        self.assertEqual(cc.anuncios(comunidades, date(2027, 2, 1)), [])
        comunidades['groups'][0]['invite'] = ''
        self.assertEqual(cc.anuncios(comunidades, HOY), [], 'sin enlace no se anuncia un canal')

    def test_un_aviso_puede_publicarse_en_otros_canales_que_los_que_anuncia(self):
        comunidades = {'groups': [{'id': 'wa', 'name': 'Canal', 'description': 'd', 'invite': 'https://whatsapp.com/channel/x'}],
                       'anuncios': [{'id': 'w', 'desde': '2026-12-26', 'hasta': '2027-01-10', 'titulo': 'T',
                                     'grupos': ['wa'], 'destinos': ['todos']}]}
        aviso, = cc.anuncios(comunidades, HOY)
        self.assertEqual(aviso['ids'], {'todos'})
        self.assertIn('https://whatsapp.com/channel/x', aviso['text'])


class TituloProvisional(unittest.TestCase):
    def test_solo_el_titulo_de_trabajo_se_queda_sin_anunciar(self):
        for t in ('Untitledja4687', 'Untitled Sl6101'):
            self.assertTrue(cc.TITULO_PROVISIONAL.fullmatch(t), t)
        for t in ('Untitled', 'Sin título', '1984', 'Untitled: una historia'):
            self.assertFalse(cc.TITULO_PROVISIONAL.fullmatch(t), t)


class NombresSinMarcas(unittest.TestCase):
    """Políticas de Amazon Afiliados, Requisitos de Participación 1(g): ninguna marca suya en el nombre de un canal."""

    def test_ningun_canal_lleva_marca_de_amazon_en_nombre_o_enlace(self):
        grupos = json.loads((ROOT / 'data' / 'communities.json').read_text(encoding='utf-8'))['groups']
        for g in grupos:
            for campo in ('name', 'invite', 'discord_invite'):
                self.assertNotRegex(str(g.get(campo) or '').lower(), 'kindle|amazon|audible', (g['id'], campo))


class Kindle(unittest.TestCase):
    def test_la_duracion_de_la_prueba_es_la_que_dice_amazon_hoy(self):
        self.assertEqual(tk.prueba_kindle(lambda _u: '<b>Kindle+</b> <span>2 meses</span> por 0,00&nbsp;€'), '2 meses')
        self.assertEqual(tk.prueba_kindle(lambda _u: '<p>Disfruta de 30 días gratis</p>'), '30 días')
        self.assertEqual(tk.prueba_kindle(lambda _u: '<p>3 meses por 0,99 €</p>'), '')
        datos = {'fecha': HOY.isoformat(), 'prueba': '2 meses', 'libros': [self.LIBRO]}
        libro = cc.leer_kindle(json.dumps(datos), HOY, 'davidporto-21')[0]
        self.assertIn('prueba gratis de 2 meses</a>', cc.texto_kindle(libro, tg.euros, tg.shorten))
        with self.assertRaises(ValueError):
            cc.leer_kindle(json.dumps({**datos, 'prueba': '<b>x</b>'}), HOY, 'davidporto-21')

    LIBRO = {'asin': 'B0KINDLE01', 'titulo': 'Uno', 'autor': 'Autora', 'precio_centimos': 0, 'antes_centimos': 0, 'sinopsis': 'S',
             'genero': 'Terror', 'nota': '4,2 (90 valoraciones)', 'portada': 'https://m.media-amazon.com/images/I/abc.jpg'}

    def leer(self, fecha='2026-12-28', **cambios):
        return cc.leer_kindle(json.dumps({'fecha': fecha, 'libros': [{**self.LIBRO, **cambios}]}), HOY, 'davidporto-21')

    def test_texto(self):
        gratis = cc.texto_kindle(self.leer()[0], tg.euros, tg.shorten)
        self.assertIn('GRATIS', gratis)
        self.assertIn('https://www.amazon.es/dp/B0KINDLE01?tag=davidporto-21', gratis)
        self.assertNotRegex(gratis, 'comprobado|puede cambiar|se renueva')
        self.assertTrue(gratis.endswith('(no necesitas suscripción)'), 'sin coletilla final')
        self.assertIn('prueba gratis</a>', gratis)
        self.assertLess(gratis.index('/kindle-dbs/hz/signup'), gratis.index('/dp/B0KINDLE01'), 'primero la prueba')
        rebajado = cc.texto_kindle(self.leer(precio_centimos=299, antes_centimos=999)[0], tg.euros, tg.shorten)
        self.assertIn('antes 9,99', rebajado)
        self.assertNotIn('GRATIS', rebajado)
        self.assertLessEqual(tg.visible_length(cc.texto_kindle(self.leer(titulo='T' * 400, sinopsis='s ' * 400)[0], tg.euros, tg.shorten)), tg.CAPTION_LIMIT)

    def test_rechaza_lo_que_no_es_de_hoy_o_viene_mal(self):
        for cambios in ({'fecha': '2026-12-27'}, {'asin': '../x'}, {'titulo': ' '}, {'precio_centimos': '0'}, {'portada': 'https://otro.com/a.jpg'}):
            with self.assertRaises(ValueError, msg=cambios):
                self.leer(**cambios)

    def bloque(self, asin, precio):
        return (f'<div id="gridItemRoot"><div data-asin="{asin}"><img alt="T&amp;t" src="x"/>'
                f'<span class="p">{precio}</span></div></div>')

    def test_lista_solo_los_de_cero_euros(self):
        pagina = self.bloque('B0KINDLE01', '0,00 €') + self.bloque('B0KINDLE02', '2,99 €') + self.bloque('B0KINDLE03', '0,00\xa0€')
        self.assertEqual(tk.lista_gratis(pagina), [('B0KINDLE01', 'T&t'), ('B0KINDLE03', 'T&t')])

    def documento(self, precio='0,00&nbsp;&euro; con un ahorro del 100 %', **cambios):
        datos = {'titulo': 'Uno', 'migas': ['Tienda Kindle', 'eBooks Kindle', 'Terror'], 'detalles': {'Idioma': 'Español'}, 'descripcion': 'Una casa.',
                 'valoracion': '4,2 de 5 estrellas', 'valoraciones': '(1.090)', 'firma': [{'nombre': 'Autora', 'rol': 'Autor'}], 'portada': 'abc', **cambios}
        return (f'<span class="apex-pricetopay-accessibility-label"> {precio} </span>'
                f'<script type="application/json" id="edge-extract">{json.dumps(datos)}</script>')

    def test_ficha(self):
        buena = tk.ficha('B0KINDLE01', lambda _u: self.documento())
        self.assertEqual((buena['precio_centimos'], buena['nota'], buena['genero']), (0, '4,2 (1.090 valoraciones)', 'Terror'))
        for cambios in ({'detalles': {'Idioma': 'Inglés'}}, {'migas': ['Tienda Kindle', 'eBooks Kindle', 'Erótica']}, {'valoraciones': '(3)'},
                        {'valoracion': '3,1 de 5 estrellas'}, {'migas': ['Libros']}):
            self.assertIsInstance(tk.ficha('B0KINDLE01', lambda _u, c=cambios: self.documento(**c)), str, cambios)
        with self.assertRaises(OSError):
            tk.ficha('B0KINDLE01', lambda _u: self.documento(captcha=True))

    def test_seleccion_salta_enviados_y_comprueba_el_precio_de_las_ofertas(self):
        pagina = ''.join(self.bloque(f'B0KINDLE{n:02d}', '0,00 €') for n in range(6))
        precio = {'B0OFERTA01': 299, 'B0OFERTA02': 950}
        ofertas = {'ofertas': [{'formato': 'ebook', 'descuento_pct': 70, 'precio_antes_centimos': 999, 'url': f'https://www.amazon.es/dp/{a}?tag=x'} for a in precio]
                   + [{'formato': 'tapa-dura', 'descuento_pct': 90, 'precio_antes_centimos': 999, 'url': 'https://www.amazon.es/dp/8400000000'}]}
        libros, fuera = tk.seleccionar({'B0KINDLE00': '2026-12-01'}, lambda _u: pagina, lambda a: {'asin': a, 'precio_centimos': precio.get(a, 0)}, lambda: ofertas)
        self.assertEqual([b['asin'] for b in libros], ['B0KINDLE01', 'B0KINDLE02', 'B0KINDLE03', 'B0OFERTA01'])
        self.assertEqual(fuera, [('B0OFERTA02', 'ya no está rebajado')])


if __name__ == '__main__':
    unittest.main()
