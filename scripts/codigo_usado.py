"""Qué parte de un módulo usa otro: para que una caché caduque por el código que la afecta y no por todo el fichero.

31/12: la cola de textos tomaba la huella de `build-reading-catalogue.py` entero. De sus 40 últimos cambios solo 7
tocaban algo que la cola use (categorías, enlaces de compra, sinopsis); los otros 33, casi todos de maquetación, obligaban
a validar otra vez los 48.000 textos: más de una hora de procesador cada uno."""
import ast


def usos_de(codigo, nombre):
    """Atributos que `codigo` pide al módulo que llama `nombre` (`catalogue.categories` → `categories`)."""
    return {n.attr for n in ast.walk(ast.parse(codigo))
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == nombre}


def _nombres(sentencia):
    """Nombres que deja definidos una sentencia del módulo."""
    if isinstance(sentencia, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {sentencia.name}
    if isinstance(sentencia, (ast.Import, ast.ImportFrom)):
        return {(a.asname or a.name).split('.')[0] for a in sentencia.names}
    if isinstance(sentencia, (ast.Assign, ast.AnnAssign)):
        return {n.id for n in ast.walk(sentencia) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return set()


def _es_arranque(sentencia):
    """`if __name__ == '__main__':` no se ejecuta al importar."""
    return isinstance(sentencia, ast.If) and any(isinstance(n, ast.Name) and n.id == '__name__' for n in ast.walk(sentencia.test))


def parte_usada(codigo, usos):
    """El código de `codigo` del que dependen `usos`, directa o indirectamente, sin comentarios ni formato (bytes).

    Las sentencias sueltas (`TABLA.update(…)`, un `for` o un `if` del módulo) pueden cambiar cualquier dato, así que entran
    siempre. Si se pide un nombre que no se encuentra, vale el fichero entero: mejor recalcular de más que de menos."""
    definen, dentro, porver = {}, {}, set(usos)

    def incluir(sentencia):
        if id(sentencia) not in dentro:
            dentro[id(sentencia)] = sentencia
            porver.update(n.id for n in ast.walk(sentencia) if isinstance(n, ast.Name))

    for sentencia in ast.parse(codigo).body:
        nombres = _nombres(sentencia)
        for nombre in nombres:
            definen.setdefault(nombre, []).append(sentencia)
        texto = isinstance(sentencia, ast.Expr) and isinstance(sentencia.value, ast.Constant)
        if not nombres and not texto and not _es_arranque(sentencia):
            incluir(sentencia)
    if not set(usos) <= set(definen):
        return codigo if isinstance(codigo, bytes) else codigo.encode()
    vistos = set()
    while porver:
        nombre = porver.pop()
        if nombre not in vistos:
            vistos.add(nombre)
            for sentencia in definen.get(nombre, ()):
                incluir(sentencia)
    return '\n'.join(ast.dump(s) for s in sorted(dentro.values(), key=lambda s: s.lineno)).encode()
