# Lo ejecuta Git antes de cada guardado y de cada subida, si el freno está activado.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato.freno import main

sys.exit(main())
