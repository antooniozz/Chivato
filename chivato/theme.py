"""Aspecto de la ventana: colores, esquinas redondeadas y mascota, solo con Tkinter."""

import math
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from tkinter import ttk

from .rules import EN_SU_SITIO, REVISAR, URGENTE

FONT = "Segoe UI"
BG, CARD, TEXT, MUTED, LINE = "#edf6f4", "#ffffff", "#17312e", "#4d6663", "#d3e4e0"
MAIN, MAIN_DARK, SOFT, HOVER = "#0f766e", "#0b5e57", "#dcefeb", "#f3f9f8"
LEVELS = {  # singular, plural, color, fondo suave
    URGENTE: ("Urgente", "Urgentes", "#b42318", "#feecea"),
    REVISAR: ("Por revisar", "Por revisar", "#8f5300", "#fff3d9"),
    EN_SU_SITIO: ("En su sitio", "En su sitio", "#1a6b45", "#e3f5ea"),
}
IMG = Path(__file__).with_name("img")


def _mix(a: str, b: str, t: float) -> str:
    """Un color entre otros dos: con 0 sale el primero y con 1, el segundo."""
    pair = [(int(a[i:i + 2], 16), int(b[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in pair)


@lru_cache(None)
def _pixels(n: int, fill: str, back: str, radius: int, border: str | None, width: int, check: str | None) -> list[list[str]]:
    """Los colores de un rectángulo redondeado, punto a punto. Se guardan: al abrir otra ventana no hay que repetir la cuenta."""
    half = n / 2

    def segment(x, y, ax, ay, bx, by):
        t = max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
        return math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay))

    rows = []
    for j in range(n):
        row = []
        for i in range(n):
            x, y = i + .5, j + .5
            dx, dy = max(abs(x - half) - half + radius, 0), max(abs(y - half) - half + radius, 0)
            inside = radius - math.hypot(dx, dy) if dx or dy else min(half - abs(x - half), half - abs(y - half))
            if not (dx and dy):
                inside = min(half - abs(x - half), half - abs(y - half))
            color = fill
            if border:
                color = _mix(border, fill, max(0, min(1, inside - width + .5)))
            if check:
                d = min(segment(x, y, n * .27, n * .52, n * .44, n * .68), segment(x, y, n * .44, n * .68, n * .74, n * .34))
                color = _mix(color, check, max(0, min(1, n * .075 - d + .5)))
            row.append(_mix(back, color, max(0, min(1, inside + .5))))
        rows.append(row)
    return rows


class Theme:
    """Los estilos y las imágenes de la ventana, al tamaño que pide la pantalla."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.scale = root.winfo_fpixels("1i") / 96
        self.images: dict[str, tk.PhotoImage] = {}  # Tk las borra si nadie las guarda
        size = min((72, 108, 144), key=lambda s: abs(s - 72 * self.scale))
        self.mascot = {m: tk.PhotoImage(master=root, file=IMG / f"{m}-{size}.png")
                       for m in ("contento", "izquierda", "derecha", "aviso")}
        # En la pantalla inicial el pájaro es más grande.
        big = min((72, 108, 144), key=lambda s: abs(s - 108 * self.scale))
        self.mascot["saludo"] = tk.PhotoImage(master=root, file=IMG / f"contento-{big}.png")
        self._styles()

    def px(self, n: float) -> int:
        """Pasa una medida normal a los píxeles de esta pantalla."""
        return round(n * self.scale)

    def _rounded(self, name: str, fill: str, back: str, radius: int, border: str | None = None, width: int = 1,
                 size: int | None = None, check: str | None = None) -> tk.PhotoImage:
        """Rectángulo redondeado con bordes suaves. Con `check` dibuja además una marca de verificación."""
        n = size or 2 * radius + 4
        rows = [list(row) for row in _pixels(n, fill, back, radius, border, width, check)]
        if size is None:
            # Tk rellena repitiendo el centro de la imagen: si es de pocos píxeles, tarda segundos en pintar.
            c, extra = n // 2, 160
            rows = [row[:c] + [row[c]] * extra + row[c:] for row in rows]
            rows = rows[:c] + [rows[c]] * extra + rows[c:]
        rows = ["{" + " ".join(row) + "}" for row in rows]
        img = tk.PhotoImage(master=self.root, width=len(rows), height=len(rows))
        img.put(" ".join(rows))
        self.images[name] = img
        return img

    def _box(self, s: ttk.Style, name: str, radius: int, normal, *states, width: int = 0) -> None:
        """Registra un fondo redondeado, con sus variantes, para usarlo en un estilo."""
        # width y height: tamaño mínimo real, que si no sería el de la imagen entera.
        s.element_create(name, "image", normal, *states, border=radius + 1, padding=0,
                         width=width or 2 * radius + 4, height=2 * radius + 1, sticky="nsew")

    def _button(self, s: ttk.Style, style: str, back: str, fill: str, hover: str, text: str, border: str | None = None,
                size: int = 10, bold: bool = False, pad: tuple[int, int] = (14, 8), radius: int = 10,
                disabled: str = "#a9bfbb", width: int = 1) -> None:
        """Crea un estilo de botón con sus cuatro estados: normal, encima, elegido y apagado."""
        r, mk = self.px(radius), self._rounded
        self._box(s, style + ".bg", r, mk(style, fill, back, r, border, width),
                  ("disabled", mk(style + "d", disabled, back, r)),
                  ("focus", mk(style + "f", hover, back, r, TEXT, self.px(2))),
                  ("active", mk(style + "a", hover, back, r, border, width)))
        s.layout(style, [(style + ".bg", {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
        s.configure(style, font=(FONT, size, "bold" if bold else "normal"), foreground=text, background=fill,
                    padding=tuple(map(self.px, pad)), anchor="center", justify="center")
        s.map(style, background=[("disabled", disabled), ("active", hover), ("focus", hover)],
              foreground=[("disabled", "#ffffff")])

    def _styles(self) -> None:
        """Define todos los estilos de la ventana."""
        s = ttk.Style(self.root)
        s.theme_use("clam")
        px, mk = self.px, self._rounded

        r = px(14)
        self._box(s, "Card.bg", r, mk("card", CARD, BG, r, LINE))
        s.layout("Card.TFrame", [("Card.bg", {"sticky": "nsew"})])
        s.configure("Card.TFrame", background=BG)

        self._button(s, "Main.TButton", BG, MAIN, MAIN_DARK, "#ffffff", size=12, bold=True, pad=(16, 11), radius=14)
        self._button(s, "CardMain.TButton", CARD, MAIN, MAIN_DARK, "#ffffff", bold=True)
        self._button(s, "Soft.TButton", BG, SOFT, "#c9e5df", MAIN_DARK)
        self._button(s, "Back.TButton", BG, BG, SOFT, MAIN_DARK, size=12, bold=True, pad=(4, 3), radius=8)
        s.configure("Back.TButton", width=0)  # sin el ancho mínimo, que la metía hacia dentro
        self._button(s, "CardSoft.TButton", CARD, SOFT, "#c9e5df", MAIN_DARK)
        for level, (_, _, color, soft) in LEVELS.items():
            for style, fill, border in ((f"{level}.Tile.TFrame", CARD, LINE), (f"Hover.{level}.Tile.TFrame", soft, soft),
                                        (f"On.{level}.Tile.TFrame", color, color)):
                self._box(s, style + ".bg", px(14), mk(style, fill, BG, px(14), border))
                s.layout(style, [(style + ".bg", {"sticky": "nsew"})])
                s.configure(style, background=BG)
            mk("tile-" + level, soft, CARD, px(11), size=px(40))
            mk("badge-" + level, soft, CARD, px(12), size=px(26))
            d = px(12)
            mk("dot-" + level, color, CARD, d // 2, size=d)

        mk("tile", SOFT, CARD, px(11), size=px(40))

        b = px(20)
        off, on = mk("off", CARD, CARD, px(6), "#6b8a85", px(1.5), b), mk("on", MAIN, CARD, px(6), size=b, check="#ffffff")
        s.element_create("Tick", "image", off, ("selected", on), sticky="")
        s.layout("TCheckbutton", [("Checkbutton.focus", {"sticky": "w", "children": [
            ("Tick", {"side": "left"}), ("Checkbutton.padding", {"side": "left", "children": [("Checkbutton.label", {})]})]})])
        s.configure("TCheckbutton", background=CARD, foreground=TEXT, font=(FONT, 11), padding=(px(8), 0), focuscolor=MAIN)
        s.map("TCheckbutton", background=[("active", CARD)])

        s.layout("Thin.Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": 1, "sticky": "nsew"})]})])
        s.configure("Thin.Vertical.TScrollbar", troughcolor=CARD, background="#a9c7c1", bordercolor=CARD, lightcolor="#a9c7c1",
                    darkcolor="#a9c7c1", gripcount=0, width=px(8), arrowsize=px(8))
        s.map("Thin.Vertical.TScrollbar", background=[("disabled", CARD), ("active", MAIN)],
              lightcolor=[("disabled", CARD)], darkcolor=[("disabled", CARD)], bordercolor=[("disabled", CARD)])
        s.configure("Page.Thin.Vertical.TScrollbar", troughcolor=BG, bordercolor=BG)  # sobre el fondo, no sobre una tarjeta
        s.map("Page.Thin.Vertical.TScrollbar", background=[("disabled", BG), ("active", MAIN)], lightcolor=[("disabled", BG)],
              darkcolor=[("disabled", BG)], bordercolor=[("disabled", BG)])
        r = px(4)
        self._box(s, "Bar.trough", r, mk("trough", LINE, BG, r))
        self._box(s, "Bar.pbar", r, mk("pbar", MAIN, LINE, r), width=px(110))
        s.layout("Horizontal.TProgressbar", [("Bar.trough", {"sticky": "ew", "children": [("Bar.pbar", {"side": "left", "sticky": ""})]})])
