"""Texto que hay dentro de una base de datos SQLite, la que usan muchos programas para guardar sus cosas en un solo archivo.

Se abre sin permiso para escribir y sin crear los archivos auxiliares de SQLite. No se ejecuta nada de lo que traiga: ni vistas, ni
disparadores, ni tablas virtuales, porque una base ajena puede llevarlos con mala intención.
"""

import os
import re
import sqlite3
from urllib.parse import quote

EXTENSIONS = {".db", ".db3", ".sqlite", ".sqlite3", ".vscdb"}
MAX_FILE = MAX_TOTAL = 200 * 1024 * 1024
MAX_VALUE, CHUNK, MAX_STEPS = 5 * 1024 * 1024, 2 * 1024 * 1024, 1000
# Lo que guarda el navegador no se abre: solo se comprueba si existe (ver huecos.py).
_BROWSER = {"cookies.sqlite", "key3.db", "key4.db", "cert8.db", "cert9.db", "places.sqlite", "formhistory.sqlite", "webappsstore.sqlite",
            "signons.sqlite", "cookies.db", "cookies.sqlite3"}
_HASHED = re.compile(r"(?i)pass|pwd|contrase|hash"), re.compile(r"(?i)(?:[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}|[0-9a-f]{128})")
_ESCAPE = re.compile(r"\\+[nrt]")
_KEY, _VALUE = {"key", "name", "clave", "nombre", "option_name", "setting"}, {"value", "valor", "option_value"}


def _open(path: str) -> sqlite3.Connection:
    """La base, solo para leer. `immutable` evita que SQLite la bloquee o cree archivos a su lado."""
    base = sqlite3.connect(f"file://{'' if path.startswith(chr(92) * 2) else '/'}{quote(path.replace(os.sep, '/'))}?mode=ro&immutable=1", uri=True)
    base.text_factory = bytes
    base.execute("PRAGMA trusted_schema=OFF")
    base.execute("PRAGMA query_only=ON")
    steps = iter(range(MAX_STEPS))
    base.set_progress_handler(lambda: next(steps, None) is None, 1_000_000)  # si una consulta no acaba nunca, se corta
    return base


def _text(value, column: str) -> str:
    """Un valor como texto, o nada si es un número, una imagen, algo enorme o una contraseña ya cifrada."""
    if not isinstance(value, bytes) or len(value) > MAX_VALUE or b"\0" in value[:4096]:
        return ""
    text = value.decode("utf-8", "replace")
    if _HASHED[0].search(column) and _HASHED[1].fullmatch(text):
        return ""
    return _ESCAPE.sub(" ", text) if text[:1] in ("{", "[") else text  # en JSON, los saltos de línea van escritos


def _quote(name: str) -> str:
    """Un nombre de tabla o columna, para meterlo en una consulta sin que pueda hacer otra cosa."""
    return '"' + name.replace('"', '""') + '"'


def texts(path: str):
    """Da (tabla, texto) con una línea `columna: valor` por cada dato. Lo que no se puede leer se salta."""
    if os.path.basename(path).lower() in _BROWSER:
        return
    with open(path, "rb") as f:
        if f.read(16) != b"SQLite format 3\0":
            return
    try:
        base, total = _open(path), 0
    except sqlite3.Error:
        raise OSError("SQLite no puede abrirla") from None  # se cuenta como «sin mirar» y la búsqueda sigue
    try:
        tables = [name.decode("utf-8", "replace") for name, sql in base.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
                  if not name.startswith(b"sqlite_") and not (sql or b"").upper().startswith(b"CREATE VIRTUAL")]
        for table in tables:
            try:
                columns = [row[1].decode("utf-8", "replace") for row in base.execute(f"PRAGMA table_info({_quote(table)})")]
                low = [c.lower() for c in columns]
                # Las tablas de ajustes tienen el nombre en una columna y el valor en otra: juntos se entienden.
                key, value = (next((i for i, c in enumerate(low) if c in names), None) for names in (_KEY, _VALUE))
                lines, size = [], 0
                for row in base.execute(f"SELECT {', '.join(map(_quote, columns))} FROM {_quote(table)}") if columns else ():
                    cells = [_text(v, c) for v, c in zip(row, columns)]
                    named = key is not None and value is not None and cells[key]
                    for i, cell in enumerate(cells):
                        if cell and not (named and i == key):
                            lines.append(f"{cells[key] if named and i == value else columns[i]}: {cell}")
                            size += len(lines[-1])
                    if size > CHUNK:
                        yield table, "\n".join(lines)
                        total, lines, size = total + size, [], 0
                        if total > MAX_TOTAL:
                            return
                if lines:
                    yield table, "\n".join(lines)
                    total += size
            except sqlite3.Error:
                continue  # una tabla dañada no impide leer las demás
    except sqlite3.Error:
        return
    finally:
        base.close()
