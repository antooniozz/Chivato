"""Pista para reconocer una clave: enseña el principio y tapa el resto.

Se calcula al abrir un aviso, leyendo otra vez el archivo. Solo va a la pantalla: ni a la memoria, ni al informe, ni al JSON.
"""

import os
import re
import time

from . import historial
from .fuentes import ENV, has_value, secrets, texts
from .scanner import AI_CHAT, Finding

MOST = 6
# El comienzo que comparten todas las claves de un servicio: no sirve para distinguirlas.
_PREFIX = re.compile(
    r"github_pat_|gh[a-z]_|glpat-|sk[-_](?:ant-|proj-|live_|test_|or-v1-)?(?:[a-z]+\d+-)?|xox[a-z]-|npm_|AKIA|AIza|"
    r"do[opr]_v1_|sb_secret_|pypi-AgEIcHlwaS5vcmc|ATATT3|dckr_[a-z]+_|glsa_|shp[a-z]+_|lin_[a-z]+_|GOCSPX-|hf_|gsk_|SG\.")
has_hint = has_value


def mask(value: str) -> str:
    """Cuanto más corta es la clave, menos se enseña."""
    size = len(value)
    if re.fullmatch(r"[\d -]{15,19}|[A-Z]{2}\d\d(?=.*\d{4}$)[A-Z\d -]{11,40}", value):  # una tarjeta o una cuenta se reconoce por el final, como en los recibos
        return "•" * 8 + value[-4:]
    if size >= 30 and value.startswith("eyJ"):  # los JWT empiezan todos igual: se enseña el final
        return "eyJ" + "•" * 8 + value[-4:] + f" ({size} caracteres)"
    shown = 4 if size >= 16 else 2 if size >= 8 else 1
    prefix = _PREFIX.match(value)
    if prefix and size >= prefix.end() + 16:
        shown = prefix.end() + 4
    return value[:shown] + "•" * 8 + (f" ({size} caracteres)" if size >= 16 else "")


def _short(name: str) -> str:
    """Acorta un nombre largo por el medio, para que se vea el final."""
    return name if len(name) <= 30 else name[:14] + "…" + name[-8:]


def _chat(f: Finding) -> list[str]:
    """Los archivos de las conversaciones tienen nombres imposibles: mejor la fecha y la carpeta."""
    if not (AI_CHAT.search(f.path) and f.path.lower().endswith(".jsonl")):
        return []
    text = next((t for *_, t, _ in texts(f)), "")
    day = time.strftime("%d/%m/%Y", time.localtime(os.path.getmtime(f.path)))
    folder = re.search(r'"cwd":"([^"]+)"', text)
    where = re.split(r"[\\/]+", folder[1].rstrip("\\/"))[-1] if folder else ""
    return [f"Conversación usada por última vez el {day}" + (f", en la carpeta «{where}»." if where else ".")]


def hints(f: Finding) -> list[str]:
    """Una línea por clave distinta. Lanza OSError si el archivo no se puede leer."""
    seen: dict[str, dict] = {}
    for file, value, line, name, detail in secrets(f):
        hit = seen.setdefault(value, {"name": name, "file": file, "detail": detail, "lines": [], "count": 0})
        hit["count"] += 1
        if not detail and line not in hit["lines"]:
            hit["lines"].append(line)
    out = _chat(f) if seen else []
    for value, hit in list(seen.items())[:MOST]:
        lines = hit["lines"][:4]
        times = f" · {hit['count']} veces" if hit["count"] > 1 else ""
        if f.path.startswith(ENV):
            place = ""
        elif f.guide == "git_history":
            name, oid = hit["detail"].rsplit("|", 1)
            place, times = " · " + " · ".join(filter(None, (_short(name), historial.commit_of(hit["file"], oid)))), ""
        elif hit["detail"]:
            place = " · " + _short(os.path.basename(hit["detail"]))
        else:
            place = (" · línea " if len(lines) == 1 else " · líneas ") + ", ".join(map(str, lines))
        out.append((f"{hit['name']}: " if hit["name"] else "") + mask(value) + place + times)
    if len(seen) > MOST:
        out.append(f"Y {len(seen) - MOST} más.")
    return out
