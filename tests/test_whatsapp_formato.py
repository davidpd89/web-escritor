import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from whatsapp_formato import a_whatsapp, con_tag, resumen_corto  # noqa: E402


def test_enlace_a_la_vista_con_el_id_de_whatsapp():
    html = '👉 <a href="https://www.amazon.es/dp/B000000000?tag=davidportotg-21">Ver en Amazon</a>'
    assert a_whatsapp(html) == '👉 Ver en Amazon:\nhttps://www.amazon.es/dp/B000000000?tag=davidportowa-21'


def test_negrita_entidades_y_etiquetas():
    html = '📚 #Novedades #publicidad\n\n<b>Uno &amp; dos</b>\n✍️ Autora'
    assert a_whatsapp(html) == '📚 *Uno & dos* #publi\n✍️ Autora'


def test_un_ebook_gratis_empieza_por_gratis_y_el_titulo():
    html = '📱 #KindleGratis #publicidad\n\n<b>Uno</b>\n✍️ Autora\n🎁 <b>GRATIS</b> en Kindle'
    assert a_whatsapp(html).startswith('🎁 GRATIS · *Uno*\n')
    assert '*GRATIS* en Kindle #publi' in a_whatsapp(html)


def test_enlace_en_negrita_no_rompe_la_url():
    html = '📖 <a href="https://www.amazon.es/dp/B000000000"><b>TÍTULO</b></a> — Autor'
    assert a_whatsapp(html) == '📖 *TÍTULO*:\nhttps://www.amazon.es/dp/B000000000?tag=davidportowa-21 — Autor'


def test_la_busqueda_de_isbn_conserva_sus_separadores():
    url = 'https://www.amazon.es/s?i=stripbooks&rh=p_66:9780000000001|9780000000002&tag=davidporto-21'
    assert con_tag(url).endswith('rh=p_66:9780000000001|9780000000002&tag=davidportowa-21')


def test_el_resumen_largo_se_recorta_uno_por_genero_y_enlaza_a_la_web():
    libros = [f'• <a href="https://www.amazon.es/dp/B00000000{i}"><b>L{i}</b></a> — A' for i in range(6)]
    html = '\n'.join(['📚 #publicidad', '<b>Hoy</b>', '🐉 <b>Fantasía</b> · 5', *libros[:5], '👻 <b>Terror</b> · 1', libros[5]])
    texto = a_whatsapp(resumen_corto(html, maximo=3))
    assert [t for t in ('L0', 'L1', 'L2', 'L5') if t in texto] == ['L0', 'L1', 'L5']
    assert 'Y 3 más en la web:\nhttps://davidportodiaz.com/recomendaciones/' in texto
    assert '• *L5* — A\nhttps://www.amazon.es/dp/B000000005?tag=davidportowa-21' in texto


def test_lo_que_no_es_un_resumen_no_se_recorta():
    assert resumen_corto('<b>Uno</b>') == '<b>Uno</b>'


def test_otros_dominios_no_se_tocan():
    assert con_tag('https://davidportodiaz.com/comunidad/') == 'https://davidportodiaz.com/comunidad/'


def test_sin_aclaraciones_ni_etiquetas():
    html = ('📱 #OfertasKindle #publicidad\n\n<b>El caso #1</b>\n💶 <b>1,04 €</b> en Kindle (antes 10,20 €)\n'
            '⭐ 4,0 (8.550 valoraciones)\n\n🎁 ¿Aún no tienes Kindle+ (antes Kindle Unlimited)? '
            '<a href="https://www.amazon.es/kindle-dbs/hz/signup">Activa aquí la prueba gratis de 2 meses</a>\n'
            '👉 <a href="https://www.amazon.es/dp/B000000000">Compra este libro rebajado</a> (no necesitas suscripción)')
    texto = a_whatsapp(html)
    assert texto.startswith('📱 *El caso #1*\n💶 *1,04 €* en Kindle · antes 10,20 € #publi\n⭐ 4,0\n')
    assert '🎁 Prueba Kindle+ gratis de 2 meses:\nhttps://' in texto
    assert '👉 Compra este libro rebajado:\nhttps://www.amazon.es/dp/B000000000?tag=davidportowa-21' in texto
    assert '(' not in texto and '#publicidad' not in texto


def test_el_audiolibro_lleva_rotulos_cortos():
    html = ('🎧 #Audiolibros #publicidad\n\n<b>Uno</b>\n\n🎁 ¿Aún no tienes Audible? '
            '<a href="https://www.amazon.es/a">Activa aquí la prueba gratis</a>\n'
            '🎧 ¿Ya lo tienes? <a href="https://www.amazon.es/dp/B000000000">Escucha este audiolibro</a>')
    texto = a_whatsapp(html)
    assert texto.startswith('🎧 *Uno*')
    assert '🎁 Prueba Audible gratis:\n' in texto and '🎧 Escúchalo en Audible:\n' in texto


def test_el_resumen_abre_con_lo_que_se_lee_y_deja_lo_profesional_al_final():
    libros = [f'• <a href="https://www.amazon.es/dp/B00000000{i}"><b>L{i}</b></a> — A' for i in range(3)]
    html = '\n'.join(['📚 #publicidad', '<b>Hoy</b>', '⚖️ <b>Derecho</b> · 1', libros[0],
                      '🎨 <b>Arte y fotografía</b> · 1', libros[1], '🏰 <b>Novela histórica</b> · 1', libros[2]])
    texto = a_whatsapp(resumen_corto(html, maximo=2))
    assert texto.index('L2') < texto.index('L1')
    assert 'L0' not in texto and 'Y 1 más en la web' in texto
