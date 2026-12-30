"""Publica en un canal de WhatsApp desde WhatsApp Web (Edge propio, puerto 9296), al ritmo de una persona.

No hay API oficial para canales. Se abre el Edge, se entra en el canal por su nombre, se pega el texto (con la portada,
si la hay), se envía y se comprueba que el mensaje aparece sin el reloj de «pendiente». Si algo falla antes de enviar,
se reintenta más tarde; si falla después, queda «uncertain» y no se reenvía nunca.
"""
from __future__ import annotations

import msvcrt
import os
import random
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

PUERTO = 9296
PERFIL = Path.home() / '.edge-whatsapp-9296'
EDGE = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Microsoft' / 'Edge' / 'Application' / 'msedge.exe'
CAJA = '[contenteditable="true"][aria-placeholder], [contenteditable="true"][aria-label*="mensaje" i]'
PEGAR = """(el, texto) => {
  const datos = new DataTransfer();
  datos.setData('text/plain', texto);
  el.dispatchEvent(new ClipboardEvent('paste', {clipboardData: datos, bubbles: true, cancelable: true}));
}"""


def _abierto() -> bool:
    try:
        urllib.request.urlopen(f'http://127.0.0.1:{PUERTO}/json/version', timeout=3)
        return True
    except OSError:
        return False


def matar_edge():
    """Cierra solo el Edge de este perfil (nunca los demás, que están en uso)."""
    orden = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like "
             f"'*{PERFIL.name}*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}")
    subprocess.run(['powershell', '-NoProfile', '-Command', orden], capture_output=True, timeout=60)
    time.sleep(3)


def marca(texto: str) -> str:
    """Trozo reconocible del mensaje: su primera línea en negrita, sin emojis (WhatsApp Web los pinta como imagen)."""
    negrita = next((linea for linea in texto.split('\n') if '*' in linea), texto.split('\n')[0])
    return max(re.split(r'[^\w .,:;!¡?¿()\-]+', negrita), key=len).strip()[:40]


class Canales:
    """Sesión de WhatsApp Web: se abre al primer envío y se cierra al terminar (el PC va justo de memoria)."""

    def __init__(self):
        self.pw = self.navegador = self.pagina = self.cerrojo = None

    def pausa(self, minimo=0.8, maximo=2.2):
        self.pagina.wait_for_timeout(random.uniform(minimo, maximo) * 1000)

    def _conectar(self):
        if not _abierto():
            subprocess.Popen([str(EDGE), f'--remote-debugging-port={PUERTO}', f'--user-data-dir={PERFIL}', '--no-first-run',
                              '--disable-extensions'])  # sin URL: la sesión restaurada ya trae su pestaña
            for _ in range(40):
                if _abierto():
                    break
                time.sleep(1)
        return self.pw.chromium.connect_over_cdp(f'http://127.0.0.1:{PUERTO}', timeout=45_000)

    def abrir(self):
        if self.pagina:
            return
        from playwright.sync_api import sync_playwright
        # Una sola sesión a la vez: dos pestañas o dos procesos hacen que WhatsApp pida «Usar aquí».
        self.cerrojo = open(Path(tempfile.gettempdir()) / 'web-escritor-whatsapp.lock', 'w')
        msvcrt.locking(self.cerrojo.fileno(), msvcrt.LK_NBLCK, 1)  # ocupado: OSError y se reintenta luego
        self.pw = sync_playwright().start()
        try:
            self.navegador = self._conectar()
        except Exception as exc:  # un Edge colgado admite la conexión y no responde: se cierra el nuestro y se reabre
            print(f'Edge de WhatsApp sin respuesta ({type(exc).__name__}): se reinicia')
            matar_edge()
            self.navegador = self._conectar()
        contexto = self.navegador.contexts[0]
        abiertas = [p for p in contexto.pages if 'web.whatsapp.com' in p.url]
        pagina = abiertas[0] if abiertas else contexto.new_page()
        for otra in contexto.pages:
            if otra != pagina:
                otra.close()
        if not abiertas:
            pagina.goto('https://web.whatsapp.com/', wait_until='commit', timeout=120_000)  # en una tarea tarda: basta con que empiece
        pagina.bring_to_front()
        canales = pagina.locator('button[aria-label="Canales"]')
        usar_aqui = pagina.get_by_role('button', name=re.compile('^(Usar aquí|Use here)$', re.I))
        canales.or_(usar_aqui).first.wait_for(timeout=120_000)  # sin sesión vinculada, falla aquí
        if usar_aqui.count():
            usar_aqui.first.click()
            canales.wait_for(timeout=60_000)
        self.pagina = pagina

    def entrar(self, canal: str):
        self.abrir()
        pagina = self.pagina
        pagina.keyboard.press('Escape')
        pagina.locator('button[aria-label="Canales"]').click()
        self.pausa()
        pagina.get_by_role('button', name=f'Canal {canal}', exact=True).click()
        self.pausa(1.5, 3)
        # Comprobación del destino: nunca escribir en otro sitio (es la cuenta personal).
        cabecera = pagina.locator('#main header').inner_text()
        if canal[:18] not in cabecera:
            raise RuntimeError('El canal abierto no es el esperado')

    def salientes(self) -> list[str]:
        return self.pagina.locator('#main div[data-id]').all_inner_texts()

    def publicar(self, canal: str, texto: str, portada: Path | None) -> str:
        """'sent' o 'uncertain'. Lanza excepción solo si no llegó a enviarse nada."""
        self.entrar(canal)
        pagina = self.pagina
        if portada:
            pagina.locator('#main [aria-label="Adjuntar"]').click()
            self.pausa()
            with pagina.expect_file_chooser(timeout=20_000) as eleccion:
                pagina.get_by_text('Fotos y videos', exact=False).click()
            eleccion.value.set_files(str(portada))
            self.pausa(2, 4)
            caja = pagina.locator('[contenteditable="true"][aria-label="Añade un comentario"]')
        else:
            caja = pagina.locator('#main footer [contenteditable="true"]')
        caja.click()
        self.pausa()
        pagina.keyboard.press('Control+A')
        pagina.keyboard.press('Delete')
        caja.evaluate(PEGAR, texto)
        self.pausa(3, 7)  # releer antes de enviar, y que cargue la vista previa del enlace
        pegado = caja.inner_text()
        if texto.split('\n')[0].strip('*')[:20] not in pegado:
            raise RuntimeError('El texto no se ha pegado')
        pagina.keyboard.press('Enter')
        try:
            for _ in range(60):
                self.pausa(1, 1.5)
                if self.ultimo_enviado(texto):
                    return 'sent'
        except Exception as exc:  # ya se pulsó enviar: el resultado es incierto, no «sin enviar»
            print(f'sin confirmar: {type(exc).__name__}: {str(exc)[:200]}')
        return 'uncertain'

    def ultimo_enviado(self, texto: str) -> bool:
        """¿El último mensaje del canal abierto es este y ya salió (sin reloj de pendiente)?"""
        mensajes = self.pagina.locator('#main [data-testid="msg-container"]')
        if not mensajes.count():
            return False
        ultimo = mensajes.last
        return (marca(texto) in ultimo.inner_text()
                and ultimo.locator('[aria-label*="Enviado"], [aria-label*="Entregado"], [aria-label*="Leído"]').count() > 0)

    def cerrar(self):
        if self.navegador:
            try:
                self.navegador.new_browser_cdp_session().send('Browser.close')
            except Exception:
                pass
            self.pw.stop()
            self.pw = self.navegador = self.pagina = None
        if self.cerrojo:
            self.cerrojo.close()
            self.cerrojo = None


def descargar(url: str) -> Path:
    """La portada a un fichero temporal JPG (WhatsApp Web no admite WebP como foto)."""
    from io import BytesIO

    from PIL import Image
    peticion = urllib.request.Request(url, headers={'User-Agent': 'web-escritor'})
    with urllib.request.urlopen(peticion, timeout=30) as respuesta:
        imagen = Image.open(BytesIO(respuesta.read())).convert('RGB')
    destino = Path(tempfile.gettempdir()) / f'wa-portada-{random.randrange(10**9)}.jpg'
    imagen.save(destino, quality=92)
    return destino
