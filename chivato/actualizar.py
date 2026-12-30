"""¿Hay una versión nueva de Chivato? Se mira al pulsar el enlace y, si la persona dice que sí, se descarga y se instala.

Es lo único de Chivato que ejecuta algo bajado de internet, así que no se fía de lo que llega:
- Solo descarga de la página del proyecto en GitHub, por una conexión segura.
- Antes de abrir el instalador comprueba que su tamaño y su huella son los que publica GitHub. Si no, lo borra.
"""

import ctypes
import glob
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__
from .comprobar import _get

LATEST = "https://api.github.com/repos/antooniozz/Chivato/releases/latest"
PAGE = "https://github.com/antooniozz/Chivato/releases/latest"
INSTALLER = "Chivato-instalador.exe"
FILE = "https://github.com/antooniozz/Chivato/releases/download/v{}/" + INSTALLER
MOST = 100 * 1024 * 1024
OPEN_MARK = "ChivatoAbierto"  # el instalador espera a que desaparezca, ver instalador.iss
_PREFIX = "chivato-nueva-"


class Failed(Exception):
    """El mensaje se enseña tal cual a la persona."""


@dataclass(frozen=True)
class New:
    """Una versión publicada. Sin `digest` no se puede comprobar, así que solo se ofrece abrir la página."""
    number: str
    size: int = 0
    digest: str = ""


def _number(version: str) -> tuple[int, ...]:
    """Una versión como números: la 0.10.0 es posterior a la 0.9.0. Nada si no tiene la forma esperada."""
    m = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})", version)
    return tuple(map(int, m.groups())) if m else ()


def newer(get=_get) -> New | None:
    """La versión nueva, o nada si esta es la última. La consulta no lleva ningún dato tuyo."""
    try:
        status, body = get(LATEST, {}, 1_000_000)
        answer = json.loads(body) if status == 200 else {}
        found = _number(answer["tag_name"])
    except (OSError, ValueError, KeyError, TypeError):
        found = ()
    if not found:
        raise Failed("No he podido mirarlo. Comprueba que tienes internet y prueba dentro de un rato.")
    if found <= _number(__version__):
        return None
    number = ".".join(map(str, found))
    try:
        file = next(a for a in answer["assets"] if a["name"] == INSTALLER)
        digest = re.fullmatch(r"sha256:([0-9a-f]{64})", file["digest"])
        if digest and 0 < file["size"] <= MOST:
            return New(number, file["size"], digest[1])
    except (StopIteration, KeyError, TypeError):
        pass
    return New(number)


def can_install() -> bool:
    """¿Se instaló con el instalador? Con un Python propio o desde el código se actualiza de otra manera."""
    app = Path(__file__).resolve().parents[1]
    return sys.platform == "win32" and (app / "unins000.exe").is_file() and Path(sys.executable).resolve().parent == app / "python"


# --- descarga ------------------------------------------------------------------
def _trusted(url: str) -> bool:
    """GitHub guarda los archivos en otro servidor suyo y redirige allí. A ningún otro sitio se le hace caso."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and parts.port in (None, 443) and (host == "github.com" or host.endswith(".githubusercontent.com"))


class _OnlyGitHub(urllib.request.HTTPRedirectHandler):
    """Sigue una redirección solo si se queda en GitHub."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """La siguiente petición, o un error si va a otro sitio."""
        if not _trusted(newurl):
            raise OSError("redirección a otro sitio")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str):
    """Abre la descarga por una conexión segura."""
    opener = urllib.request.build_opener(_OnlyGitHub, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    return opener.open(urllib.request.Request(url, headers={"User-Agent": "Chivato"}), timeout=20)


def download(new: New, stop: threading.Event, progress=lambda part: None, opener=_open) -> str:
    """Descarga el instalador en una carpeta nueva y devuelve su ruta, solo si es exactamente el que publica GitHub."""
    folder = tempfile.mkdtemp(prefix=_PREFIX)
    path = os.path.join(folder, INSTALLER)
    try:
        seal, size = hashlib.sha256(), 0
        with opener(FILE.format(new.number)) as answer, open(path, "wb") as out:
            while data := answer.read(256 * 1024):
                size += len(data)
                if stop.is_set() or size > new.size:
                    break
                seal.update(data)
                out.write(data)
                progress(size / new.size)
        if stop.is_set():
            raise Failed("He parado la descarga.")
        if not new.digest or size != new.size or seal.hexdigest() != new.digest:
            raise Failed("Lo que se ha descargado no es el instalador original, así que lo he borrado. Prueba dentro de un rato.")
        return path
    except (OSError, HTTPException):
        _remove(folder)
        raise Failed("Se ha cortado la descarga. Comprueba que tienes internet y prueba otra vez.") from None
    except Failed:
        _remove(folder)
        raise


def _remove(folder: str) -> None:
    """Borra una descarga: solo su archivo y su carpeta, nada más que hubiera dentro."""
    try:
        if os.path.isfile(file := os.path.join(folder, INSTALLER)):
            os.remove(file)
        os.rmdir(folder)
    except OSError:
        pass  # el instalador aún está abierto: se borrará la próxima vez


def clean() -> None:
    """Quita los instaladores que quedaron de otras veces."""
    for folder in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), _PREFIX + "*")):
        _remove(folder)


# --- instalación ---------------------------------------------------------------
def mark_open() -> None:
    """Deja una señal de que Chivato está abierto. Windows la quita solo al cerrarse, aunque sea de golpe."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.CreateMutexW(None, False, OPEN_MARK)


def install(path: str) -> None:
    """Abre el instalador, que espera a que Chivato se cierre, pone la versión nueva y lo vuelve a abrir."""
    try:
        subprocess.Popen([path, "/SILENT", "/NORESTART", "/CURRENTUSER", "/ABRIR=1"], cwd=os.path.dirname(path), close_fds=True)
    except OSError:
        raise Failed("Windows no me deja abrir el instalador. Descárgalo tú desde la página de Chivato.") from None
