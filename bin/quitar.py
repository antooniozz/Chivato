# Lo ejecuta el desinstalador: quita la protección automática si la activó esta copia de Chivato.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import freno, vigilar

for guard in (freno, vigilar):
    try:
        if guard.active():
            guard.remove()
    except Exception:  # un fallo aquí no puede impedir desinstalar
        pass
