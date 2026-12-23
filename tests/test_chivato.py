"""Todas las claves son inventadas y se montan por trozos para que Chivato no se delate a sí mismo."""

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato.report import write_report
from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import Area, Scanner, scan_text
from chivato.store import Store

RND = "a8Kq2ZrT7mWx4LpV9sBn3YcD6fHj1GtE5uQo"
GITHUB = "gh" + "p_" + RND
AWS = "AK" + "IA" + "Q7ZT4MWX2LPV5SBN"
PASSWORD = "Tr3bol" + "-Verde!92"
PEM = "-----BEGIN OPENSSH " + "PRIVATE KEY-----\n" + RND * 3 + "\n"


def ids(text, path="notas.txt"):
    return {f.rule for f in scan_text(text, path, "t")}


class Detection(unittest.TestCase):
    def test_known_secrets(self):
        cases = {
            "github": GITHUB, "aws": AWS, "google": "AI" + "za" + RND[:35], "slack": "xo" + "xb-" + RND,
            "stripe": "sk_" + "live_" + RND, "ai": "sk-" + "ant-" + RND, "npm": "np" + "m_" + RND,
            "gitlab": "gl" + "pat-" + RND, "private_key": PEM,
            "url_password": "postgres://ana:" + PASSWORD + "@db.empresa.com/x",
        }
        for rule, text in cases.items():
            with self.subTest(rule):
                self.assertIn(rule, ids("valor " + text + "\n"))

    def test_generic_password(self):
        for path, line in (("app.ini", "password = " + PASSWORD), (".env", "DB_PASSWORD=" + PASSWORD),
                           ("a.py", f'password = "{PASSWORD}"'), ("a.json", f'{{"client_secret": "{RND}"}}'),
                           ("nota.txt", "contraseña: " + PASSWORD)):
            with self.subTest(path):
                self.assertEqual({"generic"}, ids(line, path))

    def test_false_positives(self):
        for path, line in (
            ("a.py", "password = get_password()"), ("a.js", "const token = process.env.API_TOKEN"),
            ("a.js", 'passwordLabel: "Contraseña nueva 1"'), (".env", "API_KEY=your_api_key_here_123456"),
            (".env", "DB_PASSWORD=${DB_PASSWORD}"), (".env.example", "DB_PASSWORD=" + PASSWORD),
            ("a.json", '{"max_tokens": 4096000}'), ("a.txt", "AKIA" + "IOSFODNN7EXAMPLE"),
            ("a.yml", "password: changeme"), ("a.yml", "url: https://web.com:8080/a@b"),
            ("a.py", '"password": "La contraseña no es válida"'),
        ):
            with self.subTest(line):
                self.assertEqual(set(), ids(line, path))

    def test_history(self):
        path = r"C:\x\PSReadLine\ConsoleHost_history.txt"
        for cmd in ("tool --password " + PASSWORD, "mysql -u root -p" + PASSWORD, "curl -u ana:" + PASSWORD + " https://x.es",
                    'curl -H "Authorization: Bearer ' + RND + '"', f'ConvertTo-SecureString "{PASSWORD}" -AsPlainText'):
            with self.subTest(cmd):
                self.assertEqual({"history_password"}, ids(cmd, path))
        self.assertEqual(set(), ids("git status\nssh -p 2222 ana@web.es\ndocker run -p 80:80 web", path))

    def test_line_and_count(self):
        f = scan_text(f"hola\n\n{GITHUB}\n{GITHUB}\n", "a.txt", "t")[0]
        self.assertEqual(([3, 4], 2), (f.lines, f.count))

    def test_name_never_includes_other_lines(self):
        for before in (GITHUB, RND, "api", "\u0130" + RND):
            for f in scan_text(f"{before}\nDB_PASSWORD={PASSWORD}\n{before}\napiKey={RND}\n", "a.env", "t"):
                self.assertLessEqual(set(f.names), {"DB_PASSWORD", "apiKey"})

    def test_large_input_is_fast(self):
        import time
        start = time.perf_counter()
        scan_text("password" * 60000 + "key-" * 60000 + "a." * 100000, "a.txt", "t")
        self.assertLess(time.perf_counter() - start, 15)


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "pc"
        self.root.mkdir()
        self.store = Store(Path(tmp.name) / "memoria")

    def put(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, "utf-8")
        return p

    def scan(self):
        return Scanner().run([Area("pc", "pc", "", [str(self.root)])])

    def test_severity_depends_on_place(self):
        self.put(".ssh/id_ed25519", PEM)
        self.put("proyecto/clave.pem", PEM)
        self.put("OneDrive/app.ini", "password=" + PASSWORD)
        self.put("proyecto/app.ini", "password=" + PASSWORD)
        got = {Path(f.path).relative_to(self.root).as_posix(): f.severity for f in self.scan().findings}
        self.assertEqual({".ssh/id_ed25519": EN_SU_SITIO, "proyecto/clave.pem": URGENTE,
                          "OneDrive/app.ini": URGENTE, "proyecto/app.ini": REVISAR}, got)

    def test_certificates_skips_and_utf16(self):
        self.put("Cert.pfx", "x")
        self.put("node_modules/a.txt", GITHUB)
        self.put(".git/config", "url = https://ana:" + GITHUB + "@github.com/a/b")
        (self.root / "ps.txt").write_text(GITHUB, "utf-16")
        names = {Path(f.path).name for f in self.scan().findings}
        self.assertEqual({"Cert.pfx", "config", "ps.txt"}, names)

    def test_secret_never_written(self):
        self.put("a.env", f"DB_PASSWORD={PASSWORD}\nT={GITHUB}\nURL=postgres://ana:{PASSWORD}@db.es/x\n{AWS}\n")
        self.store.record(self.scan())
        write_report(self.store)
        self.assertGreaterEqual(len(self.store.findings()), 4)
        for file in self.store.folder.iterdir():
            text = file.read_text("utf-8")
            for secret in (PASSWORD, GITHUB, AWS, RND[:8]):
                self.assertNotIn(secret, text)

    def test_memory_new_resolved_ignored(self):
        a = self.put("a.txt", GITHUB)
        self.assertEqual([], self.store.record(self.scan())["new"])
        self.put("b.txt", GITHUB)
        a.unlink()
        last = Store(self.store.folder).record(self.scan())
        self.assertEqual((1, 1), (len(last["new"]), last["resolved"]))
        store = Store(self.store.folder)
        store.ignore(store.findings()[0])
        self.assertEqual([], store.findings())
        self.put("b.txt", GITHUB + "\n" + GITHUB)
        store.record(self.scan())
        self.assertEqual(1, len(store.findings()))

    def test_unavailable_area_is_not_resolved(self):
        self.put("a.txt", GITHUB)
        self.store.record(self.scan())
        self.root.rename(self.root.with_name("fuera"))
        last = self.store.record(self.scan())
        self.assertEqual((0, ["pc"]), (last["resolved"], last["failed"]))
        self.assertEqual(1, len(self.store.findings()))

    def test_many_folders_in_parallel(self):
        expected = set()
        for n in range(40):
            for i in range(100 if n == 0 else 3):
                expected.add(str(self.put(f"d{n}/sub/{i}.txt", GITHUB)))
        result = self.scan()
        self.assertEqual((expected, len(expected)), ({f.path for f in result.findings}, result.files))

    def test_worker_error_is_not_hidden(self):
        self.put("a.txt", GITHUB)
        with mock.patch("chivato.scanner.scan_text", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.scan()

    def test_cancel(self):
        self.put("a.txt", GITHUB)
        stop = threading.Event()
        stop.set()
        self.assertTrue(Scanner(cancel=stop).run([Area("pc", "", "", [str(self.root)])]).cancelled)

    def test_corrupt_memory(self):
        self.store.folder.mkdir()
        self.store.file.write_text('{"known": [{"mal": 1}]}', "utf-8")
        self.assertTrue(Store(self.store.folder).recovered)


if __name__ == "__main__":
    unittest.main()
