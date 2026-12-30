"""Tarjetas de banco y correos con su contraseña. Todos los números y cuentas son inventados."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import arreglar, filtraciones, ia, personales, pista, report
from chivato.fuentes import secrets
from chivato.rules import REVISAR, URGENTE
from chivato.scanner import _apply_location, scan_text
from tests.casos import CASA, CLAVE, CUENTA, grupos, tarjeta

NOTA = CASA + "nota.txt"


class Personal(unittest.TestCase):
    def rules(self, text, path=NOTA):
        return {f.rule: f.severity for f in scan_text(text, path, "")}

    def test_card_with_its_code_is_urgent_even_if_it_comes_later(self):
        one, two = grupos(tarjeta("45")), grupos(tarjeta("52"))
        self.assertEqual({"card": REVISAR}, self.rules(f"visa {one}"))
        self.assertEqual({"card": URGENTE}, self.rules(f"visa {one}" + "\n" * 200 + f"mastercard {two} cvv: 123"))

    def test_wrong_check_number_is_not_a_card(self):
        good = tarjeta("45")
        bad = good[:-1] + str((int(good[-1]) + 1) % 10)
        self.assertEqual({}, self.rules("visa " + grupos(bad)))

    def test_accounts_do_not_replace_what_was_already_found(self):
        """Los avisos que ya se descartaron siguen siendo los mismos."""
        self.assertEqual({"generic": REVISAR}, self.rules("correo: ana@" + f"correo.es\npassword: {CLAVE}"))

    def test_the_value_is_only_the_password(self):
        text = "ana@" + f"correo.es:{CLAVE}\n"
        self.assertEqual([CLAVE], [text[a:b] for a, b in personales.accounts(text, True)])

    def test_nothing_personal_leaves_the_screen(self):
        """Ni el número, ni la contraseña, ni el correo van en el aviso, en el informe o en lo que ve Claude."""
        number = grupos(tarjeta("45"))
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "nota.txt"
            file.write_text(f"visa {number} cvv 123\nana@" + f"correo.es:{CLAVE}\n", "utf-8")
            found = scan_text(file.read_text("utf-8"), str(file), "home")
            self.assertEqual({"card", "account"}, {f.rule for f in found})
            sent = json.dumps([f.to_dict() for f in found] + ia.cards(found), ensure_ascii=False)
            shown = " ".join(line for f in found for line in pista.hints(f))
            self.assertTrue(all(any(x.key == "delete" for x in arreglar.fixes(f)) for f in found))
            asked = [v for f in found for _, v, *_ in secrets(f) if filtraciones.is_key(f, v)]
        for secret in (number, number.replace(" ", ""), CLAVE, "ana@", "correo.es"):
            self.assertNotIn(secret, sent)
            self.assertNotIn(secret, shown)
        self.assertIn("•" * 8 + number[-4:], shown)  # como en los recibos
        self.assertEqual([], asked)
        self.assertNotIn("card", filtraciones.RULES)  # una tarjeta no se consulta en internet

    def test_an_account_number_is_not_urgent_in_the_cloud(self):
        """Va en todas las facturas. Tampoco sale entero en la pantalla ni se consulta en internet."""
        found, = scan_text(f"IBAN {CUENTA}", "C:\\Users\\Ana\\OneDrive\\factura.txt", "")
        self.assertEqual(("iban", REVISAR), (found.rule, _apply_location(found).severity))
        self.assertEqual("•" * 8 + CUENTA[-4:], pista.mask(CUENTA))
        self.assertFalse(filtraciones.is_key(found, CUENTA))

    def test_only_the_password_is_marked_below(self):
        text = "ana@" + "correo.es\r\n\r\n  contra: Trebol92\r\n"
        self.assertEqual(["Trebol92"], [text[a:b] for a, b in personales.accounts(text, True, True)])

    def test_long_texts_do_not_hang(self):
        for text in ("visa " + "4539 " * 60_000, "@" * 300_000, "a@" + "b." * 150_000, "ana@" + "b-" * 150_000, "ana@correo.es" + " " * 300_000,
                     "ana@correo.es\n" * 30_000, "ana@correo.es" + "\n" * 300_000, "ana@correo.es\n" + " \n" * 150_000, "ES12" * 80_000, "ES12 " * 60_000,
                     "ana@correo.es pass" + " \t" * 100_000):
            with self.subTest(text[:12]):
                self.assertLess(self.seconds(text), 1.5)

    @staticmethod
    def seconds(text):
        import time
        start = time.perf_counter()
        scan_text(text, NOTA, "")
        return time.perf_counter() - start


if __name__ == "__main__":
    unittest.main()
