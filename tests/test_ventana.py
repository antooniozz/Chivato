"""La ventana con una búsqueda simulada: los avisos se ven antes de terminar y nada cambia de pantalla solo."""

import gc
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato import filtraciones, gui, ia
from chivato.rules import REVISAR, URGENTE
from chivato.scanner import Area, Finding, Result
from chivato.store import Store
from tests.casos import github


class SlowScanner:
    """Encuentra lo que la prueba le diga y no termina hasta que se lo piden."""

    def __init__(self, progress, cancel, clean_file=None, bad_list=None):
        self.result, self.cancel, self.finish = Result(files=10), cancel, threading.Event()

    def run(self, areas):
        while not self.finish.wait(.01) and not self.cancel.is_set():
            pass
        self.result.areas = [a.key for a in areas]
        self.result.cancelled = self.cancel.is_set()
        return self.result


def finding(name, severity=URGENTE):
    return Finding(rf"C:\Ana\{name}", "github", "token", severity, "home", 1, [1])


class Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (("chivato.gui.Scanner", SlowScanner),
                            ("chivato.scanner.default_areas", lambda: [Area("home", "Mis carpetas", "", [])])):
            patch = mock.patch(name, value)
            patch.start()
            self.addCleanup(patch.stop)
        try:
            self.app = gui.App(Store(Path(tmp.name)))
        except tk.TclError as e:
            self.skipTest(f"sin pantalla: {e}")
        self.addCleanup(self._forget)  # se ejecuta después de cerrar
        self.addCleanup(self.app._close)
        self.errors = []
        self.app.report_callback_exception = lambda *e: self.errors.append(e)
        self.wait(lambda: self.app.areas is not None)
        self.app.begin()
        self.scan = self.app.scan

    def _forget(self):
        # Tk solo deja soltar sus imágenes desde el hilo principal.
        self.app = self.scan = None
        gc.collect()

    def tearDown(self):
        self.assertEqual([], self.errors)

    def wait(self, ready, seconds=5):
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, "no ha llegado a tiempo")
            self.app.update()
            time.sleep(.01)

    def pause(self, seconds=.7):
        end = time.monotonic() + seconds
        self.wait(lambda: time.monotonic() > end)

    def test_list_is_downloaded_only_with_permission(self):
        made = []

        class Fake:
            text, result, cancelled = "Descargando npm: 10%", "", False

            def __init__(self, folder):
                made.append(self)

            def state(self):
                return self.result

            def cancel(self):
                self.cancelled = True

        self.app.show_start()
        with mock.patch("chivato.gui.paquetes.Download", Fake), mock.patch("chivato.gui.messagebox") as box:
            box.askyesno.return_value = False
            self.app._get_list()
            self.assertEqual([], made)
            box.askyesno.return_value = True
            self.app._get_list()
            self.assertIn("10%", self.app.list_row.text.cget("text"))
            self.app._get_list()  # el mismo botón cancela
            self.assertTrue(made[0].cancelled)
            self.app._get_list()
            made[1].result = "error"
            self.wait(lambda: self.app.download is None)
            box.showwarning.assert_called_once()

    def test_start_fits_and_leads_everywhere(self):
        app = self.app
        app.store.data["folders"] = []
        for i in range(20):
            area = app._folder_area(rf"C:\Ana\carpeta {i}")
            app.areas.append(area)
            app.checks[area.key] = tk.BooleanVar(app, True)
        for height in (720, 768, 1080):  # 720 equivale a 1080 con la pantalla al 150 %
            with mock.patch.object(type(app), "winfo_screenheight", lambda _: height):
                app.show_start()
                app.update()
                self.assertLessEqual(app.body.winfo_reqheight() + app.px(36), min(app.px(800), height - app.px(90)), height)
        self.assertIn("y 18 más", app.places.text.cget("text"))
        app.show_places()
        app.update()
        self.assertLess(app.place_view.yview()[1], 1)  # no caben todas, pero se puede bajar
        app.place_view.yview_moveto(1)
        self.assertEqual(1, app.place_view.yview()[1])
        for check in app.checks.values():
            check.set(False)
        app.show_start()
        self.assertIn("Nada marcado", app.places.text.cget("text"))

    def test_back_arrow_and_escape(self):
        app = self.app
        arrow = lambda: [w.cget("text") for w in app.body.winfo_children() if w.winfo_class() == "TButton" and "←" in str(w.cget("text"))]
        self.assertEqual([], arrow())  # buscando: para salir está Cancelar
        app._go_back()
        self.assertEqual("scan", app.screen)
        self.scan.result.findings += [finding(f"{i}.txt") for i in range(60)]
        app.show_results()
        app.update()
        self.assertEqual(["←  Búsqueda"], arrow())
        app.list.canvas.yview_moveto(.5)
        before = app.list.canvas.yview()[0]
        app.show_detail(app.findings[30])
        self.assertEqual(["←  Avisos"], arrow())
        app.focus_force()
        app.event_generate("<Escape>")
        app.update()
        self.assertEqual("results", app.screen)
        self.assertAlmostEqual(before, app.list.canvas.yview()[0], places=2)
        app._go_back()
        self.assertEqual("scan", app.screen)
        for show in (app.show_places, app.show_guards, app.show_leaks):
            show()
            self.assertEqual(["←  Inicio"], arrow())
            app._go_back()
            self.assertEqual("start", app.screen)
        self.assertEqual([], arrow())

    def test_note_plan_and_bait_screens(self):
        app = self.app
        self.scan.result.findings = [finding("a.txt"), finding("b.txt"), finding("c.txt", REVISAR)]
        for f in self.scan.result.findings[:2]:
            f.marks = frozenset({7})
        self.scan.finish.set()
        self.wait(lambda: app.scan is None)
        self.assertEqual(2, len(app.findings))  # a y b son la misma clave
        app.show_detail(app.findings[0])
        everything = lambda w: [w, *(x for child in w.winfo_children() for x in everything(child))]
        links = [w for w in everything(app.body) if w.winfo_class() == "Label" and "underline" in str(w.cget("font"))]
        self.assertIn("b.txt", links[0].cget("text"))
        links[0].event_generate("<Button-1>")
        app.update()
        self.assertEqual("detail", app.screen)

        app.show_start()
        app.store.solve(app.store.findings()[0])
        app.store.solve(app.store.findings()[0])
        app.show_start()
        self.assertIn("▲", app.note.cget("text"))
        app.show_note()
        app.update()
        app.chart.draw(50)
        app.chart.draw()

        app.show_emergency()
        app.update()
        app.plan["net"].set(True)
        app._mark_step()
        self.assertEqual(["net"], Store(app.store.folder).data["emergency"])
        app.show_start()
        self.assertIn("1 paso", app.help_row.text.cget("text"))

    def test_leaks_form(self):
        app, sent = self.app, []
        everything = lambda w: [w, *(x for child in w.winfo_children() for x in everything(child))]
        said = lambda form: " ".join(w.get("1.0", "end") for w in everything(form[2]) if w.winfo_class() == "Text")
        idle = lambda form: "Buscando" not in said(form)
        leaks = [filtraciones.Leak(f"Sitio {i}", "2024", ["contraseña"], True, True) for i in range(8)]
        with (mock.patch.object(filtraciones, "email", lambda a: sent.append(a) or leaks),
              mock.patch.object(filtraciones, "password", lambda v: sent.append(v) or 1234)):
            app.show_leaks()
            app.mail[0].insert(0, "no es un correo")
            app._search_mail()
            self.assertEqual([], sent)
            app.mail[0].delete(0, "end")
            app.mail[0].insert(0, " ana@ejemplo.com ")
            app._search_mail()
            self.wait(lambda: idle(app.mail))
            self.assertIn("8 filtraciones", said(app.mail))
            self.assertNotIn("Sitio 7", said(app.mail))
            next(w for w in everything(app.mail[2]) if w.winfo_class() == "TButton").invoke()
            self.assertIn("Sitio 7", said(app.mail))
            app.word[0].insert(0, "inventada")
            app._search_password()
            self.assertEqual("", app.word[0].get())
            self.wait(lambda: idle(app.word))
            self.assertIn("1.234 veces", said(app.word))
        self.assertEqual(["ana@ejemplo.com", "inventada"], sent)
        for file in Path(app.store.folder).iterdir():
            if file.suffix == ".json":
                self.assertNotIn("ana@", file.read_text("utf-8"))
        with mock.patch.object(filtraciones, "password", mock.Mock(side_effect=filtraciones.Failed("Sin conexión"))):
            app.word[0].insert(0, "x")
            app._search_password()
            app.show_start()  # irse a mitad no rompe nada
            self.pause(.3)
            app.show_leaks()
            app.word[0].insert(0, "x")
            app._search_password()
            self.wait(lambda: idle(app.word))
            self.assertIn("Sin conexión", said(app.word))

    def test_second_opinion(self):
        app, asked, go = self.app, [], threading.Event()
        everything = lambda w: [w, *(x for child in w.winfo_children() for x in everything(child))]
        said = lambda: " ".join(w.get("1.0", "end") for w in everything(app.body) if w.winfo_class() == "Text")
        buttons = lambda: {w.cget("text"): w for w in everything(app.body) if w.winfo_class() == "TButton"}
        self.scan.result.findings = [finding("a.txt")]
        self.scan.finish.set()
        self.wait(lambda: app.scan is None)

        def ask(findings, stop):
            asked.append(len(findings))
            go.wait(5)
            return ia.Answer("Empieza por GitHub.", {findings[0].id: {"opinion": "arreglar", "motivo": "Parece real.", "solucion": "Anúlala."}})
        with mock.patch.object(ia, "ask", ask), mock.patch.object(ia, "login") as login, mock.patch.object(ia, "state", lambda: self.state):
            self.state = ia.MISSING
            app.show_ai()
            self.wait(lambda: "Falta instalar" in said())
            self.state = ia.CLOSED
            buttons()["Ya está"].invoke()
            self.wait(lambda: "Falta entrar" in said())
            login.assert_not_called()
            buttons()["Iniciar sesión"].invoke()
            login.assert_called_once()
            self.state = ia.READY
            buttons()["Ya he entrado"].invoke()
            self.wait(lambda: "listo" in said())
            self.assertEqual([], asked)  # nada se envía sin pulsar
            buttons()["Analizar 1 aviso"].invoke()
            app.show_start()  # sigue aunque se cambie de pantalla
            app.show_ai()
            self.assertIn("pensando", said())
            go.set()
            self.wait(lambda: "Empieza por GitHub." in said())
            self.assertEqual([1], asked)
            app.show_ai_text()
            self.wait(lambda: "a.txt" in said())
            self.assertIn("No las pidas", said())
            app.show_results()
            app.show_detail(app.findings[0])
            self.assertIn("Parece real.", said())
            self.assertEqual("urgente", app.findings[0].severity)  # la opinión no cambia nada

    def test_bait_needs_a_yes_and_a_real_pair(self):
        app, place = self.app, Path(self.app.store.folder) / "x" / "credentials.bak"
        keys = "aws_access_key_id = AKIA" + "Q3EGRT7XWZPL5MNB\naws_secret_access_key = " + "h8Jk2Lm9Qw4Er7Ty1Ui5" + "Op3As6Df0Gh8Zx2Cv4Bn"
        with (mock.patch("chivato.gui.cebo.default", lambda: place), mock.patch.object(app, "clipboard_get", lambda: self.copied),
              mock.patch.object(app, "clipboard_clear") as clear, mock.patch("chivato.gui.messagebox") as box):
            app.show_bait()
            self.copied = "cualquier cosa"
            app._place_bait()
            box.askyesnocancel.assert_not_called()
            self.copied, box.askyesnocancel.return_value = keys, None
            app._place_bait()
            self.assertFalse(place.exists())
            clear.assert_not_called()
            self.assertNotIn(keys[24:44], str(box.mock_calls))  # nunca entera
            box.askyesnocancel.return_value = True
            app._place_bait()
            self.assertTrue(place.exists())
            clear.assert_called_once()
            box.askyesno.return_value = False
            app._remove_bait()
            self.assertTrue(place.exists())
            box.askyesno.return_value = True
            app._remove_bait()
            self.assertFalse(place.exists())
            self.assertIsNone(app.store.data["bait"])

    def test_guards_need_permission(self):
        for name in ("vigilar", "freno"):
            on = []
            with mock.patch("chivato.gui.messagebox") as box, mock.patch.object(gui.freno, "supported", lambda: True), \
                    mock.patch.object(gui.vigilar, "active", lambda: bool(on)), mock.patch.object(gui.freno, "active", lambda: bool(on)), \
                    mock.patch.object(gui.freno, "partial", lambda: False), \
                    mock.patch.object(getattr(gui, name), "install", lambda: on.append(1)), \
                    mock.patch.object(getattr(gui, name), "remove", on.clear):
                self.app.store.data["last"] = {"when": "2026-01-01T00:00:00"}
                self.app.show_guards()
                self.wait(lambda: self.app.guards[name][2] is not None)
                box.askyesno.return_value = False
                self.app._switch(name)
                self.assertEqual([], on)
                box.askyesno.return_value = True
                self.app._switch(name)
                self.wait(lambda: self.app.guards[name][2])
                self.assertEqual("Quitar", str(self.app.guards[name][1].cget("text")))
                self.app._switch(name)
                self.wait(lambda: not self.app.guards[name][2])
                self.assertEqual([], on)
        self.app.store.data["last"] = None

    def test_old_brake_can_be_completed(self):
        done = []
        with mock.patch("chivato.gui.messagebox") as box, mock.patch.object(gui.freno, "supported", lambda: True), \
                mock.patch.object(gui.vigilar, "active", lambda: False), mock.patch.object(gui.freno, "active", lambda: True), \
                mock.patch.object(gui.freno, "partial", lambda: not done), mock.patch.object(gui.freno, "install", lambda: done.append(1)), \
                mock.patch.object(gui.freno, "remove", lambda: self.fail("no había que quitarlo")):
            box.askyesno.return_value = True
            self.app.show_guards()
            button = self.app.guards["freno"][1]
            self.wait(lambda: str(button.cget("text")) == "Completar")
            self.app._switch("freno")
            self.wait(lambda: str(button.cget("text")) == "Quitar")
        self.assertEqual([1], done)

    def test_finding_does_not_change_screen(self):
        self.scan.result.findings.append(finding("a.txt"))
        self.pause()
        self.assertEqual("scan", self.app.screen)
        self.assertIn("a.txt", self.app.latest[0]["text"])
        self.assertIsNone(self.app.store.last)

    def test_browse_while_scanning_then_finish(self):
        self.scan.result.findings.append(finding("a.txt"))
        self.app.show_results()
        self.scan.result.findings += [finding("b.txt"), finding("c.txt", REVISAR)]
        self.wait(lambda: len(self.app.list.rows()) == 2)
        self.assertEqual("results", self.app.screen)
        self.app.show_scan()
        self.pause(.4)
        self.scan.finish.set()
        self.wait(lambda: self.app.screen == "results")
        self.assertEqual(3, len(self.app.findings))

    def test_finish_does_not_close_open_finding(self):
        self.scan.result.findings.append(finding("a.txt"))
        self.app.show_detail(self.scan.result.findings[0])
        self.scan.finish.set()
        self.wait(lambda: self.app.store.last is not None)
        self.pause(.4)
        self.assertEqual("detail", self.app.screen)
        self.app.show_results()
        self.assertEqual(1, len(self.app.list.rows()))

    def test_text_can_be_selected_and_copied(self):
        self.scan.result.findings.append(finding("a.txt"))
        self.app.show_detail(self.scan.result.findings[0])
        self.pause(.2)
        texts = []

        def walk(widget):
            for child in widget.winfo_children():
                if isinstance(child, gui.CopyText):
                    texts.append(child)
                walk(child)
        walk(self.app.body)
        everything = " ".join(t.get("1.0", "end") for t in texts)
        for piece in ("a.txt", "Por qué te aviso", "Qué hacer"):
            self.assertIn(piece, everything)
        path = next(t for t in texts if "a.txt" in t.get("1.0", "end"))
        x, y, _, high = path.bbox("1.0")
        path.event_generate("<Button-1>", x=x, y=y + high // 2)
        path.event_generate("<B1-Motion>", x=x + 60, y=y + high // 2)
        path.event_generate("<ButtonRelease-1>", x=x + 60, y=y + high // 2)
        self.assertGreater(len(path.selection_get()), 3)
        texts[0]._all()
        self.assertEqual(texts[0].get("1.0", "end-1c"), texts[0].selection_get())
        self.app.show_results()
        with mock.patch.object(self.app, "clipboard_clear"), mock.patch.object(self.app, "clipboard_append") as copy:
            self.app._copy(self.app.list.rows())
        self.assertIn("a.txt", copy.call_args[0][0])

    def test_detail_shows_the_start_of_the_key(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "a.ini"
            file.write_text("password=" + "Tr3bol-" + "Verde!92", "utf-8")
            self.app.show_detail(Finding(str(file), "generic", "password", REVISAR, "home"))
            self.pause(.4)

            def words(widget):
                return "".join(w.get("1.0", "end") if isinstance(w, gui.CopyText) else words(w) for w in widget.winfo_children())
            seen = words(self.app.body)
        self.assertIn("password: Tr••••", seen)
        self.assertNotIn("Tr3", seen)

    def test_fix_asks_first(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "a.txt"
            file.write_text(github(), "utf-8")
            f = Finding(str(file), "github", "token", URGENTE, "home")
            self.scan.result.findings.append(f)
            self.app.show_detail(f)
            self.assertNotIn("Borrar archivo", self.buttons())  # aún está buscando
            self.scan.finish.set()
            self.wait(lambda: self.app.store.last is not None)
            self.app.show_detail(f)
            self.assertLessEqual({"Borrar archivo", "¿Sigue activa?", "Anular en GitHub"}, set(self.buttons()))
            with mock.patch.object(gui, "messagebox") as box, mock.patch("chivato.papelera.folders", lambda: []):
                box.askyesno.return_value = False
                self.buttons()["Borrar archivo"].invoke()
                self.buttons()["¿Sigue activa?"].invoke()
                self.assertTrue(file.exists())
                box.askyesno.return_value = True
                self.buttons()["Borrar archivo"].invoke()
            self.assertFalse(file.exists())
            self.assertEqual([], self.app.store.findings())
            self.assertEqual("results", self.app.screen)
            # Git puede seguir mirando la carpeta en segundo plano, y Windows no deja borrarla mientras tanto.
            self.wait(lambda: not any(t.name.endswith("(read)") for t in threading.enumerate()), 20)

    def buttons(self):
        def walk(widget):
            for child in widget.winfo_children():
                if isinstance(child, gui.ttk.Button):
                    yield str(child.cget("text")), child
                yield from walk(child)
        return dict(walk(self.app.body))

    def test_new_version(self):
        self.app.scan = None
        self.app.show_start()
        for answer, asked, text in ((gui.actualizar.New("9.0.0"), True, "la 9.0.0"), (None, False, "Tienes la última"),
                                    (gui.actualizar.Failed("x"), False, "No he podido")):
            with mock.patch.object(gui.actualizar, "newer", side_effect=[answer]), mock.patch.object(gui.webbrowser, "open") as web, \
                    mock.patch.object(gui.messagebox, "askyesno", return_value=True) as ask:
                self.app._look_version()
                self.wait(lambda: not self.app.looking)
            self.assertEqual((asked, asked), (ask.called, web.called))
            self.assertIn(text, self.app.version.cget("text"))

    def test_update_from_the_app(self):
        self.app.scan = None
        self.app.show_start()
        new = gui.actualizar.New("9.0.0", 5, "a" * 64)
        up = gui.actualizar
        for result, closes in ((up.Failed("No es el original"), False), ("C:\\x\\instalador.exe", True)):
            with mock.patch.object(up, "newer", return_value=new), mock.patch.object(up, "can_install", return_value=True), \
                    mock.patch.object(up, "download", side_effect=[result]), mock.patch.object(up, "install") as install, \
                    mock.patch.object(self.app, "_close") as close, mock.patch.object(gui, "messagebox") as box:
                box.askyesno.return_value = False
                self.app._look_version()
                self.wait(lambda: not self.app.looking)
                self.assertFalse(up.download.called)  # sin su permiso no se descarga nada
                box.askyesno.return_value = True
                self.app._look_version()
                self.wait(lambda: up.download.called and not self.app.looking)
                self.assertEqual((closes, closes, not closes), (install.called, close.called, box.showinfo.called))

    def test_update_waits_for_the_search(self):
        up = gui.actualizar
        with mock.patch.object(up, "download", return_value="x"), mock.patch.object(up, "install") as install, mock.patch.object(gui, "messagebox") as box:
            self.assertIsNotNone(self.app.scan)
            self.app._update(up.New("9.0.0", 5, "a" * 64))
            self.wait(lambda: not self.app.looking)
        self.assertFalse(install.called)
        self.assertIn("búsqueda en marcha", box.showinfo.call_args[0][1])

    def test_search_alerts(self):
        found = [Finding(rf"C:\Users\Ana\{name}\a.txt", rule, guide, level, "home", 1, [1]) for name, rule, guide, level in (
            *((f"tienda{n}", "github", "token", URGENTE) for n in range(7)), ("Gestión", "generic", "password", REVISAR))]
        self.app.scan = None
        self.app.store.record(Result(findings=found, areas=["home"]))
        self.app.show_results()
        write = self.app.search.words.set
        write("gestion CONTRASENA")
        self.assertEqual([found[-1].path], [f.path for f in self.app.list.rows()])
        self.assertEqual(REVISAR, self.app.level)  # cambia sola a la gravedad donde está
        self.app.show_detail(found[-1])
        self.app.show_results()
        self.assertEqual("gestion CONTRASENA", self.app.search.get())
        write("ana/tienda3")
        self.assertEqual(1, len(self.app.list.rows()))
        write("nada de nada")
        self.assertEqual([], self.app.list.rows())
        self.app.search.focus_force()
        self.app.update()
        self.app.search.event_generate("<Escape>")
        self.assertEqual(("results", ""), (self.app.screen, self.app.wanted))
        self.app.search.event_generate("<Escape>")
        self.assertEqual("start", self.app.screen)

    def test_see_the_line(self):
        with tempfile.TemporaryDirectory() as folder:
            file, key = Path(folder) / "a.py", github()
            file.write_text(f'a = 1\nt = "{key}"\nb = 2\nu = "{github()}"\n', "utf-8")
            self.app.show_line(Finding(str(file), "github", "token", URGENTE, "home"))
            self.wait(lambda: "Siguiente (1 de 2)" in self.buttons())
            self.buttons()["Siguiente (1 de 2)"].invoke()
            self.assertIn("Siguiente (2 de 2)", self.buttons())
            with mock.patch.object(gui.abrir, "launch") as launch:
                next(b for text, b in self.buttons().items() if text.startswith("Abrir en ")).invoke()
            self.assertEqual((str(file), 4), (launch.call_args[0][0].file, launch.call_args[0][0].line))
            self.app.show_line(Finding(str(file) + "x", "github", "token", URGENTE, "home"))  # ya no existe
            self.app.update()
        self.app.show_start()  # si se cambia de pantalla mientras lee, no pasa nada
        time.sleep(.2)
        self.app.update()

    def test_ignore_similar(self):
        self.scan.result.findings += [finding("web/a.txt", REVISAR), finding("web/b.txt", REVISAR), finding("otra/c.txt", REVISAR)]
        self.scan.finish.set()
        self.wait(lambda: self.app.scan is None)
        self.app.show_results()
        self.app.show_detail(next(f for f in self.app.findings if "a.txt" in f.path))
        self.buttons()["Descartar parecidos"].invoke()
        self.assertEqual("similar", self.app.screen)
        self.buttons()["Solo los de este tipo (2)"].invoke()
        self.assertEqual(["c.txt"], [Path(f.path).name for f in self.app.findings])
        self.buttons()["Ver descartados"].invoke()
        self.assertEqual(3, len(self.app.findings))

    def test_ignore_while_scanning_and_cancel(self):
        self.scan.result.findings.append(finding("a.txt"))
        self.app._ignore(self.scan.result.findings[0])
        self.assertEqual([], self.app.findings)
        self.app.show_scan()
        self.app._stop()
        self.wait(lambda: self.app.screen == "start")
        self.assertIsNone(self.app.store.last)


if __name__ == "__main__":
    unittest.main()
