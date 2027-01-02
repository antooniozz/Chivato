"""La ventanita: inicio, búsqueda, lista de avisos y detalle de cada uno.

La pantalla solo cambia cuando la persona pulsa algo. La única excepción es el final de la búsqueda, y ni
siquiera entonces se cierra un aviso que se esté leyendo.
"""

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import (__version__, abrir, actualizar, arreglar, cebo, comprobar, emergencia, externos, ficha, filtraciones, freno, ia, nota, paquetes, repetidas,
               scanner, vigilar)
from .lista import AlertList, search
from .piezas import CopyText, LevelTile, MenuRow, NoteChart, number, plural, shorten
from .pista import has_hint, hints, mask
from .report import export_text, where, write_report
from .rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE, reason
from .scanner import Area, Finding, Scanner
from .store import Store, ago, counts, coverage_note, data_dir, folders, matches, similar
from .theme import BG, CARD, FONT, LEVELS, LINE, MAIN, MUTED, TEXT, Theme


MANY = 8  # a partir de cuántos avisos merece la pena la casilla de buscar


class App(tk.Tk):
    """La ventana entera. Cada pantalla es un método `show_...` que borra la anterior y dibuja la suya."""

    def __init__(self, store: Store | None = None):
        super().__init__()
        self.store = store or Store()
        self.theme = Theme(self)
        self.px = self.theme.px
        self.title("Chivato")
        self.iconphoto(True, self.theme.mascot["contento"])
        self.configure(bg=BG)
        self.geometry(f"{self.px(480)}x{min(self.px(800), self.winfo_screenheight() - self.px(90))}")
        self.minsize(self.px(440), self.px(560))
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=self.px(22), pady=self.px(18))
        self.screen = ""
        self.areas: list[Area] | None = None
        self.checks: dict[str, tk.BooleanVar] = {}
        self.cancel = threading.Event()
        self.events: queue.Queue = queue.Queue()
        self.finding = False
        self.scan: Scanner | None = None  # solo mientras hay una búsqueda en marcha
        self.level: str | None = None
        self.findings: list[Finding] = []
        self.download: paquetes.Download | None = None
        self.found_open: set[str] = set()
        self.opened: dict[str, set[str]] = {}  # acordeones abiertos en cada gravedad
        self.back = None
        self.ai_busy = False
        self.ai_error = ""
        self.ai_stop = threading.Event()
        self.looking = False  # preguntando si hay versión nueva, o descargándola
        self.update_stop = threading.Event()
        self.wanted = ""  # lo que se está buscando entre los avisos
        self.list_top = 0.0  # por dónde iba la lista al abrir un aviso
        self.bind("<Escape>", self._go_back)
        self.bind("<Alt-Left>", self._go_back)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.show_start()
        if self.store.recovered:
            messagebox.showwarning("Chivato", "No he podido leer la memoria del último escaneo, así que empiezo de cero.")

    # --- piezas -----------------------------------------------------------
    def label(self, parent, text="", size=10, color=TEXT, bold=False, bg=BG, **pack):
        """Un texto que se puede seleccionar y copiar."""
        w = CopyText(parent, text, bg=bg, fg=color, font=(FONT, size, "bold" if bold else "normal"))
        w.pack(fill="x", **pack)
        return w

    def card(self, parent, **pack):
        """Tarjeta blanca redondeada. Devuelve el marco donde va el contenido."""
        outer = ttk.Frame(parent, style="Card.TFrame")
        outer.pack(**{"fill": "x", **pack})
        inner = tk.Frame(outer, bg=CARD)
        inner.pack(fill="both", expand=True, padx=self.px(16), pady=self.px(13))
        return inner

    def header(self, title: str, text: str, mood="contento", color=TEXT):
        """Mascota con un título y una frase al lado."""
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x")
        face = tk.Label(row, image=self.theme.mascot[mood], bg=BG)
        face.pack(side="left", padx=(0, self.px(14)))
        side = tk.Frame(row, bg=BG)
        side.pack(side="left", fill="x", expand=True)
        return face, self.label(side, title, 18, color, bold=True), self.label(side, text, 10, MUTED)

    def button(self, parent, text, command, style="Soft.TButton", **pack):
        """Un botón ya colocado."""
        b = ttk.Button(parent, text=text, command=command, style=style)
        b.pack(**pack)
        return b

    def open(self, screen: str, back: tuple | None = None) -> None:
        """Cambia de pantalla. `back` es (adónde se vuelve, función): pone la flecha arriba a la izquierda."""
        self.screen, self.back = screen, back and back[1]
        for child in self.body.winfo_children():
            child.destroy()
        if back:
            self.button(self.body, "←  " + back[0], back[1], "Back.TButton", anchor="w", pady=(0, self.px(8)))

    def _go_back(self, event=None) -> None:
        """Escape y Alt+Izquierda hacen lo mismo que la flecha de volver."""
        if self.back:
            self.back()

    def report_callback_exception(self, exc, value, tb):
        """Un fallo inesperado se dice, sin detalles: podrían llevar texto de un archivo."""
        messagebox.showerror("Chivato", f"Algo ha fallado: {exc.__name__}. Vuelve a intentarlo.")

    def _close(self) -> None:
        """Al cerrar no queda nada en marcha: ni búsquedas, ni consultas, ni descargas."""
        self.cancel.set()
        ia.stop()
        self.update_stop.set()
        if self.download:
            self.download.cancel()
        for job in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", job)
        self.destroy()

    # --- inicio -----------------------------------------------------------
    def show_start(self) -> None:
        """La pantalla inicial: última búsqueda, nota, menú y el botón Comenzar."""
        self.open("start")
        # Va primero para que, si falta espacio, nunca se corte el botón principal.
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x")
        self.start = self.button(bottom, "Comenzar", self.begin, "Main.TButton", fill="x")
        tk.Label(bottom, text="No borro ni envío nada si no me lo pides tú, aviso por aviso.", bg=BG, fg=MUTED,
                 font=(FONT, 9), bd=0, pady=0).pack(pady=(self.px(7), 0))
        self.version = self._link(bottom, f"Chivato {__version__} · ¿Hay una versión nueva?", self._look_version, back=BG)
        self.version.configure(anchor="center")

        title, text = "¡Hola! Soy Chivato", "Busco contraseñas y claves olvidadas en tu PC y te digo qué hacer con ellas."
        if self.winfo_screenheight() - self.px(90) < self.px(800):  # pantalla baja: el pájaro va al lado
            self.header(title, text)
        else:
            tk.Label(self.body, image=self.theme.mascot["saludo"], bg=BG).pack()
            tk.Label(self.body, text=title, bg=BG, fg=TEXT, font=(FONT, 20, "bold")).pack(pady=(self.px(6), 0))
            tk.Label(self.body, text=text, bg=BG, fg=MUTED, font=(FONT, 10), wraplength=self.px(340)).pack(pady=(self.px(2), 0))

        last = self.store.last
        if last:
            row = tk.Frame(self.body, bg=BG)
            row.pack(fill="x", pady=(self.px(12), self.px(8)))
            side = tk.Frame(row, bg=BG)
            side.pack(side="left")
            tk.Label(side, text="Última búsqueda", bg=BG, fg=TEXT, font=(FONT + " Semibold", 11), bd=0, pady=0).pack(anchor="w")
            tk.Label(side, text=ago(last["when"]), bg=BG, fg=MUTED, font=(FONT, 9), bd=0, pady=0).pack(anchor="w")
            points = self.store.points()
            self.note = self.button(row, f"Tu nota: {points[-1]['note']}{self._arrow(nota.change(points))}   ›", self.show_note, side="right")
            self._tiles(counts(self.store.united()), self._open_level).pack(fill="x")
        else:
            card = self.card(self.body, pady=(self.px(20), 0))
            self.label(card, "Es tu primera vez", 11, bold=True, bg=CARD)
            self.label(card, "Los programas usan claves para entrar en tus cuentas, y a veces quedan copias en archivos "
                             "que ya no recuerdas. No hace falta saber de informática: te lo explico paso a paso.",
                       10, MUTED, bg=CARD, pady=(self.px(2), 0))

        outer = ttk.Frame(self.body, style="Card.TFrame")
        outer.pack(fill="x", pady=(self.px(12), self.px(10)))
        menu = tk.Frame(outer, bg=CARD)
        gap = 3 if self.winfo_screenheight() - self.px(90) < self.px(680) else 8  # sin sitio, las filas se juntan para que quepan todas
        menu.pack(fill="x", padx=self.px(10), pady=self.px(8))
        self.places = MenuRow(menu, self, "\ue721", "Dónde miro", self.show_places, gap)
        self.guard_row = MenuRow(menu, self, "\uea18", "Protección automática", self.show_guards, gap)
        self.list_row = MenuRow(menu, self, "\ue7b8", "Paquetes maliciosos", self._get_list, gap)
        self.help_row = MenuRow(menu, self, "\ue7ba", "Revisar mis filtraciones", self.show_leaks, gap)
        done = len(self.store.data["emergency"])
        self.help_row.set(f"Guía para hackeos: {plural(done, 'paso')} {'hecho' if done == 1 else 'hechos'}" if done else
                          "Tu correo, tus contraseñas y guía para hackeos")
        self.ai_row = MenuRow(menu, self, "\ue8bd", "Revisar con IA", self.show_ai, gap)
        self.ai_row.set("Claude te da una segunda opinión, sin ver tus claves")
        for i, row in enumerate((self.places, self.guard_row, self.list_row, self.help_row, self.ai_row)):
            if i:
                tk.Frame(menu, bg=LINE, height=1).pack(fill="x", padx=(self.px(60), self.px(8)))
            row.pack(fill="x")
        self.guard_row.set("Revisión semanal y freno en Git")
        self._in_background(lambda: [vigilar.active(), freno.active()], self._draw_guard)
        self._draw_list()

        if self.areas is None:
            self.start.state(["disabled"])
            self.places.set("Mirando qué carpetas tienes...")
            if not self.finding:
                self.finding = True
                threading.Thread(target=self._find_areas, daemon=True).start()
                self.after(100, self._wait_areas)
        else:
            self._draw_places()

    def _look_version(self) -> None:
        """Mira si hay una versión nueva y, si la hay, ofrece instalarla."""
        if not self.looking:
            self.looking = True
            self.version.configure(text="Mirándolo...")
            self._in_background(self._ask_version, self._say_version)

    @staticmethod
    def _ask_version() -> tuple[actualizar.New | str | None, bool]:
        """(versión nueva o la frase del fallo, ¿ha ido bien?)."""
        try:
            return actualizar.newer(), True
        except actualizar.Failed as e:
            return str(e), False

    def _say_version(self, answer) -> None:
        """Cuenta el resultado. Si ya se ha cambiado de pantalla, no molesta."""
        self.looking = False
        if self.screen != "start" or not self.version.winfo_exists():
            return
        new, fine = answer if len(answer) == 2 else (answer[0], False)
        if not fine:
            self.version.configure(text="No he podido mirarlo. Pulsa para probar otra vez")
        elif not new:
            self.version.configure(text=f"Chivato {__version__} · Tienes la última versión")
        else:
            self.version.configure(text=f"Hay una versión nueva: la {new.number}")
            start = f"Tienes la {__version__} y ya está la {new.number}. "
            if new.digest and actualizar.can_install():
                if messagebox.askyesno("Chivato", f"{start}\n\nLa descargo de GitHub ({new.size / 2 ** 20:.0f} MB), compruebo que es la original y la instalo. "
                                       "Chivato se cerrará y se volverá a abrir solo.\n\nNo pierdes tus avisos ni lo que has descartado.\n\n"
                                       "¿Actualizo ahora?", parent=self):
                    self._update(new)
            elif messagebox.askyesno("Chivato", f"{start}\n\nPara actualizar, descarga el instalador y ábrelo con Chivato cerrado. No pierdes tus "
                                     "avisos ni lo que has descartado.\n\n¿Abro la página?", parent=self):
                webbrowser.open(actualizar.PAGE)

    def _update(self, new: actualizar.New) -> None:
        """Descarga la versión nueva sin parar la ventana y, si es la original, la instala."""
        self.looking = True
        done = [0.0]

        def say(text: str) -> None:
            if self.screen == "start" and self.version.winfo_exists():
                self.version.configure(text=text)

        def work() -> list:
            try:
                return [actualizar.download(new, self.update_stop, lambda part: done.__setitem__(0, part)), ""]
            except actualizar.Failed as e:
                return ["", str(e)]

        def tick() -> None:
            if self.looking:
                say(f"Descargando la {new.number}... {done[0]:.0%}")
                self.after(200, tick)

        def ready(answer: list) -> None:
            self.looking = False
            path, error = answer if len(answer) == 2 else ("", answer[0])
            say(f"Hay una versión nueva: la {new.number}")
            if path and self.scan:  # no se corta una búsqueda a medias
                error = "La versión nueva está lista, pero hay una búsqueda en marcha. Cuando termine, vuelve a pulsar en el enlace de abajo."
            if path and not error:
                try:
                    actualizar.install(path)
                    self._close()
                    return
                except actualizar.Failed as e:
                    error = str(e)
            messagebox.showinfo("Chivato", error, parent=self)
        self._in_background(work, ready)
        tick()

    @staticmethod
    def _arrow(change: int) -> str:
        """Lo que ha subido o bajado la nota."""
        return f"  ▲ {change}" if change > 0 else f"  ▼ {-change}" if change < 0 else ""

    def _open_level(self, level: str) -> None:
        """Abre los avisos por la gravedad pulsada."""
        self.wanted = ""
        self.level = level
        self.show_results()

    def _tiles(self, c: dict, command) -> tk.Frame:
        """Las tres tarjetas de gravedad, iguales en el inicio y en los avisos."""
        frame = tk.Frame(self.body, bg=BG)
        self.tiles = {}
        for i, level in enumerate(LEVELS):
            frame.columnconfigure(i, weight=1, uniform="tiles")
            tile = self.tiles[level] = LevelTile(frame, self, level, lambda x=level: command(x))
            tile.set(c[level], False)
            tile.grid(row=0, column=i, sticky="ew", padx=(self.px(8) if i else 0, 0))
        return frame

    def _draw_guard(self, found: list) -> None:
        """La frase de la protección automática en el menú."""
        if self.screen != "start" or len(found) != 2 or not self.guard_row.winfo_exists():
            return
        week, brake = found
        self.guard_row.set("Activada: revisión semanal y freno en Git" if week and brake else "Activada solo la revisión semanal" if week
                           else "Activado solo el freno en Git" if brake else "Apagada: revisión semanal y freno en Git")

    def _draw_places(self) -> None:
        """Resumen de los sitios marcados."""
        short = {"programs": "navegador", "terminal": "terminal", "home": "tus carpetas", "trash": "papelera", "drive": "otras carpetas",
                 "wsl": "Ubuntu"}
        names = [short.get(a.key, shorten(a.label, 16)) for a in self.areas if self.checks[a.key].get()]
        text = ", ".join(names[:3]) + (f" y {len(names) - 3} más" if len(names) > 3 else "")
        self.places.set(text[:1].upper() + text[1:] if names else "Nada marcado. Elige al menos un sitio")

    def _find_areas(self) -> None:
        """Mira qué carpetas hay. En otro hilo, porque preguntar por Ubuntu tarda."""
        try:
            self.events.put(("areas", scanner.default_areas()))
        except Exception as e:  # el hilo no puede morir en silencio
            self.events.put(("error", type(e).__name__))

    def _wait_areas(self) -> None:
        """Recoge las carpetas y recupera lo que se marcó la última vez."""
        try:
            kind, value = self.events.get_nowait()
        except queue.Empty:
            self.after(100, self._wait_areas)
            return
        self.areas = value if kind == "areas" else []
        for folder in self.store.data["folders"]:
            self.areas.append(self._folder_area(folder))
        chosen, offered = self.store.data["selected"], [*self.store.data["offered"], *self.checks]
        offered += [a.key for a in self.areas if a.key.startswith("folder:")]
        for a in self.areas:
            self.checks[a.key] = tk.BooleanVar(self, a.key in chosen if chosen is not None and a.key in offered else a.key != "wsl")
        if self.screen == "start":  # puede haber pasado ya a los avisos
            self.start.state(["!disabled"])
            self._draw_places()

    @staticmethod
    def _folder_area(path: str) -> Area:
        """La zona de una carpeta añadida a mano."""
        return Area("folder:" + path.lower(), os.path.basename(path.rstrip("\\/")) or path, path, [path])

    def show_places(self) -> None:
        """Todos los sitios, con desplazamiento: puede haber muchos o la pantalla ser baja."""
        if self.areas is None:
            return
        self.open("places", ("Inicio", self.show_start))
        self.button(self.body, "Listo", self.show_start, "Main.TButton", side="bottom", fill="x")
        self.header("¿Dónde miro?", "Marca los sitios donde quieres que busque. Cuantos más, más tardo.")
        box = self.card(self.body, pady=self.px(14), fill="both", expand=True)
        self.button(box, "Añadir otra carpeta", self._add_folder, "CardSoft.TButton", side="bottom", anchor="w", pady=(self.px(10), 0))
        inside = self._scroll(box)
        for a in self.areas:
            row = tk.Frame(inside, bg=CARD, cursor="hand2")
            row.pack(fill="x", pady=(0, self.px(12)))
            check = ttk.Checkbutton(row, text=a.label, variable=self.checks[a.key])
            check.pack(anchor="w")
            hint = tk.Label(row, text=shorten(a.hint, 54), bg=CARD, fg=MUTED, font=(FONT, 9), bd=0, pady=0)
            hint.pack(anchor="w", padx=(self.px(28), 0))
            for w in (row, hint):  # vale pulsar en toda la fila, no solo en la casilla
                w.bind("<Button-1>", lambda e, c=check: c.invoke())
        self._reach(inside)

    def _scroll(self, parent, bg=CARD) -> tk.Frame:
        """Hueco con desplazamiento. Después de llenarlo hay que llamar a `_reach`."""
        view = tk.Canvas(parent, bg=bg, highlightthickness=0, bd=0, width=1, height=1, yscrollincrement=self.px(20))
        bar = ttk.Scrollbar(parent, command=view.yview, style=("" if bg == CARD else "Page.") + "Thin.Vertical.TScrollbar")
        view.configure(yscrollcommand=bar.set)
        view.pack(side="left", fill="both", expand=True)
        inside = tk.Frame(view, bg=bg)
        item = view.create_window(0, 0, anchor="nw", window=inside)

        def fit(event=None) -> None:
            view.itemconfigure(item, width=view.winfo_width())
            view.configure(scrollregion=(0, 0, 1, max(inside.winfo_reqheight(), view.winfo_height())))
            needed = inside.winfo_reqheight() > view.winfo_height() > 1
            if needed and not bar.winfo_manager():
                bar.pack(side="right", fill="y", padx=(self.px(4), 0), before=view)
            elif not needed and bar.winfo_manager():
                bar.pack_forget()
        view.bind("<Configure>", fit)
        inside.bind("<Configure>", fit)
        self.place_view = view
        return inside

    def _reach(self, inside: tk.Frame) -> None:
        """La rueda funciona encima de cualquier pieza, y con el tabulador se ve siempre dónde se está."""
        view = self.place_view

        def wheel(event) -> str:
            view.yview_scroll(int(-event.delta / 40), "units")
            return "break"

        def reveal(event) -> None:
            w, total = event.widget, max(inside.winfo_reqheight(), 1)
            top = w.winfo_rooty() - inside.winfo_rooty()
            if top < view.canvasy(0):
                view.yview_moveto(top / total)
            elif top + w.winfo_height() > view.canvasy(view.winfo_height()):
                view.yview_moveto((top + w.winfo_height() - view.winfo_height()) / total)

        def bind(w) -> None:
            w.bind("<MouseWheel>", wheel)
            if w.winfo_class() in ("TButton", "TCheckbutton", "Entry"):
                w.bind("<FocusIn>", reveal)
            for child in w.winfo_children():
                bind(child)
        view.bind("<MouseWheel>", wheel)
        bind(inside)

    def _draw_list(self) -> None:
        """La lista de paquetes maliciosos: si está, de cuándo es y cómo va la descarga."""
        if self.screen != "start" or not self.list_row.winfo_exists():
            return
        known = paquetes.info(self.store.folder)
        if self.download:
            text = f"{self.download.text} · Pulsa para cancelar"
        elif known:
            old = (date.today() - known[0]).days > paquetes.OLD
            text = f"Lista del {known[0]:%d/%m/%Y}" + (" · Conviene actualizarla" if old else "")
        else:
            text = "Falta descargar la lista para buscarlos"
        self.list_row.set(text)

    def _get_list(self) -> None:
        """Descarga la lista de paquetes, o la cancela si ya estaba en ello."""
        if self.download:
            self.download.cancel()
            self.download = None
        elif messagebox.askyesno("Chivato", f"Voy a descargar la lista pública de paquetes y extensiones maliciosos: {paquetes.SIZE}. Al acabar "
                                 "me quedo solo con los nombres, que ocupan mucho menos.\n\nLa comparo aquí, en tu PC: no envío a nadie qué "
                                 "tienes instalado.\n\n¿La descargo?", default="no", parent=self):
            self.download = paquetes.Download(self.store.folder)
            self.after(300, self._watch_list)
        self._draw_list()

    def _watch_list(self) -> None:
        """Mira cada poco cómo va la descarga."""
        if not self.download:
            return
        state = self.download.state()
        if state:
            self.download = None
            if state == "error":
                messagebox.showwarning("Chivato", "No he podido descargar la lista. Comprueba la conexión y el espacio libre, y vuelve "
                                       "a intentarlo. Lo demás funciona igual.", parent=self)
            elif self.scan:
                messagebox.showinfo("Chivato", "Ya tengo la lista. La usaré en la próxima búsqueda.", parent=self)
        else:
            self.after(300, self._watch_list)
        self._draw_list()

    def _add_folder(self) -> None:
        """Añade una carpeta a los sitios donde mirar."""
        path = filedialog.askdirectory(parent=self, title="Elige una carpeta")
        if not path:
            return
        path = os.path.normpath(path)
        area = self._folder_area(path)
        if area.key not in self.checks:
            self.areas.append(area)
            self.store.data["folders"].append(path)
        self.checks[area.key] = tk.BooleanVar(self, True)
        self.show_places()
        self.update_idletasks()
        self.place_view.yview_moveto(1)  # la nueva está al final

    # --- protección automática --------------------------------------------
    def show_guards(self) -> None:
        """La pantalla de protección automática: revisión semanal, freno en Git y clave cebo."""
        self.open("guards", ("Inicio", self.show_start))
        self.header("Protección automática", "Para no tener que acordarte de mí. Tú decides qué se activa.")
        box = tk.Frame(self.body, bg=BG)
        box.pack(fill="both", expand=True, pady=(self.px(12), 0))
        inside = self._scroll(box, BG)
        self.guards = {}
        for name, title, text in (
                ("vigilar", "Revisión semanal", "Los lunes a las 12:00, o cuando vuelvas a encender el PC, busco en los mismos sitios que la "
                                                "última vez. Va en segundo plano y solo te aviso si hay algo nuevo."),
                ("freno", "Freno en Git", "Si vas a guardar en Git un archivo con una clave, o a subirla a internet, lo paro y te digo en qué "
                                          "línea está. Vale para todos tus proyectos de Windows y no cambia nada dentro de ellos.")):
            card = self.card(inside, pady=(0, self.px(12)))
            self.label(card, title, 12, bold=True, bg=CARD)
            state = self.label(card, "Mirando si está activado...", 10, MUTED, bg=CARD)
            self.label(card, text, 10, bg=CARD, pady=(self.px(6), 0))
            button = self.button(card, "Activar", lambda n=name: self._switch(n), "CardSoft.TButton", anchor="w", pady=(self.px(10), 0))
            button.state(["disabled"])
            self.guards[name] = [state, button, None]
        bait = self.store.data["bait"]
        how = cebo.state(bait) if bait else ""
        card = self.card(inside)
        self.label(card, "Clave cebo", 12, bold=True, bg=CARD)
        self.label(card, {"": "Sin poner", "ok": "●  Puesta", "changed": "Alguien ha cambiado el archivo", "missing": "El archivo ya no está"}[how],
                   10, LEVELS[EN_SU_SITIO][2] if how == "ok" else LEVELS[URGENTE][2] if how else MUTED, bg=CARD)
        self.label(card, "Una clave falsa que dejo a la vista. Si un ladrón la coge y la usa, te llega un correo y sabes que alguien ha "
                         "entrado en tu PC.", 10, bg=CARD, pady=(self.px(6), 0))
        self.button(card, "Ver el cebo" if bait else "Preparar el cebo", self.show_bait, "CardSoft.TButton", anchor="w", pady=(self.px(10), 0))
        self._reach(inside)
        self._look_guards()

    def _look_guards(self) -> None:
        """Pregunta si están activados y pone el botón que toca."""
        # Preguntar a Windows y a Git tarda un poco: en otro hilo.
        def show(found) -> None:
            if self.screen != "guards":
                return
            old = len(found) == 3 and found[2]  # el freno de una versión anterior, que no mira las subidas
            for name, on in zip(("vigilar", "freno"), found[:2] if len(found) == 3 else (None, None)):
                state, button, _ = self.guards[name]
                self.guards[name][2] = on
                state.set("●  Activado" if on else "No he podido comprobarlo" if on is None else "Apagado")
                state.configure(fg=LEVELS[EN_SU_SITIO][2] if on else MUTED)
                button.configure(text="Quitar" if on else "Activar")
                button.state(["disabled" if on is None else "!disabled"])
            if old:
                self.guards["freno"][2] = False
                self.guards["freno"][0].set("Activado al guardar, pero no al subir")
                self.guards["freno"][1].configure(text="Completar")
        self._in_background(lambda: [vigilar.active(), freno.active(), freno.partial()], show)

    def _switch(self, name: str) -> None:
        """Activa o quita una protección, siempre preguntando antes de activarla."""
        guard, on = {"vigilar": vigilar, "freno": freno}[name], self.guards[name][2]
        if not on:
            if name == "vigilar" and not self.store.last:
                messagebox.showinfo("Chivato", "Haz antes una primera búsqueda, para saber qué es nuevo y qué no.", parent=self)
                return
            if name == "freno" and not freno.supported():
                messagebox.showinfo("Chivato", "Hace falta tener instalada una versión reciente de Git. Actualízalo y vuelve a intentarlo.",
                                    parent=self)
                return
            ask = {"vigilar": "Voy a añadir una tarea a Windows que me abra una vez a la semana, sin permisos especiales.",
                   "freno": "Voy a añadir a la configuración general de Git una línea para que me pregunte antes de cada guardado y de cada subida."}[name]
            if not messagebox.askyesno("Chivato", ask + "\n\nPuedes quitarlo aquí cuando quieras. ¿Lo activo?", default="no", parent=self):
                return
        try:
            guard.remove() if on else guard.install()
        except (OSError, subprocess.SubprocessError):
            messagebox.showwarning("Chivato", "No he podido cambiarlo. Puede que tu empresa o el antivirus lo impidan.", parent=self)
        self._look_guards()

    # --- clave cebo -------------------------------------------------------
    def show_bait(self) -> None:
        """La pantalla de la clave cebo: cómo prepararla o, si ya está, cómo va."""
        self.open("bait", ("Protección", self.show_guards))
        self.header("Clave cebo", "Una trampa para ladrones: solo salta si alguien la usa.")
        box = tk.Frame(self.body, bg=BG)
        box.pack(fill="both", expand=True, pady=(self.px(12), 0))
        inside = self._scroll(box, BG)
        bait = self.store.data["bait"]
        if bait:
            how = cebo.state(bait)
            card = self.card(inside, pady=(0, self.px(12)))
            self.label(card, {"ok": "Está puesta", "changed": "Alguien ha cambiado el archivo", "missing": "El archivo ya no está"}[how], 12,
                       TEXT if how == "ok" else LEVELS[URGENTE][2], bold=True, bg=CARD)
            path = self.label(card, bait["path"], 9, MUTED, bg=CARD, pady=(self.px(2), 0))
            path.configure(font=("Consolas", 9), wrap="char")
            self.label(card, "Puesta " + ago(bait["when"]) + ". " + (
                "No uses esa clave: te llegaría un aviso falso. En las búsquedas no la cuento." if how == "ok" else
                "Si no has sido tú, conviene seguir la guía para hackeos."), 10, bg=CARD, pady=(self.px(6), 0))
            self.button(card, "Quitar el cebo", self._remove_bait, "CardSoft.TButton", anchor="w", pady=(self.px(10), 0))
            card = self.card(inside)
            self.label(card, "Si te llega el correo", 12, bold=True, bg=CARD)
            self.label(card, "Comprueba que viene de Canarytokens y no pulses sus enlaces. Si no has usado tú la clave, alguien ha copiado tus archivos.",
                       10, bg=CARD, pady=(self.px(2), 0))
            self.button(card, "Guía para hackeos", self.show_emergency, "CardMain.TButton", anchor="w", pady=(self.px(10), 0))
        else:
            for title, text, label, command in (
                    ("1.  Créala en Canarytokens", "Es un servicio gratuito, de otra empresa. Elige «AWS keys», escribe tu correo y, como recordatorio, "
                     "«Cebo de mi PC». Tu correo se lo das tú a ellos; yo no lo veo.", "Abrir Canarytokens", lambda: webbrowser.open(cebo.SITE)),
                    ("2.  Copia lo que te den", "Copia el texto entero, con sus dos claves. No uses nunca unas claves tuyas de verdad.", "", None),
                    ("3.  Déjame ponerla", "La guardo en un archivo que parece olvidado, donde suelen mirar los ladrones. No toco ninguno tuyo.",
                     "Pegar y ponerla", self._place_bait)):
                card = self.card(inside, pady=(0, self.px(12)))
                self.label(card, title, 12, bold=True, bg=CARD)
                self.label(card, text, 10, bg=CARD, pady=(self.px(2), 0))
                if label:
                    self.button(card, label, command, "CardMain.TButton" if command == self._place_bait else "CardSoft.TButton", anchor="w",
                                pady=(self.px(10), 0))
        self._reach(inside)

    def _place_bait(self) -> None:
        """Lee la clave copiada, confirma dónde ponerla y la pone."""
        try:
            keys = cebo.parse(self.clipboard_get())
        except tk.TclError:  # vacío, o una imagen
            keys = None
        if not keys:
            messagebox.showinfo("Chivato", "No veo la clave en lo que has copiado. En Canarytokens, copia el texto entero con sus dos claves "
                                "y vuelve aquí.", parent=self)
            return
        path = cebo.default()
        answer = messagebox.askyesnocancel("Chivato", f"He leído una clave que empieza por {keys[0][:8]}. ¿Es la que te acaba de dar Canarytokens? Si es tuya "
                                           f"de verdad, pulsa Cancelar.\n\nLa pondré en:\n{path}\n\nSí: ponerla ahí.\nNo: elegir otra carpeta.", parent=self)
        if answer is None:
            return
        if not answer:
            folder = filedialog.askdirectory(parent=self, title="Elige dónde poner el cebo")
            if not folder:
                return
            path = Path(os.path.normpath(folder)) / "claves-aws.txt"
        try:
            self.store.data["bait"] = cebo.place(keys, path)
        except cebo.CannotPlace as e:
            messagebox.showwarning("Chivato", str(e), parent=self)
            return
        self.store.save()
        self.clipboard_clear()  # ya no hace falta, y pegada por error haría saltar el aviso
        self.show_bait()

    def _remove_bait(self) -> None:
        """Quita el cebo. Si alguien cambió el archivo, no lo borra."""
        bait = self.store.data["bait"]
        if cebo.state(bait) == "ok" and not messagebox.askyesno("Chivato", f"Voy a borrar este archivo:\n{bait['path']}\n\n¿Quito el cebo?", default="no",
                                                                parent=self):
            return
        try:
            gone = cebo.remove(bait)
        except OSError:
            messagebox.showwarning("Chivato", "No he podido borrarlo. Puede que lo tenga abierto otro programa.", parent=self)
            return
        self.store.data["bait"] = None
        self.store.save()
        if not gone and os.path.exists(bait["path"]):
            messagebox.showinfo("Chivato", "Dejo de vigilarlo, pero no lo borro porque ha cambiado y podría tener algo tuyo.", parent=self)
        self.show_bait()

    # --- mis filtraciones -------------------------------------------------
    def show_leaks(self) -> None:
        """La pantalla de filtraciones: correo, una contraseña o todo lo encontrado."""
        self.open("leaks", ("Inicio", self.show_start))
        self.header("Revisar mis filtraciones", "Mira si tu correo, tus contraseñas o tus claves andan por internet.")
        box = tk.Frame(self.body, bg=BG)
        box.pack(fill="both", expand=True, pady=(self.px(12), 0))
        inside = self._scroll(box, BG)

        outer = ttk.Frame(inside, style="Card.TFrame")
        outer.pack(fill="x", pady=(0, self.px(14)))
        guide = MenuRow(outer, self, "\ue7ba", "Guía para hackeos", self.show_emergency)
        guide.pack(fill="x", padx=self.px(10), pady=self.px(8))
        done, total = self.store.data["emergency"], emergencia.steps(self.store.findings())
        ready = sum(s.key in done for s in total)
        guide.set(f"{ready} de {len(total)} pasos hechos" if ready else "Si crees que te han robado, empieza por aquí")

        card = self.card(inside, pady=(0, self.px(14)))
        self._heading(card, "Tu correo")
        self._note(card, f"Al pulsar Buscar se lo envío a {filtraciones.EMAILS}, un servicio gratuito, por una conexión segura. Yo no lo guardo.")
        self.mail = self._form(card, "Buscar", self._search_mail)

        card = self.card(inside, pady=(0, self.px(14)))
        self._heading(card, "Una contraseña")
        self._note(card, f"No sale de tu PC: a {filtraciones.PASSWORDS} solo le envío 5 caracteres de su huella, que comparten miles de contraseñas.")
        self.word = self._form(card, "Comprobar", self._search_password, "•")

        card = self.card(inside)
        self._heading(card, "Todo lo que he encontrado en tu PC")
        self._note(card, f"Compruebo las contraseñas como la de arriba. Las claves largas de programas, en {filtraciones.KEYS}, que vigila lo que se "
                         "publica en GitHub: le envío su huella, de la que no se pueden sacar.")
        button = self.button(card, "Comprobar todas", self._search_mine, "CardSoft.TButton", anchor="w")
        result = tk.Frame(card, bg=CARD)
        result.pack(fill="x")
        self.all_mine = [None, button, result]
        if not any(has_hint(f) for f in self.store.findings()):
            button.state(["disabled"])
            self._say(result, "No tengo ninguna. Haz antes una búsqueda en tu PC." if not self.store.last else "No hay ninguna en tus avisos.", MUTED)
        self.leaks_inside = inside
        self._reach(inside)

    def _heading(self, card, text: str, color=TEXT) -> None:
        """El título de una tarjeta."""
        self.label(card, text, 13, color, True, bg=CARD, pady=(self.px(2), self.px(6)))

    def _note(self, card, text: str) -> None:
        """La explicación en gris de una tarjeta."""
        self.label(card, text, 10, MUTED, bg=CARD, pady=(0, self.px(10)))

    def _pair(self, card, first: tuple, second: tuple) -> None:
        """Dos botones, uno al lado del otro."""
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", pady=(self.px(2), self.px(4)))
        self.button(row, *first, "CardMain.TButton", side="left")
        self.button(row, *second, "CardSoft.TButton", side="left", padx=(self.px(10), 0))

    def _line(self, card) -> None:
        """Una raya para separar."""
        tk.Frame(card, bg=LINE, height=1).pack(fill="x", pady=self.px(12))

    def _form(self, card, text: str, command, hide: str = "") -> list:
        """Una casilla con su botón. Da [casilla, botón, hueco para la respuesta]."""
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        button = self.button(row, text, command, "CardMain.TButton", side="right", padx=(self.px(8), 0))
        entry = tk.Entry(row, show=hide, font=(FONT, 11), fg=TEXT, bg="#ffffff", insertbackground=TEXT, relief="flat", bd=self.px(6), width=1,
                         highlightthickness=1, highlightbackground="#6b8a85", highlightcolor=MAIN, selectbackground=MAIN, selectforeground="#ffffff")
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: button.invoke())
        result = tk.Frame(card, bg=CARD)
        result.pack(fill="x")
        return [entry, button, result]

    def _say(self, result, text: str, color=TEXT, bold=False) -> None:
        """Una línea de respuesta debajo de un formulario."""
        self.label(result, text, 10, color, bold, bg=CARD, pady=(self.px(8), 0))

    def _look_up(self, form: list, work, draw) -> None:
        """Pregunta en otro hilo y pinta la respuesta, si la pantalla sigue abierta."""
        _, button, result = form
        for child in result.winfo_children():
            child.destroy()
        self._say(result, "Buscando...", MUTED)
        button.state(["disabled"])

        def ask():
            try:
                return "ok", work()
            except filtraciones.Failed as e:
                return "failed", str(e)
            except Exception:
                return "failed", "Algo ha fallado y no he podido comprobarlo."

        def show(answer) -> None:
            if not result.winfo_exists():
                return
            button.state(["!disabled"])
            for child in result.winfo_children():
                child.destroy()
            if answer[0] == "ok":
                draw(result, answer[1])
            else:
                self._say(result, answer[1])
            self._reach(self.leaks_inside)
        self._in_background(ask, show)

    def _search_mail(self) -> None:
        """Busca el correo escrito."""
        address = self.mail[0].get().strip()
        if not filtraciones.is_email(address):
            for child in self.mail[2].winfo_children():
                child.destroy()
            self._say(self.mail[2], "Escribe un correo completo, como ana@ejemplo.com.")
            return
        self._look_up(self.mail, lambda: filtraciones.email(address), self._draw_leaks)

    def _draw_leaks(self, result, leaks: list, most: int = 5) -> None:
        """Las filtraciones de un correo, de cinco en cinco."""
        for child in result.winfo_children():
            child.destroy()
        if not leaks:
            self._say(result, "●  No aparece en las filtraciones conocidas", LEVELS[EN_SU_SITIO][2], True)
            self._say(result, "Buena señal, aunque puede haber filtraciones que nadie ha publicado.", MUTED)
            return
        with_key = sum(x.password for x in leaks)
        self._say(result, f"●  Aparece en {number(len(leaks))} {'filtración' if len(leaks) == 1 else 'filtraciones'}", LEVELS[URGENTE][2], True)
        self._say(result, (f"En {number(with_key)} iba también una contraseña. Cámbiala en esos sitios y en cualquier otro donde uses la misma." if with_key else
                           "En ninguna consta tu contraseña. Desconfía de los correos y llamadas que usen esos datos."))
        for x in leaks[:most]:
            self.label(result, x.name + (f"  ·  {x.year}" if x.year else ""), 10, bold=True, bg=CARD, pady=(self.px(8), 0))
            self.label(result, "Se filtró: " + ", ".join(["correo", *x.data]) + (". Contraseña fácil de leer" if x.password and x.readable else "") + ".",
                       9, MUTED, bg=CARD)
        if len(leaks) > most:
            def more() -> None:
                self._draw_leaks(result, leaks, most + 20)
                self._reach(self.leaks_inside)
            self.button(result, f"Ver más ({number(len(leaks) - most)})", more, "CardSoft.TButton", anchor="w", pady=(self.px(10), 0))
        self.label(result, f"Datos de {filtraciones.EMAILS}.", 9, MUTED, bg=CARD, pady=(self.px(8), 0))

    def _search_password(self) -> None:
        """Comprueba la contraseña escrita y la borra de la casilla."""
        value = self.word[0].get()
        if not value:
            return
        self.word[0].delete(0, "end")  # no se queda a la vista ni en la casilla

        def draw(result, times: int) -> None:
            if times:
                self._say(result, f"●  Está filtrada: se ha visto {number(times)} {'vez' if times == 1 else 'veces'}", LEVELS[URGENTE][2], True)
                self._say(result, "No la uses más. Cámbiala en todos los sitios donde la tengas.")
            else:
                self._say(result, "●  No está en las filtraciones conocidas", LEVELS[EN_SU_SITIO][2], True)
                self._say(result, "Aun así, no la repitas en varios sitios.", MUTED)
        self._look_up(self.word, lambda: filtraciones.password(value), draw)

    def _search_mine(self) -> None:
        """Comprueba todas las contraseñas y claves de los avisos."""
        def draw(result, answer) -> None:
            found = answer.found
            for text in answer.failed:
                self._say(result, text)
            looked = " y ".join(filter(None, (plural(answer.passwords, "contraseña") if answer.passwords else "", plural(answer.keys, "clave") + (
                " de programas" if answer.keys != 1 else " de programa") if answer.keys else "")))
            if not looked:
                if not answer.failed:
                    self._say(result, "No encuentro ninguna que pueda comprobar.", MUTED)
                return
            self._say(result, "●  " + (f"{number(len(found))} {'está filtrada' if len(found) == 1 else 'están filtradas'}" if found else
                                       "Ninguna está en las filtraciones conocidas"), LEVELS[URGENTE if found else EN_SU_SITIO][2], True)
            self._say(result, f"He mirado {looked}." + (f" Quedan {number(answer.left)} por mirar: son más de las que puedo comprobar a la vez."
                                                         if answer.left else ""), MUTED)
            for f, value, times, url in found[:12]:
                self._line(result)
                self._link(result, mask(value), lambda f=f: self.show_detail(f), 10)
                self.label(result, f"{number(times)} {'vez' if times == 1 else 'veces'}  ·  {Path(f.shown or f.path).name}", 10, MUTED, bg=CARD, pady=(self.px(3), 0))
                if url:
                    self._link(result, "Ver dónde está publicada", lambda url=url: webbrowser.open(url))
            if found:
                self._line(result)
            if len(found) > 12:
                self._say(result, f"Y {number(len(found) - 12)} más.", MUTED)
            if found:
                self._say(result, "Pulsa una para ver dónde está. Cámbiala o anúlala en su servicio: borrar el archivo no basta.", MUTED)
        found = self.store.findings()
        self._look_up(self.all_mine, lambda: filtraciones.mine(found), draw)

    def _link(self, parent, text: str, command, size=9, back=CARD) -> tk.Label:
        """Un texto que se pulsa, también con el teclado."""
        link = tk.Label(parent, text=text, bg=back, fg=MAIN, font=(FONT, size, "underline"), cursor="hand2", anchor="w", bd=0, pady=0, width=1,
                        takefocus=1, highlightthickness=1, highlightbackground=back, highlightcolor=MAIN)
        link.pack(fill="x", pady=(self.px(2), 0))
        for event in ("<Button-1>", "<Return>"):
            link.bind(event, lambda e: command())
        return link

    # --- revisar con IA ---------------------------------------------------
    def _to_ask(self) -> list[Finding]:
        """Los siguientes que toca analizar: primero los que no tienen opinión y, dentro, los más graves."""
        return sorted(self.store.united(), key=lambda f: self.store.opinion(f) is not None)[:ia.MOST]

    def show_ai(self) -> None:
        """La pantalla de la segunda opinión de Claude."""
        if self.screen not in ("ai", "ai_text"):
            self.ai_back = ("Avisos", self.show_results) if self.screen == "results" else ("Inicio", self.show_start)
        self.open("ai", self.ai_back)
        self.header("Revisar con IA", "Claude mira tus avisos y te dice cuáles importan y cómo arreglarlos.")
        box = tk.Frame(self.body, bg=BG)
        box.pack(fill="both", expand=True, pady=(self.px(12), 0))
        inside = self.ai_inside = self._scroll(box, BG)

        self.ai_card = self.card(inside, pady=(0, self.px(14)))
        self._draw_ai_state("Mirando si tienes Claude..." if not self.ai_busy else "", None)
        if not self.ai_busy:
            card = self.ai_card
            self._in_background(ia.state, lambda state: card.winfo_exists() and self._draw_ai_state("", state))

        self._draw_opinions(inside)
        card = self.card(inside, pady=(0, self.px(14)))
        self._heading(card, "Claude no ve tus claves")
        self._note(card, "Le digo qué tipo de clave es, en qué carpeta está y cómo es por fuera, por ejemplo «larga y al azar». La clave no va, y "
                         "Claude se abre sin permiso para leer archivos.")
        self._note(card, "Los nombres de tus carpetas y archivos sí se envían a Anthropic, la empresa de Claude.")
        see = self.button(card, "Ver lo que se envía", self.show_ai_text, "CardSoft.TButton", anchor="w")
        if not self.store.united():
            see.state(["disabled"])
        self._reach(inside)

    def _draw_ai_state(self, text: str, state) -> None:
        """La tarjeta de arriba: qué falta para usarlo, el botón de analizar o la espera."""
        card, ask = self.ai_card, self._to_ask()
        for child in card.winfo_children():
            child.destroy()
        if self.ai_busy:
            self._heading(card, "Claude está pensando...")
            self._note(card, "Suele tardar menos de un minuto. Puedes seguir usando Chivato.")
            self.button(card, "Parar", self.ai_stop.set, "CardSoft.TButton", anchor="w", pady=(self.px(2), self.px(4)))
        elif text:
            self.label(card, text, 10, MUTED, bg=CARD)
        elif state == ia.READY:
            new = sum(self.store.opinion(f) is None for f in ask)
            self._heading(card, "●  Claude está listo", LEVELS[EN_SU_SITIO][2])
            self._note(card, "Uso la sesión que ya tienes abierta en este PC. Gasta un poco de tu límite de uso." if ask else
                             "No tengo avisos que enseñarle. Haz antes una búsqueda.")
            if ask:
                self.button(card, f"Analizar {plural(new, 'aviso')}" if new else "Analizar otra vez", self._ask_ai,
                            "CardMain.TButton" if new else "CardSoft.TButton", anchor="w", pady=(self.px(2), self.px(4)))
        elif state == ia.CLOSED:
            self._heading(card, "Falta entrar en tu cuenta")
            self._note(card, "Tienes Claude, pero sin sesión abierta. Al pulsar el botón se abrirán una ventana negra y tu navegador: entra allí con tu "
                             "cuenta y vuelve aquí. Yo no veo tu contraseña.")
            self._pair(card, ("Iniciar sesión", self._login_ai), ("Ya he entrado", self.show_ai))
        elif state == ia.MISSING:
            self._heading(card, "Falta instalar Claude")
            self._note(card, "Hace falta un plan de pago de Claude. Se instala en dos pasos:")
            self.label(card, f"1.  Abre {'PowerShell' if sys.platform == 'win32' else 'una terminal'}, pega esta orden y pulsa Intro:", 10, bg=CARD)
            order = tk.Frame(card, bg=BG)
            order.pack(fill="x", pady=self.px(8))
            self.label(order, ia.INSTALL, 10, padx=self.px(10), pady=self.px(8)).configure(font=("Consolas", 10))
            self.label(card, "2.  Vuelve aquí y pulsa «Ya está». Te ayudaré a entrar en tu cuenta.", 10, bg=CARD, pady=(0, self.px(12)))
            self._pair(card, ("Copiar la orden", self._copy_install), ("Ya está", self.show_ai))
            self._link(card, "Ver la guía oficial", lambda: webbrowser.open(ia.HELP), 10)
        else:  # no se ha podido ni preguntar
            self.label(card, "No he podido mirar si tienes Claude. Prueba otra vez.", 10, bg=CARD)
        if self.ai_error and not self.ai_busy and not text:
            self.label(card, self.ai_error, 10, LEVELS[URGENTE][2], bg=CARD, pady=(self.px(8), 0))
        self._reach(self.ai_inside)

    def _copy_install(self) -> None:
        """Copia la orden que instala Claude."""
        self.clipboard_clear()
        self.clipboard_append(ia.INSTALL)

    def _login_ai(self) -> None:
        """Abre la ventana de Claude para entrar."""
        try:
            ia.login()
        except ia.Failed as e:
            messagebox.showwarning("Chivato", str(e), parent=self)

    def _ask_ai(self) -> None:
        """Sigue aunque se cambie de pantalla."""
        chosen, self.ai_busy, self.ai_error = self._to_ask(), True, ""
        self.ai_stop = stop = threading.Event()
        self._draw_ai_state("", None)

        def work():
            try:
                return ia.ask(chosen, stop)
            except ia.Failed as e:
                return str(e)
            except Exception:
                return "Algo ha fallado y Claude no ha podido mirarlos."

        def show(answer) -> None:
            self.ai_busy = False
            if isinstance(answer, ia.Answer):
                self.store.add_opinions(answer.summary, answer.opinions, chosen)
            else:
                self.ai_error = answer
            if self.screen == "ai":
                self.show_ai()
        self._in_background(work, show)

    def _draw_opinions(self, inside) -> None:
        """Lo que opinó Claude, agrupado por lo que hay que hacer."""
        said = [(f, o) for f in self.store.united() if (o := self.store.opinion(f))]
        if not said:
            return
        ai = self.store.data["ai"]
        card = self.card(inside, pady=(0, self.px(14)))
        self._heading(card, "Por dónde empezar")
        self.label(card, ai["summary"], 11, bg=CARD, pady=(0, self.px(10)))
        self._note(card, f"Opinión de Claude, {ago(ai['when'])}. Puede equivocarse: no cambio ni descarto nada por ella.")
        colors = {ia.REAL: URGENTE, ia.DOUBT: REVISAR, ia.FINE: EN_SU_SITIO, ia.FALSE: EN_SU_SITIO}
        for verdict, title in ia.VERDICTS.items():
            group = [(f, o) for f, o in said if o["opinion"] == verdict]
            if not group:
                continue
            card = self.card(inside, pady=(0, self.px(14)))
            self._heading(card, f"●  {title} ({len(group)})", LEVELS[colors[verdict]][2])
            for i, (f, o) in enumerate(group):
                if i:
                    self._line(card)
                self._link(card, shorten(Path(f.shown or f.path).name, 46), lambda f=f: self.show_detail(f), 11)
                self.label(card, GUIDES[f.guide].title, 9, MUTED, bg=CARD, pady=(self.px(1), self.px(6)))
                self.label(card, o["motivo"], 10, bg=CARD, pady=(0, self.px(6)))
                self.label(card, "Qué hacer", 10, MAIN, True, bg=CARD)
                self.label(card, o["solucion"], 10, bg=CARD, pady=(self.px(1), self.px(4)))

    def show_ai_text(self) -> None:
        """Enseña el texto exacto que se envía."""
        self.open("ai_text", ("Revisar con IA", self.show_ai))
        self.label(self.body, "Lo que recibe Claude", 16, bold=True)
        self.label(self.body, "Este es el texto completo: mis instrucciones y la ficha de cada aviso.", 9, MUTED, pady=(self.px(2), self.px(10)))
        box = self.card(self.body, fill="both", expand=True)
        text = CopyText(box, "Preparándolo...", grow=False, bg=CARD, fg=TEXT, font=("Consolas", 9), height=4, width=10)
        bar = ttk.Scrollbar(box, command=text.yview, style="Thin.Vertical.TScrollbar")
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        chosen = self._to_ask()
        self._in_background(lambda: ia.ORDERS + "\n\n" + ia.message(chosen),
                            lambda got: text.winfo_exists() and text.set(got if isinstance(got, str) else got[0]))

    # --- guía para hackeos ------------------------------------------------
    def show_emergency(self) -> None:
        """La guía para hackeos, con casillas."""
        self.open("emergency", ("Filtraciones", self.show_leaks))
        plan = emergencia.steps(self.store.findings())
        done = self.store.data["emergency"]
        _, _, self.plan_text = self.header("Guía para hackeos", "", "aviso")
        self.plan_bar = ttk.Progressbar(self.body, maximum=len(plan))
        self.plan_bar.pack(fill="x", pady=(self.px(14), 0))
        box = self.card(self.body, pady=(self.px(12), 0), fill="both", expand=True)
        inside = self._scroll(box)
        self.plan = {}
        for s in plan:
            var = self.plan[s.key] = tk.BooleanVar(self, s.key in done)
            row = tk.Frame(inside, bg=CARD)
            row.pack(fill="x", pady=(0, self.px(14)))
            ttk.Checkbutton(row, text=s.title, variable=var, command=self._mark_step).pack(anchor="w")
            self.label(row, s.text, 10, MUTED, bg=CARD, padx=(self.px(26), 0), pady=(self.px(2), 0))
            if s.links:
                links = tk.Frame(row, bg=CARD)
                links.pack(anchor="w", padx=(self.px(28), 0), pady=(self.px(6), 0))
                for name, url in s.links:
                    self.button(links, name, lambda u=url: webbrowser.open(u), "CardSoft.TButton", side="left", padx=(0, self.px(8)))
        if not self.store.last:
            self.label(inside, "Aún no he buscado en este PC. Cuando lo haga, añadiré aquí las claves que tienes que anular.", 10, bg=CARD)
        self._reach(inside)
        self._draw_plan()

    def _mark_step(self) -> None:
        """Guarda los pasos hechos en cuanto se marcan."""
        self.store.data["emergency"] = [k for k, v in self.plan.items() if v.get()]
        self.store.save()
        self._draw_plan()

    def _draw_plan(self) -> None:
        """La barra y la frase de cuánto queda."""
        done, total = len([v for v in self.plan.values() if v.get()]), len(self.plan)
        self.plan_bar.configure(value=done)
        self.plan_text.set("Hecho todo. Vigila tus cuentas unas semanas y haz otra búsqueda." if done == total else
                           f"{done} de {total} hechos. Se guarda solo." if done else "Respira: por orden, lo más importante va primero. Marca lo que hagas.")

    # --- nota y evolución -------------------------------------------------
    def show_note(self) -> None:
        """La pantalla de la nota: evolución y qué quita puntos."""
        self.open("note", ("Inicio", self.show_start))
        points, c = self.store.points(), counts(self.store.united())
        now, change = points[-1]["note"], nota.change(points)
        self.header(f"{now} de 100", nota.word(now) + (f". Has {'subido' if change > 0 else 'bajado'} {plural(abs(change), 'punto')} desde la vez anterior." if change
                                                       else ". Cuantos menos avisos, más nota."), "contento" if now >= 70 else "aviso")
        box = tk.Frame(self.body, bg=BG)
        box.pack(fill="both", expand=True, pady=(self.px(12), 0))
        inside = self._scroll(box, BG)
        card = self.card(inside, pady=(0, self.px(12)))
        self.label(card, "Cómo ha cambiado", 12, bold=True, bg=CARD)
        if len(points) > 1:
            self.chart = NoteChart(card, self, points[-12:])
            self.chart.pack(fill="x", pady=(self.px(6), 0))
        else:
            self.label(card, "Con la próxima búsqueda verás aquí si subes o bajas.", 10, MUTED, bg=CARD)

        card = self.card(inside, pady=(0, self.px(12)))
        self.label(card, "Qué te quita puntos", 12, bold=True, bg=CARD)
        lost = nota.losses(c)
        for level, word, points_lost in ((URGENTE, "urgente", lost[0]), (REVISAR, "por revisar", lost[1])):
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x", pady=(self.px(6), 0))
            name = plural(c[level], word) if level == URGENTE else f"{number(c[level])} {word}"
            tk.Label(row, image=self.theme.images["dot-" + level], text="  " + name, compound="left", bg=CARD, fg=TEXT, font=(FONT, 10)).pack(side="left")
            tk.Label(row, text=f"−{points_lost}" if points_lost else "0", bg=CARD, fg=TEXT, font=(FONT + " Semibold", 10)).pack(side="right")
        if c[URGENTE]:
            self.label(card, f"Si arreglas los urgentes, subes a {nota.score({**c, URGENTE: 0})}.", 10, MUTED, bg=CARD, pady=(self.px(8), 0))
        self.label(card, "La nota resume los avisos: no garantiza que estés a salvo.", 9, MUTED, bg=CARD, pady=(self.px(6), 0))

        if len(points) > 1:
            card = self.card(inside)
            self.label(card, "Últimas búsquedas", 12, bold=True, bg=CARD)
            for p in reversed(points[-6:]):
                row = tk.Frame(card, bg=CARD)
                row.pack(fill="x", pady=(self.px(5), 0))
                tk.Label(row, text=NoteChart.day(p, points), bg=CARD, fg=TEXT, font=(FONT, 10)).pack(side="left")
                tk.Label(row, text=str(p["note"]), bg=CARD, fg=TEXT, font=(FONT + " Semibold", 10), width=4, anchor="e").pack(side="right")
                tk.Label(row, text="Cambié mis filtros" if p["updated"] else plural(p["urgent"], "urgente"), bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="right")
        self._reach(inside)

    # --- búsqueda ---------------------------------------------------------
    def begin(self) -> None:
        """Guarda los sitios marcados y empieza a buscar en otro hilo."""
        chosen = [a for a in self.areas if self.checks[a.key].get()]
        if not chosen:
            messagebox.showinfo("Chivato", "Marca al menos un sitio donde mirar.")
            self.show_places()
            return
        self.store.data["selected"] = [a.key for a in chosen]
        self.store.data["offered"] = [a.key for a in self.areas]
        self.store.save()
        self.cancel = threading.Event()
        self.progress = (0, 0, "")
        self.level = None
        self.scan = Scanner(self._progress, self.cancel, self.store.clean_file, bad_list=self.store.bad_list)
        self.show_scan()
        threading.Thread(target=self._scan, args=(self.scan, chosen), daemon=True).start()
        self.after(100, self._poll)

    def show_scan(self) -> None:
        """La pantalla de la búsqueda en marcha."""
        self.open("scan")
        self.stop = self.button(self.body, "Cancelar la búsqueda", self._stop, side="bottom", fill="x")
        self.face, _, _ = self.header("Estoy buscando...", "Sigue con lo tuyo: trabajo en segundo plano y cedo el paso a tus programas.",
                                      "izquierda")
        bar = ttk.Progressbar(self.body, mode="indeterminate")
        bar.pack(fill="x", pady=self.px(16))
        bar.start(14)
        card = self.card(self.body)
        self.status = self.label(card, "Empezando", 12, bold=True, bg=CARD)
        # Una sola línea de alto fijo: si no, el texto baila con cada carpeta.
        self.folder = tk.Label(card, bg=CARD, fg=MUTED, font=(FONT, 9), anchor="w", width=1, height=1)
        self.folder.pack(fill="x")
        live = self.card(self.body, pady=self.px(12), fill="both", expand=True)
        self.label(live, "Lo que llevo encontrado", 12, bold=True, bg=CARD)
        self.peek = self.button(live, "Ver los avisos", self.show_results, "CardMain.TButton", side="bottom", fill="x")
        self.latest = [tk.Label(live, bg=CARD, fg=TEXT, font=(FONT, 10), anchor="w", justify="left", compound="left", width=1,
                                padx=self.px(4)) for _ in range(4)]
        for row in self.latest:
            row.pack(fill="x", pady=(self.px(7), 0))
        self._refresh_scan()

    def _progress(self, *state) -> None:
        """La llama la búsqueda desde su hilo: solo apunta, porque Tkinter no se puede tocar desde ahí."""
        self.progress = state

    def _scan(self, scan: Scanner, chosen: list[Area]) -> None:
        """El hilo de la búsqueda."""
        try:
            self.events.put(("done", scan.run(chosen)))
        except Exception as e:
            self.events.put(("error", type(e).__name__))

    def _stop(self) -> None:
        """Pide a la búsqueda que pare."""
        self.cancel.set()
        self.stop.state(["disabled"])

    def _current(self) -> list[Finding]:
        """Los avisos de la búsqueda en marcha o, si no hay ninguna, los de la última."""
        if self.scan:
            return repetidas.unite([f for f in list(self.scan.result.findings) if not self.store.is_ignored(f)])
        return self.store.united()

    def _refresh_scan(self) -> None:
        """Pone al día el contador y los últimos avisos."""
        files, _, folder = self.progress
        found = self._current()
        urgent = counts(found)[URGENTE]
        self.status.set(plural(files, "archivo") + (" revisado" if files == 1 else " revisados"))
        self.folder.configure(text=shorten(folder, 62))
        self.face.configure(image=self.theme.mascot["izquierda" if int(time.time()) % 2 else "derecha"])
        for row, f in zip(self.latest, list(reversed(found[-4:])) + [None] * 4):
            if f:
                row.configure(image=self.theme.images["dot-" + f.severity],
                              text=f"  {GUIDES[f.guide].title}  ·  {shorten(os.path.basename(f.path), 26)}")
            else:
                row.configure(image="", text="")
        if not found:
            self.latest[0].configure(text="De momento, nada.")
        text = f"Ver {plural(len(found), 'aviso')}" + (f" ({plural(urgent, 'urgente')})" if urgent else "")
        self.peek.configure(text=text if found else "Ver los avisos")
        self.peek.state(["!disabled" if found else "disabled"])

    def _poll(self) -> None:
        """Mira cada poco si la búsqueda ha terminado y, mientras, refresca la pantalla."""
        try:
            kind, value = self.events.get_nowait()
        except queue.Empty:
            if self.screen == "scan":
                self._refresh_scan()
            elif self.screen == "results":
                self._refresh_results()
            self.after(300, self._poll)
            return
        self.scan = None
        if kind == "error":
            messagebox.showerror("Chivato", f"La búsqueda se ha detenido por un error ({value}). No se ha guardado nada.")
            self.show_start()
        elif value.cancelled:
            self.show_start()  # una búsqueda a medias no sustituye a la última completa
        else:
            self.store.record(value)
            self._call_attention()
            if self.screen != "detail":  # no se le quita a nadie el aviso que está leyendo
                self.show_results()

    def _call_attention(self) -> None:
        """Si está mirando otra cosa, el icono de la barra parpadea. Ni ventanas ni sonidos."""
        if sys.platform == "win32" and not self.focus_displayof():
            import ctypes
            ctypes.windll.user32.FlashWindow(ctypes.windll.user32.GetParent(self.winfo_id()), True)

    # --- lista de avisos --------------------------------------------------
    def show_results(self) -> None:
        """La pantalla de los avisos, con la búsqueda terminada o en marcha."""
        top = self.list_top if self.screen == "detail" else 0
        self.open("results", ("Búsqueda", self.show_scan) if self.scan else ("Inicio", self.show_start))
        self.findings = self._current()
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(self.px(12), 0))
        if not self.scan:
            self.button(bottom, "Informe", self._report, side="right")
            self.button(bottom, "Guardar JSON", self._export, side="right", padx=self.px(8))
            if self.store.data["ignored"] or self.store.data["quiet"]:
                self.button(bottom, "Ver descartados", self._restore, side="left")

            if self.findings:
                self.button(self.body, "Pedir una segunda opinión a Claude", self.show_ai, side="bottom", fill="x", pady=(self.px(12), 0))

        c = counts(self.findings)
        if self.scan:
            _, _, self.summary = self.header("Sigo buscando", "", "izquierda")
        elif c[URGENTE]:
            self.header(plural(c[URGENTE], "aviso") + (" urgente" if c[URGENTE] == 1 else " urgentes"),
                        "Empieza por estos. Pulsa uno y te digo qué hacer.", "aviso", LEVELS[URGENTE][2])
        elif c[REVISAR]:
            self.header("Nada urgente", "Hay algunas cosas que conviene mirar con calma.")
        else:
            self.header("¡Todo en orden!", "No he encontrado nada preocupante.")
        if not self.scan:
            last = self.store.last
            repos = f" y {plural(last['repos'], 'proyecto')} de Git" if last.get("repos") else ""
            packages = f" y {plural(last['packages'], 'paquete')}" if last.get("packages") else ""
            text = f"{plural(last['files'], 'archivo')}{repos.replace(' y ', ', ') if packages else repos}{packages}, {ago(last['when'])}."
            if last.get("updated"):
                text += " He mejorado mis filtros, así que esta vez no comparo con la anterior."
            if last["new"] or last["resolved"]:
                text += f" Desde la vez anterior: {plural(len(last['new']), 'nuevo')}, {plural(last['resolved'], 'resuelto')}."
            self.label(self.body, " ".join(filter(None, (text, coverage_note(last)))), 9, MUTED, pady=(self.px(8), 0))

        self._tiles(c, self._choose).pack(fill="x", pady=self.px(12))
        if self.level is None or not c[self.level]:
            self.level = next((x for x in LEVELS if c[x]), URGENTE)

        if len(self.findings) >= MANY or self.wanted:
            self._search_box()
        box = self.card(self.body, fill="both", expand=True)
        self.list = AlertList(box, self.theme, self.show_detail, self._copy,
                              lambda parent, **o: ttk.Scrollbar(parent, style="Thin.Vertical.TScrollbar", **o))
        self.list.pack(fill="both", expand=True)
        self.empty = tk.Label(box, bg=CARD, fg=MUTED, font=(FONT, 11))
        self._fill()
        if top:
            self.update_idletasks()
            self.list.canvas.yview_moveto(top)

    def _search_box(self) -> None:
        """La casilla para buscar entre los avisos. Filtra según se escribe."""
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x", pady=(0, self.px(12)))
        tk.Label(row, text="Buscar", bg=BG, fg=TEXT, font=(FONT, 10)).pack(side="left", padx=(self.px(2), self.px(8)))
        words = tk.StringVar(self, self.wanted)
        self.search = tk.Entry(row, textvariable=words, font=(FONT, 10), fg=TEXT, bg="#ffffff", insertbackground=TEXT, relief="flat", bd=self.px(5),
                               highlightthickness=1, highlightbackground="#6b8a85", highlightcolor=MAIN, selectbackground=MAIN,
                               selectforeground="#ffffff")
        self.search.pack(side="left", fill="x", expand=True)
        self.search.words = words  # Tk la borraría si nadie la guarda

        def change(*_) -> None:
            self.wanted = words.get()
            self.found_open = set(GUIDES)  # al buscar, los grupos salen abiertos
            self._fill()

        def clear(event) -> str | None:
            if not words.get():
                return None  # sin nada escrito, Escape vuelve atrás como siempre
            words.set("")
            return "break"
        words.trace_add("write", change)
        self.search.bind("<Escape>", clear)

    def _choose(self, level: str) -> None:
        """Cambia de gravedad."""
        self.level = level
        self._fill()

    def _refresh_results(self) -> None:
        """Con la búsqueda en marcha añade lo nuevo sin cerrar lo que se está viendo."""
        if self.scan and time.monotonic() - self.filled > 1:
            self.findings = self._current()
            self._fill()

    def _fill(self) -> None:
        """Rellena la lista con los avisos de la gravedad elegida."""
        self.filled = time.monotonic()
        found = search(self.findings, self.wanted)
        c = counts(found)
        if self.wanted.strip() and not c[self.level]:  # lo que busca está en otra gravedad: se le enseña
            self.level = next((x for x in LEVELS if c[x]), self.level)
        for level, tile in self.tiles.items():
            tile.set(c[level], level == self.level)
        if self.scan:
            self.summary.set(f"{plural(len(self.findings), 'aviso')} de momento. Irán apareciendo más aquí.")
        rows = [f for f in found if f.severity == self.level]
        if rows and not self.wanted.strip() and self.level not in self.opened:  # la primera vez, el primer grupo ya sale abierto
            self.opened[self.level] = {rows[0].guide}
        self.list.show(rows, set() if self.scan else set(self.store.last["new"]), self.found_open if self.wanted.strip() else self.opened.get(self.level, set()))
        if rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text="Ningún aviso con eso" if self.wanted.strip() else "Nada por aquí")
            self.empty.place(relx=.5, rely=.45, anchor="center")

    def _copy(self, found: list[Finding]) -> None:
        """Copia los avisos: qué son y dónde están, sin la clave."""
        if found:
            self.clipboard_clear()
            self.clipboard_append("\n".join(f"{LEVELS[f.severity][0]}: {GUIDES[f.guide].title}. {where(f)}" for f in found))

    # --- un aviso ---------------------------------------------------------
    def show_detail(self, f: Finding) -> None:
        """La pantalla de un aviso: dónde está, qué puede pasar y qué hacer."""
        if self.screen == "results":
            self.list_top = self.list.canvas.yview()[0]
        self.open("detail", ("Avisos", self.show_results))
        g = GUIDES[f.guide]
        name, _, color, _ = LEVELS[f.severity]
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(self.px(12), 0))
        self.button(bottom, "Está bien, no avisar", lambda: self._ignore(f), side="right")
        if not self.scan and folders(f):
            self.button(bottom, "Descartar parecidos", lambda: self.show_similar(f), side="right", padx=self.px(8))
        _, _, word = self.header(g.title, "●  " + name, "aviso" if f.severity == URGENTE else "contento", color)

        word.configure(fg=color, font=(FONT + " Semibold", 10))
        place = self.card(self.body, pady=self.px(12))
        self.label(place, "Dónde está", 10, bold=True, bg=CARD)
        path = self.label(place, where(f), 9, MUTED, bg=CARD)
        path.configure(font=("Consolas", 9), wrap="char")
        if f.names:
            word = "Archivo" if f.guide == "git_history" else "Nombre"
            self.label(place, word + (": " if len(f.names) == 1 else "s: ") + ", ".join(f.names), 9, MUTED, bg=CARD)
        if f.note:
            self.label(place, f.note, 10, bg=CARD, pady=(self.px(4), 0))
        others = [] if self.scan else repetidas.related(f, self.store.findings())
        if others:
            self.label(place, f"La misma clave está en {plural(len(others), 'sitio')} más:", 10, bold=True, bg=CARD, pady=(self.px(6), 0))
            for other in others[:3]:
                self._link(place, shorten(where(other), 58), lambda o=other: self.show_detail(o))
            if len(others) > 3:
                self.label(place, f"Y {len(others) - 3} más. Están todos en el informe.", 9, MUTED, bg=CARD)
        self._actions(place, f)

        box = self.card(self.body, fill="both", expand=True)
        text = CopyText(box, grow=False, bg=CARD, fg=TEXT, font=(FONT, 10), height=4, width=10, spacing2=self.px(2))
        text.tag_configure("title", font=(FONT, 11, "bold"), spacing1=self.px(8), spacing3=self.px(2))
        text.tag_configure("step", lmargin2=self.px(18), spacing1=self.px(4))
        bar = ttk.Scrollbar(box, command=text.yview, style="Thin.Vertical.TScrollbar")
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        parts = [("Por qué te aviso", "title"), (f.reason or reason(f.rule), ""), ("Qué es", "title"), (g.what, ""),
                 ("Qué puede pasar", "title"), (g.risk, ""), ("Qué hacer", "title"),
                 *((f"{n}.  {s}", "step") for n, s in enumerate(g.steps, 1))]
        said = self.store.opinion(f)
        if said:
            parts = [("Qué opina Claude", "title"), (f"{ia.VERDICTS[said['opinion']]}. {said['motivo']}", ""), (said["solucion"], ""),
                     ("Es una opinión: puede equivocarse, porque no ve la clave.", "")] + parts

        def show(lines: list[str], known: list[str] = ()) -> None:
            top = [("Qué tarjeta es" if f.rule == "card" else "Qué cuenta es" if f.rule == "iban" else "Qué clave es", "title"), *((line, "") for line in lines)] if lines else []
            top += [("Lo que sé de ella", "title"), *((line, "") for line in known)] if known else []
            text.set(*((part + "\n", tag) for part, tag in top + parts))

        show(["Buscándola..."] if has_hint(f) else [])
        if has_hint(f):
            self._find_hint(f, lambda lines: text.winfo_exists() and (show(lines), self._know(f, text, lines, show)))

    def _find_hint(self, f: Finding, show) -> None:
        """Lee el archivo en otro hilo: puede ser grande o estar en Ubuntu."""
        self._in_background(lambda: hints(f) or ["Ya no la encuentro ahí: puede que la hayas cambiado o borrado."], show)

    def _know(self, f: Finding, text, lines: list[str], show) -> None:
        """Completa el aviso con la ficha de la clave. Va después de la pista porque pregunta a Git y tarda algo más."""
        def ready(known: list) -> None:
            if text.winfo_exists() and known[0] and text.yview()[0] == 0:  # si ya está leyendo más abajo, no se le mueve el texto
                show(lines, known[0])

        def work() -> list:
            try:
                return [ficha.about(f)]
            except Exception:
                return [[]]  # es un extra: si falla, el aviso se queda como estaba
        self._in_background(work, ready)

    def _in_background(self, work, show) -> None:
        """Hace `work` en otro hilo y pasa su resultado a `show` en el de la ventana. Si falla, le pasa una frase."""
        found = []

        def read() -> None:
            try:
                lines = work()
            except FileNotFoundError:
                lines = ["Ese archivo ya no existe. Si la clave era real, anúlala igualmente en su servicio."]
            except OSError:
                lines = ["No he podido abrir el archivo para enseñártela."]
            except Exception:
                lines = ["No he podido enseñártela."]
            found.append(lines)

        def wait() -> None:
            if found:
                show(found[0])
            else:
                self.after(50, wait)
        threading.Thread(target=read, daemon=True).start()
        wait()

    def _actions(self, parent, f: Finding) -> None:
        """Botones para arreglarlo, de dos en dos."""
        buttons = []
        if self.scan is None:  # con la búsqueda en marcha, los archivos aún se están leyendo
            buttons += [(fix.label, lambda fix=fix: self._fix(f, fix)) for fix in arreglar.fixes(f)]
            if comprobar.can_check(f):
                buttons.append(("¿Sigue activa?", lambda: self._check_key(f)))
        if f.rule in arreglar.REVOKE:
            name, url = arreglar.REVOKE[f.rule]
            buttons.append((f"Anular en {name}", lambda: webbrowser.open(url)))
        if f.rule == "bad_package" and f.refs:
            buttons.append(("Ver la denuncia", lambda: webbrowser.open("https://osv.dev/vulnerability/" + f.refs[0])))
        if f.rule in arreglar.SETTINGS and sys.platform == "win32":
            buttons.append(("Abrir ajustes", lambda: os.startfile(arreglar.SETTINGS[f.rule])))
        if abrir.can_show(f):
            buttons.append(("Ver la línea", lambda: self.show_line(f)))
        if os.path.exists(f.path):
            buttons.append(("Abrir la carpeta", lambda: self._reveal(f.path)))
        grid = tk.Frame(parent, bg=CARD)
        grid.pack(fill="x", pady=(self.px(8), 0))
        for i, (text, command) in enumerate(buttons):
            grid.columnconfigure(i % 2, weight=1, uniform="actions")
            ttk.Button(grid, text=text, command=command, style="CardMain.TButton" if i == 0 else "CardSoft.TButton").grid(
                row=i // 2, column=i % 2, sticky="ew", padx=(self.px(8) if i % 2 else 0, 0), pady=(self.px(8) if i > 1 else 0, 0))
        if self.scan is not None:
            self.label(parent, "Cuando termine la búsqueda podrás arreglarlo desde aquí.", 9, MUTED, bg=CARD, pady=(self.px(6), 0))

    def _fix(self, f: Finding, fix) -> None:
        """Pregunta, arregla el aviso y dice cómo ha ido."""
        if not messagebox.askyesno("Chivato", fix.question, icon="warning", default="no", parent=self):
            return
        try:
            done = arreglar.apply(f, fix.key)
        except arreglar.CannotFix as e:
            messagebox.showwarning("Chivato", str(e), parent=self)
            return
        self.store.solve(f)
        if f.rule == "card":
            done += "\n\nSi alguien ha podido ver la tarjeta, bloquéala desde la aplicación de tu banco."
        elif has_hint(f) and f.rule != "iban":  # una cuenta no se anula
            done += "\n\nSi la clave era real, anúlala también en su servicio: alguien podría tener una copia."
        messagebox.showinfo("Chivato", done, parent=self)
        self.show_results()

    def _check_key(self, f: Finding) -> None:
        """Pregunta y comprueba si la clave sigue activa."""
        name = comprobar.SERVICES[f.rule][0]
        if not messagebox.askyesno("Chivato", f"Para saberlo tengo que enviar la clave a {name}, su propio servicio, por una conexión "
                                   "segura. No se envía a nadie más ni cambia nada.\n\n¿La compruebo?", default="no", parent=self):
            return
        self.config(cursor="watch")

        def show(lines: list[str]) -> None:
            self.config(cursor="")
            messagebox.showinfo("Chivato", lines[0], parent=self)
        self._in_background(lambda: [comprobar.check_all(f)], show)

    @staticmethod
    def _reveal(path: str) -> None:
        """Abre el Explorador con el archivo señalado."""
        if sys.platform == "win32":
            subprocess.Popen(f'"{externos.windows("explorer.exe")}" /select,"{path}"')
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])

    def show_line(self, f: Finding) -> None:
        """El trozo del archivo donde está la clave, con su línea marcada."""
        self.open("line", ("Aviso", lambda: self.show_detail(f)))
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(self.px(12), 0))
        title = self.label(self.body, "Buscándola...", 14, bold=True)
        self.label(self.body, "Aquí las claves salen tapadas. Si abres el archivo, se ven enteras.", 9, MUTED, pady=(self.px(2), self.px(10)))
        box = self.card(self.body, fill="both", expand=True)
        text = CopyText(box, grow=False, bg=CARD, fg=TEXT, font=("Consolas", 9), height=4, width=10, wrap="char", spacing1=self.px(1))
        text.tag_configure("number", foreground=MUTED)
        text.tag_configure("row", lmargin2=self.px(42))
        text.tag_configure("key", lmargin2=self.px(42), background="#ffe9a8", font=("Consolas", 9, "bold"))
        bar = ttk.Scrollbar(box, command=text.yview, style="Thin.Vertical.TScrollbar")
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)

        def show(found: list, at: int) -> None:
            place = found[at]
            title.set(f"{shorten(place.title, 34)} · línea {place.line}")
            text.set(*(part for n, row, mine in place.rows for part in ((f"{n:>5} ", "key" if mine else "number"), (row + "\n", "key" if mine else "row"))))
            mark = text.tag_ranges("key")
            if mark:
                text.update_idletasks()
                text.see("end")  # y luego de vuelta: así queda algo de texto por encima de la línea
                text.see(f"{mark[0]} - 5 lines")
                text.see(mark[1])
            for child in bottom.winfo_children():
                child.destroy()
            if place.file:
                self.button(bottom, "Abrir en " + abrir.editor()[0], lambda: self._open_editor(place), side="right")
            if len(found) > 1:
                self.button(bottom, f"Siguiente ({at + 1} de {len(found)})", lambda: show(found, (at + 1) % len(found)), side="left")

        def ready(found: list) -> None:
            if not text.winfo_exists():
                return
            if found and isinstance(found[0], abrir.Place):
                show(found, 0)
            else:
                title.set("No puedo enseñártela")
                text.set(found[0] if found else "Ya no la encuentro ahí: puede que la hayas cambiado o borrado.")
        self._in_background(lambda: abrir.places(f), ready)

    def _open_editor(self, place) -> None:
        """Abre el archivo en el editor, en la línea de la clave si sabe hacerlo."""
        try:
            abrir.launch(place)
        except OSError:
            messagebox.showwarning("Chivato", "No he podido abrir el archivo. Prueba con «Abrir la carpeta».", parent=self)

    def _ignore(self, f: Finding) -> None:
        """«Está bien, no avisar»."""
        self.store.ignore(f)
        self.show_results()

    def show_similar(self, f: Finding) -> None:
        """Descartar de una vez los avisos de una carpeta, por ejemplo la de las pruebas de un proyecto."""
        self.open("similar", ("Aviso", lambda: self.show_detail(f)))
        self.header("Descartar parecidos", "Para carpetas que ya conoces, como las pruebas o los ejemplos de un proyecto.")
        known, kind = self.store.findings(), GUIDES[f.guide].title
        for folder in folders(f):
            card = self.card(self.body, pady=(self.px(12), 0))
            self._heading(card, "En " + os.path.basename(folder))
            path = self.label(card, folder, 9, MUTED, bg=CARD, pady=(0, self.px(8)))
            path.configure(font=("Consolas", 9), wrap="char")
            choices = [("Solo los de este tipo", similar(f, folder), "CardMain.TButton")]
            if f.severity != URGENTE:
                choices.append(("Todo lo que no sea urgente", similar(f, folder, True), "CardSoft.TButton"))
            for text, rule, style in choices:
                n = sum(matches(rule, x) for x in known)
                self.button(card, f"{text} ({number(n)})", lambda rule=rule: self._ignore_similar(rule), style, fill="x", pady=(0, self.px(8)))
        card = self.card(self.body, pady=(self.px(12), 0))
        self.label(card, f"Tipo de aviso: {kind}", 10, bold=True, bg=CARD, pady=(0, self.px(4)))
        self.label(card, "Los avisos nuevos que salgan en esa carpeta y sean así tampoco los verás, aunque la clave sea de verdad. "
                         "Si aparece algo más grave, sí te aviso.", 10, bg=CARD, pady=(0, self.px(4)))
        self.label(card, "No se borra nada. Con «Ver descartados» vuelven a salir todos.", 10, MUTED, bg=CARD)

    def _ignore_similar(self, rule: dict) -> None:
        """Guarda la regla y vuelve a los avisos."""
        self.store.ignore_similar(rule)
        self.show_results()

    def _restore(self) -> None:
        """Vuelve a enseñar los descartados."""
        self.store.restore_ignored()
        self.show_results()

    def _export(self) -> None:
        """Guarda los avisos en un JSON."""
        path = filedialog.asksaveasfilename(parent=self, title="Guardar los avisos", defaultextension=".json",
                                            filetypes=[("JSON", "*.json")],
                                            initialfile=f"chivato-avisos-{self.store.last['when'][:10]}.json")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as out:
                    out.write(export_text(self.store))
            except OSError:
                messagebox.showerror("Chivato", "No he podido guardar ahí. Prueba en otra carpeta.")

    def _report(self) -> None:
        """Crea el informe y lo abre en el navegador."""
        path = write_report(self.store)
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", str(path)])


def prepare() -> None:
    """Ajustes de Windows que hay que hacer antes de crear la ventana: texto nítido e icono propio."""
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Chivato")  # icono propio en la barra
        except OSError:
            pass


def main(results: bool = False) -> None:
    """Abre Chivato. Con `results`, directamente en los avisos."""
    prepare()
    actualizar.mark_open()
    threading.Thread(target=actualizar.clean, daemon=True).start()
    turn = vigilar.Turn(data_dir())  # mientras la ventana esté abierta, la revisión semanal espera para guardar
    turn.take(3)
    app = App()
    if results and app.store.last:
        app.show_results()
    app.mainloop()
    turn.close()
