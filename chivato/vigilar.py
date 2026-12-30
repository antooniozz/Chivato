"""La vigilancia: una revisión semanal en segundo plano que solo dice algo si encuentra algo nuevo.

La lanza el Programador de tareas de Windows, con los permisos normales del usuario. No deja nada funcionando entre
una revisión y la siguiente.
"""

import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import ttk
from xml.sax.saxutils import escape

from .externos import system
from .rules import EN_SU_SITIO, URGENTE
from .scanner import Area, Finding, Scanner, default_areas
from .store import Store

TASK = "Chivato semanal"
SCRIPT = Path(__file__).resolve().parents[1] / "bin" / "vigilar.pyw"
_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Busca claves olvidadas una vez a la semana. Se quita desde Chivato.</Description></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>2026-01-05T12:00:00</StartBoundary><Enabled>true</Enabled>
    <ScheduleByWeek><DaysOfWeek><Monday /></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek></CalendarTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>true</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable><ExecutionTimeLimit>PT23H</ExecutionTimeLimit><Priority>8</Priority></Settings>
  <Actions Context="Author"><Exec><Command>{python}</Command><Arguments>{arguments}</Arguments></Exec></Actions>
</Task>
"""


# --- activar y quitar ---------------------------------------------------------
def _schtasks(*args: str) -> bytes:
    """Usa el Programador de tareas de Windows."""
    return subprocess.run([system("schtasks.exe"), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=30, check=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def _xml() -> str:
    """La tarea, con las rutas de este PC."""
    return _XML.format(python=escape(str(Path(sys.executable).with_name("pythonw.exe"))), arguments=escape(f'-I "{SCRIPT}"'))


def active(task: str = TASK) -> bool:
    """¿Está la tarea puesta y encendida, y apunta a esta copia de Chivato?"""
    if sys.platform != "win32":
        return False
    try:
        found = _schtasks("/query", "/tn", task, "/xml")
    except (OSError, subprocess.SubprocessError):
        return False
    text = found.decode("utf-16" if found[:2] in (b"\xff\xfe", b"\xfe\xff") else "oem", "replace")
    script = escape(str(SCRIPT)).encode("oem", "replace").decode("oem")  # con las mismas letras que sabe escribir la consola
    return script in text and "<Enabled>false" not in text


def install(task: str = TASK) -> None:
    """Añade la tarea a Windows, o la pone al día si ya estaba."""
    handle, name = tempfile.mkstemp(suffix=".xml")
    try:
        with open(handle, "wb") as out:
            out.write(_xml().encode("utf-16"))
        _schtasks("/create", "/tn", task, "/xml", name, "/f")
    finally:
        os.unlink(name)


def remove(task: str = TASK) -> None:
    """Quita la tarea."""
    _schtasks("/delete", "/tn", task, "/f")


# --- que la ventana y la vigilancia no escriban a la vez ----------------------
class Turn:
    """Mientras alguien lo tiene, nadie más cambia la memoria. Windows lo suelta solo si el programa se cierra."""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.file = open(folder / "en_uso.lock", "ab")

    def take(self, seconds: float = 0, step: float = .2) -> bool:
        """Pide el turno y espera como mucho esos segundos. Dice si lo ha conseguido."""
        if sys.platform != "win32":
            return True
        import msvcrt
        end = time.monotonic() + seconds
        while True:
            try:
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                if time.monotonic() >= end:
                    return False
                time.sleep(step)

    def close(self) -> None:
        """Suelta el turno."""
        self.file.close()


# --- la revisión --------------------------------------------------------------
def _running() -> set[str]:
    """Los Ubuntu que ya están encendidos: mirar en uno apagado lo arrancaría y gastaría memoria."""
    try:
        out = subprocess.run([system("wsl.exe"), "-l", "--running", "-q"], capture_output=True, timeout=15, env={**os.environ, "WSL_UTF8": "1"},
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {n.strip().lower() for n in out.decode("utf-8", "replace").replace("\0", "").splitlines() if n.strip()}


def chosen(store: Store, areas: list[Area], running=_running) -> list[Area]:
    """Los mismos sitios que se marcaron en la ventana."""
    areas = areas + [Area("folder:" + p.lower(), p, p, [p]) for p in store.data["folders"]]
    selected, offered = store.data["selected"], store.data["offered"]
    out = []
    for a in areas:
        if not (a.key in selected if selected is not None and (a.key in offered or a.key.startswith("folder:")) else a.key != "wsl"):
            continue
        if a.key == "wsl":
            on = running()
            a = replace(a, paths=[p for p in a.paths if p.split("\\")[3].lower() in on])  # sin tocar la zona original
            if not a.paths:
                continue
        out.append(a)
    return out


def review(folder: Path | None = None, areas=None, scan=None, patience: float = 6 * 3600) -> list[Finding]:
    """Busca y devuelve lo nuevo que merece un aviso."""
    store = Store(folder)
    if store.recovered or not store.last:
        return []
    started = store.last["when"]
    places = chosen(store, default_areas() if areas is None else areas)
    if not places:
        return []
    result = scan(places) if scan else Scanner(clean_file=store.clean_file, bad_list=store.bad_list).run(places)
    turn = Turn(store.folder)
    try:
        if not turn.take(patience, 5 if patience > 60 else .1):
            return []
        store = Store(folder)  # puede haber cambiado mientras se buscaba
        if store.recovered or not store.last or store.last["when"] != started:
            return []  # ya se ha hecho una búsqueda a mano
        before = {f.id for f in store.findings()}
        last = store.record(result)
        fresh = {f.id for f in store.findings() if f.severity == URGENTE} - before if last["updated"] else set(last["new"])
        return [f for f in store.findings() if f.id in fresh and f.severity != EN_SU_SITIO]
    finally:
        turn.close()


def _can_interrupt() -> bool:
    """Windows sabe si hay un juego, una presentación o la pantalla bloqueada."""
    if sys.platform != "win32":
        return True
    import ctypes
    state = ctypes.c_int(5)
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return state.value == 5


class Notice(tk.Tk):
    """Un aviso pequeño en la esquina. No quita el teclado a lo que se esté haciendo."""

    def __init__(self, found: list[Finding]):
        super().__init__()
        from .theme import BG, FONT, LEVELS, LINE, MUTED, TEXT, Theme
        self.withdraw()
        self.overrideredirect(True)
        self.open_app = False
        theme = self.theme = Theme(self)
        px = theme.px
        urgent = sum(f.severity == URGENTE for f in found)
        n = len(found)
        self.title("Chivato")
        self.configure(bg=LINE)
        box = tk.Frame(self, bg=BG)
        box.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Label(box, image=theme.mascot["aviso" if urgent else "contento"], bg=BG).pack(side="left", padx=px(14), pady=px(14))
        side = tk.Frame(box, bg=BG)
        side.pack(side="left", fill="both", expand=True, padx=(0, px(16)), pady=px(14))
        self.text = f"He encontrado {n} {'aviso nuevo' if n == 1 else 'avisos nuevos'}"
        tk.Label(side, text=self.text, bg=BG, fg=LEVELS[URGENTE][2] if urgent else TEXT, font=(FONT, 12, "bold"), anchor="w").pack(fill="x")
        more = "Ninguno es urgente." if not urgent else "Es urgente." if n == 1 else f"{urgent} {'es urgente' if urgent == 1 else 'son urgentes'}."
        tk.Label(side, text=f"Revisión semanal de Chivato. {more}", bg=BG, fg=MUTED, font=(FONT, 9), anchor="w").pack(fill="x", pady=(px(2), px(10)))
        row = tk.Frame(side, bg=BG)
        row.pack(fill="x")
        ttk.Button(row, text="Ver los avisos", style="Soft.TButton", command=self._open).pack(side="left")
        ttk.Button(row, text="Ahora no", style="Soft.TButton", command=self.destroy).pack(side="left", padx=px(8))
        self.update_idletasks()
        self._place()

    def _open(self) -> None:
        """Cierra el aviso y abre la ventana con los resultados."""
        self.open_app = True
        self.destroy()

    def _place(self) -> None:
        """Lo pone abajo a la derecha, por encima de lo demás pero sin robar el teclado."""
        width, height, gap = self.winfo_reqwidth(), self.winfo_reqheight(), self.theme.px(14)
        right, bottom = self.winfo_screenwidth(), self.winfo_screenheight()
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            area = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0):  # sin la barra de tareas
                right, bottom = area.right, area.bottom
        self.geometry(f"{width}x{height}+{right - width - gap}+{bottom - height - gap}")
        self.attributes("-topmost", True)
        if sys.platform != "win32":
            self.deiconify()
            return
        user = ctypes.WinDLL("user32")
        user.GetAncestor.argtypes, user.GetAncestor.restype = (wintypes.HWND, wintypes.UINT), wintypes.HWND
        user.GetWindowLongPtrW.argtypes, user.GetWindowLongPtrW.restype = (wintypes.HWND, ctypes.c_int), ctypes.c_ssize_t
        user.SetWindowLongPtrW.argtypes, user.SetWindowLongPtrW.restype = (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t), ctypes.c_ssize_t
        me = user.GetAncestor(self.winfo_id(), 2)
        user.SetWindowLongPtrW(me, -20, user.GetWindowLongPtrW(me, -20) | 0x08000000)  # WS_EX_NOACTIVATE
        self.deiconify()


def main() -> None:
    """La revisión completa: busca, espera a no molestar y avisa."""
    found = review()
    if not found:
        return
    end = time.monotonic() + 12 * 3600
    while not _can_interrupt():
        if time.monotonic() > end:
            return  # al abrir Chivato saldrán marcados como nuevos
        time.sleep(60)
    from . import gui
    gui.prepare()
    notice = Notice(found)
    notice.mainloop()
    if notice.open_app:
        gui.main(results=True)
