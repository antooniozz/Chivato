# Abre la ventana. Lo usan el acceso directo del menú Inicio y el comando "chivato".
import sys
from pathlib import Path

# La condición es imprescindible: los procesos de búsqueda vuelven a cargar este archivo.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from chivato.gui import main

    main()
