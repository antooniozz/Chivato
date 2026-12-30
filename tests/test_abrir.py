"""Ver la línea de una clave: que salga la buena, que la clave vaya tapada y que el editor se abra en su sitio."""

import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import abrir, historial
from chivato.scanner import Area, Scanner
from tests.casos import CLAVE, PEM, azar, github


class Lines(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, name, text):
        (self.root / name).write_text(text, "utf-8", newline="")

    def find(self, rule, guide=None):
        found = Scanner(processes=0).run([Area("pc", "", "", [str(self.root)])]).findings
        return next(f for f in found if f.rule == rule and guide in (None, f.guide))

    def shown(self, place):
        return "\n".join(row for _, row, _ in place.rows)

    def test_line_is_marked_and_every_key_is_covered(self):
        one, two = github(), github()
        self.put("a.py", "\r\n" * 30 + f'uno = "{one}"\r\npassword = "{CLAVE}"\r\n' + "x = 1\r\n" * 40 + f'dos = "{two}"\r\n')
        first, second = abrir.places(self.find("github"))
        self.assertEqual((31, 8, 73), (first.line, first.column, second.line))
        self.assertEqual([31], [n for n, _, mine in first.rows if mine])
        self.assertEqual(2 * abrir.AROUND + 1, len(first.rows))
        self.assertIn(one[:8], self.shown(first))
        for value in (one[8:], CLAVE[4:]):
            self.assertNotIn(value, self.shown(first))
        self.assertEqual(str(self.root / "a.py"), first.file)

    def test_very_long_lines_are_cut_without_uncovering_half_a_key(self):
        one, two = github(), github()
        for gap in range(1, 200, 7):
            self.put("a.txt", "ñ " * 5000 + two + " " * gap + one + " fin" * 5000)
            for place in abrir.places(self.find("github")):
                text = self.shown(place)
                self.assertLessEqual(len(text), abrir.WIDE + 2)
                for value in (one, two):
                    self.assertFalse(any(value[i:i + 8] in text for i in range(8, 32)), gap)

    def test_private_key_is_covered(self):
        self.put("servidor.txt", "uno\n" + PEM + "dos\n")
        place = abrir.places(self.find("private_key"))[0]
        text = self.shown(place)
        self.assertEqual(2, place.line)
        self.assertIn("dos", text)
        for line in PEM.split("\n")[1:3]:
            self.assertNotIn(line[:10], text)

    def test_conversations(self):
        (self.root / ".claude/projects/x").mkdir(parents=True)
        self.put(".claude/projects/x/a.jsonl", '{"text":"hola"}\n{"text":"mira\\npassword: ' + CLAVE + '\\nadiós"}\n')
        place = abrir.places(self.find("generic"))[0]
        self.assertEqual(2, place.line)
        self.assertNotIn(CLAVE[4:], self.shown(place))

    def test_inside_a_zip_there_is_no_file_to_open(self):
        with zipfile.ZipFile(self.root / "a.zip", "w") as z:
            z.writestr("b.txt", github())
        self.assertEqual("", abrir.places(self.find("github"))[0].file)

    @unittest.skipUnless(historial.find_git(), "sin Git")
    def test_git_history(self):
        def git(*args):
            subprocess.run([historial.find_git(), "-C", str(self.root), "-c", "user.name=Ana", "-c", "user.email=ana@ejemplo.com",
                            "-c", "core.hooksPath=nada", *args], check=True, capture_output=True)
        key = github()
        self.put("a.py", f'x = 1\nt = "{key}"\n')
        git("init", "-q")
        git("add", ".")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(self.root / "vacio")}):
            git("commit", "-qm", "x")
        place = abrir.places(self.find("github", "git_history"))[0]
        self.assertEqual(("a.py", 2, ""), (place.title, place.line, place.file))

    def test_editor(self):
        place = abrir.Place("a b.py", 12, 5, [], r"C:\Ana\a b.py")
        self.assertEqual(["c", "--goto", r"C:\Ana\a b.py:12:5"], abrir.command("VS Code", "c", place))
        self.assertEqual(["n", "-n12", "-c5", r"C:\Ana\a b.py"], abrir.command("Notepad++", "n", place))
        self.assertEqual(["b", r"C:\Ana\a b.py"], abrir.command("el Bloc de notas", "b", place))
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.root), "ProgramFiles": str(self.root)}):
            name, exe = abrir.editor()
            self.assertTrue(name == "el Bloc de notas" and os.path.isabs(exe))
            code = self.root / "Programs/Microsoft VS Code/Code.exe"
            code.parent.mkdir(parents=True)
            code.write_bytes(b"")
            self.assertEqual("VS Code", abrir.editor()[0])

    def test_large_file_is_fast(self):
        import time
        self.put("a.log", (f"password={azar(20)} " + "x" * 300 + "\n") * 9000)
        f = self.find("generic")
        f.path = str(self.root / "a.log")
        start = time.monotonic()
        self.assertEqual(1, len({p.rows[0][1] for p in abrir.places(f)[20:21]}))
        self.assertLess(time.monotonic() - start, 20)


if __name__ == "__main__":
    unittest.main()
