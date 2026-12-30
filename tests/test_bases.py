"""Bases de datos SQLite: se encuentra lo que hay dentro, no se escribe nada y una base con trampas no hace daño."""

import os
import sqlite3
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from chivato import abrir, arreglar, bases
from chivato.pista import hints
from tests.casos import CLAVE, azar
from tests.test_fuentes import GITHUB, Case


class Databases(Case):
    def base(self, name, *orders):
        path = self.files / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as base, base:
            for order in orders:
                base.execute(*order) if isinstance(order, tuple) else base.execute(order)
        return path

    def read(self, path):
        return "\n".join(text for _, text in bases.texts(str(path)))

    def test_finds_and_covers(self):
        path = self.base("mi app/datos #1.db", "CREATE TABLE usuarios (id INTEGER, email TEXT, password TEXT, foto BLOB)",
                         ("INSERT INTO usuarios VALUES (1, 'ana@ejemplo.com', ?, ?)", (CLAVE, b"\x89PNG\0\0")),
                         "CREATE TABLE ajustes (key TEXT, value TEXT)", ("INSERT INTO ajustes VALUES ('github', ?)", (GITHUB,)))
        before = path.read_bytes()
        found = {f.rule: f for f in self.scan().findings}
        self.assertEqual({"generic", "github"}, set(found))
        self.assertEqual("Está dentro, en la tabla: usuarios.", found["generic"].note)
        self.assertEqual(1, len(hints(found["github"])))
        self.assertNotIn(GITHUB[12:], hints(found["github"])[0])
        place = abrir.places(found["generic"])[0]
        self.assertEqual(("usuarios", ""), (place.title, place.file))  # no se abre en un editor: no es texto
        self.assertNotIn(CLAVE[4:], str(place.rows))
        self.assertEqual([], arreglar.fixes(found["generic"]))
        self.assertEqual((before, [path.name]), (path.read_bytes(), os.listdir(path.parent)))

    def test_settings_join_name_and_value(self):
        path = self.base("a.sqlite", "CREATE TABLE t (key TEXT, value TEXT)", ("INSERT INTO t VALUES ('smtp_password', ?)", (CLAVE,)))
        self.assertEqual("smtp_password: " + CLAVE, self.read(path))
        self.assertEqual(["smtp_password"], self.scan().findings[0].names)

    def test_hashed_passwords_do_not_count(self):
        hashes = ("9dd4e461268c8034f5c8564e155c67a6", "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881",
                  "$2b$12$KIXQ8n0Zb1u1mY7wQ1r0uO3pW8t9l2k4j6h8g0f1d3s5a7q9w1e3r")
        self.base("a.db", "CREATE TABLE u (password TEXT)", *(("INSERT INTO u VALUES (?)", (h,)) for h in hashes))
        self.assertEqual([], self.scan().findings)

    def test_opencode(self):
        text = '{"text":"entra con\\npassword: ' + CLAVE + '\\ny dime"}'
        self.base(".local/share/opencode/opencode.db", "CREATE TABLE part (id TEXT, data TEXT)", ("INSERT INTO part VALUES ('1', ?)", (text,)))
        self.put(".local/share/opencode/auth.json", '{"openai":{"type":"api","key":"' + GITHUB + '"}}')
        found = {f.path.rsplit(os.sep, 1)[1]: f for f in self.scan().findings}
        self.assertEqual("ai_chat", found["opencode.db"].guide)
        self.assertEqual("en su sitio", found["auth.json"].severity.replace("_", " "))

    def test_traps_and_damage(self):
        self.base("vista.db", "CREATE TABLE a (x TEXT)", "CREATE VIEW v AS SELECT load_extension('malo') AS password", "CREATE TABLE \"b\"\"; DROP\" (y TEXT)",
                  ("INSERT INTO \"b\"\"; DROP\" VALUES (?)", (GITHUB,)))
        good = self.base("rota.db", "CREATE TABLE a (x TEXT)", *(("INSERT INTO a VALUES (?)", (azar(900),)) for _ in range(200)))
        data = bytearray(good.read_bytes())
        data[5000:90000] = os.urandom(85000)
        good.write_bytes(data)
        self.put("falsa.db", b"no soy una base")
        self.put("corta.db", b"SQLite format 3\0")
        result = self.scan()
        self.assertEqual({"vista.db"}, {Path(f.path).name for f in result.findings if f.rule == "github"})

    def test_unopenable_does_not_stop_the_search(self):
        self.base("a.db", "CREATE TABLE a (x TEXT)")
        self.put("b.txt", GITHUB)
        with mock.patch.object(bases.sqlite3, "connect", side_effect=bases.sqlite3.OperationalError("x")):
            result = self.scan()
        self.assertEqual((1, 1), (len(result.findings), len(result.unreadable)))

    def test_browser_files_stay_closed(self):
        for name in ("cookies.sqlite", "Key4.db", "places.sqlite"):
            self.base(name, "CREATE TABLE a (password TEXT)", ("INSERT INTO a VALUES (?)", (CLAVE,)))
        self.assertEqual([], self.scan().findings)

    def test_big_one_is_read_in_pieces(self):
        path = self.base("grande.db", "CREATE TABLE a (x TEXT)", *(("INSERT INTO a VALUES (?)", ("hola que tal " * 4000,)) for _ in range(400)),
                         ("INSERT INTO a VALUES (?)", (GITHUB,)))
        start = time.monotonic()
        self.assertEqual(1, len(self.scan().findings))
        self.assertLess(time.monotonic() - start, 15)
        with mock.patch.object(bases, "MAX_TOTAL", 3_000_000):
            self.assertLess(sum(len(t) for _, t in bases.texts(str(path))), 6_000_000)


if __name__ == "__main__":
    unittest.main()
