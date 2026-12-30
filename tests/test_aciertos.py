"""Los filtros, medidos con los casos inventados de `casos.py`, y lo que se puede descartar."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import historial, rules
from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import Area, Finding, Result, Scanner, scan_text
from chivato.store import Store, folders, matches, similar
from tests.casos import azar, github, medir


class Accuracy(unittest.TestCase):
    def test_cases(self):
        missed, wrong = medir()
        self.assertEqual([], missed, "claves que ya no salen")
        self.assertEqual([], wrong, "falsas alarmas")

    def test_cases_do_not_give_themselves_away(self):
        for name in ("casos.py", "test_aciertos.py"):
            text = Path(__file__).with_name(name).read_text("utf-8")
            self.assertEqual([], [f.rule for f in scan_text(text, "C:\\x\\" + name, "")])

    def test_github_control_number(self):
        # Pareja publicada en una explicación del formato: comprueba la cuenta con algo que no hemos calculado aquí.
        good = "gh" + "p_" + "zQWBuTSOoRi4A9spHcVY5ncnsDkxkJ" + "0mLq17"
        self.assertFalse(rules.is_impossible("github", good))
        self.assertTrue(rules.is_impossible("github", good[:-1] + "8"))
        self.assertFalse(rules.is_impossible("github", good + "x"))  # pegada a otro texto: no se puede saber

    def test_random_keys_are_never_filler(self):
        for _ in range(20000):
            self.assertFalse(rules.is_filler(azar(40)))


class ByName(unittest.TestCase):
    """Avisos que salen por el nombre del archivo."""

    def found(self, **files):
        with tempfile.TemporaryDirectory() as folder:
            desk = Path(folder) / "Desktop"
            desk.mkdir()
            for name, data in files.items():
                (desk / name).write_bytes(data)
            result = Scanner(processes=0).run([Area("pc", "pc", "", [folder])])
            self.assertFalse(result.unreadable)
            return {Path(f.path).name for f in result.findings}

    def test_only_backups_of_a_database(self):
        sql = "-- copia\nCREATE TABLE clientes (id int);".encode("utf-16")
        self.assertEqual({"tienda.bak", "ventas.bak", "copia.bak"}, self.found(**{
            "plano.bak": b"AC1032" + bytes(500), "carta.bak": b"Hola, Ana", "vacio.bak": b"",
            "tienda.bak": b"TAPE" + bytes(500), "ventas.bak": sql, "copia.bak": b"PGDMP" + bytes(50)}))

    def test_books_are_not_lists_of_passwords(self):
        names = ("10 CLAVES PARA INVERTIR.pdf", "Las 5 claves del éxito.docx", "Mis claves.txt", "claves para administrar.txt", "10 claves.txt",
                 "contraseñas.pdf")
        self.assertEqual(set(names[2:]), self.found(**dict.fromkeys(names, b"x")))


    def test_notes_of_the_assistant(self):
        with tempfile.TemporaryDirectory() as folder:
            notes = Path(folder) / ".claude" / "projects" / "web" / "memory"
            notes.mkdir(parents=True)
            (notes / "gestor-de-contraseñas.md").write_text("Idea para otro día", "utf-8")
            (notes / "acceso.md").write_text("token " + github(), "utf-8")
            (Path(folder) / "mis contraseñas.md").write_text("Las de casa", "utf-8")
            found = Scanner(processes=0).run([Area("pc", "pc", "", [folder])]).findings
        self.assertEqual({("acceso.md", "github"), ("mis contraseñas.md", "password_file")}, {(Path(f.path).name, f.rule) for f in found})


class Ignored(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def git(self, *args):
        subprocess.run([historial.find_git(), "-C", str(self.root), "-c", "user.name=Ana", "-c", "user.email=ana@ejemplo.com",
                        "-c", "core.hooksPath=nada", *args], check=True, capture_output=True)

    def env(self, name=".env"):
        found = Scanner(processes=0).run([Area("pc", "", "", [str(self.root)])]).findings
        return next(f for f in found if Path(f.path).name == name and f.guide != "git_history")

    @unittest.skipUnless(historial.find_git(), "sin Git")
    def test_env_left_out_of_git(self):
        (self.root / ".env").write_text("T=" + github(), "utf-8")
        self.assertEqual(URGENTE, self.env().severity)  # sin proyecto no se sabe
        self.git("init", "-q")
        self.assertEqual(URGENTE, self.env().severity)
        self.assertIn(".gitignore", self.env().note)
        (self.root / ".gitignore").write_text(".env\n", "utf-8")
        self.assertEqual(EN_SU_SITIO, self.env().severity)
        (self.root / ".env.example").write_text("T=" + github(), "utf-8")
        self.assertIn("inventado", self.env(".env.example").note)  # ese sí se sube: sobra la clave, no el archivo
        self.git("add", "-f", ".env")  # si ya está dentro, .gitignore no sirve de nada
        self.assertEqual(URGENTE, self.env().severity)

    def test_similar(self):
        def f(name, rule="generic", severity=REVISAR):
            return Finding(str(self.root / name), rule, "password", severity, "pc")
        tests, near = self.root / "web" / "pruebas", f("web/pruebas2/a.py")
        found = [f("web/pruebas/a.py"), f("web/pruebas/x/b.py"), f("web/pruebas/c.py", "jwt"), f("web/pruebas/d.py", severity=URGENTE), near]
        kind, every = similar(found[0], str(tests)), similar(found[0], str(tests), True)
        self.assertEqual([True, True, False, False, False], [matches(kind, x) for x in found])
        self.assertEqual([True, True, True, False, False], [matches(every, x) for x in found])
        other = f("web/pruebas/a.py")
        other.guide = "git_history"
        self.assertFalse(matches(kind, other))
        self.assertFalse(matches(every, f("web/pruebas/tasks.json", "autorun")))
        store = Store(self.root / "memoria")
        store.record(Result(findings=found, areas=["pc"]))
        store.ignore_similar(kind)
        store = Store(store.folder)
        self.assertEqual({found[2].id, found[3].id, near.id}, {x.id for x in store.findings()})
        last = store.record(Result(findings=[*found, f("web/pruebas/nuevo.py"), f("web/otro.py")], areas=["pc"]))
        self.assertEqual([f("web/otro.py").id], last["new"])
        store.restore_ignored()
        self.assertEqual(7, len(store.findings()))

    def test_folders(self):
        (self.root / "web/.git").mkdir(parents=True)
        (self.root / "web/pruebas").mkdir()
        f = Finding(str(self.root / "web/pruebas/a.py"), "generic", "password", REVISAR, "pc")
        self.assertEqual([str(self.root / "web/pruebas"), str(self.root / "web")], folders(f))
        for path in (Path.home() / "a.txt", Path.home() / "Downloads/a.txt", r"D:\OneDrive - Casa\a.txt", Path(Path.home().anchor) / "a.txt", "Chrome", r"\\wsl.localhost\Ubuntu\home\ana\a.txt"):
            self.assertEqual([], folders(Finding(str(path), "generic", "password", REVISAR, "pc")))


if __name__ == "__main__":
    unittest.main()
