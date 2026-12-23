"""Recorre carpetas y busca claves. Solo lee: nunca modifica ni guarda lo que encuentra.

El valor de una clave no sale de `scan_text`: hacia fuera solo van la ruta, la línea y el tipo.
"""

import os
import queue
import re
import stat
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import rules
from .rules import EN_SU_SITIO, REVISAR, URGENTE

MAX_BYTES = 5 * 1024 * 1024
MAX_LINES = 20
# Casi todo el tiempo se va en esperar al disco (y al antivirus), así que se leen varias carpetas a la vez.
WORKERS, WORKERS_NETWORK = 8, 16
BATCH = 64

SKIP_DIRS = {
    "node_modules", "__pycache__", "site-packages", "venv", ".venv", ".venvs", ".tox", ".cache", ".npm", ".bun",
    ".nuget", ".cargo", ".rustup", ".gradle", ".m2", ".vscode-server", ".chivato", "appdata", "vendor",
    "$recycle.bin", "system volume information", ".next", ".nuxt", ".mypy_cache", ".pytest_cache",
}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", "poetry.lock", "uv.lock", "cargo.lock"}
SKIP_EXT = set(
    ".png .jpg .jpeg .gif .webp .ico .bmp .tif .tiff .heic .psd .mp3 .wav .flac .ogg .mp4 .mkv .avi .mov .webm "
    ".zip .rar .7z .gz .tar .xz .iso .vhdx .exe .dll .msi .sys .so .pyd .pyc .class .jar .woff .woff2 .ttf .otf "
    ".pdf .docx .xlsx .pptx .doc .xls .ppt .db .sqlite .sqlite3 .bin .dat .pak .map .svg".split()
)
CODE_EXT = set(
    ".py .js .mjs .cjs .ts .tsx .jsx .php .java .cs .go .rb .c .h .cpp .hpp .rs .kt .swift .vue .svelte .html .css "
    ".scss .ps1 .psm1 .sh .lua .dart .sql".split()
)
CERT_EXT = {".pfx", ".p12", ".jks", ".keystore", ".ppk"}
DOC_EXT = {".txt", ".md", ".csv", ".xlsx", ".xls", ".docx", ".doc", ".odt", ".ods", ".pdf", ".rtf"}
PASSWORD_FILE = re.compile(r"(?i)passwords?|contrase(?:ñ|n)as?|(?:^|[\W_])claves?(?:[\W_]|$)")
EXAMPLE_FILE = re.compile(r"(?i)\.(?:example|sample|template|dist)(?:\.|$)|\.env\.(?:ejemplo)$")
HISTORY_NAMES = {".bash_history", ".zsh_history", ".python_history", ".psql_history", ".mysql_history",
                 ".node_repl_history"}
CLOUD_DIR = re.compile(r"(?i)[\\/](?:onedrive[^\\/]*|dropbox|google ?drive|mi unidad|icloud ?drive)[\\/]")
EXPOSED_DIR = re.compile(r"(?i)[\\/](?:downloads|descargas|desktop|escritorio)[\\/]")
# Sitios donde los propios programas guardan sus claves.
EXPECTED = re.compile(
    r"(?i)[\\/](?:\.ssh[\\/][^\\/]+|\.gnupg[\\/].+|\.aws[\\/](?:credentials|config|sso[\\/].+)|\.azure[\\/].+|"
    r"\.kube[\\/]config|\.docker[\\/]config\.json|\.claude[\\/]\.credentials\.json|\.codex[\\/]auth\.json|"
    r"\.config[\\/]gh[\\/]hosts\.yml|\.npmrc|\.pypirc)$"
)
LX_SYMLINK = 0xA000001D  # enlace de Linux visto desde Windows
CLOUD_ONLY = 0x1000 | 0x40000 | 0x400000  # archivos que habría que descargar para leer


@dataclass
class Finding:
    path: str
    rule: str
    guide: str
    severity: str
    area: str
    count: int = 1
    lines: list[int] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def id(self) -> str:
        return f"{self.path.lower()}|{self.rule}"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Area:
    """Una zona que se puede marcar en la ventana."""
    key: str
    label: str
    hint: str
    paths: list[str]
    kind: str = "folder"  # folder | terminal


@dataclass
class Result:
    findings: list[Finding] = field(default_factory=list)
    areas: list[str] = field(default_factory=list)
    failed_areas: list[str] = field(default_factory=list)
    unreadable: set[str] = field(default_factory=set)
    files: int = 0
    too_big: int = 0
    cloud_only: int = 0
    cancelled: bool = False


def is_history(path: str) -> bool:
    p = Path(path)
    return p.name.lower() in HISTORY_NAMES or p.parent.name.lower() == "psreadline"


def _decode(data: bytes) -> str | None:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\0" in data[:4096]:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def scan_text(text: str, path: str, area: str) -> list[Finding]:
    low = text.replace("\u0130", "i").lower()  # la única letra que cambia de tamaño y descuadraría las posiciones
    history = is_history(path)
    name = os.path.basename(path)
    taken: list[tuple[int, int]] = []
    found: dict[str, Finding] = {}

    def add(rule_id, guide, severity, start, end, var=""):
        if any(start < e and end > s for s, e in taken):
            return
        taken.append((start, end))
        f = found.get(rule_id)
        if f is None:
            f = found[rule_id] = Finding(path, rule_id, "history" if history else guide, severity, area, 0)
        f.count += 1
        if len(f.lines) < MAX_LINES:
            f.lines.append(text.count("\n", 0, start) + 1)
        if var and var not in f.names and len(f.names) < 5:
            f.names.append(var)

    for rule in rules.RULES:
        if rule.history_only and not history:
            continue
        haystack = low if rule.history_only else text
        for k in rule.keywords:
            if k in haystack:
                break
        else:
            continue
        for m in rule.pattern.finditer(text):
            value = m.group(rule.group)
            if rule.id != "private_key" and rules.is_placeholder(value):
                continue
            severity = rule.severity
            if rule.id == "url_password" and re.match(r"(?:localhost|127\.0\.0\.1|\[::1)", text[m.end() - 1:m.end() + 12]):
                severity = REVISAR
            add(rule.id, rule.guide, severity, *m.span(rule.group))

    if not EXAMPLE_FILE.search(name):
        code = os.path.splitext(name)[1].lower() in CODE_EXT
        for var, value, quoted, start, end in rules.assignments(text, low):
            if rules.generic_is_real(var, value, quoted, code):
                add("generic", "password", REVISAR, start, end, var=var)
    return list(found.values())


def _file_findings(path: str, area: str) -> list[Finding]:
    """Avisos que dependen solo del nombre del archivo."""
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    if ext in CERT_EXT:
        return [Finding(path, "certificate", "certificate", REVISAR, area)]
    if ext in DOC_EXT and PASSWORD_FILE.search(name):
        return [Finding(path, "password_file", "password_file", REVISAR, area)]
    if ext in {".sql", ".dump", ".bak"} and EXPOSED_DIR.search(path):
        return [Finding(path, "dump", "dump", REVISAR, area)]
    return []


def _apply_location(f: Finding) -> Finding:
    if CLOUD_DIR.search(f.path):
        f.severity = URGENTE
        f.note = "Está en una carpeta que se sincroniza con la nube, así que hay copias fuera de este PC."
    elif EXPECTED.search(f.path):
        f.severity = EN_SU_SITIO
        f.note = "Es el sitio donde el programa guarda esta clave. No hace falta moverla, solo no la compartas."
    elif EXPOSED_DIR.search(f.path):
        f.note = "Está en Descargas o en el Escritorio, donde es fácil olvidarla o compartirla sin querer."
    elif os.path.basename(f.path).lower().startswith(".env"):
        f.note = "Los archivos .env suelen guardar claves de proyectos. Lo importante es que no se suba a Git."
    return f


class Scanner:
    def __init__(self, progress=None, cancel: threading.Event | None = None):
        self.progress = progress or (lambda files, found, where: None)
        self.cancel = cancel or threading.Event()
        self.result = Result()
        self._seen: set[str] = set()
        self._lock = threading.Lock()

    def run(self, areas: list[Area]) -> Result:
        for area in areas:
            if self.cancel.is_set():
                break
            self.result.areas.append(area.key)
            if area.kind == "terminal":
                self._environment(area.key)
            for path in area.paths:
                if os.path.isfile(path):
                    self._file(path, area.key)
                elif os.path.isdir(path):
                    self._walk(path, area)
                elif area.key not in self.result.failed_areas:
                    self.result.failed_areas.append(area.key)
        self.result.cancelled = self.cancel.is_set()
        order = {URGENTE: 0, REVISAR: 1, EN_SU_SITIO: 2}
        # Lista nueva y no .sort(): la ventana puede estar leyéndola desde otro hilo.
        self.result.findings = sorted(self.result.findings, key=lambda f: (order[f.severity], f.path.lower()))
        return self.result

    def _walk(self, root: str, area: Area) -> None:
        """Reparte carpetas y grupos de archivos entre varios hilos."""
        # El último en entrar sale primero: así la cola no crece con todo el disco.
        tasks: queue.LifoQueue = queue.LifoQueue()
        errors: list[Exception] = []

        def work():
            while (task := tasks.get()) is not None:
                try:
                    if not self.cancel.is_set() and not errors:
                        folder, files = task
                        if files is None:
                            self._folder(folder, root, area, tasks)
                        else:
                            self._files(files, folder, area)
                except Exception as e:
                    errors.append(e)
                finally:
                    tasks.task_done()

        count = WORKERS_NETWORK if root.startswith("\\\\") else WORKERS  # Ubuntu se lee como si fuera red
        threads = [threading.Thread(target=work, daemon=True) for _ in range(count)]
        tasks.put((root, None))
        for t in threads:
            t.start()
        tasks.join()
        for _ in threads:
            tasks.put(None)
        for t in threads:
            t.join()
        if errors:
            raise errors[0]

    def _folder(self, folder: str, root: str, area: Area, tasks: queue.LifoQueue) -> None:
        try:
            with os.scandir(folder) as it:
                entries = list(it)
        except OSError:
            with self._lock:
                self.result.unreadable.add(folder.lower())
                if folder == root and area.key not in self.result.failed_areas:
                    self.result.failed_areas.append(area.key)
            return
        files = []
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
                # Seguir enlaces contaría dos veces la misma clave (p. ej. ~/.aws de Ubuntu -> Windows).
                if entry.is_symlink() or entry.is_junction() or getattr(info, "st_reparse_tag", 0) == LX_SYMLINK:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    name = entry.name.lower()
                    if name == ".git":
                        config = os.path.join(entry.path, "config")
                        if os.path.isfile(config):
                            files.append((config, None))
                    elif name not in SKIP_DIRS and not (name == "extensions" and ".vscode" in folder.lower()):
                        tasks.put((entry.path, None))
                elif stat.S_ISREG(info.st_mode):
                    files.append((entry.path, info))
            except OSError:
                with self._lock:
                    self.result.unreadable.add(entry.path.lower())
        for i in range(BATCH, len(files), BATCH):
            tasks.put((folder, files[i:i + BATCH]))
        self._files(files[:BATCH], folder, area)

    def _files(self, files: list, folder: str, area: Area) -> None:
        for path, info in files:
            if self.cancel.is_set():
                return
            self._file(path, area.key, info)
        self.progress(self.result.files, len(self.result.findings), folder)

    def _file(self, path: str, area: str, info: os.stat_result | None = None) -> None:
        key = os.path.normcase(os.path.abspath(path))
        with self._lock:
            if key in self._seen:
                return
            self._seen.add(key)
            self.result.files += 1
        found = _file_findings(path, area)
        name = os.path.basename(path).lower()
        ext = os.path.splitext(name)[1]
        missed = ""
        if not (ext in SKIP_EXT or ext in CERT_EXT or name in SKIP_NAMES or name.endswith((".min.js", ".min.css"))):
            try:
                info = info or os.stat(path)
                if getattr(info, "st_file_attributes", 0) & CLOUD_ONLY:
                    missed = "cloud"
                elif info.st_size > MAX_BYTES and not is_history(path):
                    missed = "big"
                elif info.st_size:
                    with open(path, "rb", buffering=0) as fh:
                        text = _decode(fh.read())
                    if text:
                        found += scan_text(text, path, area)
            except OSError:
                missed = "unreadable"
        if found or missed:
            with self._lock:
                self.result.findings += [_apply_location(f) for f in found]
                self.result.cloud_only += missed == "cloud"
                self.result.too_big += missed == "big"
                if missed == "unreadable":
                    self.result.unreadable.add(path.lower())

    def _environment(self, area: str) -> None:
        for name, value in user_environment().items():
            for f in scan_text(f"{name}={value}", f"Variable de entorno: {name}", area):
                f.lines = []
                self.result.findings.append(f)


def user_environment() -> dict[str, str]:
    """Variables de entorno guardadas de forma permanente para este usuario."""
    if sys.platform != "win32":
        return {}
    import winreg
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            for i in range(winreg.QueryInfoKey(key)[1]):
                name, value, _ = winreg.EnumValue(key, i)
                if isinstance(value, str):
                    out[name] = value
    except OSError:
        pass
    return out


def wsl_homes() -> list[str]:
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run(["wsl.exe", "-l", "-q"], capture_output=True, timeout=8,
                             env={**os.environ, "WSL_UTF8": "1"}, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode:
        return []
    names = [n.strip() for n in out.stdout.decode("utf-8", "replace").replace("\0", "").splitlines()]
    return [rf"\\wsl.localhost\{n}\home" for n in names if n and not n.startswith("docker-desktop")]


def default_areas() -> list[Area]:
    home = Path.home()
    history = [home / n for n in sorted(HISTORY_NAMES)]
    appdata = os.environ.get("APPDATA")
    if appdata:
        history += sorted((Path(appdata) / "Microsoft/Windows/PowerShell/PSReadLine").glob("*.txt"))
    areas = [
        Area("terminal", "Historial de la terminal", "Comandos que has escrito y variables guardadas",
             [str(p) for p in history if p.is_file()], "terminal"),
        Area("home", "Mis carpetas", "Documentos, Descargas, Escritorio...", [str(home)]),
    ]
    system = {"windows", "program files", "program files (x86)", "programdata", "users", "perflogs", "recovery",
              "$recycle.bin", "system volume information", "documents and settings", "msocache", "$windows.~bt",
              "$winreagent", "windows.old", "python313"}
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    try:
        others = [e.path for e in os.scandir(drive)
                  if e.is_dir(follow_symlinks=False) and not e.is_junction() and e.name.lower() not in system
                  and not e.stat(follow_symlinks=False).st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM)]
    except (OSError, AttributeError):
        others = []
    if others:
        names = ", ".join(os.path.basename(p) for p in others)
        areas.append(Area("drive", f"Otras carpetas de {drive}", names if len(names) < 48 else names[:45] + "...", others))
    wsl = wsl_homes()
    if wsl:
        areas.append(Area("wsl", "Linux dentro de Windows (WSL)", "Puede tardar un poco más", wsl))
    return areas
