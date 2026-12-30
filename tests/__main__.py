"""Pasa todas las pruebas a la vez, en varios procesos:  python -m tests

Es lo mismo que ejecuta GitHub. Encuentra solo los archivos `test_*.py` nuevos y comprueba al final que no se ha quedado ninguna
prueba sin pasar. En GitHub, además, una prueba saltada cuenta como fallo: allí tienen que poder pasar todas.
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
MOST = 6  # pruebas de ventana en cada proceso: abrir una ventana es lo más lento
LIMIT = 300  # segundos por grupo: si algo se cuelga, se sabe qué ha sido


def every(suite) -> list[unittest.TestCase]:
    """Las pruebas sueltas de un grupo."""
    return [t for one in suite for t in every(one)] if isinstance(suite, unittest.TestSuite) else [suite]


def groups() -> list[list[str]]:
    """Las pruebas repartidas por clases. Las de la ventana, en trozos, y los primeros los que más tardan."""
    names = [f"tests.{f.stem}" for f in sorted(Path(__file__).parent.glob("test_*.py"))]
    classes = defaultdict(list)
    for test in every(unittest.defaultTestLoader.loadTestsFromNames(names)):
        classes[test.id().rpartition(".")[0]].append(test.id())
    parts = [ids[i::n] for ids in classes.values() for n in [-(-len(ids) // MOST) if "ventana" in ids[0] else 1] for i in range(n)]
    return sorted(parts, key=lambda ids: "ventana" not in ids[0])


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


def main() -> int:
    """Devuelve 1 si algo falla, para que GitHub pare ahí."""
    start, parts, bad, total, skipped = time.monotonic(), groups(), 0, 0, 0
    with ThreadPoolExecutor(max(2, min(8, os.cpu_count() or 2))) as pool:
        for ids, (ok, ran, left, seconds, text) in zip(parts, pool.map(run, parts)):
            total, skipped, bad = total + ran, skipped + left, bad + (not ok)
            print(f"{'bien ' if ok else 'FALLA'} {ran:3} {seconds:5.1f} s  {ids[0].rpartition('.')[0]}", flush=True)
            if not ok:
                print(text, flush=True)
    wanted = sum(map(len, parts))
    print(f"\n{total} de {wanted} pruebas en {time.monotonic() - start:.0f} s, {skipped} saltadas, {bad} grupos con fallos")
    return int(bool(bad or total != wanted or skipped and os.environ.get("CI")))


if __name__ == "__main__":
    sys.exit(main())
