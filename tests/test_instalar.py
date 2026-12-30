"""El instalador, y que nunca se abra un programa falso de la carpeta actual."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import chivato
from chivato import externos, historial, ia
from chivato.scanner import scan_text


@unittest.skipUnless(sys.platform == "win32", "solo en Windows")
class Programs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.here = Path(tmp.name).resolve()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.here)

    def test_programs_of_the_current_folder_are_never_used(self):
        for name in ("git.exe", "claude.exe"):
            (self.here / name).write_bytes(b"falso")
        env = {k: v for k, v in os.environ.items() if k != "NoDefaultCurrentDirectoryInExePath"}
        with mock.patch.dict(os.environ, {**env, "PATH": ".;" + env["PATH"]}, clear=True):
            historial.find_git.cache_clear()
            self.addCleanup(historial.find_git.cache_clear)
            for found in (historial.find_git(), ia.program()):
                self.assertTrue(found is None or os.path.isabs(found) and Path(found).parent != self.here, found)

    def test_windows_programs_have_their_full_path(self):
        for name in ("netstat.exe", "schtasks.exe", r"WindowsPowerShell\v1.0\powershell.exe"):
            self.assertTrue(os.path.isabs(externos.system(name)) and os.path.isfile(externos.system(name)), name)
        self.assertTrue(os.path.isfile(externos.windows("explorer.exe")))

    def test_no_module_opens_a_program_by_its_bare_name(self):
        for file in (ROOT / "chivato").glob("*.py"):
            text = file.read_text("utf-8")
            for name in ("wsl.exe", "netstat", "schtasks.exe", "explorer", "powershell.exe"):
                self.assertNotIn(f'["{name}"', text, file.name)


class Changelog(unittest.TestCase):
    def test_this_version_is_explained(self):
        """Sin esto se podría publicar una versión sin decir qué cambia."""
        sys.path.insert(0, str(ROOT / "empaquetado"))
        self.addCleanup(sys.path.remove, str(ROOT / "empaquetado"))
        from novedades import FILE, section
        text = FILE.read_text("utf-8")
        news = section(chivato.__version__, text)
        self.assertTrue(news)
        self.assertNotIn("## [", news)
        self.assertNotIn("]: http", news)
        self.assertIn(f"\n[{chivato.__version__}]: ", text)
        self.assertEqual("", section("9.9.9", text))
        split = "## [1.0.0] - 2026-01-01\n\n### Nuevo\n\n- **Uno:** frase\n  partida.\n- Dos.\n\nTexto\npartido.\n"
        self.assertEqual("### Nuevo\n\n- **Uno:** frase partida.\n- Dos.\n\nTexto partido.", section("1.0.0", split))
        self.assertIn(f'\nversion = "{chivato.__version__}"\n', (ROOT / "pyproject.toml").read_text("utf-8"))


class Shares(unittest.TestCase):
    def test_machines_run_every_test_once(self):
        """Repartidas entre máquinas, ni se pierde una prueba ni se repite."""
        from tests.__main__ import groups, share
        parts = groups()
        for count in (1, 2, 3):
            mine = [p for i in range(count) for p in share(parts, f"{i + 1}/{count}")]
            self.assertEqual(sorted(parts), sorted(mine))
        for wrong in ("0/2", "3/2", "2", "a/b"):
            self.assertRaises(SystemExit, share, parts, wrong)

    def test_github_uses_every_share(self):
        text = (ROOT / ".github/workflows/pruebas.yml").read_text("utf-8")
        self.assertIn('parte: ["1/2", "2/2"]', text)
        self.assertIn("-m tests ${{ matrix.parte }}", text)


class Samples(unittest.TestCase):
    def test_the_keys_used_to_try_the_installer_are_still_found(self):
        """El instalador se prueba en GitHub con una clave inventada. Si un filtro nuevo la descarta, que se sepa aquí."""
        for name in ("comprobar.py", "probar.ps1", "anterior.py"):
            line = re.search(r"token = \"gh' \+ '(p_\w+)\"", (ROOT / "empaquetado" / name).read_text("utf-8"))
            self.assertEqual(["github"], [f.rule for f in scan_text(f'token = "gh{line[1]}"', "a.py", "")], name)


@unittest.skipUnless(sys.platform == "win32", "solo en Windows")
class Installer(unittest.TestCase):
    """Con una clave del registro y un menú inventados: no toca los del PC."""

    def setUp(self):
        import winreg
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.menu = Path(tmp.name)
        self.key = "ChivatoPrueba" + uuid.uuid4().hex
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.key) as key:
            winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, r"%USERPROFILE%\mio")
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, self.key)

    def path(self):
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.key) as key:
            return winreg.QueryValueEx(key, "Path")[0]

    def install(self, *args):
        python = os.path.dirname(sys.executable)
        return subprocess.run([str(ROOT / "instalar.cmd"), *args, "-Clave", self.key, "-Menu", str(self.menu)], capture_output=True, timeout=60,
                              stdin=subprocess.DEVNULL, env={**os.environ, "CHIVATO_SIN_PAUSA": "1", "PATH": python + ";" + os.environ["PATH"]})

    @unittest.skipUnless(shutil.which("pythonw"), "hace falta pythonw")
    def test_install_and_remove(self):
        for _ in range(2):  # repetirlo no duplica nada
            done = self.install()
            self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual(rf"%USERPROFILE%\mio;{ROOT / 'bin'}", self.path())
        self.assertTrue((self.menu / "Chivato.lnk").is_file())
        self.assertEqual(0, self.install("-Quitar").returncode)
        self.assertEqual(r"%USERPROFILE%\mio", self.path())
        self.assertFalse((self.menu / "Chivato.lnk").exists())


if __name__ == "__main__":
    unittest.main()
