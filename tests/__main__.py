"""Pasa todas las pruebas a la vez, en varios procesos:  python -m tests

Es lo mismo que ejecuta GitHub. Encuentra solo los archivos `test_*.py` nuevos y comprueba al final que no se ha quedado ninguna
prueba sin pasar. En GitHub, además, una prueba saltada cuenta como fallo: allí tienen que poder pasar todas.
Con `python -m tests 1/2` pasa solo la primera de dos mitades. Así GitHub las reparte entre dos máquinas.
"""

import os
import re
import subprocess
import sys
import time
import unittest
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOST = 4  # pruebas en cada proceso, en las clases lentas
SLOW = ("ventana", "History", "Brake", "Installer", "Containers", "Accordion")
LIMIT = 300  # segundos por grupo: si algo se cuelga, se sabe qué ha sido


def every(suite) -> list[unittest.TestCase]:
    """Las pruebas sueltas de un grupo."""
    return [t for one in suite for t in every(one)] if isinstance(suite, unittest.TestSuite) else [suite]


def groups() -> list[list[str]]:
    """Las pruebas repartidas por clases y, las lentas, en trozos. Primero lo que más tarda, para que nada largo quede al final."""
    names = [f"tests.{f.stem}" for f in sorted(Path(__file__).parent.glob("test_*.py"))]
    classes = defaultdict(list)
    for test in every(unittest.defaultTestLoader.loadTestsFromNames(names)):
        classes[test.id().rpartition(".")[0]].append(test.id())
    parts = [ids[i::n] for ids in classes.values()
             for n in [-(-len(ids) // MOST) if any(name in ids[0] for name in SLOW) else 1] for i in range(n)]
    return sorted(parts, key=lambda ids: next((i for i, name in enumerate(SLOW) if name in ids[0]), len(SLOW)))


def share(parts: list, which: str) -> list:
    """Lo que toca a una máquina: con "1/2", los grupos 1, 3, 5... Sin nada, todos."""
    number, _, count = (which or "1/1").partition("/")
    if not (number.isdecimal() and count.isdecimal() and 1 <= int(number) <= int(count)):
        raise SystemExit(f"No entiendo «{which}»: se escribe, por ejemplo, 1/2")
    return parts[int(number) - 1::int(count)]


def run(ids: list[str]) -> tuple[bool, int, int, float, str]:
    """(bien, pasadas, saltadas, segundos, texto) de un grupo, en su propio proceso."""
    start = time.monotonic()
    try:
        done = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", *ids], cwd=ROOT, capture_output=True, timeout=LIMIT)
        text, ok = done.stderr.decode("utf-8", "replace") + done.stdout.decode("utf-8", "replace"), done.returncode == 0
    except subprocess.TimeoutExpired:
        text, ok = f"Se ha quedado colgado más de {LIMIT} segundos:\n  " + "\n  ".join(ids), False
    ran, skipped = re.search(r"^Ran (\d+) test", text, re.M), re.search(r"skipped=(\d+)", text)
    return ok, int(ran[1]) if ran else 0, int(skipped[1]) if skipped else 0, time.monotonic() - start, text


def main(which: str = "") -> int:
    """Devuelve 1 si algo falla, para que GitHub pare ahí."""
    start, parts, bad, total, skipped = time.monotonic(), share(groups(), which), 0, 0, 0
    with ThreadPoolExecutor(max(2, min(8, os.cpu_count() or 2))) as pool:
        for ids, (ok, ran, left, seconds, text) in zip(parts, pool.map(run, parts)):
            total, skipped, bad = total + ran, skipped + left, bad + (not ok)
            print(f"{'bien ' if ok else 'FALLA'} {ran:3} {seconds:5.1f} s  {ids[0].rpartition('.')[0]}", flush=True)
            if not ok:
                print(text, flush=True)
    wanted = sum(map(len, parts))
    print(f"\n{total} de {wanted} pruebas en {time.monotonic() - start:.0f} s, {skipped} saltadas, {bad} grupos con fallos")
    return int(bool(bad or not total or total != wanted or skipped and os.environ.get("CI")))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
