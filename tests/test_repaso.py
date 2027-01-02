"""Comprobaciones de Windows, carteras, arranques automáticos y la lista en acordeones. Todo inventado."""

import gc
import sys
import tempfile
import tkinter as tk
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import huecos, rules
from chivato.lista import GLYPH, AlertList, describe
from chivato.rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE
from chivato.scanner import Finding, _file_findings, scan_text
from chivato.theme import Theme
from tests.casos import github

WORDS = "gato mesa luna tren papel nube roca piano verde lago fuego campo".split()
PASSWORD = "Tr3bol-" + "Verde!92"
GITHUB = github("aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1")


def rules_in(text, path=r"C:\Ana\notas.txt"):
    return {f.rule for f in scan_text(text, path, "home")}


class Checks(unittest.TestCase):
    def test_seed_phrase(self):
        self.assertIn("seed", rules_in("Seed phrase: " + " ".join(WORDS)))
        self.assertIn("seed", rules_in("frase de recuperación: " + " ".join(WORDS)))
        for text in ("Seed phrase: " + " ".join(WORDS[:11]),
                     "seed phrase: words that you must write down with your own hand and never share",
                     " ".join(WORDS)):
            self.assertNotIn("seed", rules_in(text))

    def test_wifi_and_nuget(self):
        wifi = "<protected>%s</protected>\n<keyMaterial>" + PASSWORD + "</keyMaterial>"
        self.assertIn("wifi", rules_in(wifi % "false", r"C:\Ana\casa.xml"))
        self.assertNotIn("wifi", rules_in(wifi % "true", r"C:\Ana\casa.xml"))
        self.assertIn("nuget", rules_in(f'<add key="ClearTextPassword" value="{PASSWORD}" />', r"C:\Ana\nuget.config"))

    def test_names(self):
        for name, rule in (("wallet.dat", "wallet_file"), ("github-recovery-codes.txt", "recovery_codes"),
                           ("códigos de respaldo.txt", "recovery_codes"), ("notas.txt", None), ("recovery.py", None)):
            found = _file_findings("C:\\Ana\\" + name, "home")
            self.assertEqual([rule] if rule else [], [f.rule for f in found], name)

    def test_invented_passwords_in_tests(self):
        text = f'password = "{PASSWORD}"\nurl = "postgresql://ana:{PASSWORD}@db.empresa.com/x"\n'
        self.assertEqual({"generic", "url_password"}, rules_in(text, r"C:\Ana\web\app.py"))
        self.assertEqual(set(), rules_in(text, r"C:\Ana\web\tests\test_app.py"))
        self.assertEqual({"github"}, rules_in(f'x = "{GITHUB}"', r"C:\Ana\web\tests\test_app.py"))  # esta sí es de verdad
        self.assertIn("generic", rules_in(f"password={PASSWORD}", r"C:\Ana\web\tests\.env"))

    def test_autorun(self):
        task, hook = '{"runOptions": {"runOn": "folderOpen"}}', '{"hooks": {"SessionStart": [{"hooks": [{"command": "node x.mjs"}]}]}}'
        for path, text, n in ((r"C:\web\.vscode\tasks.json", task, 1), (r"C:\web\.vscode\tasks.json", "{}", 0),
                              (r"C:\web\tasks.json", task, 0), (r"C:\web\.claude\settings.json", hook, 1),
                              ("/home/ana/web/.claude/settings.local.json", hook, 1),
                              (r"C:\web\.claude\settings.json", '{"hooks": {"SessionStart": []}}', 0)):
            self.assertEqual(n, len(huecos.autorun("home", path, text)), path)

    def test_windows(self):
        bad = {"fDenyTSConnections": 0, "EnableLUA": 0, "SMB1": 1, "EnableCloudClipboard": 1, "CloudClipboardAutomaticUpload": 1,
               "CurrentBuild": "19045", "EditionID": "Core"}
        found = huecos.windows("home", lambda root, path, name: bad[name], lambda drive: "2")
        self.assertEqual({"remote_desktop", "uac", "smb1", "clipboard", "disk", "old_windows"}, {f.rule for f in found})
        self.assertEqual([], huecos.windows("home", lambda *a: None, lambda drive: ""))  # si no se sabe, no se avisa
        self.assertEqual([], huecos.windows("home", lambda *a: None, lambda drive: "1"))

    def test_windows_without_updates(self):
        def look(build, day, edition="Professional"):
            return huecos.old_windows("home", build, edition, date.fromisoformat(day))
        self.assertIn("ESU", look(19045, "2027-01-02")[0].note)
        self.assertEqual("", look(19045, "2027-10-13")[0].note)
        self.assertEqual("", look(19044, "2027-01-02")[0].note)  # esas actualizaciones solo son para la última versión
        self.assertEqual([], look(26100, "2026-10-13"))  # el último día aún recibe
        self.assertEqual("Windows 11 24H2", look(26100, "2026-10-14", "CoreSingleLanguage")[0].path)
        self.assertEqual([], look(26300, "2027-01-02"))
        self.assertEqual([], look(99999, "2040-01-01"))  # si no se conoce, no se avisa
        for edition in ("Enterprise", "EnterpriseS", "Education", "None"):
            self.assertEqual([], look(19045, "2027-01-02", edition))

    def test_open_programs(self):
        with tempfile.TemporaryDirectory() as tmp:
            roaming, local = Path(tmp, "r"), Path(tmp, "l")
            (roaming / "discord/Local Storage/leveldb").mkdir(parents=True)
            (roaming / "Exodus/exodus.wallet").mkdir(parents=True)
            found = {f.rule: f for f in huecos.sessions("home", roaming, local)}
        self.assertIn("Discord", found["app_session"].names)
        self.assertEqual(["Exodus"], found["wallet_app"].names)
        self.assertEqual({EN_SU_SITIO}, {f.severity for f in found.values()})

    def test_every_guide_has_icon_and_text(self):
        self.assertEqual(set(GUIDES), set(GLYPH))
        for rule in ("seed", "wifi", "nuget", "wallet_file", "recovery_codes"):
            self.assertTrue(rules.reason(rule))


class Accordion(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"sin pantalla: {e}")
        self.root.geometry("460x500")
        self.chosen, self.copied = [], []
        self.theme = Theme(self.root)
        self.list = AlertList(self.root, self.theme, self.chosen.append, self.copied.append, tk.Scrollbar)
        self.list.pack(fill="both", expand=True)
        self.root.update()
        f = lambda name, guide: Finding("C:\\Users\\Ana\\" + name, guide, guide, REVISAR, "home", 1, [1])
        self.items = [f("a.txt", "token"), f("b.txt", "token"), f("c.txt", "password")]

    def tearDown(self):
        self.root.destroy()
        self.root = self.list = self.theme = None
        gc.collect()

    def test_open_close_and_choose(self):
        self.list.show(self.items, set(), {"token"})
        self.assertEqual([None, "a.txt", "b.txt", None], [f and f.path[-5:] for *_, f in self.list.lines])
        self.list._press(2)
        self.assertEqual([self.items[1]], self.chosen)
        self.list._press(0)
        self.assertEqual(2, len(self.list.lines))
        self.list._press(1)
        self.assertEqual(self.items[2], self.list.lines[-1][3])

    def test_keyboard_and_copy(self):
        self.list.show(self.items, set(), {"token"})
        self.list._move(1)
        self.list._move(1)
        self.assertEqual(1, self.list.current)
        self.assertEqual(self.items[:2], self.list._under(0))  # la cabecera copia el grupo entero
        self.assertEqual(self.items, self.list.rows())

    def test_many(self):
        many = [Finding(f"C:\\Ana\\{i}.txt", "github", "token", URGENTE, "home", 1, [1]) for i in range(400)]
        self.list.show(many, {many[0].id}, {"token"})
        self.assertEqual(401, len(self.list.lines))

    def test_names_are_short(self):
        f = Finding(r"C:\Users\Ana\proyectos\tienda\src\app\api\route.ts", "generic", "password", REVISAR, "home")
        self.assertEqual(("api › route.ts", "proyectos › … › src › app"), describe(f))
        f = Finding("Puerto 5432 de este PC", "port_5432", "open_port", REVISAR, "home", names=["PostgreSQL"])
        self.assertEqual(("Puerto 5432 de este PC", "PostgreSQL"), describe(f))


if __name__ == "__main__":
    unittest.main()
