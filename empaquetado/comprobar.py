"""Se ejecuta con el Python del programa ya instalado: que busque de verdad, con sus procesos, y que tenga todo lo que necesita."""

import os
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    app = Path(sys.executable).resolve().parents[1]
    sys.path.insert(0, str(app))
    import sqlite3  # noqa: F401  estos tres los usa Chivato solo a veces, así que se cargan aquí para ver que están
    import ssl

    from chivato import freno, scanner, vigilar

    assert Path(scanner.__file__).is_relative_to(app), scanner.__file__
    assert ssl.create_default_context().get_ca_certs(), "sin certificados no podría conectarse"
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "config.py").write_text('token = "gh' + 'p_aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW11ySowm"\n')
        found = scanner.Scanner(processes=2).run([scanner.Area("folder:x", "x", "x", [folder])]).findings
    assert [f.rule for f in found] == ["github"], found
    freno.install()
    vigilar.install()
    assert freno.active() and vigilar.active()
    os.write(1, b"Bien: busca, y la proteccion se activa\n")
