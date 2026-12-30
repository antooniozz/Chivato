"""Vuelve a leer lo que hay detrás de un aviso. El valor de una clave solo vive en memoria mientras se usa."""

import os
from pathlib import Path

from . import contenido, historial, papelera, rules
from .scanner import MAX_BYTES, Finding, _decode, readable, scan_text, user_environment

ENV = "Variable de entorno: "


def extension(path: str) -> str:
    """La terminación del archivo, en minúsculas."""
    return os.path.splitext(path)[1].lower()


def texts(f: Finding):
    """Da (archivo, ruta con la que se analiza, texto, detalle para enseñar)."""
    if f.path.startswith(ENV):
        name = f.path[len(ENV):]
        value = user_environment().get(name)
        if value is not None:
            yield f.path, f.path, f"{name}={value}", ""
        return
    if f.guide == "git_history":
        for ref in f.refs:
            git_dir, oid, name = ref.split("|", 2)
            for _, data in historial.blobs(git_dir, [oid]):
                yield git_dir, os.path.join(f.path, name), _decode(data) or "", f"{name}|{oid}"
        return
    label = papelera.original(f.path) if papelera.inside(f.path) else f.path
    if extension(f.path) in contenido.CONTAINERS and os.path.getsize(f.path):
        for name, text in contenido.texts(f.path, extension(f.path), readable, _decode):
            yield f.path, os.path.join(label, name), text, "" if extension(f.path) in contenido.OFFICE else name
        return
    path = Path(f.path)
    if path.is_dir():  # varios registros del mismo programa en un solo aviso
        files = [p for p in path.iterdir() if p.suffix.lower() in (".log", ".key") and p.stat().st_size <= MAX_BYTES]
        for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True):
            yield str(p), str(p), _decode(p.read_bytes()) or "", p.name
        return
    yield f.path, label, _decode(path.read_bytes()) or "", ""


def secrets(f: Finding):
    """Da (archivo, clave, línea, nombre, detalle) de cada clave del aviso. Lanza OSError si no se puede leer."""
    for file, label, text, detail in texts(f):
        found = []

        def spy(rule, value, line, name):
            if rule == f.rule:
                found.append((value, line, name))
        scan_text(text, label, f.area, spy)
        for value, line, name in found:
            yield file, value, line, name, detail


WITH_VALUE = {r.id for r in rules.RULES} - {"private_key"} | {"generic", "supabase_admin", "card", "iban", "account"}


def has_value(f: Finding) -> bool:
    """¿Hay una clave que se pueda volver a leer? Un puerto abierto, por ejemplo, no la tiene."""
    return f.rule in WITH_VALUE and (f.path.startswith(ENV) or os.path.isabs(f.path))
