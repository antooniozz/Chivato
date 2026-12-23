"""Pista para reconocer una clave: enseña el principio y tapa el resto.

Se calcula al abrir un aviso, leyendo otra vez el archivo. Solo va a la pantalla: ni a la memoria, ni al informe, ni al JSON.
"""
import os
import re
import time
from pathlib import Path

from . import rules
from .scanner import AI_CHAT, MAX_BYTES, Finding, _decode, scan_text, user_environment

_ENV = "Variable de entorno: "
_WITH_VALUE = {r.id for r in rules.RULES} - {"private_key"} | {"generic", "supabase_admin"}
MOST = 6
# El comienzo que comparten todas las claves de un servicio: no sirve para distinguirlas.
_PREFIX = re.compile(r"github_pat_|gh[a-z]_|glpat-|sk[-_](?:ant-|proj-|live_|test_)?(?:[a-z]+\d+-)?|xox[a-z]-|npm_|AKIA|AIza")


def mask(value: str) -> str:
    """Cuanto más corta es la clave, menos se enseña."""
    size = len(value)
    if size >= 30 and value.startswith("eyJ"):  # los JWT empiezan todos igual: se enseña el final
        return "eyJ" + "•" * 8 + value[-4:] + f" ({size} caracteres)"
    shown = 4 if size >= 16 else 2 if size >= 8 else 1
    prefix = _PREFIX.match(value)
    if prefix and size >= prefix.end() + 16:
        shown = prefix.end() + 4
    return value[:shown] + "•" * 8 + (f" ({size} caracteres)" if size >= 16 else "")


def _short(name: str) -> str:
    return name if len(name) <= 30 else name[:14] + "…" + name[-8:]


def has_hint(f: Finding) -> bool:
    return f.rule in _WITH_VALUE and (f.path.startswith(_ENV) or os.path.isabs(f.path))


def _texts(f: Finding):
    if f.path.startswith(_ENV):
        name = f.path[len(_ENV):]
        value = user_environment().get(name)
        if value is not None:
            yield f.path, f"{name}={value}"
        return
    path = Path(f.path)
    files = [path]
    if path.is_dir():  # varios registros del mismo programa en un solo aviso
        files = [p for p in path.iterdir() if p.suffix.lower() in (".log", ".key")]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for file in files:
        if len(files) == 1 or file.stat().st_size <= MAX_BYTES:
            yield str(file), _decode(file.read_bytes()) or ""


def _chat(path: str, text: str) -> str:
    """Los archivos de las conversaciones tienen nombres imposibles: mejor la fecha y la carpeta."""
    if not (AI_CHAT.search(path) and path.lower().endswith(".jsonl")):
        return ""
    day = time.strftime("%d/%m/%Y", time.localtime(os.path.getmtime(path)))
    folder = re.search(r'"cwd":"([^"]+)"', text)
    where = re.split(r"[\\\\/]+", folder[1].rstrip("\\\\/"))[-1] if folder else ""
    return f"Conversación usada por última vez el {day}" + (f", en la carpeta «{where}»." if where else ".")


def hints(f: Finding) -> list[str]:
    """Una línea por clave distinta. Lanza OSError si el archivo no se puede leer."""
    seen: dict[str, dict] = {}
    out = []
    for path, text in _texts(f):
        def spy(rule, value, line, name):
            if rule == f.rule:
                hit = seen.setdefault(value, {"name": name, "file": _short(os.path.basename(path)), "lines": [], "count": 0})
                hit["count"] += 1
                if path == f.path and line not in hit["lines"]:
                    hit["lines"].append(line)
        scan_text(text, path, f.area, spy)
        about = _chat(path, text)
        if about and seen:
            out.append(about)
    for value, hit in list(seen.items())[:MOST]:
        lines = hit["lines"][:4]
        if f.path.startswith(_ENV):
            place = ""
        elif lines:
            place = (" · línea " if len(lines) == 1 else " · líneas ") + ", ".join(map(str, lines))
        else:
            place = " · " + hit["file"]
        times = f" · {hit['count']} veces" if hit["count"] > 1 else ""
        out.append((f"{hit['name']}: " if hit["name"] else "") + mask(value) + place + times)
    if len(seen) > MOST:
        out.append(f"Y {len(seen) - MOST} más.")
    return out
