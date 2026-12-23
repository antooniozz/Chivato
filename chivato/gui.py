"""La ventanita: inicio, escaneo y resultados."""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import scanner
from .report import where, write_report
from .rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE
from .scanner import Area, Scanner
from .store import Store, ago, counts, coverage_note

BG, CARD, TEXT, MUTED, LINE = "#f6f7f9", "#ffffff", "#1b2330", "#5b6675", "#dfe3e8"
BLUE, RED, AMBER, GREEN = "#1d4ed8", "#b91c1c", "#92570a", "#166534"
LEVELS = {
    URGENTE: ("Urgente", RED),
    REVISAR: ("Por revisar", AMBER),
    EN_SU_SITIO: ("En su sitio", GREEN),
}
FONT = "Segoe UI"


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


class App(tk.Tk):
    def __init__(self, store: Store | None = None):
        super().__init__()
        self.store = store or Store()
        self.scale = self.winfo_fpixels("1i") / 96
        self.title("Chivato")
        self.configure(bg=BG)
        self.geometry(f"{self.px(480)}x{self.px(680)}")
        self.minsize(self.px(420), self.px(520))
        self._styles()
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=self.px(24), pady=self.px(20))
        self.areas: list[Area] | None = None
        self.checks: dict[str, tk.BooleanVar] = {}
        self.cancel = threading.Event()
        self.events: queue.Queue = queue.Queue()
        self.finding = False
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.show_start()
        if self.store.recovered:
            messagebox.showwarning("Chivato", "No he podido leer la memoria del último escaneo, así que empiezo de cero.")

    # --- utilidades -------------------------------------------------------
    def px(self, n: int) -> int:
        return round(n * self.scale)

    def _styles(self) -> None:
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TButton", font=(FONT, 10), padding=(self.px(12), self.px(7)), background=CARD, foreground=TEXT,
                    bordercolor=LINE, lightcolor=CARD, darkcolor=CARD)
        s.map("TButton", background=[("active", "#e9edf3")])
        s.configure("Main.TButton", font=(FONT, 11, "bold"), background=BLUE, foreground="white", bordercolor=BLUE,
                    lightcolor=BLUE, darkcolor=BLUE)
        s.map("Main.TButton", background=[("disabled", "#a9b4c4"), ("active", "#1e40af")])
        s.configure("TCheckbutton", background=BG, foreground=TEXT, font=(FONT, 11))
        s.map("TCheckbutton", background=[("active", BG)])
        s.configure("Treeview", font=(FONT, 10), rowheight=self.px(28), background=CARD, fieldbackground=CARD,
                    foreground=TEXT, bordercolor=LINE)
        s.map("Treeview", background=[("selected", "#dbe6fd")], foreground=[("selected", TEXT)])
        s.configure("TProgressbar", background=BLUE, troughcolor=LINE, bordercolor=LINE)

    def label(self, parent, text="", size=10, color=TEXT, bold=False, **pack):
        w = tk.Label(parent, text=text, bg=parent["bg"], fg=color, justify="left", anchor="w",
                     font=(FONT, size, "bold" if bold else "normal"))
        w.bind("<Configure>", lambda e: w.configure(wraplength=max(e.width - 4, 50)))
        w.pack(fill="x", **pack)
        return w

    def clear(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()

    def report_callback_exception(self, exc, value, tb):
        messagebox.showerror("Chivato", f"Algo ha fallado: {exc.__name__}. Tus archivos no se han tocado.")

    def _close(self) -> None:
        self.cancel.set()
        self.destroy()

    # --- inicio -----------------------------------------------------------
    def show_start(self) -> None:
        self.clear()
        # Va primero para que, si falta espacio, nunca se corte el botón principal.
        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x")
        self.start = ttk.Button(bottom, text="Comenzar", style="Main.TButton", command=self.begin)
        self.start.pack(fill="x")
        self.label(bottom, "Solo leo: no borro ni cambio nada, y nada sale de tu PC.", 9, MUTED, pady=(self.px(8), 0))

        self.label(self.body, "Chivato", 20, bold=True)
        self.label(self.body, "Busca contraseñas y claves que se han quedado olvidadas en tu PC.", 11, MUTED)

        card = tk.Frame(self.body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x", pady=self.px(16))
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="x", padx=self.px(14), pady=self.px(12))
        last = self.store.last
        if last:
            c = counts(self.store.findings())
            self.label(inner, f"Último escaneo: {ago(last['when'])}", 11, bold=True)
            self.label(inner, f"{c[URGENTE]} urgentes · {c[REVISAR]} por revisar · {c[EN_SU_SITIO]} en su sitio", 10, MUTED)
            ttk.Button(inner, text="Ver resultados", command=self.show_results).pack(anchor="w", pady=(self.px(8), 0))
        else:
            self.label(inner, "Es tu primera vez", 11, bold=True)
            self.label(inner, "Los programas usan claves para entrar en tus cuentas. A veces quedan copias en archivos "
                              "que ya no recuerdas. Te digo dónde están y qué hacer con ellas.", 10, MUTED)

        self.label(self.body, "¿Dónde miro?", 12, bold=True)
        self.options = tk.Frame(self.body, bg=BG)
        self.options.pack(fill="x", pady=(self.px(4), 0))

        if self.areas is None:
            self.start.state(["disabled"])
            self.label(self.options, "Mirando qué carpetas tienes...", 10, MUTED)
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
        if self.start.winfo_exists():  # puede haber pasado ya a los resultados
            self.start.state(["!disabled"])
            self._draw_areas()

    @staticmethod
    def _folder_area(path: str) -> Area:
        return Area("folder:" + path.lower(), os.path.basename(path.rstrip("\\/")) or path, path, [path])

    def _draw_areas(self) -> None:
        for child in self.options.winfo_children():
            child.destroy()
        for a in self.areas:
            ttk.Checkbutton(self.options, text=a.label, variable=self.checks[a.key]).pack(anchor="w", pady=(self.px(5), 0))
            self.label(self.options, a.hint, 9, MUTED, padx=(self.px(24), 0))
        ttk.Button(self.options, text="Añadir otra carpeta", command=self._add_folder).pack(anchor="w", pady=self.px(10))
        self.update_idletasks()
        need = min(self.winfo_reqheight(), self.winfo_screenheight() - self.px(90))
        if need > self.winfo_height():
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

    # --- escaneo ----------------------------------------------------------
    def begin(self) -> None:
        chosen = [a for a in self.areas if self.checks[a.key].get()]
        if not chosen:
            messagebox.showinfo("Chivato", "Marca al menos un sitio donde mirar.")
            return
        self.store.data["selected"] = [a.key for a in chosen]
        self.store.save()
        self.clear()
        self.label(self.body, "Buscando...", 20, bold=True)
        self.label(self.body, "Puedes seguir usando el PC mientras tanto.", 11, MUTED)
        bar = ttk.Progressbar(self.body, mode="indeterminate")
        bar.pack(fill="x", pady=self.px(20))
        bar.start(12)
        self.status = self.label(self.body, "Empezando", 12, bold=True)
        self.folder = self.label(self.body, "", 9, MUTED)
        self.stop = ttk.Button(self.body, text="Cancelar", command=self._stop)
        self.stop.pack(side="bottom", fill="x")

        self.cancel = threading.Event()
        self.progress = (0, 0, "")
        threading.Thread(target=self._scan, args=(chosen,), daemon=True).start()
        self.after(100, self._poll)

    def _scan(self, chosen: list[Area]) -> None:
        def progress(*state):
            self.progress = state
        try:
            self.events.put(("done", Scanner(progress, self.cancel).run(chosen)))
        except Exception as e:
            self.events.put(("error", type(e).__name__))

    def _stop(self) -> None:
        self.cancel.set()
        self.stop.state(["disabled"])

    def _poll(self) -> None:
        try:
            kind, value = self.events.get_nowait()
        except queue.Empty:
            files, found, folder = self.progress
            self.status.configure(text=f"{files} archivos revisados · {found} avisos")
            self.folder.configure(text=folder if len(folder) < 90 else "..." + folder[-87:])
            self.after(150, self._poll)
            return
        if kind == "error":
            messagebox.showerror("Chivato", f"El escaneo se ha detenido por un error ({value}). No se ha guardado nada.")
            self.show_start()
        elif value.cancelled:
            self.show_start()  # un escaneo a medias no sustituye al último completo
        else:
            self.store.record(value)
            self.show_results()

    # --- resultados -------------------------------------------------------
    def show_results(self) -> None:
        self.clear()
        self.findings = self.store.findings()
        last, c = self.store.last, counts(self.findings)
        if c[URGENTE]:
            title, color = f"{c[URGENTE]} {'aviso urgente' if c[URGENTE] == 1 else 'avisos urgentes'}", RED
        elif c[REVISAR]:
            title, color = f"Nada urgente, {c[REVISAR]} por revisar", AMBER
        else:
            title, color = "No he encontrado nada preocupante", GREEN
        self.label(self.body, title, 17, color, bold=True)
        changes = f"{last['files']} archivos, {ago(last['when'])}."
        if last["new"] or last["resolved"]:
            changes += f" Desde la vez anterior: {plural(len(last['new']), 'nuevo')}, {plural(last['resolved'], 'resuelto')}."
        self.label(self.body, changes, 10, MUTED)
        note = coverage_note(last)
        if note:
            self.label(self.body, note, 9, MUTED)

        bottom = tk.Frame(self.body, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(self.px(10), 0))
        ttk.Button(bottom, text="Volver", command=self.show_start).pack(side="left")
        ttk.Button(bottom, text="Informe completo", command=self._report).pack(side="right")
        if self.store.data["ignored"]:
            ttk.Button(bottom, text="Recuperar descartados", command=self._restore).pack(side="right", padx=self.px(6))

        box = tk.Frame(self.body, bg=BG)
        box.pack(fill="both", expand=True, pady=(self.px(10), 0))
        box.rowconfigure(0, weight=1)
        box.rowconfigure(1, weight=1)
        box.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(box, show="tree", selectmode="browse", height=6)
        bar = ttk.Scrollbar(box, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        new = set(last["new"])
        first = None
        for level, (name, tint) in LEVELS.items():
            items = [(i, f) for i, f in enumerate(self.findings) if f.severity == level]
            if not items:
                continue
            self.tree.tag_configure(level, foreground=tint, font=(FONT, 10, "bold"))
            self.tree.insert("", "end", level, text=f"{name} ({len(items)})", open=level != EN_SU_SITIO, tags=(level,))
            for i, f in items:
                mark = "NUEVO  " if f.id in new else ""
                self.tree.insert(level, "end", str(i), text=f"{mark}{os.path.basename(f.path)}  –  {GUIDES[f.guide].title}")
                first = first or str(i)

        detail = tk.Frame(box, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        detail.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(self.px(8), 0))
        self.actions = tk.Frame(detail, bg=CARD)
        self.actions.pack(side="bottom", fill="x", padx=self.px(10), pady=self.px(8))
        self.text = tk.Text(detail, bg=CARD, fg=TEXT, font=(FONT, 10), wrap="word", relief="flat", height=6, width=10,
                            padx=self.px(12), pady=self.px(8), state="disabled", cursor="arrow")
        self.text.tag_configure("b", font=(FONT, 10, "bold"), spacing1=self.px(6))
        self.text.tag_configure("path", foreground=MUTED, font=("Consolas", 9))
        scroll = ttk.Scrollbar(detail, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._select)
        if first:
            self.tree.selection_set(first)
            self.tree.focus(first)
        else:
            self._write([("Vuelve a pasar Chivato de vez en cuando, sobre todo después de instalar o configurar algo.", "")])

    def _write(self, parts) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for text, tag in parts:
            self.text.insert("end", text + "\n", tag)
        self.text.configure(state="disabled")

    def _select(self, _event=None) -> None:
        for child in self.actions.winfo_children():
            child.destroy()
        sel = self.tree.selection()
        if not sel or not sel[0].isdigit():
            self._write([("Elige un aviso para ver qué es y qué hacer.", "")])
            return
        f = self.findings[int(sel[0])]
        g = GUIDES[f.guide]
        parts = [(g.title, "b"), (where(f), "path")]
        if f.names:
            parts.append(("Nombre: " + ", ".join(f.names), "path"))
        if f.note:
            parts.append((f.note, ""))
        parts += [("Qué es", "b"), (g.what, ""), ("Qué puede pasar", "b"), (g.risk, ""), ("Qué hacer", "b")]
        parts += [(f"{n}. {s}", "") for n, s in enumerate(g.steps, 1)]
        self._write(parts)
        if os.path.exists(f.path):
            ttk.Button(self.actions, text="Abrir carpeta", command=lambda: self._reveal(f.path)).pack(side="left")
        ttk.Button(self.actions, text="Está bien, no avisar", command=lambda: self._ignore(f)).pack(side="right")

    @staticmethod
    def _reveal(path: str) -> None:
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{path}"')
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])

    def _ignore(self, f) -> None:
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
        except OSError:
            pass
    App().mainloop()
