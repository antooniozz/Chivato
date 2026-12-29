"""La papelera de Windows. Cada cosa borrada son dos archivos: `$R...` con el contenido y `$I...` con la ruta que tenía."""

import os
import shutil
import stat
import struct
import sys
from functools import lru_cache

BIN = "$recycle.bin"


def folders() -> list[str]:
    """La papelera de este usuario en cada disco fijo."""
    if sys.platform != "win32":
        return []
    import ctypes
    out = []
    for drive in os.listdrives():
        if ctypes.windll.kernel32.GetDriveTypeW(drive) != 3:
            continue
        try:
            mine = [e.path for e in os.scandir(os.path.join(drive, "$Recycle.Bin")) if e.is_dir(follow_symlinks=False)]
        except OSError:
            continue
        for folder in mine:
            try:
                os.scandir(folder).close()
                out.append(folder)
            except OSError:
                pass  # la de otro usuario
    return out


def inside(path: str) -> bool:
    """¿Está esta ruta dentro de la papelera?"""
    return f"\\{BIN}\\" in path.replace("/", "\\").lower()


def _item(path: str) -> tuple[str, str]:
    """(el elemento `$R...`, lo que queda de la ruta por dentro)."""
    parts = path.replace("/", "\\").split("\\")
    at = next(i for i, p in enumerate(parts) if p.lower() == BIN) + 2
    return "\\".join(parts[:at + 1]), "\\".join(parts[at + 1:])


@lru_cache(4096)
def _info(item: str) -> str:
    """La ruta que tenía un elemento antes de borrarlo, leída de su archivo `$I...`."""
    folder, name = os.path.split(item)
    if not name.upper().startswith("$R"):
        return ""
    try:
        with open(os.path.join(folder, "$I" + name[2:]), "rb") as f:
            data = f.read(70000)
        version = struct.unpack_from("<q", data)[0]
        text = data[28:] if version == 2 else data[24:24 + 520]
        return text.decode("utf-16-le", "ignore").split("\0")[0]
    except (OSError, struct.error):
        return ""


def original(path: str) -> str:
    """Dónde estaba antes de borrarlo."""
    item, rest = _item(path)
    before = _info(item)
    return (os.path.join(before, rest) if rest else before) if before else path


def _writable_first(function, path, _error) -> None:
    """Quita la marca de solo lectura y repite el borrado que había fallado."""
    os.chmod(path, stat.S_IWRITE)
    function(path)


def purge(path: str) -> None:
    """Borra del todo un elemento de la papelera, o solo un archivo de una carpeta que está en ella."""
    item, rest = _item(path)
    folder, name = os.path.split(item)
    if not name.upper().startswith("$R"):
        raise ValueError("no es un elemento de la papelera")
    if rest:
        os.chmod(path, stat.S_IWRITE)
        os.remove(path)
        return
    if os.path.isdir(item) and not os.path.islink(item) and not os.path.isjunction(item):
        shutil.rmtree(item, onexc=_writable_first)
    else:
        os.chmod(item, stat.S_IWRITE)
        os.remove(item)
    try:
        os.remove(os.path.join(folder, "$I" + name[2:]))
    except FileNotFoundError:
        pass


def copies_of(path: str, roots: list[str] | None = None) -> list[str]:
    """Elementos de la papelera que estaban exactamente en esa ruta."""
    out = []
    for root in folders() if roots is None else roots:
        try:
            names = os.listdir(root)
        except OSError:
            continue
        for name in names:
            item = os.path.join(root, name)
            if name.upper().startswith("$R") and os.path.isfile(item) and _info(item).lower() == path.lower():
                out.append(item)
    return out
