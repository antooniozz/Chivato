"""Claves repetidas, nota, plan de emergencia y clave cebo. Todo inventado y en carpetas temporales."""

import hashlib
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import cebo, emergencia, filtraciones, ia, nota, repetidas
from chivato.report import export, write_report
from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import Area, Finding, Result, Scanner
from chivato.store import Store
from tests.casos import github

# Partidas para que nadie las confunda con claves reales.
ONE, TWO = github("Zk4mWq8LrT2vNx6PbY9sHd3FgJ7cQa"), github("Bv7nXc3MzQ9wLk5TjR2yHf8GdS4pUa")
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


class Leaks(Temp):
    def service(self, leaked, times=57):
        """Imita a Have I Been Pwned y apunta lo que le llega."""
        self.asked = []
        tail = hashlib.sha1(leaked.encode()).hexdigest().upper()

        def get(url, headers, limit, data=None):
            self.asked.append(url)
            if data:
                self.sent = json.loads(data)["hashes"]
                return 200, json.dumps({"secrets": [{"hash": h, "count": 3, "location": {"u": self.link}} for h in self.sent[:1]]}).encode()
            lines = ["0" * 35 + ":0", "A" * 35 + ":9"] + ([f"{tail[5:]}:{times}"] if url.endswith(tail[:5]) else [])
            return 200, "\r\n".join(lines).encode()
        return get

    def test_password_never_leaves(self):
        get = self.service("Perro-Azul-77")
        self.assertEqual(57, filtraciones.password("Perro-Azul-77", get))
        self.assertEqual(0, filtraciones.password("otra distinta", get))
        for url in self.asked:
            self.assertRegex(url, r"^https://api\.pwnedpasswords\.com/range/[0-9A-F]{5}$")

    def test_padding_is_not_a_match(self):
        self.assertEqual(0, filtraciones.password("x1", self.service("x1", 0)))

    def test_a_bad_answer_is_never_good_news(self):
        def broken(*a):
            raise OSError
        for get in (broken, lambda *a: (429, b""), lambda *a: (503, b""), lambda *a: (200, b"<html>hola</html>"), lambda *a: (200, b"")):
            with self.assertRaises(filtraciones.Failed):
                filtraciones.password("x", get)
            with self.assertRaises(filtraciones.Failed):
                filtraciones.email("ana@ejemplo.com", get)

    def test_email(self):
        asked = []
        one = {"breach": "Vieja", "xposed_date": "2015", "xposed_data": "Email addresses;Passwords;", "password_risk": "plaintext"}
        two = {"breach": "Nueva", "xposed_date": "2026", "xposed_data": "Email addresses;Names;Cosas raras", "password_risk": "unknown"}
        answers = [{"ExposedBreaches": {"breaches_details": [two, one]}}, {"ExposedBreaches": None}]
        get = lambda url, headers, limit, data=None: asked.append(url) or (200, json.dumps(answers.pop(0)).encode())
        first, second = filtraciones.email("ana+a&b=c@ejemplo.com", get)
        self.assertEqual(("Vieja", True, True), (first.name, first.password, first.readable))
        self.assertEqual(["nombre"], second.data)
        self.assertEqual([], filtraciones.email("ana@ejemplo.com", get))
        self.assertTrue(asked[0].endswith("?email=ana%2Ba%26b%3Dc%40ejemplo.com"))
        self.assertTrue(filtraciones.is_email("ana@ejemplo.com"))
        for bad in ("ana", "ana@", "@x.com", "a b@x.com", "a@x", "a@x.com/otro", "a@x.com?b=1"):
            self.assertFalse(filtraciones.is_email(bad), bad)

    def test_checks_the_passwords_found(self):
        self.write("web.ini", 'db_password = "Perro-Azul-7719"\n')
        self.write("otra.ini", 'db_password = "Gato-Verde-4418"\n')
        self.write("token.txt", f"token {ONE}")
        self.scan()
        gone = Finding(str(self.files / "no_existe.ini"), "generic", "password", REVISAR, "home")
        self.link = "https://github.com/ana/tienda/blob/x/a.txt"
        done = filtraciones.mine([gone, *self.store.findings()], self.service("Perro-Azul-7719"))
        self.assertEqual((2, 1, 0, []), (done.passwords, done.keys, done.left, done.failed))
        self.assertEqual([("Perro-Azul-7719", 57, ""), (ONE, 3, self.link)], [x[1:] for x in done.found])
        self.assertEqual(1, len(self.sent))  # las contraseñas de persona no van a GitGuardian
        self.assertNotIn(ONE, repr((self.asked, self.sent)))
        self.link = "https://otro.example/robo"  # solo se enlaza a GitHub
        self.assertEqual("", filtraciones.mine(self.store.findings(), self.service("nada")).found[0][3])

    def test_one_service_down_does_not_hide_the_other(self):
        self.write("web.ini", 'db_password = "Perro-Azul-7719"\n')
        self.write("token.txt", f"token {ONE}")
        self.scan()
        good = self.service("Perro-Azul-7719")
        done = filtraciones.mine(self.store.findings(), lambda url, h, n, data=None: (429, b"") if data else good(url, h, n))
        self.assertEqual((1, 0, 1, 1), (done.passwords, done.keys, len(done.found), len(done.failed)))

    def test_only_unguessable_keys_travel(self):
        of = lambda rule: Finding("x", rule, "token", REVISAR, "home")
        for rule, value, ok in (("github", ONE, True), ("generic", "a81f" * 2 + "9c3e7b20d4f65e1c8a07b9d2", True), ("generic", "MiPerroSeLlamaToby2019casa", False),
                                ("generic", "Toby-12-03-2019-casanueva", False), ("generic", "corta123", False), ("seed", ONE, False), ("docker", ONE, False)):
            self.assertEqual(ok, filtraciones.is_key(of(rule), value), value)


class SecondOpinion(Temp):
    def answer(self, opinions, **more):
        return json.dumps({"is_error": False, "result": "", "structured_output": {"resumen": "Empieza por el 1.", "avisos": opinions}, **more}).encode()

    def test_no_key_reaches_claude(self):
        secret = "Perro-Azul-7719"
        self.write("web.ini", f'db_password = "{secret}"\n')
        self.write(f"nota-{ONE}.txt", f"token {ONE}")
        self.write("dos.txt", f"token {TWO}")
        self.scan()
        findings = self.store.united()
        findings[0].note = f"nota con {TWO} dentro"
        text = ia.message(findings)
        for value in (secret, ONE, TWO):
            self.assertNotIn(value, text)
            self.assertNotIn(value[6:14], text)
        self.assertIn("[clave oculta]", text)
        self.assertNotIn(f"\\{Path.home().name}\\", text)
        self.assertIn("No las pidas", ia.ORDERS)

    def test_what_looks_like_a_key_is_hidden_even_if_it_is_no_alert(self):
        wrong, filler = ONE[:-1] + ("a" if ONE[-1] != "a" else "b"), "sk-" + "proj-" + "abcdefghijklmnopqrstuvwxyz1234567890"
        self.write(f"copia {wrong}.txt", f"token {TWO}")
        self.scan()
        findings = self.store.united()
        findings[0].note = f"junto a {filler}"
        text = ia.message(findings)
        self.assertEqual(1, len(findings))
        for value in (wrong, filler, TWO):
            self.assertNotIn(value[8:20], text)

    def test_claude_gets_no_tools_nor_stray_keys(self):
        args = ia.command("claude")
        self.assertEqual("", args[args.index("--tools") + 1])
        for flag in ("--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, args)
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": "http://otro"}):
            self.assertFalse([k for k in ia._clean_environment() if k.startswith("ANTHROPIC")])

    def test_shape_says_little(self):
        self.assertIn("al azar", ia.shape(ONE))
        self.assertIn("ejemplo", ia.shape("your_password_here"))
        self.assertEqual(ia.shape("Perro-Azul-7719"), ia.shape("Gato-Verde-44180"[:15]))

    def test_opinions_are_kept_until_the_alert_changes(self):
        self.write("a.txt", f"token {ONE}")
        self.scan()
        findings = self.store.united()
        one = {"numero": 1, "opinion": "arreglar", "motivo": "Es real.", "solucion": "Anúlala."}
        raw = self.answer([one, {**one, "numero": 9}, {**one, "opinion": "otra"}])  # números y opiniones que no existen se ignoran
        with mock.patch.object(ia, "program", lambda: "claude"):
            said = ia.ask(findings, threading.Event(), lambda *a: raw)
        self.store.add_opinions(said.summary, said.opinions, findings)
        store = Store(self.store.folder)
        f = store.findings()[0]
        self.assertEqual("arreglar", store.opinion(f)["opinion"])
        f.count += 1
        self.assertIsNone(store.opinion(f))
        (self.files / "a.txt").unlink()
        self.scan()
        self.assertEqual({}, self.store.data["ai"]["opinions"])

    def test_failures_are_explained(self):
        for raw, word in ((b"", "actualizarlo"), (b"[]", "actualizarlo"), (self.answer([], is_error=True, result="Please run /login"), "sesión"),
                          (self.answer([], is_error=True, result="usage limit reached"), "límite"), (self.answer([]), "ningún"),
                          (json.dumps({"is_error": False, "result": "hola"}).encode(), "entiendo")):
            with self.assertRaisesRegex(ia.Failed, word):
                ia.read(raw, [])

    def test_state(self):
        done = lambda out: mock.patch.object(ia.subprocess, "run", lambda *a, **k: mock.Mock(stdout=out))
        with mock.patch.object(ia, "program", lambda: None):
            self.assertEqual(ia.MISSING, ia.state())
        with mock.patch.object(ia, "program", lambda: "claude"):
            for out, state in ((b'{"loggedIn": true}', ia.READY), (b'{"loggedIn": false}', ia.CLOSED), (b"error", ia.CLOSED)):
                with done(out):
                    self.assertEqual(state, ia.state())

    def test_stops_a_slow_answer(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaisesRegex(ia.Failed, "parado"):
            ia._run([sys.executable, "-c", "import time; time.sleep(60)"], "x", cancel)
        self.assertEqual(set(), ia._jobs)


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
