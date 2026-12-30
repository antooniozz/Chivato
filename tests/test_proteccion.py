"""El freno en Git y la revisión semanal. Con proyectos, claves y configuración de Git temporales."""

import gc
import os
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import freno, historial, vigilar
from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import Area, Finding, Result
from chivato.store import Store
from tests.casos import github

GITHUB = github("aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1")
OTHER = github("zY3xW5vU7tS9rQ1pN3mL5kJ7hG9fE1")


class Temp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()


@unittest.skipUnless(historial.find_git() and freno.supported(), "hace falta un Git reciente")
class Brake(Temp):
    def setUp(self):
        super().setUp()
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env |= {"GIT_CONFIG_GLOBAL": str(self.root / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        (self.root / "gitconfig").write_text("[user]\n\tname = Ana\n\temail = ana@example.com\n")
        freno.install()
        self.repo = self.root / "mi web"
        self.repo.mkdir()
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, encoding="utf-8")

    def put(self, name, text):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, "utf-8")
        self.git("add", "-f", name)

    def commit(self, *args):
        return self.git("commit", "-qm", "x", *args)

    def test_key_is_stopped_and_never_shown(self):
        self.put("bien.py", "print('hola')\n")
        self.assertEqual(0, self.commit().returncode)
        self.put("src/año.py", f'a = 1\ntoken = "{GITHUB}"\n')
        done = self.commit()
        self.assertEqual(1, done.returncode)
        self.assertIn("src/año.py, línea 2", done.stderr)
        self.assertNotIn(GITHUB[4:12], done.stderr + done.stdout)
        self.assertEqual("1", self.git("rev-list", "--count", "HEAD").stdout.strip())

    def test_first_commit_and_skip_once(self):
        self.put("a.py", f'token = "{GITHUB}"\n')
        self.assertEqual(1, self.commit().returncode)
        self.assertEqual(0, self.commit("--no-verify").returncode)
        self.put("a.py", f'token = "{GITHUB}"\nb = 2\n')  # la que ya estaba no vuelve a molestar
        self.assertEqual(0, self.commit().returncode)
        self.put("a.py", f'token = "{GITHUB}"\nb = "{OTHER}"\n')
        self.assertIn("línea 2", self.commit().stderr)

    def test_allowed_line(self):
        self.put("a.py", f'token = "{GITHUB}"  # chivato: permitir\n')
        self.assertEqual(0, self.commit().returncode)

    def test_only_what_is_being_saved(self):
        self.put("a.py", "x = 1\n")
        (self.repo / "a.py").write_text(f'token = "{GITHUB}"\n')  # cambiado después de prepararlo
        self.assertEqual(0, self.commit().returncode)
        self.assertEqual(1, self.commit("-a").returncode)  # así sí entra
        self.assertEqual(1, self.commit("a.py").returncode)

    def test_huge_file_does_not_hide_the_rest(self):
        self.put("a.txt", "x" * (historial.MAX_BLOB + 1))
        self.put("b.py", f'token = "{GITHUB}"\n')
        self.put("imagen.png", GITHUB)
        found = self.commit().stderr
        self.assertIn("b.py", found)
        self.assertNotIn("a.txt", found)
        self.assertNotIn("imagen", found)

    def test_certificate_and_deletion(self):
        self.put("cert.pfx", "x")
        self.assertIn("cert.pfx", self.commit().stderr)
        self.assertEqual(0, self.commit("--no-verify").returncode)
        self.git("rm", "-q", "cert.pfx")
        self.assertEqual(0, self.commit().returncode)

    def test_project_hooks_still_run(self):
        hook = self.repo / ".git/hooks/pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho corre >> corrido\n", newline="\n")
        hook.chmod(0o755)
        self.put("a.py", "x = 1\n")
        self.assertEqual(0, self.commit().returncode)
        self.assertTrue((self.repo / "corrido").exists())

    def test_failure_does_not_stop_work(self):
        self.put("a.py", f'token = "{GITHUB}"\n')
        with mock.patch.object(freno, "SCRIPT", self.root / "ya no está.py"):
            freno.install()  # Chivato borrado del PC
        self.assertEqual(0, self.commit().returncode)
        with mock.patch.object(freno, "staged", side_effect=ValueError(GITHUB)), mock.patch("sys.stderr") as err:
            self.assertEqual(0, freno.main())
        self.assertNotIn(GITHUB, str(err.mock_calls))

    def test_on_and_off(self):
        self.assertTrue(freno.active())
        freno.install()  # dos veces no lo duplica
        self.assertEqual(1, (self.root / "gitconfig").read_text("utf-8").count("event"))
        freno.remove()
        self.assertFalse(freno.active())
        self.assertIn("Ana", (self.root / "gitconfig").read_text("utf-8"))
        self.put("a.py", f'token = "{GITHUB}"\n')
        self.assertEqual(0, self.commit().returncode)


def finding(name, severity=URGENTE):
    return Finding(rf"C:\Ana\{name}", "github", "token", severity, "home", 1, [1])


class Watch(Temp):
    AREAS = [Area("home", "", "", ["x"]), Area("drive", "", "", ["y"]), Area("wsl", "", "", [r"\\wsl.localhost\Ubuntu\home"])]

    def setUp(self):
        super().setUp()
        store = Store(self.root)
        store.data["selected"] = ["home", "wsl"]
        store.record(Result(findings=[finding("vieja.txt")], areas=["home"]), datetime.now() - timedelta(days=7))

    def review(self, *found, **options):
        scan = lambda places: Result(findings=[finding("vieja.txt"), *found], areas=[a.key for a in places])
        with mock.patch.object(vigilar, "_running", lambda: set()):
            return vigilar.review(self.root, list(self.AREAS), scan, **{"patience": 0, **options})

    def test_only_tells_what_is_new(self):
        self.assertEqual([], self.review())
        self.assertEqual([], self.review(finding("normal.txt", EN_SU_SITIO)))
        new = self.review(finding("normal.txt", EN_SU_SITIO), finding("nueva.txt"))
        self.assertEqual(["nueva.txt"], [f.path[-9:] for f in new])
        self.assertEqual([], self.review(finding("normal.txt", EN_SU_SITIO), finding("nueva.txt")))
        self.assertEqual(3, len(Store(self.root).findings()))

    def test_same_places(self):
        keys = lambda running: [a.key for a in vigilar.chosen(Store(self.root), [Area(a.key, "", "", list(a.paths)) for a in self.AREAS], running)]
        self.assertEqual(["home"], keys(lambda: set()))  # Ubuntu apagado no se enciende
        self.assertEqual(["home", "wsl"], keys(lambda: {"ubuntu"}))

    @unittest.skipUnless(sys.platform == "win32", "solo Windows")
    def test_waits_for_the_window(self):
        turn = vigilar.Turn(self.root)
        self.assertTrue(turn.take())
        before = Store(self.root).last["when"]
        self.assertEqual([], self.review(finding("nueva.txt")))
        self.assertEqual(before, Store(self.root).last["when"])
        turn.close()
        self.assertEqual(1, len(self.review(finding("nueva.txt"))))

    def test_manual_scan_wins(self):
        def scan(places):
            Store(self.root).record(Result(findings=[finding("a mano.txt")], areas=["home"]))
            return Result(findings=[finding("nueva.txt")], areas=["home"])
        self.assertEqual([], vigilar.review(self.root, self.AREAS[:1], scan, 0))
        self.assertEqual(["a mano.txt"], [f.path[-10:] for f in Store(self.root).findings()])

    def test_never_used(self):
        self.assertEqual([], vigilar.review(self.root / "otra", self.AREAS[:1], None, 0))

    def test_notice(self):
        try:
            notice = vigilar.Notice([finding("a.txt"), finding("b.txt", REVISAR)])
        except tk.TclError as e:
            self.skipTest(f"sin pantalla: {e}")
        notice.update()
        self.assertEqual("He encontrado 2 avisos nuevos", notice.text)
        notice._open()
        self.assertTrue(notice.open_app)
        notice.theme = None
        del notice
        gc.collect()

    @unittest.skipUnless(sys.platform == "win32", "solo Windows")
    def test_task_is_valid(self):
        name = f"Chivato prueba {os.getpid()}"  # otro nombre: no toca la tarea de verdad
        try:
            vigilar.install(name)
        except subprocess.SubprocessError:
            self.skipTest("Windows no deja crear tareas aquí")
        try:
            self.assertTrue(vigilar.active(name))
            with mock.patch.object(vigilar, "SCRIPT", self.root / "bin/vigilar.pyw"):
                self.assertFalse(vigilar.active(name))  # la activó otra copia de Chivato
        finally:
            vigilar.remove(name)
        self.assertFalse(vigilar.active(name))


if __name__ == "__main__":
    unittest.main()
