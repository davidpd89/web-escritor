"""Coordinación entre procesos de Meta: leases del SO y pausa común sin datos de sesión."""
import json
import errno
import os
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path


def control_dir():
    if os.environ.get('META_CONTROL_DIR'):
        return Path(os.environ['META_CONTROL_DIR'])
    root = Path(__file__).resolve().parents[1]
    dotgit = root / '.git'
    if dotgit.is_file():
        gitdir = (root / dotgit.read_text().strip().split(': ', 1)[1]).resolve()
        root = (gitdir / (gitdir / 'commondir').read_text().strip()).resolve().parent
    return root / '.local/meta-control'


@contextmanager
def file_lock(path, blocking=True):
    """El SO libera el bloqueo también tras taskkill; no hay caducidad que expire un lote vivo."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        if handle.seek(0, 2) == 0:
            handle.write(b'0')
            handle.flush()
        while True:
            handle.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if not blocking:
                    raise BlockingIOError(str(path)) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_UN)


def replace_retry(src, dst, attempts=8, delay=0.05):
    """os.replace que reintenta el «Acceso denegado» de Windows (18/12: el bucle GPT cayó con WinError 5 al
    reemplazar out/.cache/pendientes-*.json mientras otro carril lo leía). Es momentáneo: el lector lo suelta en
    milisegundos. Agotados los reintentos (~6 s) se relanza el error."""
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay * 2 ** attempt)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        replace_retry(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def merge_json(path, entries):
    path = Path(path)
    with file_lock(path.with_name(path.name + '.lock')):
        previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        atomic_json(path, {**previous, **entries})


def worker_state(base, provider, worker):
    # El estado anterior se usa como semilla; nunca se vuelve a escribir entre trabajadores.
    return Path(base).with_name(f'state-{provider}-{worker}.json')


class Control:
    def __init__(self, port, root=None):
        self.root = Path(root) if root is not None else control_dir()
        self.browser = self.root / str(port)
        self.mutex = self.browser / 'lifecycle.lock'

    @contextmanager
    def worker(self, start=None):
        lease = self.browser / (uuid.uuid4().hex + '.lease')
        with file_lock(self.mutex):
            if start:
                start()
            guard = file_lock(lease)
            guard.__enter__()
        try:
            yield lease
        finally:
            with file_lock(self.mutex):
                guard.__exit__(None, None, None)
                lease.unlink(missing_ok=True)

    def busy(self, exclude=None):
        """Llamar bajo mutex. Aparta leases de procesos muertos, sin usar PIDs reciclables."""
        for lease in self.browser.glob('*.lease'):
            if lease == exclude:
                continue
            try:
                with file_lock(lease, blocking=False):
                    pass
            except BlockingIOError:
                return True
            lease.unlink(missing_ok=True)
        return False

    def when_idle(self, action, exclude=None):
        with file_lock(self.mutex):
            if self.busy(exclude):
                return False
            return action()

    def remaining(self, clock=time.time):
        with file_lock(self.root / 'pause.lock'):
            path = self.root / 'pause.json'
            until = json.loads(path.read_text()) if path.exists() else 0
            return max(0, until - clock())

    def pause(self, seconds, clock=time.time):
        with file_lock(self.root / 'pause.lock'):
            path = self.root / 'pause.json'
            until = json.loads(path.read_text()) if path.exists() else 0
            atomic_json(path, max(until, clock() + seconds))


def retry_after(value, now=None, fallback=3 * 3600):
    now = time.time() if now is None else now
    try:
        return max(0, float(value))
    except (ValueError, TypeError):
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            return max(0, date.timestamp() - now)
        except (ValueError, TypeError, OverflowError):
            return fallback
