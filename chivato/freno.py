"""El freno: revisa lo que se va a guardar en Git y lo para si lleva una clave nueva.

Usa los controles que Git permite poner en la configuración del usuario, así que no sustituye a los de cada proyecto.
Si algo falla, el guardado sigue adelante: un fallo de Chivato no puede impedir trabajar.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

from . import historial
from .rules import GUIDES
from .scanner import _decode, _file_findings, readable, scan_text

NAME = "hook.chivato"
SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "freno.py"
ALLOW = re.compile(r"(?i)chivato:\s*permitir")
_BAD_FILES = {"certificate", "password_export", "wallet_file"}


def _git(*args: str, data: bytes | None = None) -> bytes:
    """Con el entorno intacto: Git indica ahí qué se está guardando exactamente."""
    done = subprocess.run([historial.find_git(), "--no-pager", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL if data is None else None, timeout=60, check=True,
                          env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.stdout


# --- activar y quitar ---------------------------------------------------------
def command() -> str:
    """La orden que ejecuta Git. Si Chivato o Python ya no están, no hace nada."""
    python = Path(sys.executable).with_name("python.exe" if os.name == "nt" else Path(sys.executable).name)
    exe, script = ("'" + p.as_posix().replace("'", "'\\''") + "'" for p in (python, SCRIPT))
    return f"if [ -f {exe} ] && [ -f {script} ]; then {exe} -I {script}; fi"


def supported() -> bool:
    """¿Es este Git lo bastante nuevo para tener controles en la configuración del usuario?"""
    if not historial.find_git():
        return False
    try:
        return b"prueba" in _git("-c", "hook.prueba.command=true", "-c", "hook.prueba.event=pre-commit", "hook", "list", "pre-commit")
    except (OSError, subprocess.SubprocessError):
        return False


def active() -> bool:
    """¿Está activado, y apunta a esta copia de Chivato?"""
    if not historial.find_git():
        return False
    try:
        return _git("config", "--global", "--get", NAME + ".command").decode("utf-8", "replace").strip() == command()
    except (OSError, subprocess.SubprocessError):
        return False


def install() -> None:
    """Lo activa para todos los proyectos de este usuario."""
    _git("config", "--global", "--replace-all", NAME + ".command", command())
    _git("config", "--global", "--replace-all", NAME + ".event", "pre-commit")


def remove() -> None:
    """Lo quita de la configuración de Git."""
    _git("config", "--global", "--remove-section", NAME)


# --- revisar un guardado ------------------------------------------------------
def _blobs(oids: list[str]) -> dict[str, bytes]:
    """El contenido de varios archivos guardados en Git, pedido de una vez."""
    raw = _git("cat-file", "--batch", f"--filter=blob:limit={historial.MAX_BLOB}", data="\n".join(oids).encode() + b"\n")
    out, at = {}, 0
    while at < len(raw):
        end = raw.index(b"\n", at)
        head = raw[at:end].split()
        if len(head) != 3:  # demasiado grande: Git solo dice que lo ha saltado
            at = end + 1
            continue
        size = int(head[2])
        out[head[0].decode()] = raw[end + 1:end + 1 + size]
        at = end + 2 + size
    return out


def _keys(data: bytes | None, name: str) -> list[tuple[str, int, str]]:
    """(clave, línea, qué es) de un archivo. Las claves no salen de este programa."""
    text = _decode(data) if data else None
    if not text:
        return []
    path, found = "\\proyecto\\" + name.replace("/", "\\"), []
    guides = {}
    for f in scan_text(text, path, "", lambda rule, value, line, var: found.append((rule, value, line))):
        guides[f.rule] = GUIDES[f.guide].title
    lines = text.split("\n")
    return [(value, line, guides[rule]) for rule, value, line in found if rule in guides and not ALLOW.search(lines[line - 1])]


def staged() -> list[tuple[str, int, str]]:
    """(archivo, línea, qué es) de cada clave que entra nueva. Lo que ya estaba guardado no vuelve a molestar."""
    order = ("diff-index", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=AMT")
    try:
        fields = _git(*order, "HEAD")
    except subprocess.CalledProcessError:  # primer guardado del proyecto: se compara con nada
        fields = _git(*order, _git("hash-object", "-t", "tree", "--stdin", data=b"").decode().strip())
    parts, changes, out = fields.decode("utf-8", "replace").split("\0"), [], []
    for head, name in zip(parts[::2], parts[1::2]):
        _, mode, old, new, status = head.split()
        if mode.startswith("100"):  # ni enlaces ni submódulos
            changes.append((name, old, new))
            if status == "A":
                out += [(name, 0, GUIDES[f.guide].title) for f in _file_findings(name, "") if f.rule in _BAD_FILES]
    changes = [c for c in changes if readable(c[0])]
    now = _blobs([new for _, _, new in changes]) if changes else {}
    suspects = [(name, old, found) for name, old, new in changes if (found := _keys(now.get(new), name))]
    olds = [old for _, old, _ in suspects if old.strip("0")]
    before = _blobs(olds) if olds else {}
    for name, old, found in suspects:
        known = {value for value, *_ in _keys(before.get(old), name)}
        out += [(name, line, what) for value, line, what in found if value not in known]
    return sorted(set(out))


def message(found: list[tuple[str, int, str]]) -> str:
    """Lo que se lee en la terminal cuando se para un guardado. Dice dónde está la clave, no cuál es."""
    rows = [f"  {name}{f', línea {line}' if line else ''}: {what}" for name, line, what in found[:15]]
    if len(found) > 15:
        rows.append(f"  y {len(found) - 15} más")
    return "\n".join(["", "Chivato ha parado este guardado: parece que lleva claves.", "", *rows, "",
                      "Qué hacer:",
                      "  1. Saca la clave de ahí, por ejemplo a un archivo .env que Git ignore, y repite el guardado.",
                      "  2. Si es inventada, escribe en un comentario de esa línea  chivato: permitir",
                      "  3. Para saltártelo solo esta vez:  git commit --no-verify", ""])


def main() -> int:
    """Devuelve 1 para parar el guardado y 0 para dejarlo pasar."""
    if not sys.stderr.isatty():
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        found = staged()
    except Exception as e:  # sin el mensaje: podría llevar texto del archivo
        print(f"Chivato no ha podido revisar este guardado ({type(e).__name__}) y lo deja pasar.", file=sys.stderr)
        return 0
    if found:
        print(message(found), file=sys.stderr)
    return 1 if found else 0
