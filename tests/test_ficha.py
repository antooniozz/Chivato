"""La ficha de una clave: servicio, caducidad, antigüedad y si está subida a internet. Todo con datos inventados."""

import base64
import json
import os
import subprocess
import unittest
import zipfile

from chivato import ficha, historial
from chivato.rules import RULES
from tests.casos import CLAVE
from tests.test_fuentes import GITHUB, Case

DAY = 86400
NOW = 1_800_000_000


def token(**claims):
    parts = ({"alg": "HS256", "typ": "JWT"}, claims)
    return ".".join([*(base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip("=") for p in parts), "k3Jx9Qw7Lm2Np5Rt8Vz1Bc4Df6Gh0Ys"])


class Card(Case):
    def about(self, **how):
        return ficha.about(self.scan().findings[0], **how)

    def test_every_service_is_explained(self):
        """Al añadir una regla de un servicio hay que contar para qué sirve esa clave."""
        general = {"jwt"}
        self.assertEqual(set(), {r.id for r in RULES if r.guide in ("token", "cloud")} - set(ficha.POWER) - general)

    def test_service_and_age(self):
        path = self.put("a.txt", GITHUB)
        os.utime(path, (NOW, NOW - 800 * DAY))
        service, age = self.about(now=NOW)
        self.assertEqual("Es de GitHub. Quien la tenga puede leer tus proyectos privados y, si tiene permiso, cambiarlos.", service)
        self.assertIn(", hace 2 años.", age)
        self.assertNotIn(GITHUB[8:16], service + age)
        for days, text in ((0, "hoy"), (1, "hace 1 día"), (59, "hace 59 días"), (60, "hace 2 meses"), (729, "hace 24 meses"), (731, "hace 2 años")):
            self.assertEqual(text, ficha._since(NOW - days * DAY, NOW))

    def test_expiry(self):
        self.assertIn("Caduca sola el ", ficha.expiry([token(exp=NOW + DAY)], NOW))
        self.assertIn("Ya ha caducado", ficha.expiry([token(exp=NOW - DAY)], NOW))
        self.assertIn("No tiene fecha", ficha.expiry([token(sub="ana")], NOW))
        self.assertIn("No tiene fecha", ficha.expiry([token(exp=10 ** 400), token(exp="mañana")], NOW))
        self.assertEqual("", ficha.expiry(["nada"], NOW))

    def test_plain_password_says_only_what_is_known(self):
        self.put("a.ini", "password=" + CLAVE)
        self.assertEqual(1, len(self.about()))


@unittest.skipUnless(historial.find_git(), "hace falta Git")
class Online(Case):
    def git(self, *args, folder="web"):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run([historial.find_git(), "-c", "user.name=Ana", "-c", "user.email=ana@example.com", *args], cwd=self.files / folder,
                       check=True, capture_output=True, env=env)

    def project(self, name="web/mis cosas/ajustes ñ.py"):
        self.put("web/leeme.txt", "hola\n")
        (self.root / "copia").mkdir()
        self.git("init", "-q", "--bare", folder=self.root / "copia")
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", str(self.root / "copia"))
        self.commit(push=True)
        return name

    def commit(self, push=False):
        self.git("add", ".")
        self.git("commit", "-qm", "x")
        if push:
            self.git("push", "-q", "origin", "main")

    def last(self, guide="token"):
        return ficha.about(next(f for f in self.scan().findings if f.guide == guide))[-1]

    def test_uploaded_or_not(self):
        name = self.project()
        self.put(name, f'x = "{GITHUB}"\n')
        self.assertIn("No la veo en lo último que se subió a internet", self.last())
        self.commit()
        self.assertIn("No la veo", self.last())
        self.assertIn("Aún estás a tiempo", self.last("git_history"))
        self.git("push", "-q", "origin", "main")
        self.git("remote", "set-url", "origin", "https://ana:nada@github.com/ana/web.git")
        self.assertIn("Ya está subida a github.com", self.last())
        self.put(name, "x = 1\n")
        self.commit()
        self.assertIn("Ya está subida a github.com", self.last("git_history"))

    def test_another_key_in_the_same_file_is_not_uploaded(self):
        name = self.project()
        self.put(name, "x = 1\n")
        self.commit(push=True)
        self.put(name, f'x = "{GITHUB}"\n')
        self.assertIn("No la veo", self.last())

    def test_inside_a_zip_it_is_never_wrong(self):
        self.project()
        path = self.put("web/a.zip", b"")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.txt", GITHUB)
        self.assertNotIn("subi", self.last())  # no se puede saber, así que no se dice
        self.commit(push=True)
        self.assertIn("Ya está subida", self.last())

    def test_other_encodings(self):
        self.project()
        self.put("web/a.txt", f"clave ñ {GITHUB}".encode("utf-16"))
        self.commit(push=True)
        self.assertIn("Ya está subida", self.last())

    def test_project_without_copy_says_nothing(self):
        self.put("web/a.py", f'x = "{GITHUB}"\n')
        self.git("init", "-q")
        self.commit()
        self.assertNotIn("subi", self.last() + self.last("git_history"))


if __name__ == "__main__":
    unittest.main()
