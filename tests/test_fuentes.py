"""Historial de Git, papelera, comprimidos y ajustes. Todo con archivos y claves inventados."""

import gzip
import io
import os
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import contenido, historial, scanner
from chivato.pista import hints
from chivato.report import export_text, write_report
from chivato.rules import URGENTE
from chivato.scanner import Area, Scanner, scan_text
from chivato.store import Store
from tests.casos import github

RND = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY3zA5"
GITHUB = github(RND[:30])
PASSWORD = "Tr3bol-" + "Verde!92"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.files = self.root / "pc"
        self.files.mkdir()
        self.store = Store(self.root / "memoria")

    def put(self, name, text):
        p = self.files / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text) if isinstance(text, bytes) else p.write_text(text, "utf-8")
        return p

    def scan(self, folder=None):
        return Scanner(processes=0, clean_file=self.store.clean_file).run([Area("pc", "pc", "", [str(folder or self.files)])])


@unittest.skipUnless(historial.find_git(), "hace falta Git")
class History(Case):
    def git(self, *args, folder="web"):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "-c", "user.name=Ana", "-c", "user.email=ana@example.com", *args], cwd=self.files / folder,
                       check=True, capture_output=True, env=env)

    def repo(self):
        self.put("web/app.py", "print('hola')\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "uno")

    def commit(self, name, text):
        self.put("web/" + name, text)
        self.git("add", ".")
        self.git("commit", "-qm", "cambio")

    def test_deleted_key_is_found(self):
        self.repo()
        self.commit("claves.py", f'TOKEN = "{GITHUB}"\n')
        for n in range(3):
            self.commit("claves.py", f'TOKEN = "{GITHUB}"\n# {n}\n')
        self.commit("claves.py", "TOKEN = None\n")
        r = self.scan()
        (f,) = r.findings
        self.assertEqual(("git_history", "github", URGENTE, 1, ["claves.py"], str(self.files / "web")),
                         (f.guide, f.rule, f.severity, f.count, f.names, f.path))
        self.assertEqual(1, r.repos)
        (hint,) = hints(f)
        self.assertRegex(hint, r"^ghp_aB3d•{8} \(40 caracteres\) · claves\.py · commit [0-9a-f]{7,} del \d\d/\d\d/20\d\d$")

    def test_stash_and_undone_commits(self):
        self.repo()
        self.put("web/app.py", f"k = '{GITHUB}'\n")
        self.git("stash")
        self.commit("b.ini", "password=" + PASSWORD + "\n")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual({"github", "generic"}, {f.rule for f in self.scan().findings})

    def test_nothing_is_saved(self):
        self.repo()
        self.git("remote", "add", "origin", f"https://ana:{GITHUB}@github.com/ana/web.git")
        self.commit("a.ini", "password=" + PASSWORD)
        self.commit("a.ini", "")
        self.store.record(self.scan())
        f = next(f for f in self.store.findings() if f.guide == "git_history")
        self.assertIn("copia en github.com:", f.note)
        write_report(self.store)
        texts = [p.read_bytes().decode("utf-8", "replace") for p in self.store.folder.iterdir()] + [export_text(self.store)]
        for text in texts:
            self.assertNotIn(PASSWORD[:6], text)
            self.assertNotIn(GITHUB[:8], text)

    def test_second_time_reads_only_what_is_new(self):
        self.repo()
        self.commit("a.txt", "nada")
        self.scan()
        with mock.patch.object(historial, "blobs", wraps=historial.blobs) as read:
            self.scan()
            self.assertEqual([], read.call_args[0][1])
            self.commit("a.txt", GITHUB)
            self.assertIn("github", {f.rule for f in self.scan().findings})
            self.assertEqual(1, len(read.call_args[0][1]))

    def test_tricky_repo_runs_nothing(self):
        self.repo()
        self.commit("claves.py", f'TOKEN = "{GITHUB}"\n')
        self.commit("claves.py", "")
        proof = self.root / "ejecutado"
        run = f"cmd /c echo x>{proof}" if os.name == "nt" else f"touch {proof}"
        for key in ("core.fsmonitor", "core.pager", "diff.external", "diff.x.textconv", "gpg.program", "core.sshCommand",
                    "filter.x.smudge", "alias.log", "alias.rev-list", "alias.cat-file"):
            self.git("config", key, ("!" if key.startswith("alias") else "") + run)
        self.git("config", "log.showSignature", "true")
        self.put("web/.gitattributes", "* diff=x filter=x\n")
        for f in self.scan().findings:
            hints(f)
        self.assertFalse(proof.exists())

    def test_tests_examples_and_libraries_do_not_count(self):
        self.repo()
        self.commit("tests/a.py", f'password = "{PASSWORD}"\n')
        self.commit(".env.example", "PASSWORD=" + PASSWORD)
        self.commit("node_modules/x/a.js", GITHUB)
        self.assertEqual([], [f for f in self.scan().findings if f.guide == "git_history"])

    def test_bare_repo_and_missing_git(self):
        self.repo()
        self.commit("a.txt", GITHUB)
        subprocess.run(["git", "clone", "-q", "--bare", "web", "copia.git"], cwd=self.files, check=True, capture_output=True)
        self.assertEqual(["github"], [f.rule for f in self.scan(self.files / "copia.git").findings])
        with mock.patch.object(historial, "available", lambda folder: False):
            r = self.scan()
        self.assertTrue(r.no_git)
        self.store.record(r)
        from chivato.store import coverage_note
        self.assertIn("no encuentro Git", coverage_note(self.store.last))


class Bin(Case):
    def trash(self, name, before, data):
        """Imita la papelera de Windows 10 y 11."""
        folder = "$Recycle.Bin/S-1-5-21-1/"
        self.put(folder + "$I" + name, struct.pack("<qqqI", 2, 1, 0, len(before) + 1) + (before + "\0").encode("utf-16-le"))
        return self.put(folder + "$R" + name, data)

    def test_original_name_is_used(self):
        self.trash("AB12.env", r"C:\web\.env", "DB_PASSWORD=" + PASSWORD)
        self.trash("CD34.docx", r"C:\Users\Ana\contraseñas.docx", b"x")
        found = {f.rule: f for f in self.scan(self.files / "$Recycle.Bin/S-1-5-21-1").findings}
        self.assertEqual({"generic", "password_file"}, set(found))
        f = found["generic"]
        self.assertEqual(("trash", r"C:\web\.env"), (f.guide, f.shown))
        self.assertIn("DB_PASSWORD: Tr•", hints(f)[0])

    def test_folder_in_the_bin(self):
        self.trash("EF56", r"C:\viejo", b"")
        folder = self.files / "$Recycle.Bin/S-1-5-21-1/$REF56"
        folder.unlink()
        self.put("$Recycle.Bin/S-1-5-21-1/$REF56/src/a.txt", GITHUB)
        (f,) = self.scan(self.files / "$Recycle.Bin/S-1-5-21-1").findings
        self.assertEqual(r"C:\viejo\src\a.txt", f.shown)

    def test_home_scan_does_not_enter(self):
        self.trash("AB12.txt", r"C:\a.txt", GITHUB)
        self.assertEqual([], self.scan().findings)


class Containers(Case):
    def zip(self, name, files):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
            for inner, text in files.items():
                z.writestr(inner, text)
        return self.put(name, data.getvalue())

    def test_zip_office_tar_and_gz(self):
        self.zip("web.zip", {"web/.env": "DB_PASSWORD=" + PASSWORD, "web/logo.png": GITHUB, "web/node_modules/a.js": GITHUB})
        self.zip("notas.docx", {"word/document.xml": f"<w:p><w:t>contra</w:t><w:t>seña: {PASSWORD}</w:t></w:p>"})
        self.zip("tabla.xlsx", {"xl/sharedStrings.xml": f"<sst><si><t>{GITHUB}</t></si></sst>"})
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:gz") as t:
            info = tarfile.TarInfo("srv/a.txt")
            info.size = len(GITHUB)
            t.addfile(info, io.BytesIO(GITHUB.encode()))
        self.put("copia.tar.gz", data.getvalue())
        self.put("viejo.log.gz", gzip.compress(GITHUB.encode()))
        found = {Path(f.path).name: f for f in self.scan().findings}
        self.assertEqual({"web.zip": "generic", "notas.docx": "generic", "tabla.xlsx": "github", "copia.tar.gz": "github",
                          "viejo.log.gz": "github"}, {k: f.rule for k, f in found.items()})
        self.assertEqual("Está dentro, en: web/.env.", found["web.zip"].note)
        self.assertEqual([f"DB_PASSWORD: Tr{'•' * 8} · .env"], hints(found["web.zip"]))
        self.assertIn("ghp_aB3d•", hints(found["copia.tar.gz"])[0])

    def test_broken_and_huge_files_do_no_harm(self):
        self.put("roto.zip", b"PK\x03\x04basura")
        damaged = io.BytesIO()
        with zipfile.ZipFile(damaged, "w", zipfile.ZIP_LZMA) as z:
            z.writestr("a.txt", "hola " * 5000)
        data = bytearray(damaged.getvalue())
        data[45:90] = bytes(b ^ 0x5A for b in data[45:90])
        self.put("lzma.zip", bytes(data))
        self.put("roto.tar.gz", b"\x1f\x8bbasura")
        self.put("roto.docx", b"nada")
        self.zip("bomba.zip", {f"{n}.txt": "0" * 4_000_000 for n in range(40)})
        with mock.patch.object(contenido, "MAX_TOTAL", 9_000_000):
            read = sum(len(t) for _, t in contenido.texts(str(self.files / "bomba.zip"), ".zip", lambda n: True, bytes.decode))
        self.assertLess(read, 9_000_001)
        self.assertEqual([], self.scan().findings)

    def test_one_bad_file_does_not_stop_the_search(self):
        self.put("a.txt", GITHUB)
        self.put("b.txt", "mal")
        real = scanner.scan_text

        def fails(text, *args):
            if text == "mal":
                raise RecursionError
            return real(text, *args)
        with mock.patch.object(scanner, "scan_text", fails):
            result = self.scan()
        self.assertEqual(["github"], [f.rule for f in result.findings])
        self.assertEqual({str(self.files / "b.txt").lower()}, result.unreadable)


class Settings(Case):
    def test_unsafe_settings(self):
        self.put(".gitconfig", "[http]\n\tsslVerify = false\n[credential]\n\thelper = store\n")
        self.put(".ssh/config", "Host github.com\n  ForwardAgent yes\nHost *\n  StrictHostKeyChecking no\n")
        self.put(".npmrc", "strict-ssl=false\n")
        found = {Path(f.path).name: (f.rule, f.count) for f in self.scan().findings}
        self.assertEqual({".gitconfig": ("unsafe_setting", 2), "config": ("unsafe_setting", 1), ".npmrc": ("unsafe_setting", 1)}, found)

    def test_safe_settings(self):
        self.put(".gitconfig", "[credential]\n\thelper = manager\n[http]\n\tsslVerify = true\n")
        self.put(".ssh/config", "Host mio\n  ForwardAgent yes\nHost *\n  ForwardAgent no\n")
        self.assertEqual([], self.scan().findings)


class MoreServices(unittest.TestCase):
    def test_each_service(self):
        low, hexa = "a1b2c3d4e5" * 30, "7f3a91c04de852b6" * 20
        keys = {
            "openai": "sk-" + "proj-" + RND, "openrouter": "sk-" + "or-v1-" + hexa[:64], "groq": "gs" + "k_" + (RND * 2)[:52],
            "xai": "xa" + "i-" + (RND * 3)[:80], "perplexity": "pp" + "lx-" + (RND * 2)[:48], "replicate": "r8" + "_" + (RND * 2)[:37],
            "google_oauth": "GOC" + "SPX-" + RND[:28], "digitalocean": "do" + "p_v1_" + hexa[:64], "databricks": "da" + "pi" + hexa[:32],
            "netlify": "nf" + "p_" + (RND * 2)[:36], "supabase_token": "sb" + "p_" + hexa[:40], "pulumi": "pu" + "l-" + hexa[:40],
            "tailscale": "tsk" + "ey-auth-" + RND, "grafana": "gl" + "sa_" + RND[:32] + "_" + hexa[:8], "newrelic": "NR" + "AK-" + "K7Q2ZXW4T9LBM3VR8HJ5CNY6DPF",
            "docker_hub": "dck" + "r_pat_" + RND[:27], "pypi": "py" + "pi-AgEIcHlwaS5vcmc" + RND * 2, "rubygems": "ruby" + "gems_" + hexa[:48],
            "atlassian": "ATA" + "TT3" + (RND * 6)[:190], "notion": "nt" + "n_" + (RND * 2)[:46], "linear": "lin" + "_api_" + (RND * 2)[:40],
            "figma": "fi" + "gd_" + (RND * 2)[:40], "postman": "PM" + "AK-" + hexa[:24] + "-" + hexa[:34],
            "airtable": "pa" + "t" + RND[:14] + "." + hexa[:64], "shopify": "shp" + "at_" + hexa[:32],
            "square": "sq0" + "atp-" + RND[:22], "brevo": "xkey" + "sib-" + hexa[:64] + "-" + RND[:16],
            "sentry": "snt" + "rys_" + (RND * 2)[:64], "terraform": RND[:14] + ".atl" + "asv1." + (RND * 2)[:64],
            "vault": "hv" + "s." + (RND * 3)[:95], "slack_hook": "https://hooks.slack" + ".com/services/T0000/B0000/" + (RND * 2)[:36],
            "discord_hook": "https://discord" + ".com/api/webhooks/" + "1" * 18 + "/" + (RND * 2)[:68],
            "netrc": "machine web.es login ana password " + PASSWORD, "heroku": "HR" + "KU-" + (RND * 2)[:40],
        }
        for rule, key in keys.items():
            with self.subTest(rule):
                self.assertIn(rule, {f.rule for f in scan_text(f"x {key}\n" if rule != "netrc" else key, "a.txt", "x")})
        self.assertEqual([], scan_text(low, "a.txt", "x"))

    def test_ordinary_text(self):
        for text in ("pattern.compile(x)", "https://cdn.web.com/a1b2c3d4-us1/x", "dapixel", "pat" + "a" * 14 + ".txt", "r8_mode", "xai-model"):
            self.assertEqual([], scan_text(text, "a.txt", "x"), text)


if __name__ == "__main__":
    unittest.main()
