"""Enseña el trozo del archivo donde está la clave, con la línea marcada, y abre el archivo en un editor justo ahí.

En la vista de Chivato las claves salen tapadas, para poder mirarla con alguien delante. En el editor se ve el archivo entero.
"""

import os
import re
import subprocess
from dataclasses import dataclass

from .externos import windows
from .fuentes import ENV, has_value, texts
from .pista import mask
from .rules import RULES
from .scanner import Finding, scan_text

AROUND = 12  # líneas que se enseñan antes y después
WIDE = 160  # letras de cada línea: en una conversación con una IA puede haber un millón
MOST = 50  # sitios de un mismo aviso
_PEM = re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----)(.*?)(?=-----END|\Z)", re.S)


@dataclass
class Place:
    """Un sitio donde está la clave: `rows` son las líneas (número, texto, ¿es la de la clave?)."""
    title: str
    line: int
    column: int
    rows: list[tuple[int, str, bool]]
    file: str = ""  # vacío si no es un archivo que se pueda abrir: está en Git, en un ZIP o en la papelera


def can_show(f: Finding) -> bool:
    """¿Es un aviso sobre una línea de un archivo?"""
    return (has_value(f) or f.rule in ("private_key", "ssh_open")) and not f.path.startswith(ENV)


def _cover(text: str, values: list[str]) -> str:
    """Tapa las claves de una línea, primero las más largas por si una va dentro de otra."""
    for value in values:
        if value in text:  # en un registro puede haber miles, y casi ninguna está en esta línea
            text = text.replace(value, mask(value))
    return text


def _hide_blocks(text: str) -> str:
    """Tapa el contenido de las claves privadas sin mover ninguna línea."""
    return _PEM.sub(lambda m: m[1] + re.sub(r"[^\s\\]+", "••••", m[2]), text)


def places(f: Finding) -> list[Place]:
    """Los sitios de un aviso, en orden. Lanza OSError si el archivo no se puede leer."""
    out = []
    for file, label, text, detail in texts(f):
        hits, values = [], set()

        def spy(rule, value, line, name):
            if rule not in ("private_key", "ssh_open"):  # de esas solo llega la cabecera
                values.add(value)
            if rule == f.rule:
                hits.append((line, value))
        scan_text(text, label, f.area, spy)
        # También lo que parece una clave aunque no sea un aviso: tapar de más no hace daño.
        values |= {m.group(r.group) for r in RULES if r.id != "private_key" and any(k in text for k in r.keywords)
                   for m in r.pattern.finditer(text)}
        order, lines = sorted(filter(None, values), key=len, reverse=True), _hide_blocks(text).split("\n")
        covered: dict[int, str] = {}  # los trozos de dos claves cercanas comparten líneas
        own = os.path.isfile(file) and file == label  # ni una versión de Git, ni un ZIP, ni la papelera
        for line, value in dict.fromkeys(hits):
            whole = lines[line - 1]
            at = max(whole.find(value), 0)
            rows = []
            for n in range(max(1, line - AROUND), min(len(lines), line + AROUND) + 1):
                # Se tapa antes de recortar: si no, podría quedar a la vista media clave.
                if n == line:
                    left, rest = _cover(whole[:at], order), _cover(whole[at:], order)
                else:
                    if n not in covered:
                        covered[n] = _cover(lines[n - 1], order)
                    left, rest = "", covered[n]
                near = left[-(WIDE // 3):]
                row = near + rest[:WIDE - len(near)].rstrip()
                rows.append((n, ("…" if len(near) < len(left) else "") + row + ("…" if len(near) + len(rest) > WIDE else ""), n == line))
            title = detail.split("|")[0] or os.path.basename(label)
            out.append(Place(title, line, at + 1, rows, file if own else ""))
            if len(out) == MOST:
                return out
    return out


def editor() -> tuple[str, str]:
    """(nombre, programa) del editor que sabe ir a una línea o, si no hay, el Bloc de notas."""
    for name, folder, exe in (("VS Code", "LOCALAPPDATA", r"Programs\Microsoft VS Code\Code.exe"),
                              ("VS Code", "ProgramFiles", r"Microsoft VS Code\Code.exe"),
                              ("Notepad++", "ProgramFiles", r"Notepad++\notepad++.exe")):
        file = os.path.join(os.environ.get(folder, ""), exe)
        if os.path.isabs(file) and os.path.isfile(file):
            return name, file
    return "el Bloc de notas", windows("notepad.exe")


def command(name: str, exe: str, place: Place) -> list[str]:
    """La orden que abre el archivo. El Bloc de notas no sabe ir a una línea."""
    if name == "VS Code":
        return [exe, "--goto", f"{place.file}:{place.line}:{place.column}"]
    if name == "Notepad++":
        return [exe, f"-n{place.line}", f"-c{place.column}", place.file]
    return [exe, place.file]


def launch(place: Place) -> None:
    """Abre el archivo en el editor. No lo ejecuta, aunque sea un programa."""
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}  # con ella, VS Code no abre su ventana
    subprocess.Popen(command(*editor(), place), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
