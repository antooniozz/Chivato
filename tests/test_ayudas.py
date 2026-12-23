"""Claves repetidas, nota, plan de emergencia y clave cebo. Todo inventado y en carpetas temporales."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import cebo, emergencia, nota, repetidas
from chivato.report import export, write_report
from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import Area, Finding, Result, Scanner
from chivato.store import Store, counts

# Partidas para que nadie las confunda con claves reales.
ONE, TWO = "ghp_" + "Zk4mWq8LrT2vNx6PbY9sHd3FgJ7cQa5eRu1K", "ghp_" + "Bv7nXc3MzQ9wLk5TjR2yHf8GdS4pUa6eWi1N"
PAIR = ("AKIA" + "Q3EGRT7XWZPL5MNB", "h8Jk2Lm9Qw4Er7Ty1Ui5Op3As6Df0Gh" + "8Zx2Cv4Bn")


class Temp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.files = self.home / "archivos"
        self.files.mkdir()
        self.store = Store(self.home / "memoria")

    def write(self, name, text):
        (self.files / name).write_text(text, "utf-8")

    def scan(self, processes=0):
        result = Scanner(processes=processes).run([Area("home", "", "", [str(self.files)])])
        self.store.record(result)
        return result


class Repeated(Temp):
    def test_same_key_is_one_alert(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"otra vez {ONE}")
        self.write("c.txt", f"distinta {TWO}")
        self.scan()
        self.assertEqual(3, len(self.store.findings()))
        united = Store(self.store.folder).united()  # también después de cerrar y abrir
        self.assertEqual([1, 0], sorted((len(f.also) for f in united), reverse=True))

    def test_partial_match_is_related_but_apart(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"token {ONE}\ntoken {TWO}")
        self.scan()
        a, b = self.store.united()
        self.assertEqual((), a.also)
        self.assertEqual([b.path], [f.path for f in repetidas.related(a, self.store.findings())])

    def test_every_process_uses_the_same_seal(self):
        for i in range(40):  # carpetas distintas, para que las reparta entre procesos
            (self.files / str(i)).mkdir()
            self.write(f"{i}/a.txt", f"token {ONE}")
        self.scan(processes=2)
        self.assertEqual([39], [len(f.also) for f in self.store.united()])

    def test_memory_has_no_key_and_no_seal(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"token {ONE}")
        result = self.scan()
        text = self.store.file.read_text("utf-8")
        self.assertNotIn(ONE[:12], text)
        for f in result.findings:
            self.assertTrue(f.marks)
            for m in f.marks:
                self.assertNotIn(str(m), text)

    def test_unscanned_places_keep_their_group(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"token {ONE}")
        self.scan()
        self.store.record(Result(areas=["otra"], findings=[]))
        self.assertEqual([1], [len(f.also) for f in self.store.united()])

    def test_ignoring_covers_every_copy_and_solving_only_one(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"token {ONE}")
        self.scan()
        self.store.solve(self.store.united()[0])
        self.assertEqual(1, len(self.store.findings()))
        self.scan()
        self.store.ignore(self.store.united()[0])
        self.assertEqual([], self.store.findings())

    def test_report_and_json_list_the_copies(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"token {ONE}")
        self.scan()
        data = export(self.store)
        self.assertEqual(1, len(data["avisos"]))
        self.assertIn("b.txt", data["avisos"][0]["misma_clave_en"][0])
        html = write_report(self.store).read_text("utf-8")
        self.assertIn("b.txt", html)
        self.assertNotIn(ONE[:12], html)


class Note(Temp):
    def test_scale(self):
        c = lambda u, r: {URGENTE: u, REVISAR: r, EN_SU_SITIO: 9}
        self.assertEqual(100, nota.score(c(0, 0)))
        self.assertGreater(nota.score(c(0, 5)), nota.score(c(5, 0)))
        self.assertGreater(nota.score(c(25, 40)), nota.score(c(30, 40)))  # se mueve aunque haya muchos
        self.assertGreaterEqual(nota.score(c(9999, 9999)), 0)

    def test_history_grows_and_shows_repairs_at_once(self):
        self.write("a.txt", f"token {ONE}")
        self.write("b.txt", f"token {TWO}")
        self.scan()
        self.assertEqual(1, len(self.store.points()))
        self.store.solve(self.store.findings()[0])
        points = self.store.points()
        self.assertEqual(2, len(points))
        self.assertGreater(nota.change(points), 0)
        (self.files / "a.txt").unlink()
        self.scan()
        self.assertEqual(2, len(self.store.points()))

    def test_new_filters_are_not_an_improvement(self):
        self.write("a.txt", f"token {ONE}")
        self.scan()
        self.store.data["rules"] = "vieja"
        (self.files / "a.txt").unlink()
        self.scan()
        self.assertEqual(0, nota.change(self.store.points()))

    def test_old_memory_starts_with_its_last_search(self):
        self.write("a.txt", f"token {ONE}")
        self.scan()
        old = json.loads(self.store.file.read_text("utf-8"))
        for key in ("history", "same", "bait", "emergency"):
            del old[key]
        self.store.file.write_text(json.dumps(old), "utf-8")
        again = Store(self.store.folder)
        self.assertFalse(again.recovered)
        self.assertEqual(1, len(again.points()))


class Emergency(unittest.TestCase):
    def test_plan_includes_the_services_found(self):
        found = [Finding("a", "github", "token", URGENTE, "home"), Finding("b", "stripe", "token", EN_SU_SITIO, "home"),
                 Finding("c", "github", "token", REVISAR, "home"), Finding("d", "generic", "password", URGENTE, "home")]
        keys = [s.key for s in emergencia.steps(found)]
        self.assertEqual(["net", "mail", "bank", "key:GitHub", "key:Stripe", "sessions"], keys[:6])
        self.assertEqual(len(keys), len(set(keys)))

    def test_links_are_safe(self):
        for step in emergencia.steps([]):
            for _, url in step.links:
                self.assertRegex(url, r"^(https|windowsdefender)://")


class Bait(Temp):
    TEXT = f"[default]\naws_access_key_id = {PAIR[0]}\naws_secret_access_key = {PAIR[1]}\noutput = json\nregion = us-east-2"

    def test_reads_only_a_full_pair(self):
        self.assertEqual(PAIR, cebo.parse(self.TEXT))
        self.assertIsNone(cebo.parse(PAIR[0]))
        self.assertIsNone(cebo.parse("hola"))
        self.assertIsNone(cebo.parse(self.TEXT + "\n" + "AKIA" + "B" * 16))

    def test_never_overwrites(self):
        path = self.files / "claves.txt"
        path.write_text("mío", "utf-8")
        with self.assertRaises(cebo.CannotPlace):
            cebo.place(PAIR, path)
        self.assertEqual("mío", path.read_text("utf-8"))

    def test_bait_is_not_reported_but_a_copy_is(self):
        bait = cebo.place(PAIR, self.files / "sub" / "credentials.bak")
        self.scan()
        self.assertTrue(self.store.findings())  # sin saber que es un cebo, lo delata
        self.store.data["bait"] = bait
        self.scan()
        self.assertEqual([], self.store.findings())
        self.assertEqual(100, self.store.points()[-1]["note"])
        self.assertNotIn(PAIR[0], self.store.file.read_text("utf-8"))
        self.write("copia.txt", self.TEXT)
        self.scan()
        self.assertTrue(all("copia" in f.path for f in self.store.findings()) and self.store.findings())

    def test_removes_only_what_it_made(self):
        path = self.files / "credentials.bak"
        bait = cebo.place(PAIR, path)
        path.write_text("otra cosa que he escrito yo", "utf-8")
        self.assertEqual("changed", cebo.state(bait))
        self.assertFalse(cebo.remove(bait))
        self.assertTrue(path.exists())
        path.unlink()
        self.assertEqual("missing", cebo.state(bait))
        bait = cebo.place(PAIR, path)
        self.assertTrue(cebo.remove(bait))
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
