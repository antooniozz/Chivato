"""La lista de avisos: un acordeón por tipo de problema.

Se dibuja en un solo lienzo en vez de crear decenas de piezas de Tkinter: así abre al instante aunque haya cientos.
"""

import os
import re
import tkinter as tk
import unicodedata
from tkinter import font as tkfont

from .rules import GUIDES
from .scanner import Finding
from .theme import CARD, FONT, HOVER, LEVELS, LINE, MAIN, MUTED, TEXT, Theme

ICONS = "Segoe MDL2 Assets"  # viene con Windows 10 y 11
_GLYPHS = {
    "\ue8d7": "token cloud private_key ssh_open", "\ue72e": "password account password_file password_export weak_store autologon",
    "\ue71b": "url", "\ue81c": "history git_history", "\ue74d": "trash", "\ue8bd": "ai_chat", "\ue8a5": "log dump",
    "\ueb95": "certificate", "\ue774": "browser_session browser_profile session_file", "\uea86": "extension unpacked",
    "\ue713": "unsafe_setting remote_debug clipboard", "\ue968": "open_port share remote_desktop", "\ue8c7": "wallet card iban",
    "\ue8b7": "disk", "\ue7b8": "bad_package bad_extension", "\ue7ba": "autorun windows_weak old_windows", "\ue716": "app_session", "\ue8ec": "recovery_codes",
}
GLYPH = {guide: glyph for glyph, guides in _GLYPHS.items() for guide in guides.split()}
OPEN, CLOSED = "\ue70d", "\ue76c"
# Nombres que por sí solos no dicen nada: se acompañan de su carpeta.
_VAGUE = re.compile(r"(?i)^(?:index|route|main|app|config|settings|page|__init__|service|auth|package)\.\w+$|^(?:config|\.env.*|credentials|auth)$")


def _parts(path: str) -> list[str]:
    """La ruta partida en carpetas."""
    return [p for p in re.split(r"[\\/]+", path) if p]


def describe(f: Finding) -> tuple[str, str]:
    """(qué es, dónde está) en palabras cortas."""
    path = f.shown or f.path
    if not (os.path.isabs(path) or path.startswith("\\\\")):  # un puerto, un ajuste de Windows...
        return path, ", ".join(f.names) or f.reason
    if f.guide in ("browser_session", "extension", "unpacked") and f.note.startswith("Navegador: "):
        browser = f.note.split("Navegador: ")[1].split(".")[0]
        names = ", ".join("Perfil principal" if n == "Default" else n for n in f.names)
        return (names, browser) if f.guide != "browser_session" else (browser, names)
    if f.guide in ("bad_package", "bad_extension"):
        return ", ".join(f.names), " › ".join(_parts(path)[-3:])
    parts = _parts(path)
    home = [p.lower() for p in parts[:2]] == ["c:", "users"]
    linux = parts[0].lower() in ("wsl.localhost", "wsl$")
    folders = parts[3:-1] if home else parts[4:-1] if linux else parts[1:-1]
    name = parts[-1]
    if _VAGUE.match(name) and folders:
        name = f"{folders.pop()} › {name}"
    elif re.fullmatch(r"[0-9a-f\-]{30,}(?:\.\w+)?", name):
        name = name[:8] + "…" + os.path.splitext(name)[1]
    if f.guide == "git_history":
        return name, "En " + ", ".join(dict.fromkeys(_parts(n)[-1] for n in f.names[:3])) + (" y más" if len(f.names) > 3 else "")
    where = (["Ubuntu"] if linux else []) + ([folders[0], "…", *folders[-2:]] if len(folders) > 3 else folders)
    return name, " › ".join(where) or ("Tu carpeta personal" if home or linux else parts[0])


def _plain(text: str) -> str:
    """En minúsculas y sin tildes, para que «contrasena» encuentre «contraseña»."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))


def search(findings: list[Finding], words: str) -> list[Finding]:
    """Los avisos que tienen todas las palabras en el tipo, la ruta, los nombres o las notas."""
    wanted = _plain(words).replace("/", "\\").split()
    if not wanted:
        return findings
    return [f for f in findings for text in [_plain("\n".join(
        (GUIDES[f.guide].title, f.rule, *f.names, f.note, *(p for one in (f, *f.also) for p in (one.path, one.shown)))).replace("/", "\\"))]
        if all(word in text for word in wanted)]


class AlertList(tk.Frame):
    """El lienzo con los acordeones, y lo que pasa al usar el ratón o el teclado."""

    def __init__(self, parent, theme: Theme, choose, copy, scrollbar):
        super().__init__(parent, bg=CARD)
        self.theme, self.choose, self.copy = theme, choose, copy
        px = theme.px
        self.fonts = {"title": tkfont.Font(self, family=FONT + " Semibold", size=11), "name": tkfont.Font(self, family=FONT, size=10),
                      "small": tkfont.Font(self, family=FONT, size=9), "count": tkfont.Font(self, family=FONT + " Semibold", size=9)}
        self.canvas = tk.Canvas(self, bg=CARD, highlightthickness=0, bd=0, yscrollincrement=px(20), takefocus=1, height=px(80), width=px(100))
        bar = scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(fill="both", expand=True)
        self.groups: list[tuple[str, list[Finding]]] = []
        self.new: set[str] = set()
        self.copies: list[int] = []
        self.opened: set[str] = set()
        self.lines: list[tuple[int, int, str, Finding | None]] = []  # arriba, abajo, grupo, aviso
        self.current = -1
        self.width = 0
        c = self.canvas
        c.bind("<Configure>", self._resize)
        c.bind("<Motion>", lambda e: self._focus(self._at(e.y), False))
        c.bind("<Leave>", lambda e: self._focus(-1, False))
        c.bind("<Button-1>", self._click)
        c.bind("<Button-3>", self._menu)
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(int(-e.delta / 40), "units"))
        c.bind("<Down>", lambda e: self._move(1))
        c.bind("<Up>", lambda e: self._move(-1))
        for key in ("<Return>", "<space>"):
            c.bind(key, lambda e: self._press(self.current))
        c.bind("<Control-c>", lambda e: self.copy(self._under(self.current)))

    # --- datos ------------------------------------------------------------
    def show(self, findings: list[Finding], new: set[str], opened: set[str]) -> None:
        """Cambia los avisos. Si son los mismos no redibuja, para que no parpadee."""
        groups: dict[str, list[Finding]] = {}
        for f in findings:
            groups.setdefault(f.guide, []).append(f)
        copies = [len(f.also) for f in findings]
        if (list(groups.items()), new, copies) == (self.groups, self.new, self.copies) and opened is self.opened:
            return
        self.copies = copies
        self.groups, self.new, self.opened = list(groups.items()), new, opened
        self.draw()

    def _fresh(self, f: Finding) -> bool:
        """¿Es nuevo, él o alguno de los otros sitios con la misma clave?"""
        return any(one.id in self.new for one in (f, *f.also))

    def rows(self) -> list[Finding]:
        """Todos los avisos de la lista, estén abiertos o no."""
        return [f for _, items in self.groups for f in items]

    def toggle(self, guide: str) -> None:
        """Abre o cierra un grupo."""
        self.opened ^= {guide}
        self.draw()

    # --- dibujo -----------------------------------------------------------
    def _cut(self, text: str, kind: str, width: int, middle: bool = False) -> str:
        """Recorta un texto para que quepa, por el final o por el medio."""
        measure = self.fonts[kind].measure
        if measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            n = (low + high + 1) // 2
            short = text[:(n + 1) // 2] + "…" + text[len(text) - n // 2:] if middle else text[:n] + "…"
            low, high = (n, high) if measure(short) <= width else (low, n - 1)
        return text[:(low + 1) // 2] + "…" + text[len(text) - low // 2:] if middle else text[:low] + "…"

    def draw(self) -> None:
        """Dibuja la lista entera y apunta qué hay en cada altura."""
        c, px, width = self.canvas, self.theme.px, self.canvas.winfo_width()
        if width < 2:
            return
        top = c.yview()[0]
        c.delete("all")
        self.lines, self.current, y = [], -1, 0
        images = self.theme.images
        icon = (ICONS, 13)
        for guide, items in self.groups:
            _, _, color, soft = LEVELS[items[0].severity]
            is_open, tall = guide in self.opened, px(62)
            fresh = sum(map(self._fresh, items))
            n = len(self.lines)
            c.create_rectangle(0, y, width, y + tall, fill=CARD, outline="", tags=f"bg{n}")
            c.create_image(px(4), y + tall // 2, image=images["tile-" + items[0].severity], anchor="w")
            c.create_text(px(4) + px(20), y + tall // 2, text=GLYPH.get(guide, "\ue7ba"), font=icon, fill=color)
            c.create_text(width - px(16), y + tall // 2, text=OPEN if is_open else CLOSED, font=(ICONS, 9), fill=MUTED)
            c.create_image(width - px(46), y + tall // 2, image=images["badge-" + items[0].severity])
            c.create_text(width - px(46), y + tall // 2, text=str(len(items)) if len(items) < 100 else "99+", font=self.fonts["count"], fill=color)
            left, room = px(56), width - px(56) - px(66)
            first = describe(items[0])[0]
            under = "Pulsa para cerrar" if is_open else first + (f" y {len(items) - 1} más" if len(items) > 1 else "")
            c.create_text(left, y + tall // 2 - px(10), text=self._cut(GUIDES[guide].title, "title", room), font=self.fonts["title"], fill=TEXT, anchor="w")
            text = (f"{fresh} {'nuevo' if fresh == 1 else 'nuevos'}  ·  " if fresh else "") + under
            c.create_text(left, y + tall // 2 + px(11), text=self._cut(text, "small", room), font=self.fonts["small"],
                          fill=MAIN if fresh else MUTED, anchor="w")
            self.lines.append((y, y + tall, guide, None))
            y += tall
            if is_open:
                start = y
                for f in items:
                    n, tall = len(self.lines), px(48)
                    name, where = describe(f)
                    if f.also:
                        where = f"Y en {len(f.also)} {'sitio' if len(f.also) == 1 else 'sitios'} más  ·  {where}"
                    c.create_rectangle(px(32), y, width, y + tall, fill=CARD, outline="", tags=f"bg{n}")
                    room = width - left - px(34) - (px(48) if self._fresh(f) else 0)
                    c.create_text(left, y + tall // 2 - px(9), text=self._cut(name, "name", room, True), font=self.fonts["name"], fill=TEXT, anchor="w")
                    c.create_text(left, y + tall // 2 + px(10), text=self._cut(where, "small", room, True), font=self.fonts["small"], fill=MUTED, anchor="w")
                    if self._fresh(f):
                        c.create_text(width - px(34), y + tall // 2, text="Nuevo", font=self.fonts["count"], fill=MAIN, anchor="e")
                    c.create_text(width - px(16), y + tall // 2, text=CLOSED, font=(ICONS, 8), fill=MUTED)
                    self.lines.append((y, y + tall, guide, f))
                    y += tall
                c.create_rectangle(px(23), start, px(25), y - px(8), fill=soft, outline="")
                y += px(6)
            c.create_line(0, y, width, y, fill=LINE)
            y += 1
        c.configure(scrollregion=(0, 0, width, max(y, 1)))
        c.yview_moveto(top)

    def _resize(self, event) -> None:
        """Redibuja solo si cambia el ancho."""
        if event.width != self.width:
            self.width = event.width
            self.draw()

    # --- ratón y teclado --------------------------------------------------
    def _at(self, y: int) -> int:
        """Qué línea hay a esa altura, o -1 si ninguna."""
        y = self.canvas.canvasy(y)
        return next((i for i, (a, b, *_) in enumerate(self.lines) if a <= y < b), -1)

    def _focus(self, n: int, scroll: bool) -> None:
        """Marca una línea y, si hace falta, mueve la lista para que se vea."""
        if n != self.current:
            self.canvas.itemconfigure(f"bg{self.current}", fill=CARD)
            self.canvas.itemconfigure(f"bg{n}", fill=HOVER)
            self.canvas.configure(cursor="hand2" if n >= 0 else "")
            self.current = n
        if scroll and n >= 0:
            a, b, *_ = self.lines[n]
            total, tall = max(self.lines[-1][1], 1), self.canvas.winfo_height()
            if a < self.canvas.canvasy(0):
                self.canvas.yview_moveto(a / total)
            elif b > self.canvas.canvasy(tall):
                self.canvas.yview_moveto((b - tall) / total)

    def _move(self, step: int) -> str:
        """Sube o baja una línea con las flechas."""
        if self.lines:
            self._focus(max(0, min(len(self.lines) - 1, self.current + step)), True)
        return "break"

    def _press(self, n: int) -> None:
        """Abre el aviso o, si es una cabecera, su grupo."""
        if 0 <= n < len(self.lines):
            _, _, guide, f = self.lines[n]
            if f:
                self.choose(f)
            else:
                self.toggle(guide)
                self._focus(next(i for i, line in enumerate(self.lines) if line[2] == guide), False)

    def _click(self, event) -> None:
        """Pulsar con el ratón."""
        self.canvas.focus_set()
        self._press(self._at(event.y))

    def _under(self, n: int) -> list[Finding]:
        """El aviso, o todos los del grupo si es una cabecera."""
        if not 0 <= n < len(self.lines):
            return []
        _, _, guide, f = self.lines[n]
        return [f] if f else dict(self.groups)[guide]

    def _menu(self, event) -> None:
        """El menú del botón derecho, para copiar."""
        found = self._under(self._at(event.y))
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Copiar este aviso" if len(found) < 2 else f"Copiar estos {len(found)} avisos",
                         command=lambda: self.copy(found), state="normal" if found else "disabled")
        menu.add_command(label="Copiar toda la lista", command=lambda: self.copy(self.rows()))
        menu.tk_popup(event.x_root, event.y_root)
