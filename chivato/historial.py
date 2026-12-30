"""Historial de Git: una clave borrada del código sigue guardada en las versiones antiguas.

Lee cada versión distinta de cada archivo una sola vez, también lo guardado en `stash` y lo que se deshizo hace poco.
Un repositorio ajeno puede traer una configuración con trampas, así que no se usa ninguna orden de Git que ejecute
programas externos (nada de `status`, ni de `diff` con filtros), ni se conecta a internet.
"""

import os
import re
import subprocess
import threading
from functools import lru_cache
from pathlib import Path

from .externos import in_path, system

MAX_BLOB = 2 * 1024 * 1024
MAX_REFS = 12
_OPTIONS = ("-c", "safe.directory=*", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false", "--no-pager")
_ENV = {"GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1"}


@lru_cache(1)
def find_git() -> str | None:
    """El Git instalado en el PC, o nada si no hay."""
    return in_path("git.exe" if os.name == "nt" else "git")


def git_dirs(folder: str) -> list[str]:
    """La carpeta `.git` de un proyecto y las de sus submódulos, o la propia carpeta si es un repositorio sin archivos."""
    inside = os.path.join(folder, ".git")
    if not os.path.isdir(inside):
        return [folder]
    return [inside, *(str(p.parent) for p in Path(inside).glob("modules/*/HEAD"))]


def _from(folder: str) -> list[str]:
    """Git trabajando desde una carpeta, el de Windows o el de Linux según dónde esté. Nada si no hay."""
    m = _WSL.match(folder)
    if m and _linux_git(m[1]):
        return [system("wsl.exe"), "-d", m[1], "--exec", "env", *(f"{k}={v}" for k, v in _ENV.items()),
                "git", *_OPTIONS, "-C", m[2].replace("\\", "/")]
    git = find_git()
    return [git, *_OPTIONS, "-C", folder] if git else []


def ignored(path: str) -> bool | None:
    """¿Deja Git fuera este archivo? Nada si no está en un proyecto o no se puede saber. Si ya se subió, no lo deja fuera."""
    folder, name = os.path.split(path)
    order = _from(folder)
    if not order:
        return None
    try:
        code = subprocess.run([*order, "check-ignore", "-q", "--", name], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              timeout=15, **_options()).returncode
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(code)


def _in_project(folder: str, *args: str) -> list[str]:
    """Lo que contesta Git desde una carpeta de un proyecto, línea a línea. Nada si no hay Git o no es un proyecto."""
    order = _from(folder)
    if not order:
        return []
    try:
        done = subprocess.run([*order, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=15, **_options())
    except (OSError, subprocess.SubprocessError):
        return []
    return done.stdout.decode("utf-8", "replace").splitlines() if not done.returncode else []


def branches(git_dir: str) -> list[str]:
    """Las ramas de la copia de internet, tal como estaban la última vez que se subió o se descargó algo."""
    try:
        done = subprocess.run(_command(git_dir, "for-each-ref", "--format=%(refname)", f"--count={MAX_REFS}", "refs/remotes"),
                              stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=15, **_options())
    except (OSError, subprocess.SubprocessError):
        return []
    return done.stdout.decode("utf-8", "replace").splitlines()


def uploaded(git_dir: str, oid: str) -> bool:
    """¿Está esa versión en alguna rama de la copia de internet?"""
    try:
        done = subprocess.run(_command(git_dir, "log", "--remotes", "-1", "--no-ext-diff", "--no-textconv", "--format=%h", f"--find-object={oid}"),
                              stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=15, **_options())
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(done.stdout.strip())


def online_copies(path: str) -> tuple[str, list[bytes]]:
    """(carpeta de Git, contenido del archivo en cada rama de internet). Sin copia en internet, nada."""
    folder, name = os.path.split(path)
    found = _in_project(folder, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-prefix")
    if not found:
        return "", []
    git_dir, inside = found[0], found[1] if len(found) > 1 else ""
    m = _WSL.match(folder)
    if m and git_dir.startswith("/"):
        git_dir = rf"\\wsl.localhost\{m[1]}" + git_dir.replace("/", "\\")
    refs = branches(git_dir)
    if not refs:
        return "", []
    oids = {line for ref in refs for line in _in_project(folder, "rev-parse", "--verify", "--quiet", f"{ref}:{inside}{name}")}
    try:
        return git_dir, [data for _, data in blobs(git_dir, sorted(oids))]
    except (OSError, subprocess.SubprocessError):
        return git_dir, []


_WSL = re.compile(r"(?i)^\\\\wsl(?:\.localhost|\$)\\([^\\]+)(\\.*)$")


@lru_cache(16)
def _linux_git(distro: str) -> bool:
    """¿Hay Git dentro de ese Linux?"""
    try:
        return not subprocess.run([system("wsl.exe"), "-d", distro, "--exec", "git", "--version"], stdout=subprocess.DEVNULL,
                                  stdin=subprocess.DEVNULL, timeout=15, **_options()).returncode
    except (OSError, subprocess.SubprocessError):
        return False


def available(folder: str) -> bool:
    """¿Se puede leer el historial de esa carpeta?"""
    m = _WSL.match(folder)
    return bool(find_git() or m and _linux_git(m[1]))


def _command(git_dir: str, *args: str) -> list[str]:
    """La orden completa, con el Git de Windows o con el de Linux según dónde esté el proyecto."""
    m = _WSL.match(git_dir)
    if m and _linux_git(m[1]):  # con el Git de Ubuntu es unas 50 veces más rápido que leyendo sus archivos desde Windows
        path = m[2].replace("\\", "/")
        return [system("wsl.exe"), "-d", m[1], "--exec", "env", *(f"{k}={v}" for k, v in _ENV.items()), "nice", "-n", "19",
                "git", *_OPTIONS, f"--git-dir={path}", *args]
    return [find_git(), *_OPTIONS, f"--git-dir={git_dir}", *args]


def _options() -> dict:
    """El entorno para abrir Git, sin variables que puedan cambiar lo que hace."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    return {"env": {**env, **_ENV}, "stderr": subprocess.DEVNULL, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


def _feed(process: subprocess.Popen, oids: list[str]) -> None:
    """Le pasa a Git la lista de versiones desde otro hilo. En el mismo, los dos se quedarían esperando."""
    def write() -> None:
        try:
            with process.stdin as pipe:
                for i in range(0, len(oids), 500):
                    pipe.write(("\n".join(oids[i:i + 500]) + "\n").encode())
        except OSError:
            pass
    threading.Thread(target=write, daemon=True).start()


def versions(git_dir: str) -> dict[str, str]:
    """Todos los objetos con nombre: identificador -> ruta dentro del proyecto."""
    done = subprocess.run(_command(git_dir, "rev-list", "--all", "--reflog", "--objects"), stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, **_options())
    if done.returncode:
        raise OSError("git no puede leer el repositorio")
    out = {}
    for line in done.stdout.split(b"\n"):
        oid, _, path = line.partition(b" ")
        if path:
            out[oid.decode("ascii")] = path.decode("utf-8", "replace")
    return out


def sizes(git_dir: str, oids: list[str]) -> dict[str, int]:
    """Cuánto ocupa cada versión, para saltarse las enormes sin leerlas."""
    process = subprocess.Popen(_command(git_dir, "cat-file", "--batch-check"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, **_options())
    _feed(process, oids)
    out = {}
    with process:
        for line in process.stdout:
            parts = line.split()
            if len(parts) == 3 and parts[1] == b"blob":
                out[parts[0].decode("ascii")] = int(parts[2])
    return out


def blobs(git_dir: str, oids: list[str]):
    """Da (identificador, contenido) de cada versión."""
    process = subprocess.Popen(_command(git_dir, "cat-file", "--batch"), stdin=subprocess.PIPE, stdout=subprocess.PIPE, **_options())
    _feed(process, oids)
    with process:
        for _ in oids:
            head = process.stdout.readline().split()
            if not head:
                raise OSError("git se ha cerrado antes de tiempo")
            if len(head) < 3:
                continue  # falta en una copia incompleta del repositorio
            data = process.stdout.read(int(head[2]))
            process.stdout.read(1)
            yield head[0].decode("ascii"), data


def remote_host(git_dir: str) -> str:
    """Dónde está la copia en internet, si la hay. Solo el nombre del sitio: la dirección puede llevar una clave."""
    try:
        text = Path(git_dir, "config").read_text("utf-8", "replace")
    except OSError:
        return ""
    m = re.search(r"(?m)^\s*url\s*=\s*(?:\w+://)?(?:[^@\s/]*@)?([\w\-]+(?:\.[\w\-]+)+)[:/]", text)
    return m[1] if m else ""


def commit_of(git_dir: str, oid: str) -> str:
    """El commit que añadió esa versión, con su fecha."""
    try:
        done = subprocess.run(_command(git_dir, "log", "--all", "--reflog", "--no-ext-diff", "--no-textconv", "--format=%h %as",
                                       f"--find-object={oid}"),
                              stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=15, **_options())
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = [line.split() for line in done.stdout.decode("ascii", "replace").splitlines() if len(line.split()) == 2]
    if not lines:
        return ""
    short, day = lines[-1]
    return f"commit {short} del {'/'.join(reversed(day.split('-')))}"
