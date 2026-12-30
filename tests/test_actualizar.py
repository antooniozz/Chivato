"""Las versiones nuevas: saber si las hay, descargarlas y no fiarse de lo que llegue. Sin conectarse de verdad ni instalar nada."""

import hashlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock

from chivato import actualizar
from chivato.actualizar import Failed, New

DATA = b"MZ instalador inventado" * 1000
GOOD = New("9.0.0", len(DATA), hashlib.sha256(DATA).hexdigest())


class Update(unittest.TestCase):
    def ask(self, tag, status=200, mine="0.9.0", **more):
        sent = []

        def get(url, headers, limit):
            sent.append((url, headers))
            if isinstance(tag, Exception):
                raise tag
            return status, tag if isinstance(tag, bytes) else json.dumps({"tag_name": tag, **more}).encode()
        with mock.patch.object(actualizar, "__version__", mine):
            try:
                return actualizar.newer(get)
            finally:
                self.assertEqual([(actualizar.LATEST, {})], sent)  # no sale ningún dato

    def test_compares_numbers_and_not_letters(self):
        self.assertEqual("0.10.0", self.ask("v0.10.0").number)
        self.assertIsNone(self.ask("v0.9.0"))
        self.assertIsNone(self.ask("v0.8.9"))

    def test_strange_answers(self):
        for answer in ("v1.0", "https://malo.example", None, b"[]", b"nada", OSError()):
            self.assertRaises(Failed, self.ask, answer)
        self.assertRaises(Failed, self.ask, "v9.0.0", 403)

    def test_without_a_seal_only_the_page_is_offered(self):
        file = {"name": actualizar.INSTALLER, "size": 5, "digest": "sha256:" + "a" * 64}
        self.assertEqual(New("9.0.0", 5, "a" * 64), self.ask("v9.0.0", assets=[{"name": "otro"}, file]))
        for bad in ([], None, [1], [{**file, "digest": None}], [{**file, "digest": "md5:1"}], [{**file, "size": "5"}], [{**file, "size": 10 ** 12}]):
            self.assertEqual(New("9.0.0"), self.ask("v9.0.0", assets=bad))

    def test_only_what_was_installed_updates_itself(self):
        self.assertFalse(actualizar.can_install())


class Download(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name)
        patch = mock.patch.object(tempfile, "tempdir", tmp.name)
        patch.start()
        self.addCleanup(patch.stop)

    def get(self, new=GOOD, data=DATA, stop=None):
        asked = []

        def opener(url):
            asked.append(url)
            if isinstance(data, Exception):
                raise data
            return io.BytesIO(data)
        try:
            return actualizar.download(new, stop or threading.Event(), opener=opener)
        finally:
            self.assertEqual(["https://github.com/antooniozz/Chivato/releases/download/v9.0.0/Chivato-instalador.exe"], asked)

    def test_the_original(self):
        path = Path(self.get())
        self.assertEqual(DATA, path.read_bytes())
        (self.temp / "otra").mkdir()
        actualizar.clean()
        self.assertEqual(["otra"], os.listdir(self.temp))  # se limpia lo suyo y nada más

    def test_anything_else_is_deleted(self):
        stopped = threading.Event()
        stopped.set()
        changed = DATA[:-1] + b"X"
        for name, args in {"cambiado": {"data": changed}, "a medias": {"data": DATA[:-9]}, "más largo": {"data": DATA + b"X"}, "sin internet": {"data": OSError()}, "cortado": {"data": IncompleteRead(b"")},
                           "sin huella": {"new": New("9.0.0", len(DATA))}, "cancelado": {"stop": stopped}}.items():
            with self.subTest(name):
                self.assertRaises(Failed, self.get, **args)
                self.assertEqual([], os.listdir(self.temp))

    def test_only_github(self):
        for url in ("https://github.com/x", "https://release-assets.githubusercontent.com/x?y=1"):
            self.assertTrue(actualizar._trusted(url), url)
        for url in ("http://github.com/x", "https://github.com.malo.example/x", "https://malogithubusercontent.com/x", "https://github.com@malo.example/x",
                    "https://github.com:8443/x", "file:///C:/x.exe", ""):
            self.assertFalse(actualizar._trusted(url), url)
            self.assertRaises(OSError, actualizar._OnlyGitHub().redirect_request, None, None, 302, "", {}, url)

    def test_installer_waits_for_this_window(self):
        """El instalador y el programa tienen que hablar de la misma señal y de la misma orden."""
        script = (Path(__file__).resolve().parents[1] / "empaquetado" / "instalador.iss").read_text("utf-8-sig")
        self.assertIn(f"CheckForMutexes('{actualizar.OPEN_MARK}')", script)
        with mock.patch.object(actualizar.subprocess, "Popen") as run:
            actualizar.install(os.path.join(str(self.temp), "a.exe"))
        self.assertIn("/ABRIR=1", run.call_args[0][0])
        self.assertIn("{param:ABRIR|0}", script)


if __name__ == "__main__":
    unittest.main()
