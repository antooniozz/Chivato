"""Junta en `dist/Chivato` todo lo que lleva el instalador: Chivato y una copia recortada del Python que ejecuta esto.

No se convierte el programa en un `.exe` hecho con herramientas de empaquetar, por dos razones: los antivirus suelen desconfiar de ellos, y así
el código instalado se puede leer. Python viene de python.org, con la firma digital de sus autores.
"""

import compileall
import py_compile
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "Chivato"
PYTHON = Path(sys.base_prefix)
UNUSED = shutil.ignore_patterns(  # partes de Python que Chivato no usa
    "__pycache__", "test", "tests", "idlelib", "ensurepip", "site-packages", "turtledemo", "lib2to3", "venv", "pydoc_data", "demos",
    "_test*", "*.lib", "*.pdb", "*_d.dll", "*_d.pyd")


def main() -> None:
    """Empieza siempre de cero, para que no se cuele nada de una vez anterior."""
    if OUT.exists():
        shutil.rmtree(OUT)
    target = OUT / "python"
    target.mkdir(parents=True)
    for pattern in ("python.exe", "pythonw.exe", "python3*.dll", "vcruntime*.dll", "LICENSE.txt"):
        for file in PYTHON.glob(pattern):
            shutil.copy2(file, target)
    for folder in ("Lib", "DLLs", "tcl"):
        shutil.copytree(PYTHON / folder, target / folder, ignore=UNUSED)
    for folder in ("chivato", "bin"):
        shutil.copytree(ROOT / folder, OUT / folder, ignore=shutil.ignore_patterns("__pycache__", "*.cmd"))
    shutil.copy2(ROOT / "LICENSE", OUT)
    # Ya compilado arranca antes, y no aparecen archivos nuevos en la carpeta al usarlo.
    for folder in ("python/Lib", "chivato"):
        compileall.compile_dir(OUT / folder, quiet=2, stripdir=str(OUT), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"{OUT}: {size / 2 ** 20:.0f} MB, Python {sys.version.split()[0]}")


if __name__ == "__main__":
    main()
