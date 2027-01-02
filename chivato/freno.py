"""El freno: revisa lo que se va a guardar en Git o a subir a internet, y lo para si lleva una clave nueva.

Usa los controles que Git permite poner en la configuración del usuario, así que no sustituye a los de cada proyecto.
Si algo falla, Git sigue adelante: un fallo de Chivato no puede impedir trabajar.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import historial
from .rules import GUIDES
from .scanner import _decode, _file_findings, readable, scan_text

NAME = "hook.chivato"
SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "freno.py"
ALLOW = re.compile(r"(?i)chivato:\s*permitir")
EVENTS = ["pre-commit", "pre-push"]
_MAX_SECONDS = 90  # al subir por primera vez un proyecto enorme no se puede mirar todo
_BAD_FILES = {"certificate", "password_export", "wallet_file"}


def _git(*args: str, data: bytes | None = None) -> bytes:
    """Con el entorno intacto: Git indica ahí qué se está guardando exactamente."""
    done = subprocess.run([historial.find_git(), "--no-pager", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL if data is None else None, timeout=60, check=True,
                          env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.stdout


# --- activar y quitar ---------------------------------------------------------
def command(complete: bool = True) -> str:
    """La orden que ejecuta Git. Si Chivato o Python ya no están, no hace nada. Sin `complete`, la que ponía la 0.3.1."""
    python = Path(sys.executable).with_name("python.exe" if os.name == "nt" else Path(sys.executable).name)
    exe, script = ("'" + p.as_posix().replace("'", "'\\''") + "'" for p in (python, SCRIPT))
    if not complete:
        return f"if [ -f {exe} ] && [ -f {script} ]; then {exe} -I {script}; fi"
    # Antes de subir, Git añade al final el nombre y la dirección de la copia de internet: por eso es una función.
    return f'chivato() {{ if [ -f {exe} ] && [ -f {script} ]; then {exe} -I {script} "$@"; fi; }}; chivato'


def supported() -> bool:
    """¿Es este Git lo bastante nuevo para tener controles en la configuración del usuario?"""
    if not historial.find_git():
        return False
    try:
        return b"prueba" in _git("-c", "hook.prueba.command=true", "-c", "hook.prueba.event=pre-commit", "hook", "list", "pre-commit")
    except (OSError, subprocess.SubprocessError):
        return False


def _uses(order: str) -> bool:
    """¿Es esa la orden que hay en la configuración de Git?"""
    if not historial.find_git():
        return False
    try:
        return _git("config", "--global", "--get", NAME + ".command").decode("utf-8", "replace").strip() == order
    except (OSError, subprocess.SubprocessError):
        return False


def active() -> bool:
    """¿Está activado, y apunta a esta copia de Chivato?"""
    return _uses(command()) or partial()


def partial() -> bool:
    """¿Se activó con la 0.3.1 o una anterior? Esas solo miraban al guardar, no al subir."""
    return _uses(command(complete=False))


def install() -> None:
    """Lo activa para todos los proyectos de este usuario."""
    _git("config", "--global", "--replace-all", NAME + ".command", command())
    _git("config", "--global", "--replace-all", NAME + ".event", EVENTS[0])
    for event in EVENTS[1:]:
        _git("config", "--global", "--add", NAME + ".event", event)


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
        if head[1] == b"blob":
            out[head[0].decode()] = raw[end + 1:end + 1 + size]
        at = end + 2 + size
    return out


def _keys(data: bytes | None, name: str, allowed: bool = False) -> list[tuple[str, int, str]]:
    """(clave, línea, qué es) de un archivo; con `allowed`, solo las que se han permitido. Las claves no salen de este programa."""
    text = _decode(data) if data else None
    if not text:
        return []
    path, found = "\\proyecto\\" + name.replace("/", "\\"), []
    guides = {}
    for f in scan_text(text, path, "", lambda rule, value, line, var: found.append((rule, value, line))):
        guides[f.rule] = GUIDES[f.guide].title
    lines = text.split("\n")
    return [(value, line, guides[rule]) for rule, value, line in found if rule in guides and bool(ALLOW.search(lines[line - 1])) == allowed]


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


# --- revisar una subida -------------------------------------------------------
def _files_in(version: str, names: list[str]) -> dict[str, str]:
    """(archivo -> identificador) de esos archivos en una versión del proyecto."""
    out = {}
    for i in range(0, len(names), 100):  # Windows no admite órdenes muy largas
        raw = _git("--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", version, "--", *names[i:i + 100])
        for row in raw.decode("utf-8", "replace").split("\0"):
            head, _, name = row.partition("\t")
            if name:
                out[name] = head.split()[2]
    return out


def _commit(oid: str, new: str, known: list[str]) -> str:
    """El guardado que trajo esa versión de un archivo, con su fecha."""
    rows = _git("log", "-m", "--no-ext-diff", "--no-textconv", "--format=%h %as", f"--find-object={oid}", new, "--not", *known).decode().split("\n")
    rows = [r.split() for r in rows if len(r.split()) == 2]
    return f"{rows[-1][0]} del {'/'.join(reversed(rows[-1][1].split('-')))}" if rows else ""


def _known(remote: str, old: str) -> tuple[list[str], list[str]]:
    """Lo que ya está en internet, según la última vez que se subió o se descargó algo: (para decírselo a Git, versiones sueltas)."""
    order, versions = [], []
    if old.strip("0"):
        try:
            versions.append(_git("rev-parse", "--verify", "--quiet", old + "^{commit}").decode().strip())
            order += versions
        except subprocess.CalledProcessError:
            pass  # alguien ha subido algo que aquí aún no está
    if re.fullmatch(r"\w[\w.\-/]*", remote):  # también puede ser una dirección suelta, que no tiene ramas apuntadas aquí
        order.append(f"--remotes={remote}")
        versions += _git("for-each-ref", "--format=%(objectname)", "--sort=-committerdate", "--count=30", f"refs/remotes/{remote}/").decode().split()
    return order, list(dict.fromkeys(versions))


def outgoing(remote: str, listing: str) -> tuple[list[tuple[str, int, str]], bool]:
    """([archivo, línea, qué es], ¿se ha mirado todo?) de las claves que llegarían a internet, también las de guardados antiguos.

    `listing` es lo que Git cuenta antes de subir: qué rama sale, en qué versión está, a cuál va y qué hay allí.
    """
    limit, out, complete, seen = time.monotonic() + _MAX_SECONDS, {}, True, set()
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) != 4 or not parts[1].strip("0"):  # borrar una rama no sube nada
            continue
        new, (known, online) = parts[1], _known(remote, parts[3])
        rows = _git("rev-list", "--objects", new, "--not", *known).decode("utf-8", "replace").split("\n")
        versions = [(oid, name) for oid, _, name in (row.partition(" ") for row in rows) if name and (oid, name) not in seen]
        seen.update(versions)
        found = [(oid, name, [("", 0, GUIDES[f.guide].title)]) for oid, name in versions
                 for f in _file_findings(name, "") if f.rule in _BAD_FILES]
        texts = [(oid, name) for oid, name in versions if readable(name)]
        for i in range(0, len(texts), 200):
            if time.monotonic() > limit:
                complete = False
                break
            some = texts[i:i + 200]
            data = _blobs([oid for oid, _ in some])
            found += [(oid, name, keys) for oid, name in some if (keys := _keys(data.get(oid), name))]
        if not found:
            continue
        names = sorted({name for _, name, _ in found})
        last = _files_in(new, names)
        # Lo que ya estaba en internet no vuelve a molestar, y lo que se permite en la última versión vale para las anteriores.
        ignore, folders = set(), [_files_in(version, names) for version in online]
        data = _blobs(sorted({oid for files in [last, *folders] for oid in files.values()})) if last or any(folders) else {}
        for name in names:
            ignore |= {(name, value) for value, *_ in _keys(data.get(last.get(name, "")), name, allowed=True)}
            for files in folders:
                if name in files:
                    ignore |= {(name, value) for value, *_ in _keys(data.get(files[name]), name)} | {(name, "")}
        now = {(name, value) for name in names for value, *_ in _keys(data.get(last.get(name, "")), name)} | {(name, "") for name in last}
        for oid, name, keys in found:  # de lo nuevo a lo antiguo: queda el guardado que la trajo
            for value, at, what in keys:
                if (name, value) not in ignore:
                    out[name, value, what] = (oid, at, new, known, (name, value) in now)
    rows = []
    for (name, _, what), (oid, at, new, known, still) in out.items():
        when = _commit(oid, new, known)
        rows.append((name, at, what + (f", en el guardado {when}" if when else "") + ("" if still else " (ya la quitaste, pero sigue en el historial)")))
    return sorted(set(rows)), complete


def push_message(found: list[tuple[str, int, str]]) -> str:
    """Lo que se lee en la terminal cuando se para una subida."""
    return "\n".join(["", "Chivato ha parado esta subida: parece que lleva claves. No se ha subido nada.", "", *_rows(found), "",
                      "Qué hacer:",
                      "  1. Borrarla del archivo no basta: Git también sube los guardados anteriores.",
                      "  2. Si está en el último guardado, quítala, prepara el archivo con  git add  y ejecuta:  git commit --amend",
                      "  3. Si está en uno anterior, pide ayuda antes de cambiar el historial, o anula la clave y crea otra.",
                      "  4. Si es inventada, escribe en un comentario de esa línea  chivato: permitir  y guarda el cambio.",
                      "  5. Para saltártelo solo esta vez:  git push --no-verify", ""])


def _rows(found: list[tuple[str, int, str]]) -> list[str]:
    """Una línea por clave. Dice dónde está, no cuál es."""
    rows = [f"  {name}{f', línea {line}' if line else ''}: {what}" for name, line, what in found[:15]]
    return rows + [f"  y {len(found) - 15} más"] if len(found) > 15 else rows


def message(found: list[tuple[str, int, str]]) -> str:
    """Lo que se lee en la terminal cuando se para un guardado."""
    return "\n".join(["", "Chivato ha parado este guardado: parece que lleva claves.", "", *_rows(found), "",
                      "Qué hacer:",
                      "  1. Saca la clave de ahí, por ejemplo a un archivo .env que Git ignore, y repite el guardado.",
                      "  2. Si es inventada, escribe en un comentario de esa línea  chivato: permitir",
                      "  3. Para saltártelo solo esta vez:  git commit --no-verify", ""])


def main() -> int:
    """Devuelve 1 para parar a Git y 0 para dejarlo seguir. Solo antes de subir algo Git dice adónde va."""
    push = len(sys.argv) > 1
    if not sys.stderr.isatty():
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        found, complete = outgoing(sys.argv[1], sys.stdin.buffer.read().decode("utf-8", "replace")) if push else (staged(), True)
    except Exception as e:  # sin el mensaje: podría llevar texto del archivo
        print(f"Chivato no ha podido revisar {'esta subida' if push else 'este guardado'} ({type(e).__name__}) y deja seguir a Git.", file=sys.stderr)
        return 0
    if found:
        print((push_message if push else message)(found), file=sys.stderr)
    elif not complete:
        print("Chivato solo ha podido mirar una parte de esta subida, porque es muy grande.", file=sys.stderr)
    return 1 if found else 0
