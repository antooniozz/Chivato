"""Los arreglos. Trabajan siempre en una carpeta temporal: nunca en la papelera ni en los archivos de verdad."""

import http.server
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import arreglar, comprobar, papelera
from chivato.arreglar import CannotFix, fixes
from chivato.rules import EN_SU_SITIO, REVISAR
from chivato.scanner import Area, Finding, Scanner
from tests.casos import github

RND = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY3zA5"
GITHUB = github(RND[:30])
PASSWORD = "Tr3bol-" + "Verde!92"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        guard = mock.patch.object(papelera, "folders", lambda: [])  # nunca la papelera de verdad
        guard.start()
        self.addCleanup(guard.stop)

    def put(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text) if isinstance(text, bytes) else p.write_text(text, "utf-8", newline="")
        return p

    def scan(self, folder=""):
        return Scanner(processes=0).run([Area("pc", "pc", "", [str(self.root / folder)])]).findings

    def keys(self, f):
        return [x.key for x in fixes(f)]


class Delete(Case):
    @unittest.skipUnless(sys.platform == "win32", "solo Windows impide borrar un archivo abierto")
    def test_waits_if_someone_is_reading_it(self):
        p = self.put("a.txt", GITHUB)
        f, = self.scan()
        reader = open(p, "rb")
        self.addCleanup(reader.close)
        with self.assertRaises(CannotFix):  # no lo sueltan: se rinde y no se borra
            arreglar.delete(f)
        self.assertTrue(p.exists())
        soon = threading.Timer(.2, reader.close)
        soon.start()
        self.addCleanup(soon.join)
        arreglar.delete(f)  # lo sueltan enseguida, como cuando lo lee el propio Chivato
        self.assertFalse(p.exists())

    def test_file_and_its_copies_in_the_bin(self):
        file, other = self.put("notas.txt", GITHUB), self.put("otro.txt", "hola")
        bin_ = "papelera/$Recycle.Bin/S-1/"
        for name, before in (("AA.txt", str(file)), ("BB.txt", str(other))):
            self.put(bin_ + "$I" + name, struct.pack("<qqqI", 2, 1, 0, len(before) + 1) + (before + "\0").encode("utf-16-le"))
            self.put(bin_ + "$R" + name, "copia")
        f = next(f for f in self.scan() if f.path == str(file))
        self.assertIn("también su copia", arreglar.delete(f, [str(self.root / bin_)]))
        self.assertFalse(file.exists())
        self.assertTrue(other.exists())
        self.assertEqual({"$IBB.txt", "$RBB.txt"}, set(os.listdir(self.root / bin_)))

    def test_from_the_bin(self):
        before = r"C:\web\.env"
        base = "$Recycle.Bin/S-1/"
        self.put(base + "$IAA.env", struct.pack("<qqqI", 2, 1, 0, len(before) + 1) + (before + "\0").encode("utf-16-le"))
        self.put(base + "$RAA.env", "PASSWORD=" + PASSWORD)
        self.put(base + "$RZZ.txt", "otra cosa")
        (f,) = self.scan(base)
        self.assertEqual(["delete"], self.keys(f))
        arreglar.apply(f, "delete")
        self.assertEqual(["$RZZ.txt"], os.listdir(self.root / base))
        self.assertRaises(ValueError, papelera.purge, str(self.root / base / "$IAA.env"))

    def test_only_logs_with_keys(self):
        self.put("juego/a.log", f"token={RND}")
        self.put("juego/b.log", "todo bien")
        self.put("juego/datos.sav", "partida")
        (f,) = self.scan()
        arreglar.apply(f, "delete")
        self.assertEqual({"b.log", "datos.sav"}, set(os.listdir(self.root / "juego")))

    def test_read_only_file(self):
        file = self.put("a.txt", GITHUB)
        os.chmod(file, 0o444)
        arreglar.apply(self.scan()[0], "delete")
        self.assertFalse(file.exists())

    def test_refuses_when_it_should(self):
        file = self.put("a.txt", GITHUB)
        (f,) = self.scan()
        file.write_text("ya la quité yo")
        self.assertRaises(CannotFix, arreglar.apply, f, "delete")
        self.assertTrue(file.exists())
        file.unlink()
        self.assertRaises(CannotFix, arreglar.apply, f, "delete")
        file.mkdir()
        self.assertRaises(CannotFix, arreglar.apply, f, "delete")
        self.assertTrue(file.exists())

    def test_never_offered(self):
        self.put(".aws/credentials", "[default]\naws_secret_access_key = " + RND + "\n")
        self.put("app.py", f'password = "{PASSWORD}"\n')
        found = {Path(f.path).name: f for f in self.scan()}
        self.assertEqual(EN_SU_SITIO, found["credentials"].severity)
        for f in found.values():
            self.assertEqual([], self.keys(f))
            for key in ("delete", "blank", "profile", "cookies"):
                self.assertRaises(CannotFix, arreglar.apply, f, key)
        self.assertEqual([], self.keys(Finding("Puerto 5432 de este PC", "port_5432", "open_port", REVISAR, "x")))
        self.assertEqual([], self.keys(Finding(str(self.root), "github", "git_history", REVISAR, "x")))

    @unittest.skipUnless(os.name == "nt", "solo en Windows")
    def test_file_in_use(self):
        file = self.put("a.txt", GITHUB)
        (f,) = self.scan()
        with open(file):
            with self.assertRaisesRegex(CannotFix, "usando un programa"):
                arreglar.apply(f, "delete")
        self.assertTrue(file.exists())


class Blank(Case):
    def test_chat_stays_valid(self):
        lines = [{"cwd": "/web", "c": f"DB_PASSWORD={PASSWORD}\nB=2"}, {"c": "hola ñ €"}, {"c": f'{{"password": "{PASSWORD}"}}'}]
        text = "\n".join(json.dumps(x, ensure_ascii=False) for x in lines)
        file = self.put(".claude/projects/web/1.jsonl", text)
        (f,) = self.scan()
        self.assertEqual({"blank", "delete"}, set(self.keys(f)))
        arreglar.apply(f, "blank")
        after = file.read_text("utf-8")
        self.assertEqual(text.replace(PASSWORD, "*" * len(PASSWORD)), after)
        self.assertEqual("/web", json.loads(after.split("\n")[0])["cwd"])
        self.assertEqual([], self.scan())

    def test_terminal_history(self):
        for encoding in ("utf-8", "utf-16"):
            file = self.put("PSReadLine/ConsoleHost_history.txt", f"cd web\r\nmysql -u ana -p{PASSWORD}\r\nls\r\n".encode(encoding))
            size = file.stat().st_size
            arreglar.apply(self.scan()[0], "blank")
            self.assertEqual(f"cd web\r\nmysql -u ana -p{'*' * len(PASSWORD)}\r\nls\r\n", file.read_bytes().decode(encoding))
            self.assertEqual(size, file.stat().st_size)

    def test_file_changing_now(self):
        file = self.put(".claude/projects/web/1.jsonl", "password: " + PASSWORD)
        (f,) = self.scan()
        real = arreglar.secrets

        def meanwhile(finding):
            yield from real(finding)
            with open(file, "a") as out:
                out.write("\nmás texto")
        with mock.patch.object(arreglar, "secrets", meanwhile):
            self.assertRaisesRegex(CannotFix, "cambiando ahora", arreglar.blank, f)
        self.assertIn(PASSWORD, file.read_text())


class Browser(Case):
    def browser(self):
        self.put("Chrome/Local State", "{}")
        for name in ("Default", "Viejo"):
            self.put(f"Chrome/{name}/Network/Cookies", "x")
            self.put(f"Chrome/{name}/Bookmarks", "x")
        return str(self.root / "Chrome")

    def test_cookies(self):
        path = self.browser()
        arreglar.apply(Finding(path, "browser_session", "browser_session", EN_SU_SITIO, "x", names=["Default"]), "cookies")
        self.assertFalse((self.root / "Chrome/Default/Network/Cookies").exists())
        self.assertTrue((self.root / "Chrome/Default/Bookmarks").exists())
        self.assertTrue((self.root / "Chrome/Viejo/Network/Cookies").exists())

    @unittest.skipUnless(os.name == "nt", "solo en Windows")
    def test_open_browser_is_not_touched(self):
        f = Finding(self.browser(), "browser_session", "browser_session", EN_SU_SITIO, "x", names=["Default"])
        with open(self.root / "Chrome/lockfile", "w"):
            self.assertRaisesRegex(CannotFix, "abierto", arreglar.apply, f, "cookies")
        self.assertTrue((self.root / "Chrome/Default/Network/Cookies").exists())

    @unittest.skipUnless(os.name == "nt", "solo en Windows")
    def test_profile_goes_to_the_bin(self):
        path, sent = self.browser(), []
        old = Finding(path, "browser_old", "browser_session", REVISAR, "x", names=["Viejo"])
        arreglar.profile(old, sent.append)
        self.assertEqual([os.path.join(path, "Viejo")], sent)
        for names in ([".."], [r"..\otra"], ["C:\\"], ["Nada"], []):
            old.names = names
            self.assertRaises(CannotFix, arreglar.profile, old, sent.append)
        self.put("fotos/verano.jpg", "x")
        self.assertRaises(CannotFix, arreglar.profile,
                          Finding(str(self.root / "fotos"), "browser_profile", "browser_profile", REVISAR, "x"), sent.append)
        self.assertEqual(1, len(sent))


class Check(Case):
    def finding(self):
        self.put("a.txt", GITHUB)
        return self.scan()[0]

    def test_answers(self):
        f = self.finding()
        for status, text in ((200, "Sigue activa"), (403, "Sigue activa"), (401, "ya no la acepta"), (500, "No lo he podido saber")):
            sent = []

            def get(url, headers):
                sent.append((url, headers))
                return status, b""
            answer = comprobar.check_all(f, get)
            self.assertIn(text, answer)
            self.assertNotIn(GITHUB[4:10], answer)
            self.assertEqual([("https://api.github.com/user", {"Authorization": "Bearer " + GITHUB})], sent)
        self.assertEqual(comprobar.UNKNOWN, comprobar.check("github", GITHUB, mock.Mock(side_effect=OSError)))
        self.assertEqual(comprobar.DEAD, comprobar.check("slack", "x", lambda *a: (200, b'{"ok":false,"error":"token_revoked"}')))
        self.assertTrue(all(url.startswith("https://") for _, url, _ in comprobar.SERVICES.values()))

    def test_redirects_are_not_followed(self):
        seen = []

        class Server(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/robo")
                self.end_headers()

            def log_message(self, *args):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        status, _ = comprobar._get(f"http://127.0.0.1:{server.server_port}/yo", {"Authorization": "x"})
        self.assertEqual((302, ["/yo"]), (status, seen))


if __name__ == "__main__":
    unittest.main()
