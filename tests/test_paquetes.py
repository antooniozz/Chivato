"""Paquetes y extensiones maliciosos. Listas y proyectos inventados, sin internet."""

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import arreglar, paquetes
from chivato.fuentes import has_value
from chivato.scanner import Area, Scanner

ALL = [{"type": "SEMVER", "events": [{"introduced": "0"}]}]


def record(origin, name, versions=(), ranges=(), **extra):
    return {"id": "MAL-2026-" + str(abs(hash(name)) % 9999), **extra,
            "affected": [{"package": {"ecosystem": origin, "name": name}, "versions": list(versions), "ranges": list(ranges)}]}


NPM = [record("npm", "robaclaves", ranges=ALL), record("npm", "@ana/colores", ["2.0.1"]),
       record("npm", "retirado", ranges=ALL, withdrawn="2026-01-01T00:00:00Z"),
       record("npm", "tramo", ranges=[{"type": "SEMVER", "events": [{"introduced": "1.2.0"}, {"fixed": "1.3.0"}]}])]
PYPI = [record("PyPI", "Roba_Datos", ["1.0"], ALL), record("PyPI", "pedidos", ["9.9"])]


def fake_fetch(url, file, tell=None):
    if url in paquetes.ZIPS.values():
        with zipfile.ZipFile(file, "w") as z:
            for i, r in enumerate(NPM if "npm" in url else PYPI):
                z.writestr(f"MAL-{i}.json", json.dumps(r))
            z.writestr("GHSA-1.json", json.dumps(record("npm", "solo-fallo", ranges=ALL)))
    elif url == paquetes.REMOVED:
        file.write_text("| Extension Identifier | Removal Date | Type |\n|---|---|---|\n| Falsa.tema | 1/1/2026 | Malware |\n"
                        "| Otra.vieja | 1/1/2026 | Spam |\n| Mixta.ext | 1/1/2026 | Spam / Malware |\n", "utf-8")
    else:
        file.write_text(json.dumps({"malicious": ["Mala.ext", "autormalo"] if url == paquetes.MICROSOFT else ["mala.abierta"]}), "utf-8")


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.memory = Path(cls.tmp.name, "memoria")
        paquetes.build(cls.memory, fetch=fake_fetch)
        cls.list = str(cls.memory / paquetes.FILE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, name, text=""):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text if isinstance(text, str) else json.dumps(text), "utf-8")
        return str(p)

    def names(self, *packages):
        return [name for _, name, *_ in paquetes.bad_ones(set(packages), self.list)]

    def scan(self, processes=0, bad_list=None):
        return Scanner(processes=processes, bad_list=bad_list or self.list).run([Area("pc", "pc", "", [str(self.root)])])

    def test_what_matches(self):
        self.assertEqual(["robaclaves"], self.names(("npm", "robaclaves", "0.0.7")))
        self.assertEqual(["@ana/colores"], self.names(("npm", "@ana/colores", "2.0.1")))
        self.assertEqual(["roba.datos"], self.names(("PyPI", "roba.datos", "3")))
        self.assertEqual(["tramo"], self.names(("npm", "tramo", "1.2.9")))
        self.assertEqual(["Mala.Ext"], self.names(("vscode", "Mala.Ext", "1")))
        self.assertEqual(["autormalo.lo-que-sea"], self.names(("vscode", "autormalo.lo-que-sea", "1")))
        self.assertEqual(["falsa.tema"], self.names(("vscode", "falsa.tema", "1")))
        self.assertEqual(["mixta.ext"], self.names(("vscode", "mixta.ext", "1")))

    def test_what_does_not_match(self):
        for package in (("npm", "@ana/colores", "2.0.0"), ("npm", "@ana/colores", ""), ("npm", "retirado", "1.0.0"),
                        ("npm", "tramo", "1.3.0"), ("npm", "tramo", "1.1.9"), ("npm", "solo-fallo", "1.0.0"),
                        ("npm", "roba-datos", "1.0"), ("PyPI", "pedidos", "2.0"), ("vscode", "otra.vieja", "1"),
                        ("vscode", "mala.abierta", "1"), ("openvsx", "mala.ext", "1")):
            self.assertEqual([], self.names(package), package)

    def test_version_order(self):
        order = ["1.0.0-alpha.2", "1.0.0-alpha.10", "1.0.0-beta", "1.0.0", "1.0.10", "1.2", "10.0"]
        self.assertEqual(order, sorted(order[::-1], key=paquetes._key))
        self.assertEqual(paquetes._key("1.0"), paquetes._key("v1.0.0+build"))

    def test_every_lock_format(self):
        v3 = {"packages": {"": {"name": "web"}, "node_modules/a": {"version": "1.0.0"}, "node_modules/a/node_modules/@b/c": {"version": "2.0.0"},
                           "node_modules/local": {"link": True}, "packages/mio": {"version": "1.0.0"}}}
        v1 = {"dependencies": {"a": {"version": "1.0.0", "dependencies": {"@b/c": {"version": "2.0.0"}}}}}
        same = {
            "package-lock.json": json.dumps(v3), "npm-shrinkwrap.json": json.dumps(v1),
            "yarn.lock": '# yarn\n\na@^1.0.0, a@^1:\n  version "1.0.0"\n\n"@b/c@npm:^2":\n  version: 2.0.0\n',
            "pnpm-lock.yaml": "packages:\n\n  a@1.0.0:\n    resolution: {}\n\n  '@b/c@2.0.0(a@1.0.0)':\n    resolution: {}\n",
            "bun.lock": '{\n  "packages": {\n    "a": ["a@1.0.0", "", {}, "x"],\n    "@b/c": ["@b/c@2.0.0", "", {}, "x"],\n  }\n}',
        }
        for name, text in same.items():
            self.assertEqual({("npm", "a", "1.0.0"), ("npm", "@b/c", "2.0.0")}, paquetes.read_lock(self.put(name, text)), name)
        python = {
            "requirements-dev.txt": "# nota\n-r otro.txt\na==1.0 ; python_version > '3'\nB_c[extra]==2.0\n",
            "uv.lock": '[[package]]\nname = "a"\nversion = "1.0"\n\n[[package]]\nname = "B_c"\nversion = "2.0"\n',
            "Pipfile.lock": '{"default": {"a": {"version": "==1.0"}}, "develop": {"B_c": {"version": "==2.0"}}}',
        }
        for name, text in python.items():
            self.assertEqual({("PyPI", "a", "1.0"), ("PyPI", "B_c", "2.0")}, paquetes.read_lock(self.put(name, text)), name)

    def test_scan_finds_them(self):
        self.put("web/package-lock.json", {"packages": {"node_modules/robaclaves": {"version": "1.0.0"}, "node_modules/bueno": {"version": "1.0.0"}}})
        self.put("web/node_modules/robaclaves/package.json", {"name": "robaclaves", "version": "1.0.0"})
        self.put("web/node_modules/@ana/colores/package.json", {"name": "@ana/colores", "version": "2.0.1"})
        self.put("api/.venv/Lib/site-packages/roba_datos-1.0.dist-info/METADATA")
        self.put(".venvs/uno/Lib/site-packages/pedidos-2.0.dist-info/METADATA")
        self.put(".vscode/extensions/extensions.json", [{"identifier": {"id": "mala.ext"}, "version": "1.0.0"}])
        self.put(".cursor/extensions/mala.abierta-1.2.3/package.json", "{}")
        for processes in (0, 1):
            r = self.scan(processes)
            found = {(f.rule, Path(f.path).relative_to(self.root).as_posix()): f for f in r.findings}
            self.assertEqual({("bad_package", "web/package-lock.json"), ("bad_package", "web/node_modules"),
                              ("bad_package", "api/.venv/Lib/site-packages"), ("bad_extension", ".vscode/extensions"),
                              ("bad_extension", ".cursor/extensions")}, set(found))
            self.assertEqual(8, r.packages)
        f = found["bad_package", "web/node_modules"]
        self.assertEqual((2, {"robaclaves 1.0.0", "@ana/colores 2.0.1"}), (f.count, set(f.names)))
        self.assertTrue(f.refs[0].startswith("MAL-"))
        self.assertEqual([], arreglar.fixes(f))
        self.assertFalse(has_value(f))

    def test_broken_files_do_no_harm(self):
        for name, text in (("a/package-lock.json", "{mal"), ("b/package-lock.json", "[]"), ("c/uv.lock", "x = ["), ("d/yarn.lock", ":\n@:\n"),
                           ("e/package-lock.json", '{"packages": {"node_modules/x": null}}')):
            self.put(name, text)
        self.assertEqual([], self.scan().findings)

    def test_without_list(self):
        self.put("web/node_modules/robaclaves/package.json", {"name": "robaclaves", "version": "1.0.0"})
        r = self.scan(bad_list=str(self.root / "no-existe.db"))
        self.assertEqual((True, 0, []), (r.no_list, r.packages, r.findings))
        self.assertIsNone(paquetes.info(self.root))

    def test_failed_download_keeps_the_old_list(self):
        def broken(url, file, tell=None):
            file.write_text("{}")
            raise OSError
        before = Path(self.list).read_bytes()
        with self.assertRaises(OSError):
            paquetes.build(self.memory, fetch=broken)
        self.assertEqual(before, Path(self.list).read_bytes())
        self.assertEqual([paquetes.FILE], [p.name for p in self.memory.iterdir()])
        self.assertGreater(paquetes.info(self.memory)[1], 5)


if __name__ == "__main__":
    unittest.main()
