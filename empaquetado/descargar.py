"""Prueba de verdad la descarga de una versión:  python empaquetado/descargar.py anterior/Chivato-instalador.exe

Se ejecuta con el Python del programa ya instalado. El archivo que se le pasa es el de la última versión publicada, ya comprobado.
"""

import hashlib
import json
import os
import sys
import threading
import urllib.request
from pathlib import Path

if __name__ == "__main__":
    known = Path(sys.argv[1]).resolve().read_bytes()
    sys.path.insert(0, str(Path(sys.executable).resolve().parents[1]))
    from chivato import actualizar

    assert actualizar.can_install(), "no se reconoce como instalado"
    request = urllib.request.Request(actualizar.LATEST, headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"]})  # sin él, GitHub limita las consultas
    number = json.load(urllib.request.urlopen(request, timeout=20))["tag_name"][1:]
    new = actualizar.New(number, len(known), hashlib.sha256(known).hexdigest())
    path = Path(actualizar.download(new, threading.Event()))
    assert path.read_bytes() == known
    actualizar.clean()
    assert not path.exists()
    try:
        actualizar.download(actualizar.New(number, len(known), "0" * 64), threading.Event())
    except actualizar.Failed:
        os.write(1, b"Bien: descarga la original y rechaza la que no cuadra\n")
    else:
        sys.exit("ha dado por buena una descarga que no cuadra")
