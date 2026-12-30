"""Saca del CHANGELOG lo que cambia en una versión, para el texto de la página de descargas:  python empaquetado/novedades.py 0.2.0"""

import re
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def section(version: str, text: str) -> str:
    """Lo escrito bajo `## [versión] - fecha`, o nada si no está."""
    m = re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d\d-\d\d\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", text, re.M | re.S)
    # GitHub respeta los saltos de línea al enseñarlo: se unen las frases que en el archivo van partidas.
    return re.sub(r"(?<!\n)\n *(?=[^\s#\-])", " ", m[1].strip()) if m else ""


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    news = section(sys.argv[1], FILE.read_text("utf-8"))
    if not news:
        sys.exit(f"Falta la versión {sys.argv[1]} en CHANGELOG.md")
    print(news)
