"""Todas las claves son inventadas y se montan por trozos para que Chivato no se delate a sí mismo."""

import base64
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import huecos
from chivato.pista import has_hint, hints, mask
from chivato.report import export, export_text, write_report
from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import Area, Scanner, scan_text
from chivato.store import Store
from tests.casos import github

RND = "a8Kq2ZrT7mWx4LpV9sBn3YcD6fHj1GtE5uQo"
GITHUB = github(RND[:30])
AWS = "AK" + "IA" + "Q7ZT4MWX2LPV5SBN"
PASSWORD = "Tr3bol" + "-Verde!92"
PEM = "-----BEGIN OPENSSH " + "PRIVATE KEY-----\n" + RND * 3 + "\n"


def jwt(exp, **more):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part({'sub': 'ana', 'exp': exp, **more})}.{RND}"


def ids(text, path="notas.txt"):
    return {f.rule for f in scan_text(text, path, "t")}


class Detection(unittest.TestCase):
    def test_known_secrets(self):
        cases = {
            "github": GITHUB, "aws": AWS, "google": "AI" + "za" + RND[:35], "slack": "xo" + "xb-" + RND,
            "stripe": "sk_" + "live_" + RND, "anthropic": "sk-" + "ant-" + RND, "npm": "np" + "m_" + RND,
            "gitlab": "gl" + "pat-" + RND, "private_key": PEM,
            "jwt": jwt(9999999999), "url_password": "postgres://ana:" + PASSWORD + "@db.empresa.com/x",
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
            ("a.py", '"password": "La contraseña no es válida"'), ("a.json", '{"firstTokenDate": "2026-01-02T10:20:30.123Z"}'),
            ("a.md", "DB_PASSWORD=mysecretpassword"), ("a.md", "postgres://user:password@localhost/x"),
            ("a.yaml", "password_encryption: scram-sha-256"), (".env.local", "NEXT_PUBLIC_MAPBOX_TOKEN=pk." + RND),
            ("es.json", '{"Password": "Nueva Clave"}'), ("a.pyi", "password: Optional[str1]"),
            ("a.php", "'auth.password' => 'Illuminate\\\\Auth\\\\Passwords'"), ("a.log", jwt(1000)), ("a.py", 'password = "Tr3bol" + otra'),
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

    def test_lines_are_counted_like_an_editor(self):
        for text, line in ((GITHUB, 1), ("\n" + GITHUB, 2), ("a\r\n\r\n" + GITHUB + "\r\n", 3), ("x\n" * 500 + GITHUB, 501)):
            seen = []
            self.assertEqual([line], scan_text(text, "a.txt", "t", lambda rule, value, at, name: seen.append(at))[0].lines)
            self.assertEqual([line], seen)

    def test_name_never_includes_other_lines(self):
        for before in (GITHUB, RND, "api", "\u0130" + RND):
            for f in scan_text(f"{before}\nDB_PASSWORD={PASSWORD}\n{before}\napiKey={RND}\n", "a.env", "t"):
                self.assertLessEqual(set(f.names), {"DB_PASSWORD", "apiKey"})

    def test_large_input_is_fast(self):
        import time
        start = time.perf_counter()
        scan_text("password" * 60000 + "key-" * 60000 + "a." * 100000, "a.txt", "t")
        self.assertLess(time.perf_counter() - start, 15)


class Holes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, name, data):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data if isinstance(data, str) else json.dumps(data), "utf-8")
        return p

    def test_browser(self):
        every = {"api": ["cookies"], "explicit_host": ["<all_urls>"]}
        self.put("Local State", {})
        self.put("Default/Network/Cookies", "x")
        self.put("Default/Preferences", {})
        self.put("Default/Secure Preferences", {"extensions": {"settings": {
            "a": {"location": 1, "manifest": {"name": "Poderosa"}, "active_permissions": every},
            "b": {"location": 1, "manifest": {"name": "Apagada"}, "active_permissions": every, "disable_reasons": [1]},
            "c": {"location": 5, "manifest": {"name": "Interna"}, "active_permissions": every},
            "d": {"location": 1, "manifest": {"name": "Normal"}, "active_permissions": {"api": ["storage"]}},
            "e": {"location": 4, "manifest": {"name": "Casera"}, "active_permissions": {"api": ["storage"]}}}}})
        old = self.put("Profile 1/Network/Cookies", "x")
        guest = self.put("Guest Profile/Network/Cookies", "x")  # el del modo invitado no cuenta aunque sea viejo
        self.put("Guest Profile/Preferences", {})
        self.put("Profile 1/Preferences", {})
        os.utime(old, (1, 1))
        os.utime(guest, (1, 1))
        got = {f.rule: f.names for f in huecos.chromium("p", "Chrome", self.root)}
        self.assertEqual({"browser_session": ["Default"], "browser_old": ["Profile 1"], "extension": ["Poderosa"],
                          "unpacked": ["Casera"]}, got)

    def test_ports(self):
        text = ("  TCP    0.0.0.0:5432    0.0.0.0:0    LISTENING\n  TCP    127.0.0.1:3306    0.0.0.0:0    LISTENING\n"
                "  TCP    [::]:5432    [::]:0    ESCUCHANDO\n  TCP    0.0.0.0:2375    0.0.0.0:0    X\n"
                "  TCP    127.0.0.1:9222    0.0.0.0:0    X\n  TCP    192.168.1.2:6379    1.2.3.4:443    ESTABLISHED\n")
        self.assertEqual({"port_5432": REVISAR, "port_2375": URGENTE, "port_9222": REVISAR},
                         {f.rule: f.severity for f in huecos.ports("p", text)})

    def test_programs_and_shortcuts(self):
        self.put("r/FileZilla/sitemanager.xml", '<Pass encoding="base64">' + RND + "</Pass>")
        self.put("r/FileZilla/recentservers.xml", '<Pass encoding="crypt">' + RND + "</Pass>")
        self.put("r/DBeaverData/workspace6/General/.dbeaver/credentials-config.json", "x")
        self.put("r/Claude/claude_desktop_config.json", {"env": {"API_KEY": RND}})
        self.assertEqual(["dbeaver", "filezilla", "generic"],
                         sorted(f.rule for f in huecos.programs("p", self.root / "r", self.root / "l")))
        (self.root / "a.lnk").write_bytes(b"L\0" + "chrome.exe --remote-debugging-port=9222".encode("utf-16-le"))
        (self.root / "b.lnk").write_bytes(b"L\0" + "chrome.exe".encode("utf-16-le"))
        self.assertEqual(["a.lnk"], [Path(f.path).name for f in huecos.shortcuts("p", [self.root])])

    def test_every_guide_exists(self):
        import re
        from chivato.rules import GUIDES, RULES
        source = Path(huecos.__file__).read_text("utf-8")
        used = set(re.findall(r'_finding\(area, [^\n]*?"\w+", "(\w+)"', source)) | {r.guide for r in RULES}
        self.assertLessEqual(used | {"log", "ai_chat", "history", "password_export", "session_file", "ssh_open"}, set(GUIDES))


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
        return Scanner(processes=0, clean_file=self.store.clean_file).run([Area("pc", "pc", "", [str(self.root)])])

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
        (self.store.folder / "avisos.json").write_text(export_text(self.store), "utf-8")
        self.assertGreaterEqual(len(self.store.findings()), 4)
        for file in self.store.folder.iterdir():
            text = file.read_bytes().decode("utf-8", "replace")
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

    def test_processes_find_the_same(self):
        for n in range(6):
            self.put(f"d{n}/a.txt", GITHUB)
        self.put("d0/b.ini", "password=" + PASSWORD)
        areas = [Area("pc", "pc", "", [str(self.root)])]
        one, many = (Scanner(processes=n).run(areas) for n in (0, 2))
        self.assertEqual([f.to_dict() for f in one.findings], [f.to_dict() for f in many.findings])
        self.assertEqual(7, len(many.findings))

    def test_unchanged_files_are_not_read_again(self):
        self.put("limpio.txt", "hola")
        self.put("a.txt", GITHUB)
        self.assertEqual(0, self.scan().unchanged)
        again = self.scan()
        self.assertEqual((1, 1, 2), (again.unchanged, len(again.findings), again.files))
        self.put("limpio.txt", "ahora si: " + GITHUB)
        self.assertEqual(2, len(self.scan().findings))

    def test_logs_become_one_finding(self):
        for n in range(3):
            self.put(f"juego/log{n}.log", f"token={RND}{n}")
        self.assertEqual([("juego", 3)], [(Path(f.path).name, f.count) for f in self.scan().findings])

    def test_new_filters_do_not_count_as_resolved(self):
        a = self.put("a.txt", GITHUB)
        self.store.record(self.scan())
        self.store.data["rules"] = "otra"
        a.unlink()
        last = self.store.record(self.scan())
        self.assertEqual((0, True), (last["resolved"], last["updated"]))

    def test_browser_inside_is_skipped_but_reported(self):
        self.put("robot/Local State", "{}")
        self.put("robot/Default/Preferences", f'{{"token": "{RND}"}}')
        self.put("robot/Default/Network/Cookies", "x")
        self.assertEqual(["browser_profile"], [f.rule for f in self.scan().findings])

    def test_sessions_and_exports(self):
        self.put("a.har", '{"headers":[{"name":"Cookie","value":"' + RND + '"}]}')
        self.put("cookies.txt", "# Netscape HTTP Cookie File\n.web.es\tTRUE\t/\tTRUE\t0\tsid\t" + RND)
        self.put("estado.json", '{"cookies": [{"name":"sid","value":"' + RND + '","httpOnly":true}]}')
        self.put("claves.csv", "name,url,username,password\nweb,https://x.es,ana," + PASSWORD)
        self.put("notas.csv", "producto,precio\nmesa,20")
        rules = {Path(f.path).name: f.rule for f in self.scan().findings if f.rule != "password_file"}
        self.assertEqual({"a.har": "har", "cookies.txt": "cookies", "estado.json": "storage_state",
                          "claves.csv": "password_export"}, rules)

    def test_ssh_key_without_password(self):
        for name, cipher in (("abierta", b"none"), ("cerrada", b"aes256-ctr")):
            raw = b"openssh-key-v1\0" + len(cipher).to_bytes(4, "big") + cipher + os.urandom(90)
            self.put(f".ssh/{name}", PEM.split("\n")[0] + "\n" + base64.b64encode(raw).decode() + "\n")
        self.assertEqual({"abierta": ("ssh_open", REVISAR), "cerrada": ("private_key", EN_SU_SITIO)},
                         {Path(f.path).name: (f.rule, f.severity) for f in self.scan().findings})

    def test_export_explains_everything(self):
        self.put("a.ini", "password=" + PASSWORD)
        self.store.record(self.scan())
        notice = export(self.store)["avisos"][0]
        self.assertEqual("Por revisar", notice["gravedad"])
        for key in ("motivo", "titulo", "donde", "guia"):
            self.assertTrue(notice[key], key)
        self.assertTrue(notice["guia"]["que_hacer"])

    def test_public_and_master_jwt(self):
        late = 9999999999
        got = lambda name, **claims: [(f.rule, f.severity) for f in scan_text(f'const k = "{jwt(late, **claims)}"', name, "x")]
        self.assertEqual([], got("a.js", role="anon", iss="supabase"))
        self.assertEqual([("supabase_admin", URGENTE)], got("a.js", role="service_role", iss="supabase"))
        self.assertEqual([("supabase_admin", REVISAR)], got(".env.local", role="service_role", iss="supabase"))
        self.assertEqual([], got(r"C:\web\cesium\index.js", iss="https://api.cesium.com"))
        self.assertEqual([("jwt", URGENTE)], [(r, URGENTE) for r, _ in got("mapa.js", iss="https://api.cesium.com")])

    def test_program_keys_in_their_place(self):
        for n in range(3):
            self.put(f".claude/sessions/{n}.key", json.dumps({"peerToken": RND + str(n)}))
        self.put("My Games/Juego/Logs/a.log", f"token={RND}")
        self.put(".config/opencode/service.json", json.dumps({"password": PASSWORD}))
        found = self.scan().findings
        self.assertEqual([("Logs", 1), ("service.json", 1), ("sessions", 3)],
                         sorted((Path(f.path).name, f.count) for f in found))
        self.assertEqual({EN_SU_SITIO}, {f.severity for f in found})

    def test_hint_shows_only_the_start(self):
        self.assertEqual(["h••••••••", "ho••••••••", "abcd•••••••• (16 caracteres)"],
                         [mask(v) for v in ("hola12", "hola1234", "abcd" * 4)])
        self.assertEqual("ghp_Ab12•••••••• (40 caracteres)", mask("ghp_" + "Ab12" * 9))
        self.assertEqual("eyJ••••••••wxyz (40 caracteres)", mask("eyJ" + "a" * 33 + "wxyz"))
        self.put("a.ini", f"x=1\npassword={PASSWORD}\npassword={PASSWORD}\n")
        self.put("juego/uno.log", f"token={RND}")
        chat = json.dumps({"cwd": "/home/ana/tienda", "c": "DB_PASSWORD=" + PASSWORD + "\nB=2"}, separators=(",", ":"))
        self.put(".claude/projects/x/1.jsonl", chat)
        shown = {f.guide: hints(f) for f in self.scan().findings if has_hint(f)}
        self.assertEqual([f"password: {PASSWORD[:2]}•••••••• · líneas 2, 3 · 2 veces"], shown["password"])
        self.assertEqual([f"token: {RND[:4]}•••••••• ({len(RND)} caracteres) · uno.log"], shown["log"])
        self.assertIn("«tienda»", shown["ai_chat"][0])
        self.assertIn(f"DB_PASSWORD: {PASSWORD[:2]}•", shown["ai_chat"][1])
        for secret in (PASSWORD, RND):
            self.assertNotIn(secret[:5], str(shown))

    def test_hint_is_never_stored(self):
        file = self.put("a.ini", "password=" + PASSWORD)
        self.store.record(self.scan())
        f = self.store.findings()[0]
        hints(f)
        write_report(self.store)
        for saved in (*self.store.folder.iterdir(), None):
            text = saved.read_bytes().decode("utf-8", "replace") if saved else export_text(self.store)
            self.assertNotIn("••", text)
            self.assertNotIn(PASSWORD[:5], text)
        file.unlink()
        self.assertRaises(FileNotFoundError, hints, f)

    def test_text_inside_text(self):
        inner = "A=1\nDB_PASSWORD=" + PASSWORD + "\nTOKEN=\nB=2"
        once = json.dumps({"c": inner})
        for text in (once, json.dumps({"c": once}), json.dumps({"c": json.dumps({"DB_PASSWORD": PASSWORD})})):
            found = [f for f in scan_text(text, "charla.jsonl", "x") if f.rule == "generic"]
            self.assertEqual([["DB_PASSWORD"]], [f.names for f in found], text.replace(PASSWORD, "?"))

    def test_cancel_stops_the_processes(self):
        import multiprocessing
        import threading
        import time
        for n in range(300):
            self.put(f"d{n % 20}/{n}.txt", "clave = hola\n" * 9000)
        stop = threading.Event()
        threading.Timer(.4, stop.set).start()
        start = time.perf_counter()
        self.assertTrue(Scanner(cancel=stop, processes=2).run([Area("pc", "pc", "", [str(self.root)])]).cancelled)
        self.assertLess(time.perf_counter() - start, 5)
        self.assertEqual([], multiprocessing.active_children())

    def test_worker_error_is_not_hidden(self):
        self.put("a.txt", GITHUB)
        with mock.patch("chivato.scanner.scan_text", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.scan()

    def test_cancel(self):
        self.put("a.txt", GITHUB)
        stop = threading.Event()
        stop.set()
        self.assertTrue(Scanner(cancel=stop, processes=0).run([Area("pc", "", "", [str(self.root)])]).cancelled)

    def test_corrupt_memory(self):
        self.store.folder.mkdir()
        self.store.file.write_text('{"known": [{"mal": 1}]}', "utf-8")
        self.assertTrue(Store(self.store.folder).recovered)


if __name__ == "__main__":
    unittest.main()
