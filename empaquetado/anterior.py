"""Que actualizar no pierda nada. Lo ejecuta dos veces `probar.ps1`, cada vez con el Chivato que hay instalado en ese momento:

  anterior.py dejar CARPETA      con la versión publicada: busca, descarta un aviso y activa la protección
  anterior.py comprobar CARPETA  con la nueva, instalada encima: todo eso tiene que seguir ahí

Usa solo lo que ya existía en la versión 0.1.0. Con una tercera ruta se prueba otra copia del programa, sin instalar nada.
"""

import os
import sys
from pathlib import Path


def main(action: str, folder: str, app: str = "") -> None:
    """Deja las cosas como las dejaría una persona, o comprueba que siguen igual."""
    sys.path.insert(0, app or str(Path(sys.executable).resolve().parents[1]))
    from chivato import freno, vigilar
    from chivato.scanner import Area, Scanner
    from chivato.store import Store

    def names(store) -> list[str]:
        return sorted(Path(f.path).name for f in store.findings())

    def search(store) -> dict:
        result = Scanner(processes=2, clean_file=store.clean_file).run([Area("folder:x", "x", "x", [folder])])
        return store.record(result)

    protect = not app and os.environ.get("CI")  # cambia la configuración de Git y las tareas de Windows: solo en GitHub
    store = Store()
    if action == "dejar":
        Path(folder).mkdir()
        Path(folder, "clave.py").write_text('token = "gh' + 'p_aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW11ySowm"\n')
        Path(folder, "propia.ini").write_text("password = Tr3bol" + "-Verde!92\n")
        search(store)
        assert names(store) == ["clave.py", "propia.ini"], names(store)
        store.ignore(next(f for f in store.findings() if f.path.endswith(".ini")))
        if protect:
            freno.install()
            vigilar.install()
    else:
        assert not store.recovered and store.last, "no entiende la memoria de la versión anterior"
        assert names(store) == ["clave.py"], names(store)
        last = search(store)
        assert names(store) == ["clave.py"] and last["new"] == [], (names(store), last["new"])
        assert Store(store.folder).last["when"] == last["when"], "no guarda la memoria nueva"
        assert not protect or freno.active() and vigilar.active(), "se ha perdido la protección"
    print("Bien:", action)


if __name__ == "__main__":
    main(*sys.argv[1:])
