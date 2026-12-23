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
from tkinter import filedialog, messagebox, ttk

from . import scanner
from .report import where, write_report
from .rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE
from .scanner import Area, Finding, Scanner
from .store import Store, ago, counts, coverage_note
from .theme import BG, CARD, FONT, LEVELS, MUTED, TEXT, Theme


def plural(n: int, word: str) -> str:
    return f"{number(n)} {word}{'' if n == 1 else 's'}"


def number(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def shorten(text: str, size: int) -> str:
    return text if len(text) <= size else "..." + text[3 - size:]


class App(tk.Tk):
    def __init__(self, store: Store | None = None):
        super().__init__()
        self.store = store or Store()
        self.theme = Theme(self)
        self.px = self.theme.px
        self.title("Chivato")
        self.iconphoto(True, self.theme.mascot["contento"])
        self.configure(bg=BG)
        self.geometry(f"{self.px(480)}x{min(self.px(720), self.winfo_screenheight() - self.px(90))}")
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
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.show_start()
        if self.store.recovered:
            messagebox.showwarning("Chivato", "No he podido leer la memoria del último escaneo, así que empiezo de cero.")

    # --- piezas -----------------------------------------------------------
    def label(self, parent, text="", size=10, color=TEXT, bold=False, bg=BG, **pack):
        w = tk.Label(parent, text=text, bg=bg, fg=color, justify="left", anchor="w",
                     font=(FONT, size, "bold" if bold else "normal"))
        w.bind("<Configure>", lambda e: w.configure(wraplength=max(e.width - 4, 50)))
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
        b = ttk.Button(parent, text=text, command=command, style=style)
        b.pack(**pack)
        return b

    def open(self, screen: str) -> None:
        self.screen = screen
        for child in self.body.winfo_children():
            child.destroy()

    def report_callback_exception(self, exc, value, tb):
        messagebox.showerror("Chivato", f"Algo ha fallado: {exc.__name__}. Tus archivos no se han tocado.")

    def _close(self) -> None:
        self.cancel.set()
        for job in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", job)
        self.destroy()

    # --- inicio -----------------------------------------------------------
    def show_start(self) -> None:
        self.open("start")
        # Va primero para que, si falta espacio, nunca se corte el botón principal.
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x")
        self.start = self.button(bottom, "Comenzar", self.begin, "Main.TButton", fill="x")
        self.label(bottom, "Solo leo: no borro ni cambio nada, y nada sale de tu PC.", 9, MUTED, pady=(self.px(8), 0))

        self.header("¡Hola! Soy Chivato", "Busco contraseñas y claves olvidadas en tu PC y te digo qué hacer con ellas.")
        card = self.card(self.body, pady=(self.px(14), self.px(10)))
        last = self.store.last
        if last:
            c = counts(self.store.findings())
            self.label(card, f"Última búsqueda: {ago(last['when'])}", 11, bold=True, bg=CARD)
            self.label(card, f"{plural(c[URGENTE], 'urgente')}, {c[REVISAR]} por revisar y {c[EN_SU_SITIO]} en su sitio.",
                       10, MUTED, bg=CARD)
            self.button(card, "Ver los avisos", self.show_results, "CardSoft.TButton", anchor="w", pady=(self.px(8), 0))
        else:
            self.label(card, "Es tu primera vez", 11, bold=True, bg=CARD)
            self.label(card, "Los programas usan claves para entrar en tus cuentas, y a veces quedan copias en archivos "
                             "que ya no recuerdas. No hace falta saber de informática: te lo explico paso a paso.",
                       10, MUTED, bg=CARD)

        self.options = self.card(self.body)
        if self.areas is None:
            self.start.state(["disabled"])
            self.label(self.options, "Mirando qué carpetas tienes...", 10, MUTED, bg=CARD)
            if not self.finding:
                self.finding = True
                threading.Thread(target=self._find_areas, daemon=True).start()
                self.after(100, self._wait_areas)
        else:
            self._draw_areas()

    def _find_areas(self) -> None:
        try:
            self.events.put(("areas", scanner.default_areas()))
        except Exception as e:  # el hilo no puede morir en silencio
            self.events.put(("error", type(e).__name__))

    def _wait_areas(self) -> None:
        try:
            kind, value = self.events.get_nowait()
        except queue.Empty:
            self.after(100, self._wait_areas)
            return
        self.areas = value if kind == "areas" else []
        for folder in self.store.data["folders"]:
            self.areas.append(self._folder_area(folder))
        chosen = self.store.data["selected"]
        for a in self.areas:
            self.checks[a.key] = tk.BooleanVar(self, a.key in chosen if chosen is not None else a.key != "wsl")
        if self.screen == "start":  # puede haber pasado ya a los avisos
            self.start.state(["!disabled"])
            self._draw_areas()

    @staticmethod
    def _folder_area(path: str) -> Area:
        return Area("folder:" + path.lower(), os.path.basename(path.rstrip("\\/")) or path, path, [path])

    def _draw_areas(self) -> None:
        for child in self.options.winfo_children():
            child.destroy()
        self.label(self.options, "¿Dónde miro?", 12, bold=True, bg=CARD)
        for a in self.areas:
            ttk.Checkbutton(self.options, text=a.label, variable=self.checks[a.key]).pack(anchor="w", pady=(self.px(7), 0))
            self.label(self.options, shorten(a.hint, 56), 9, MUTED, bg=CARD, padx=(self.px(29), 0))
        self.button(self.options, "Añadir otra carpeta", self._add_folder, "CardSoft.TButton", anchor="w", pady=(self.px(10), 0))
        self.update_idletasks()
        need = min(self.winfo_reqheight(), self.winfo_screenheight() - self.px(90))
        if need > self.winfo_height() > 1:
            self.geometry(f"{self.winfo_width()}x{need}")

    def _add_folder(self) -> None:
        path = filedialog.askdirectory(parent=self, title="Elige una carpeta")
        if not path:
            return
        path = os.path.normpath(path)
        area = self._folder_area(path)
        if area.key not in self.checks:
            self.areas.append(area)
            self.store.data["folders"].append(path)
        self.checks[area.key] = tk.BooleanVar(self, True)
        self._draw_areas()

    # --- búsqueda ---------------------------------------------------------
    def begin(self) -> None:
        chosen = [a for a in self.areas if self.checks[a.key].get()]
        if not chosen:
            messagebox.showinfo("Chivato", "Marca al menos un sitio donde mirar.")
            return
        self.store.data["selected"] = [a.key for a in chosen]
        self.store.save()
        self.cancel = threading.Event()
        self.progress = (0, 0, "")
        self.level = None
        self.scan = Scanner(self._progress, self.cancel)
        self.show_scan()
        threading.Thread(target=self._scan, args=(self.scan, chosen), daemon=True).start()
        self.after(100, self._poll)

    def show_scan(self) -> None:
        self.open("scan")
        self.stop = self.button(self.body, "Cancelar la búsqueda", self._stop, side="bottom", fill="x")
        self.face, _, _ = self.header("Estoy buscando...", "Puede tardar un buen rato. Sigue con lo tuyo mientras tanto.",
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
        self.progress = state

    def _scan(self, scan: Scanner, chosen: list[Area]) -> None:
        try:
            self.events.put(("done", scan.run(chosen)))
        except Exception as e:
            self.events.put(("error", type(e).__name__))

    def _stop(self) -> None:
        self.cancel.set()
        self.stop.state(["disabled"])

    def _current(self) -> list[Finding]:
        """Los avisos de la búsqueda en marcha o, si no hay ninguna, los de la última."""
        if self.scan:
            return [f for f in list(self.scan.result.findings) if not self.store.is_ignored(f)]
        return self.store.findings()

    def _refresh_scan(self) -> None:
        files, _, folder = self.progress
        found = self._current()
        urgent = counts(found)[URGENTE]
        self.status.configure(text=plural(files, "archivo") + (" revisado" if files == 1 else " revisados"))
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
            if self.screen != "detail":  # no se le quita a nadie el aviso que está leyendo
                self.show_results()

    # --- lista de avisos --------------------------------------------------
    def show_results(self) -> None:
        self.open("results")
        self.findings = self._current()
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(self.px(12), 0))
        if self.scan:
            self.button(bottom, "Volver a la búsqueda", self.show_scan, side="left")
        else:
            self.button(bottom, "Volver al inicio", self.show_start, side="left")
            self.button(bottom, "Informe", self._report, side="right")
            if self.store.data["ignored"]:
                self.button(bottom, "Ver descartados", self._restore, side="right", padx=self.px(6))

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
            text = f"{plural(last['files'], 'archivo')}, {ago(last['when'])}."
            if last["new"] or last["resolved"]:
                text += f" Desde la vez anterior: {plural(len(last['new']), 'nuevo')}, {plural(last['resolved'], 'resuelto')}."
            self.label(self.body, " ".join(filter(None, (text, coverage_note(last)))), 9, MUTED, pady=(self.px(8), 0))

        chips = tk.Frame(self.body, bg=BG)
        chips.pack(fill="x", pady=self.px(12))
        self.chips = {}
        for i, level in enumerate(LEVELS):
            chips.columnconfigure(i, weight=1, uniform="chips")
            self.chips[level] = ttk.Button(chips, command=lambda x=level: self._choose(x))
            self.chips[level].grid(row=0, column=i, sticky="ew", padx=(self.px(8) if i else 0, 0))
        if self.level is None or not c[self.level]:
            self.level = next((x for x in LEVELS if c[x]), URGENTE)

        box = self.card(self.body, fill="both", expand=True)
        self.tree = ttk.Treeview(box, show="tree", selectmode="browse", height=3)
        bar = ttk.Scrollbar(box, command=self.tree.yview, style="Thin.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.empty = tk.Label(box, bg=CARD, fg=MUTED, font=(FONT, 11))
        self.tree.bind("<ButtonRelease-1>", lambda e: self._open_row(self.tree.identify_row(e.y)))
        self.tree.bind("<Return>", lambda e: self._open_row(self.tree.focus()))
        self.tree.bind("<Motion>", lambda e: self.tree.configure(cursor="hand2" if self.tree.identify_row(e.y) else ""))
        self.shown = None
        self._fill()

    def _choose(self, level: str) -> None:
        self.level = level
        self.shown = None
        self._fill()

    def _refresh_results(self) -> None:
        """Con la búsqueda en marcha añade lo nuevo sin mover lo que se está viendo."""
        if self.scan and time.monotonic() - self.filled > 1:
            self.findings = self._current()
            self._fill()

    def _fill(self) -> None:
        self.filled = time.monotonic()
        c = counts(self.findings)
        for level, chip in self.chips.items():
            one, many, *_ = LEVELS[level]
            chip.configure(text=f"{number(c[level])}\n{one if c[level] == 1 else many}",
                           style=("On." if level == self.level else "") + level + ".TButton")
        if self.scan:
            self.summary.configure(text=f"{plural(len(self.findings), 'aviso')} de momento. Irán apareciendo más aquí.")
        rows = {f.id: f for f in self.findings if f.severity == self.level}
        if self.shown is None:
            self.tree.delete(*self.tree.get_children())
            self.shown = {}
        new = set() if self.scan else set(self.store.last["new"])
        for key, f in rows.items():
            if key not in self.shown:
                folder = os.path.basename(os.path.dirname(f.path))
                text = ("Nuevo  ·  " if key in new else "") + os.path.basename(f.path) + (f"  ·  en {folder}" if folder else "")
                item = self.tree.insert("", "end", text=f"  {GUIDES[f.guide].title}\n  {text}",
                                        image=self.theme.images["dot-" + f.severity])
                self.shown[key] = item
        self.rows = {item: rows[key] for key, item in self.shown.items() if key in rows}
        first = next(iter(self.rows), "")
        if first and not self.tree.focus():
            self.tree.focus(first)
        if rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text="Nada por aquí")
            self.empty.place(relx=.5, rely=.45, anchor="center")

    def _open_row(self, item: str) -> None:
        if item in getattr(self, "rows", {}):
            self.show_detail(self.rows[item])

    # --- un aviso ---------------------------------------------------------
    def show_detail(self, f: Finding) -> None:
        self.open("detail")
        g = GUIDES[f.guide]
        name, _, color, _ = LEVELS[f.severity]
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(self.px(12), 0))
        self.button(bottom, "Está bien, no avisar", lambda: self._ignore(f), side="right")
        self.button(bottom, "Volver a los avisos", self.show_results, side="left")
        self.header(g.title, name, "aviso" if f.severity == URGENTE else "contento", color)

        place = self.card(self.body, pady=self.px(12))
        self.label(place, "Dónde está", 10, bold=True, bg=CARD)
        path = self.label(place, where(f), 9, MUTED, bg=CARD)
        path.configure(font=("Consolas", 9))
        if f.names:
            self.label(place, "Nombre: " + ", ".join(f.names), 9, MUTED, bg=CARD)
        if f.note:
            self.label(place, f.note, 10, bg=CARD, pady=(self.px(4), 0))
        if os.path.exists(f.path):
            self.button(place, "Abrir la carpeta", lambda: self._reveal(f.path), "CardMain.TButton", anchor="w",
                        pady=(self.px(8), 0))

        box = self.card(self.body, fill="both", expand=True)
        text = tk.Text(box, bg=CARD, fg=TEXT, font=(FONT, 10), wrap="word", relief="flat", height=4, width=10, bd=0,
                       highlightthickness=0, cursor="arrow", spacing2=self.px(2))
        text.tag_configure("title", font=(FONT, 11, "bold"), spacing1=self.px(8), spacing3=self.px(2))
        text.tag_configure("step", lmargin2=self.px(18), spacing1=self.px(4))
        bar = ttk.Scrollbar(box, command=text.yview, style="Thin.Vertical.TScrollbar")
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        for part, tag in (("Qué es", "title"), (g.what, ""), ("Qué puede pasar", "title"), (g.risk, ""),
                          ("Qué hacer", "title"), *((f"{n}.  {s}", "step") for n, s in enumerate(g.steps, 1))):
            text.insert("end", part + "\n", tag)
        text.configure(state="disabled")

    @staticmethod
    def _reveal(path: str) -> None:
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{path}"')
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])

    def _ignore(self, f: Finding) -> None:
        self.store.ignore(f)
        self.show_results()

    def _restore(self) -> None:
        self.store.restore_ignored()
        self.show_results()

    def _report(self) -> None:
        path = write_report(self.store)
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", str(path)])


def main() -> None:
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Chivato")  # icono propio en la barra
        except OSError:
            pass
    App().mainloop()
