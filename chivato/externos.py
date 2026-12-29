"""Dónde están los programas que Chivato necesita abrir: siempre con su ruta completa.

Al pedir un programa solo por su nombre, Windows mira antes en la carpeta actual. Si alguien abre Chivato desde una carpeta
descargada que trae su propio `netstat.exe`, se ejecutaría ese.
"""

import os


def windows(name: str) -> str:
    """Un archivo de la carpeta de Windows."""
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), name)


def system(name: str) -> str:
    """Un programa que viene con Windows."""
    return windows(os.path.join("System32", name))


def in_path(name: str) -> str | None:
    """Un programa que ha instalado la persona. Solo valen las carpetas del PATH con la ruta entera."""
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        file = os.path.join(folder.strip('"'), name)
        if os.path.isabs(file) and os.path.isfile(file):
            return file
    return None
