"""Saber si hay una versión nueva, sin conectarse de verdad."""

import json
import unittest
from unittest import mock

from chivato import actualizar


class Update(unittest.TestCase):
    def ask(self, tag, status=200, mine="0.9.0"):
        sent = []

        def get(url, headers, limit):
            sent.append((url, headers))
            if isinstance(tag, Exception):
                raise tag
            return status, tag if isinstance(tag, bytes) else json.dumps({"tag_name": tag}).encode()
        with mock.patch.object(actualizar, "__version__", mine):
            try:
                return actualizar.newer(get)
            finally:
                self.assertEqual([(actualizar.LATEST, {})], sent)  # no sale ningún dato

    def test_compares_numbers_and_not_letters(self):
        self.assertEqual("0.10.0", self.ask("v0.10.0"))
        self.assertEqual("", self.ask("v0.9.0"))
        self.assertEqual("", self.ask("v0.8.9"))

    def test_strange_answers(self):
        for answer in ("v1.0", "https://malo.example", None, b"[]", b"nada", OSError()):
            self.assertRaises(actualizar.Failed, self.ask, answer)
        self.assertRaises(actualizar.Failed, self.ask, "v9.0.0", 403)


if __name__ == "__main__":
    unittest.main()
