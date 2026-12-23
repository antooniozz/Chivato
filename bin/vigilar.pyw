# Lo ejecuta el Programador de tareas de Windows una vez a la semana, si la vigilancia está activada.
import sys
from pathlib import Path

# La condición es imprescindible: los procesos de búsqueda vuelven a cargar este archivo.
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from chivato.vigilar import main

    main()
