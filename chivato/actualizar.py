"""¿Hay una versión nueva de Chivato? Solo lo mira cuando se pulsa el enlace, y no descarga ni instala nada por su cuenta."""

import json
import re

from . import __version__
from .comprobar import _get

LATEST = "https://api.github.com/repos/antooniozz/Chivato/releases/latest"
PAGE = "https://github.com/antooniozz/Chivato/releases/latest"


class Failed(Exception):
    """El mensaje se enseña tal cual a la persona."""


def _number(version: str) -> tuple[int, ...]:
    """Una versión como números: la 0.10.0 es posterior a la 0.9.0. Nada si no tiene la forma esperada."""
    m = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})", version)
    return tuple(map(int, m.groups())) if m else ()


def newer(get=_get) -> str:
    """El número de la versión nueva, o nada si esta es la última. La consulta no lleva ningún dato tuyo."""
    try:
        status, body = get(LATEST, {}, 1_000_000)
        tag = json.loads(body)["tag_name"] if status == 200 else ""
        found = _number(tag)
    except (OSError, ValueError, KeyError, TypeError):
        found = ()
    if not found:
        raise Failed("No he podido mirarlo. Comprueba que tienes internet y prueba dentro de un rato.")
    return ".".join(map(str, found)) if found > _number(__version__) else ""
