"""La clave cebo: una clave falsa que manda un correo a su dueño si alguien la usa.

La crea la persona en Canarytokens, que es quien vigila y avisa. Chivato solo la deja en un archivo tentador y recuerda dónde
está. No guarda la clave, ni se conecta a ningún sitio.
"""

import os
import re
from datetime import datetime
from pathlib import Path

SITE = "https://canarytokens.org"
_ID = re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])")
_SECRET = re.compile(r"(?<![A-Za-z0-9/+=])[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+=])")


class CannotPlace(Exception):
    """El mensaje se enseña tal cual a la persona."""


def parse(text: str) -> tuple[str, str] | None:
    """(identificador, clave secreta) si lo copiado son unas claves de AWS, como las que da Canarytokens."""
    ids, secrets = set(_ID.findall(text)), set(_SECRET.findall(text))
    return (ids.pop(), secrets.pop()) if len(ids) == len(secrets) == 1 else None


def default() -> Path:
    """Junto a donde las guarda Amazon, donde miran los ladrones, pero con otro nombre: ningún programa la usará sin querer."""
    return Path.home() / ".aws" / "credentials.bak"


def place(keys: tuple[str, str], path: Path) -> dict:
    """Crea el archivo. Nunca pisa uno que ya exista."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "x", encoding="utf-8", newline="\n") as out:
            out.write(f"[default]\naws_access_key_id = {keys[0]}\naws_secret_access_key = {keys[1]}\nregion = us-east-2\n")
    except FileExistsError:
        raise CannotPlace(f"Ya hay un archivo llamado {path.name} en esa carpeta y no lo quiero tocar. Elige otra.") from None
    except OSError:
        raise CannotPlace("No he podido escribir en esa carpeta. Elige otra.") from None
    s = path.stat()
    return {"path": str(path), "size": s.st_size, "mtime": s.st_mtime_ns, "when": datetime.now().isoformat(timespec="seconds")}


def state(bait: dict) -> str:
    """ok, changed (alguien ha tocado el archivo) o missing."""
    try:
        s = os.stat(bait["path"])
    except OSError:
        return "missing"
    return "ok" if (s.st_size, s.st_mtime_ns) == (bait["size"], bait["mtime"]) else "changed"


def is_bait(bait: dict | None, path: str) -> bool:
    """¿Es este archivo el cebo, sin que nadie lo haya tocado? Entonces no cuenta como aviso."""
    return bool(bait) and path.lower() == bait["path"].lower() and state(bait) == "ok"


def remove(bait: dict) -> bool:
    """Borra el archivo solo si sigue siendo el que se creó."""
    if state(bait) != "ok":
        return False
    os.unlink(bait["path"])
    return True
