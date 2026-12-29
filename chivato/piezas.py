"""Las piezas de la ventana que se repiten: texto que se copia, tarjetas de gravedad, filas de menú y la gráfica de la nota."""

import tkinter as tk
from datetime import datetime
from tkinter import ttk

from .lista import CLOSED, ICONS
from .theme import CARD, FONT, HOVER, LEVELS, LINE, MAIN, MUTED, TEXT


def plural(n: int, word: str) -> str:
    """«1 aviso», «2 avisos»."""
    return f"{number(n)} {word}{'' if n == 1 else 's'}"


def number(n: int) -> str:
    """Un número con el punto de los miles."""
    return f"{n:,}".replace(",", ".")


def shorten(text: str, size: int) -> str:
    """Recorta un texto por el principio: de una ruta importa más el final."""
    return text if len(text) <= size else "..." + text[3 - size:]


class CopyText(tk.Text):
    """Texto que se puede seleccionar con el ratón y copiar. Crece solo hasta enseñarlo todo."""

    def __init__(self, parent, text="", grow=True, **options):
        super().__init__(parent, **{"height": 1, "width": 1, "bd": 0, "relief": "flat", "highlightthickness": 0, "wrap": "word",
                                    "padx": 2, "pady": 0, "cursor": "xterm", "selectbackground": MAIN,
                                    "selectforeground": "#ffffff", "inactiveselectbackground": MAIN, "takefocus": 0, **options})
        self.grow, self.seen, self.shown = grow, 0, None
        self.set(text)
        self.bind("<Button-1>", lambda e: self.focus_set(), add=True)  # sin foco, Ctrl+C no llega
        self.bind("<Button-3>", self._menu)
        self.bind("<Control-a>", self._all)
        self.bind("<Configure>", self._resize)

    def set(self, *parts) -> None:
        """Cada parte es un texto o un par (texto, etiqueta)."""
        if parts == self.shown:
            return  # no se pierde lo que haya seleccionado
        self.shown = parts
        tk.Text.configure(self, state="normal")
        self.delete("1.0", "end")
        for part in parts:
            self.insert("end", *(part if isinstance(part, tuple) else (part,)))
        tk.Text.configure(self, state="disabled")
        self._fit()

    def _resize(self, event) -> None:
        """Al cambiar el ancho cambian las líneas que ocupa."""
        if event.width != self.seen:
            self.seen = event.width
            self._fit()

    def _fit(self) -> None:
        """Ajusta el alto a las líneas que se ven."""
        if self.grow and self.seen > 1:
            lines = int(self.tk.call(self._w, "count", "-update", "-displaylines", "1.0", "end-1c") or 0) + 1
            if lines != int(self["height"]):
                tk.Text.configure(self, height=lines)

    def _all(self, _event=None) -> str:
        """Selecciona todo el texto."""
        self.focus_set()
        self.tag_add("sel", "1.0", "end-1c")
        return "break"

    def _menu(self, event) -> None:
        """El menú del botón derecho."""
        self.focus_set()
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Copiar", command=lambda: self.event_generate("<<Copy>>"),
                         state="normal" if self.tag_ranges("sel") else "disabled")
        menu.add_command(label="Seleccionar todo", command=self._all)
        menu.tk_popup(event.x_root, event.y_root)


class LevelTile(ttk.Frame):
    """Cuántos avisos hay de una gravedad. La elegida se ve en color."""

    def __init__(self, parent, app, level: str, command):
        super().__init__(parent, takefocus=1, cursor="hand2")
        self.level, self.on, (self.one, self.many, self.color, self.soft) = level, False, LEVELS[level]
        self.number = tk.Label(self, font=(FONT + " Semibold", 20), bd=0, pady=0)
        self.word = tk.Label(self, font=(FONT, 10), bd=0, pady=0)
        self.number.pack(pady=(app.px(6), 0))
        self.word.pack(pady=(0, app.px(9)))
        for w in (self, self.number, self.word):
            w.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<FocusIn>", lambda e: self._paint(True))
        self.bind("<FocusOut>", lambda e: self._paint(False))
        self.bind("<Return>", lambda e: command())
        self.bind("<space>", lambda e: command())

    def set(self, count: int, on: bool) -> None:
        """Cambia el número y si es la elegida."""
        self.number.configure(text=number(count))
        self.word.configure(text=self.one if count == 1 else self.many)
        self.on = on
        self._paint(False)

    def _paint(self, hover: bool) -> None:
        """Pone los colores según esté elegida, con el ratón encima o normal."""
        self.configure(style=("On." if self.on else "Hover." if hover else "") + self.level + ".Tile.TFrame")
        back = self.color if self.on else self.soft if hover else CARD
        for w in (self.number, self.word):
            w.configure(bg=back, fg="#ffffff" if self.on else self.color)


class MenuRow(tk.Frame):
    """Una fila que lleva a otra pantalla: icono, título, cómo está y una flecha."""

    def __init__(self, parent, app, icon: str, title: str, command, gap=8):
        super().__init__(parent, bg=CARD, takefocus=1, cursor="hand2", highlightthickness=app.px(2), highlightbackground=CARD,
                         highlightcolor=MAIN)
        px = app.px
        parts = [tk.Label(self, image=app.theme.images["tile"], text=icon, compound="center", font=(ICONS, 13), fg=MAIN, bd=0),
                 tk.Label(self, text=CLOSED, font=(ICONS, 9), fg=MUTED, bd=0)]
        parts[0].pack(side="left", padx=(px(6), px(12)), pady=px(gap))
        parts[1].pack(side="right", padx=(px(8), px(8)))
        side = tk.Frame(self)
        side.pack(side="left", fill="x", expand=True)
        name = tk.Label(side, text=title, font=(FONT + " Semibold", 11), fg=TEXT, anchor="w", bd=0, pady=0)
        self.text = tk.Label(side, font=(FONT, 9), fg=MUTED, anchor="w", bd=0, pady=0, width=1)  # el ancho lo pone la fila
        name.pack(fill="x")
        self.text.pack(fill="x")
        self.parts = [self, side, name, self.text, *parts]
        for w in self.parts:
            w.configure(bg=CARD)
            w.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self._paint(HOVER))
        self.bind("<Leave>", lambda e: self._paint(CARD))
        self.bind("<Return>", lambda e: command())
        self.bind("<space>", lambda e: command())

    def _paint(self, color: str) -> None:
        """Cambia el fondo de toda la fila."""
        for w in self.parts:
            w.configure(bg=color)

    def set(self, text: str) -> None:
        """Cambia la frase pequeña de debajo del título."""
        self.text.configure(text=text)


class NoteChart(tk.Canvas):
    """La nota de las últimas búsquedas. Al pasar el ratón dice la de cada una."""

    def __init__(self, parent, app, points: list[dict]):
        super().__init__(parent, bg=CARD, highlightthickness=0, bd=0, height=app.px(150), width=1)
        self.app, self.points = app, points
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", lambda e: self.draw(e.x))
        self.bind("<Leave>", lambda e: self.draw())

    @staticmethod
    def day(point: dict, points: list[dict]) -> str:
        """Con la hora si ese día hubo varias."""
        when = datetime.fromisoformat(point["when"])
        many = sum(p["when"][:10] == point["when"][:10] for p in points) > 1
        return f"{when:%d/%m/%Y}" + (f", {when:%H:%M}" if many else "")

    def draw(self, mouse: int | None = None) -> None:
        """Dibuja la línea. Con el ratón encima, señala el punto más cercano."""
        self.delete("all")
        px, points = self.app.px, self.points
        left, right, top, bottom = px(30), self.winfo_width() - px(30), px(24), self.winfo_height() - px(26)
        if right <= left:
            return
        xs = [left + px(8) + (right - left - px(16)) * i / (len(points) - 1) for i in range(len(points))]
        ys = [bottom - (bottom - top) * p["note"] / 100 for p in points]
        for value in (0, 50, 100):
            y = bottom - (bottom - top) * value / 100
            self.create_line(left, y, right, y, fill=LINE)
            self.create_text(left - px(6), y, text=str(value), anchor="e", fill=MUTED, font=(FONT, 8))
        self.create_text(left, bottom + px(8), text=self.day(points[0], [])[:5], anchor="nw", fill=MUTED, font=(FONT, 8))
        self.create_text(right, bottom + px(8), text=self.day(points[-1], [])[:5], anchor="ne", fill=MUTED, font=(FONT, 8))
        near = None if mouse is None else min(range(len(xs)), key=lambda i: abs(xs[i] - mouse))
        if near is not None:
            self.create_line(xs[near], top, xs[near], bottom, fill=MUTED, dash=(2, 3))
        self.create_line(*[v for xy in zip(xs, ys) for v in xy], fill=MAIN, width=px(2), joinstyle="round", capstyle="round")
        r = px(4)
        for x, y in zip(xs, ys):
            self.create_oval(x - r, y - r, x + r, y + r, fill=MAIN, outline=CARD, width=px(2))
        if near is None:
            self.create_text(xs[-1], ys[-1] - px(8), text=str(points[-1]["note"]), anchor="s", fill=TEXT, font=(FONT + " Semibold", 10))
            return
        p = points[near]
        tip = self.create_text(xs[near], ys[near] - px(12), text=f"{self.day(p, self.app.store.points())}: {p['note']}", anchor="s", fill="#ffffff", font=(FONT, 9))
        x0, y0, x1, y1 = self.bbox(tip)
        dx = max(px(6) - x0, 0) + min(self.winfo_width() - px(6) - x1, 0)
        dy = max(px(4) - y0, 0)
        self.move(tip, dx, dy)
        self.tag_raise(tip, self.create_rectangle(x0 + dx - px(6), y0 + dy - px(3), x1 + dx + px(6), y1 + dy + px(3), fill=TEXT, outline=""))
