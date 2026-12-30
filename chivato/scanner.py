"""Recorre carpetas y busca claves. Solo lee: nunca modifica ni guarda lo que encuentra.

El valor de una clave no sale de `scan_text`: hacia fuera solo van la ruta, la línea y el tipo.

El trabajo se hace en procesos aparte con la prioridad más baja de Windows. Así la ventana no se congela y el resto
del PC tiene preferencia. `Scanner.run` solo reparte carpetas y junta resultados.
"""

import multiprocessing as mp
import os
import queue
import re
import stat
import subprocess
import sys
import threading
from array import array
from bisect import bisect, bisect_left
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from hashlib import blake2b
from pathlib import Path

from . import bases, contenido, historial, paquetes, papelera, personales, rules
from .externos import system
from .rules import CODE, CONFIG, EN_SU_SITIO, PROSE, REVISAR, URGENTE

MAX_BYTES = 5 * 1024 * 1024
MAX_LINES = 20
THREADS = 4  # por proceso: casi todo es esperar al disco, y más aún en Ubuntu
BATCH, BATCH_BYTES = 64, 2 * 1024 * 1024
MAX_CLEAN = 3_000_000

SKIP_DIRS = {
    "node_modules", "__pycache__", "site-packages", "venv", ".venv", ".venvs", ".tox", ".cache", ".npm", ".bun",
    ".nuget", ".cargo", ".rustup", ".gradle", ".m2", ".vscode-server", ".chivato", "appdata", "vendor",
    "$recycle.bin", "system volume information", ".next", ".nuxt", ".mypy_cache", ".pytest_cache", "zxcvbndata",
}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", "poetry.lock", "uv.lock", "cargo.lock"}
SKIP_EXT = set(
    ".png .jpg .jpeg .gif .webp .ico .bmp .tif .tiff .heic .psd .mp3 .wav .flac .ogg .mp4 .mkv .avi .mov .webm "
    ".zip .rar .7z .gz .tar .xz .iso .vhdx .exe .dll .msi .sys .so .pyd .pyc .class .jar .woff .woff2 .ttf .otf "
    ".pdf .docx .xlsx .pptx .doc .xls .ppt .db .db3 .vscdb .sqlite .sqlite3 .bin .dat .pak .map .svg .1pux .upk .bank .blend .fbx "
    ".onnx .safetensors .parquet .node .wasm .lib .obj .pdb .o .a .apk .aab .dex .cab .mui .etl".split()
)
CODE_EXT = set(
    ".py .pyi .js .mjs .cjs .ts .mts .cts .tsx .jsx .php .java .cs .go .rb .c .h .cpp .hpp .rs .kt .swift .vue .svelte "
    ".html .css .scss .ps1 .psm1 .sh .lua .dart .sql".split()
)
PROSE_EXT = {".md", ".mdx", ".rst", ".jsonl", ".log"}
CERT_EXT = {".pfx", ".p12", ".jks", ".keystore", ".ppk"}
DOC_EXT = {".txt", ".md", ".csv", ".xlsx", ".xls", ".docx", ".doc", ".odt", ".ods", ".pdf", ".rtf"}
NOTE_FILE = re.compile(r"(?i)\.(?:txt|rtf|docx?|odt)(?:[\\/]|$)")  # donde la gente apunta cosas
OFFICE_FILE = re.compile(r"(?i)\.(?:docx|xlsx|pptx|od[tsp])[\\/]")  # lo de dentro de un documento de Office
PASSWORD_FILE = re.compile(r"(?i)passwords?|contrase(?:ñ|n)as?|(?:^|[\W_])claves?(?:[\W_]|$)")
PASSWORD_EXPORT = re.compile(
    r"(?i)^(?:bitwarden_export|lastpass_export|.*\.1pux$|(?:google |microsoft )?(?:chrome|edge|brave|firefox|opera)"
    r"[ _\-](?:passwords|contraseñas).*\.(?:csv|json)$)")
RECOVERY = re.compile(r"(?i)(?:recovery|backup|respaldo|recuperaci[oó]n|emergencia)[ _\-]?(?:codes?|keys?|kit)|"
                      r"(?:c[oó]digos?|claves?)[ _\-]de[ _\-](?:respaldo|recuperaci[oó]n|seguridad)|emergency[ _\-]kit")
WALLET = re.compile(r"(?i)^(?:wallet\.dat|UTC--\d{4}-\d\d-\d\dT.*--[0-9a-f]{40})$")
# «10 claves para invertir» es un libro. «Claves para entrar», sin el número, puede ser una lista de contraseñas.
ADVICE = re.compile(r"(?i)(?:^|[\W_])(?:\d{1,3}|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)[ _\-]+claves[ _\-]+(?:para|del?)[ _\-]+[a-záéíóú]{4}")
# Una web guardada con el navegador deja sus archivos en una carpeta «Título de la página_files». Lo que traen ya lo ve cualquiera que entre en ella.
SAVED_WEB = re.compile(r"(?i)\.(?:descarga|download)$|[\\/][^\\/]* [^\\/]*_(?:files|archivos)[\\/](?:[^\\/.]+|[^\\/]+\.(?:js|css|html?))$")
_SAVED_FROM = "<!-- saved from url=("
# Las claves con las que Python se prueba a sí mismo. Vienen en cada instalación, iguales para todo el mundo.
PYTHON_TESTS = re.compile(r"(?i)[\\/]test[\\/](?:certdata[\\/])?(?:badcert|badkey|keycert\d?|keycert\.passwd|ssl_key|ssl_key\.passwd|wrongcert)\.pem$")
_BACKUP = re.compile(rb"TAPE|MSSQLBAK|PGDMP|SQLite format 3|.{4}Standard (?:Jet|ACE) DB", re.S)
_SQL = re.compile(r"(?i)create table|insert into|(?:mysql|sql server|database) dump|drop table")
EXAMPLE_FILE = re.compile(r"(?i)\.(?:example|sample|template|dist)(?:\.|$)|\.env\.(?:ejemplo)$")
TEST_FILE = re.compile(r"(?i)[\\/](?:tests?|__tests__|specs?|fixtures|mocks?|examples?)[\\/]|[\\/]test_[^\\/]*$|\.(?:test|spec)\.")
AI_CHAT = re.compile(r"(?i)[\\/]\.(?:claude[\\/](?:projects|file-history|history)|codex[\\/](?:sessions|history|archived)|"
                     r"gemini[\\/].*[\\/]brain|local[\\/]share[\\/]opencode[\\/](?!auth\.json))")
# Claude guarda aquí una copia de cada archivo que cambia, sin su nombre. Si es la prueba de un programa, solo se sabe por lo que lleva dentro.
_AI_COPY = re.compile(r"(?i)[\\/]\.claude[\\/]file-history[\\/]")
_TEST_CODE = re.compile(r"(?m)^[ \t]{0,12}(?:(?:async )?def test_\w+\(|(?:it|test|describe)\([\"'`])")
# Lo que Claude apunta para recordar. El nombre es el tema de la nota; lo de dentro se mira igual.
_AI_NOTE = re.compile(r"(?i)[\\/]\.claude[\\/]projects[\\/][^\\/]+[\\/]memory[\\/]")
# Material que instalan los asistentes, lleno de ejemplos.
AI_DOCS = re.compile(r"(?i)[\\/]\.(?:claude|codex|agents|gemini|copilot|opencode|cursor)[\\/](?:.*[\\/])?(?:plugins|skills)$")
HISTORY_NAMES = {".bash_history", ".zsh_history", ".python_history", ".psql_history", ".mysql_history",
                 ".node_repl_history"}
CLOUD_DIR = re.compile(r"(?i)[\\/](?:onedrive[^\\/]*|dropbox|google ?drive|mi unidad|icloud ?drive)[\\/]")
EXPOSED_DIR = re.compile(r"(?i)[\\/](?:downloads|descargas|desktop|escritorio)[\\/]")
# Sitios donde los propios programas guardan sus claves.
EXPECTED = re.compile(
    r"(?i)[\\/](?:\.ssh[\\/][^\\/]+|\.gnupg[\\/].+|\.aws[\\/](?:credentials|config|sso[\\/].+)|\.azure[\\/].+|"
    r"\.kube[\\/]config|\.docker[\\/]config\.json|\.claude[\\/](?:\.credentials\.json|sessions[\\/].+)|\.codex[\\/](?:auth\.json|config\.toml)|"
    r"\.config[\\/](?:gh[\\/]hosts\.yml|opencode[\\/]service\.json|Code[\\/]agent-host[\\/].+)|"
    r"\.local[\\/](?:state[\\/]opencode[\\/]service|share[\\/]opencode[\\/]auth)\.json|\.npmrc|\.pypirc|ngrok\.yml)$"
)
GAME = re.compile(r"(?i)[\\/](?:My Games|Rockstar Games)[\\/]")
LX_SYMLINK = 0xA000001D  # enlace de Linux visto desde Windows
CLOUD_ONLY = 0x1000 | 0x40000 | 0x400000  # archivos que habría que descargar para leer


@dataclass
class Finding:
    """Un aviso: dónde está, qué es y qué gravedad tiene. Nunca lleva la clave dentro."""
    path: str
    rule: str
    guide: str
    severity: str
    area: str
    count: int = 1
    lines: list[int] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    note: str = ""
    reason: str = ""
    shown: str = ""  # ruta para enseñar, si la real no se entiende (papelera)
    refs: list[str] = field(default_factory=list)  # versiones de Git donde está
    # Sin tipo a propósito: no son campos, así que no se guardan (ver repetidas.py).
    marks = frozenset()  # sellos de sus claves, para saber cuáles se repiten
    also = ()  # otros avisos con la misma clave, si se enseñan juntos

    @property
    def id(self) -> str:
        """Lo que distingue a un aviso de otro entre búsquedas: el sitio y el tipo."""
        return f"{self.path.lower()}|{self.rule}"

    def to_dict(self) -> dict:
        """Para guardarlo en la memoria."""
        return asdict(self)


@dataclass
class Area:
    """Una zona que se puede marcar en la ventana."""
    key: str
    label: str
    hint: str
    paths: list[str]
    kind: str = "folder"  # folder | terminal | programs


@dataclass
class Result:
    """Todo lo que deja una búsqueda: avisos, cuánto se ha mirado y qué se ha quedado sin mirar."""
    findings: list[Finding] = field(default_factory=list)
    areas: list[str] = field(default_factory=list)
    failed_areas: list[str] = field(default_factory=list)
    unreadable: set[str] = field(default_factory=set)
    files: int = 0
    too_big: int = 0
    cloud_only: int = 0
    unchanged: int = 0
    cancelled: bool = False
    repos: int = 0
    versions: int = 0
    no_git: bool = False
    packages: int = 0
    no_list: bool = False


@dataclass
class Task:
    """Un trozo de trabajo para un proceso de búsqueda."""
    kind: str  # folder | files | env | programs | git | packages
    area: str
    folder: str = ""
    files: list = field(default_factory=list)
    root: bool = False


@dataclass
class Batch:
    """Lo que devuelve un trabajador por cada tarea."""
    task: Task
    findings: list[Finding] = field(default_factory=list)
    todo: list[Task] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    clean: list[int] = field(default_factory=list)
    files: int = 0
    too_big: int = 0
    cloud_only: int = 0
    unchanged: int = 0
    repos: int = 0
    versions: int = 0
    no_git: bool = False
    packages: int = 0
    failed: bool = False
    error: str = ""


# --- memoria de archivos sin novedad ------------------------------------------
@lru_cache(1)
def version() -> str:
    """Cambia cuando cambian los filtros: entonces hay que volver a mirarlo todo."""
    here = Path(__file__).parent
    return blake2b(b"".join((here / f).read_bytes() for f in
                            ("rules.py", "scanner.py", "huecos.py", "historial.py", "contenido.py", "bases.py", "papelera.py", "paquetes.py",
                             "personales.py")),
                   digest_size=8).hexdigest()


def fingerprint(path: str, size: int, mtime: int) -> int:
    """Huella de un archivo limpio. Si cambia el archivo o cambian los filtros, cambia la huella y se vuelve a leer."""
    key = f"{path}|{size}|{mtime}|{version()}".encode("utf-8", "surrogatepass")
    return int.from_bytes(blake2b(key, digest_size=8).digest(), "little")


def load_clean(file: str | None) -> set[int]:
    """Las huellas de lo que estaba limpio la vez anterior. Si el archivo está dañado, se empieza de cero."""
    data = array("Q")
    if file:
        try:
            data.frombytes(Path(file).read_bytes())
        except (OSError, ValueError):
            return set()
    return set(data)


def save_clean(file: str, clean: set[int]) -> None:
    """Escribe primero en otro archivo: si se corta la luz a medias, el anterior sigue entero."""
    tmp = Path(file).with_suffix(".tmp")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(array("Q", clean).tobytes())
    os.replace(tmp, file)


def readable(name: str) -> bool:
    """¿Merece la pena mirar un archivo de un ZIP o del historial, a juzgar por su ruta?"""
    parts = re.split(r"[\\/]", name.lower())
    ext = os.path.splitext(parts[-1])[1]
    return not (ext in SKIP_EXT or ext in CERT_EXT or parts[-1] in SKIP_NAMES or parts[-1].endswith((".min.js", ".min.css", ".map"))
                or any(p in SKIP_DIRS for p in parts[:-1]))


# --- análisis de un archivo ---------------------------------------------------
def is_history(path: str) -> bool:
    """¿Es el historial o la transcripción de una terminal?"""
    folder, name = os.path.split(path)
    return name.lower() in HISTORY_NAMES or os.path.basename(folder).lower() == "psreadline" or name.lower().startswith(
        "powershell_transcript.")


_salt = os.urandom(16)  # distinto en cada búsqueda y nunca se guarda


def _seal(value: str) -> int:
    """El sello de una clave en esta búsqueda: sirve para ver si dos son iguales, no para averiguarla."""
    return int.from_bytes(blake2b(value.encode("utf-8", "surrogatepass"), digest_size=8, key=_salt).digest(), "little")


def _decode(data: bytes) -> str | None:
    """Los bytes de un archivo como texto, o nada si es binario."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\0" in data[:4096]:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


_ESCAPE = re.compile(r"\\+[nrt]")
_LOCAL_HOST = re.compile(r"(?i)localhost|[\w.\-]+\.test(?![\w.\-])|127\.0\.0\.1|\[::1|host\.docker\.internal")
_PLAIN_HOST = re.compile(r"[\w\-]+(?![\w.\-])")  # sin puntos: el nombre de un contenedor
_HAR = re.compile(r'(?i)"name"\s*:\s*"(?:cookie|set-cookie|authorization)"')
_STORAGE = re.compile(r'"cookies"\s*:\s*\[\s*\{')


def _session_or_export(text: str, path: str, ext: str) -> tuple[str, str, str] | None:
    """Archivos que son, enteros, una sesión o una lista de contraseñas: (regla, guía, gravedad)."""
    if ext == ".har":
        return ("har", "session_file", URGENTE if EXPOSED_DIR.search(path) else REVISAR) if _HAR.search(text) else None
    if text.startswith(("# Netscape HTTP Cookie File", "# HTTP Cookie File")):
        return "cookies", "session_file", URGENTE
    if ext == ".json" and '"httpOnly"' in text and _STORAGE.search(text):
        return "storage_state", "session_file", REVISAR
    if ext == ".rdp" and "password 51:b:" in text:
        return "rdp", "weak_store", REVISAR
    if ext == ".csv":
        head, _, rest = text.partition("\n")
        columns = {c.strip().strip('"').lower() for c in re.split("[,;\t]", head[:1000])}
        if rest.strip() and columns & {"password", "contraseña", "login_password"} and columns & {
                "url", "username", "login_username", "website", "login_uri", "usuario"}:
            return "password_export", "password_export", URGENTE
    return None


_MANUAL_HOST = re.compile(r"(?i)(?:[\w\-]+\.)*(?:(?:example|ejemplo|bogus)\.(?:com|org|net|es)|[\w\-]+\.(?:example|invalid))(?![\w\-]|\.\w)")
_FIREBASE = re.compile(r"(?i)authDomain|firebaseapp\.com|firebasestorage|mobilesdk_app_id|GOOGLE_APP_ID")
_JOINED = re.compile(r"[\"'][ \t]*\+")


def scan_text(text: str, path: str, area: str, spy=None) -> list[Finding]:
    """`spy(regla, valor, línea, nombre)` recibe cada hallazgo; los avisos nunca llevan el valor."""
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    special = _session_or_export(text, path, ext)
    if special:
        rule, guide, severity = special
        return [Finding(path, rule, guide, severity, area, reason=rules.reason(rule))]

    if ext in (".json", ".jsonl") and "\\" in text:
        text = _ESCAPE.sub(lambda m: "\v".rjust(len(m[0])), text)  # misma longitud, mismas líneas
    low = text.replace("\u0130", "i").lower()  # la única letra que cambia de tamaño y descuadraría las posiciones
    history, chat, test = is_history(path), bool(AI_CHAT.search(path)), bool(TEST_FILE.search(path))
    style = PROSE if chat or ext in PROSE_EXT else CODE if ext in CODE_EXT else CONFIG
    saved = bool(SAVED_WEB.search(path)) or ext in (".html", ".htm") and _SAVED_FROM in text[:3000]
    if _AI_COPY.search(path) and len(_TEST_CODE.findall(text)) > 1:
        test = invented = True
    else:
        invented = test and ext in CODE_EXT  # las pruebas de un programa están llenas de contraseñas de mentira
    translated, local = bool(rules.TRANSLATION.search(path)), bool(rules.COMPOSE.search(path))
    taken: list[tuple[int, int]] = []  # siempre en orden y sin solaparse
    found: dict[str, Finding] = {}

    breaks: list[int] = []  # dónde acaba cada línea; solo se calcula si hay algo que señalar

    def line_of(at: int) -> int:
        if not breaks:
            breaks.extend(m.start() for m in re.finditer("\n", text))
            breaks.append(len(text))
        return bisect_left(breaks, at) + 1

    def add(rule_id, guide, severity, start, end, var=""):
        i = bisect(taken, (start, end))
        if i and taken[i - 1][1] > start or i < len(taken) and taken[i][0] < end:
            return
        taken.insert(i, (start, end))
        if spy:
            spy(rule_id, text[start:end], line_of(start), var)
        f = found.get(rule_id)
        if f is None:
            guide = "history" if history else "ai_chat" if chat else "log" if ext == ".log" else guide
            f = found[rule_id] = Finding(path, rule_id, guide, severity, area, 0, reason=rules.reason(rule_id))
        f.count += 1
        if rule_id != "private_key":  # de esas solo se lee la cabecera, que es igual en todas
            f.marks |= {_seal(text[start:end])}
        if len(f.lines) < MAX_LINES:
            f.lines.append(line_of(start))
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
            rule_id, guide, severity = rule.id, rule.guide, rule.severity
            if rule_id == "private_key":
                if PYTHON_TESTS.search(path):
                    continue
                if guide == "private_key" and EXPECTED.search(path) and rules.ssh_is_open(text[m.start():m.start() + 400]):
                    rule_id = guide = "ssh_open"
            elif rules.is_placeholder(value) or rule_id == "seed" and not rules.is_seed(value):
                continue
            elif rules.is_impossible(rule_id, value) or guide in ("token", "cloud") and rule_id not in ("jwt", "docker") and rules.is_filler(value):
                continue
            elif rule_id == "google" and saved or rule_id == "netrc" and invented:
                continue
            elif rule_id == "google" and _FIREBASE.search(text, max(0, m.start() - 1500), m.end() + 1500):
                rule_id, severity = "google_web", REVISAR
            elif rule_id == "jwt":
                line = text[text.rfind("\n", 0, m.start()) + 1:m.start()][-80:]
                claims = rules.jwt_claims(value)
                if rules.harmless_jwt(claims, path) or re.search(r"(?:NEXT_PUBLIC|EXPO_PUBLIC|REACT_APP|VITE|NUXT_PUBLIC)_", line):
                    continue
                if claims.get("role") == "service_role":
                    rule_id, severity = "supabase_admin", URGENTE if style == CODE and not test else REVISAR
            elif rule_id == "url_password":
                host = m.end() - 1
                near = bool(_LOCAL_HOST.match(text, host) or _PLAIN_HOST.match(text, host))
                if _MANUAL_HOST.match(text, host):
                    continue
                if text[max(0, m.start() - 6):m.start()] == "dotenv" or rules.is_trivial(value) and (near or test or style == PROSE):
                    continue
                if invented:
                    continue
                if near or test:
                    severity = REVISAR
            add(rule_id, guide, severity, *m.span(rule.group))

    if not (EXAMPLE_FILE.search(name) or invented or saved):
        for var, value, quoted, start, end in rules.assignments(text, low):
            if quoted and _JOINED.match(text, end):
                continue  # `"abc" + otra`: es un trozo, no una clave entera
            if translated and (" " in value or not re.search(r"\d", value)) or local and rules.is_trivial(value):
                continue
            if rules.generic_is_real(var, value, quoted, style, test):
                add("generic", "password", REVISAR, start, end, var=var)
        if not test:  # en las pruebas de un programa, tarjetas y cuentas son inventadas
            notes = ext in DOC_EXT or bool(OFFICE_FILE.search(path))
            for start, end, coded in personales.cards(text, low, notes, text[:text.find("\n") + 1][:1000] if ext == ".csv" else ""):
                add("card", "card", REVISAR, start, end)
                if coded and "card" in found:  # basta con que una de las del archivo lo lleve
                    found["card"].severity = URGENTE
            for start, end in personales.ibans(text, low, notes):
                add("iban", "iban", REVISAR, start, end)
            for start, end in personales.accounts(text, notes and ext != ".csv", bool(NOTE_FILE.search(path))):
                add("account", "account", REVISAR, start, end)
    return list(found.values())


def _file_findings(path: str, area: str) -> list[Finding]:
    """Avisos que dependen solo del nombre del archivo."""
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    rule = ""
    if ext in CERT_EXT:
        rule, severity = "certificate", REVISAR
    elif PASSWORD_EXPORT.match(name):
        rule, severity = "password_export", URGENTE
    elif WALLET.match(name):
        return [Finding(path, "wallet_file", "wallet", REVISAR, area, reason=rules.reason("wallet_file"))]
    elif ext in DOC_EXT and RECOVERY.search(name) and ext != ".md":
        rule, severity = "recovery_codes", REVISAR
    elif ext in DOC_EXT and PASSWORD_FILE.search(name) and not ADVICE.search(name) and not _AI_NOTE.search(path):
        rule, severity = "password_file", REVISAR
    elif ext in {".sql", ".dump", ".bak"} and EXPOSED_DIR.search(path):
        rule, severity = "dump", REVISAR
    return [Finding(path, rule, rule, severity, area, reason=rules.reason(rule))] if rule else []


def _is_backup(path: str) -> bool:
    """¿Guarda un .bak una base de datos? AutoCAD y otros programas usan la misma terminación para la copia de un dibujo."""
    with open(path, "rb") as file:
        head = file.read(65536)
    return bool(_BACKUP.match(head) or _SQL.search(_decode(head) or ""))


def _apply_location(f: Finding) -> Finding:
    """Ajusta la gravedad según la carpeta: no es lo mismo la nube que los registros de un juego."""
    if CLOUD_DIR.search(f.path) and f.rule != "iban":  # un número de cuenta va en cada factura: ni en la nube es urgente
        f.severity = URGENTE
        f.note = "Está en una carpeta que se sincroniza con la nube, así que hay copias fuera de este PC."
    elif f.rule == "ssh_open":
        f.severity = REVISAR
    elif GAME.search(f.path) and f.guide in ("log", "browser_profile"):
        f.severity = EN_SU_SITIO
        f.note = ("Es el registro de un juego: suelen ser contraseñas de partida o claves de un solo uso." if f.guide == "log"
                  else "Es el navegador interno que usa el programa del juego.")
    elif EXPECTED.search(f.path):
        f.severity = EN_SU_SITIO
        f.note = "Es el sitio donde el programa guarda esta clave. No hace falta moverla, solo no la compartas."
    elif EXPOSED_DIR.search(f.path):
        f.note = "Está en Descargas o en el Escritorio, donde es fácil olvidarla o compartirla sin querer."
    elif os.path.basename(f.path).lower().startswith(".env"):
        f.note = "Los archivos .env suelen guardar claves de proyectos. Lo importante es que no se suba a Git."
    elif TEST_FILE.search(f.path):
        f.note = "Está en una carpeta de pruebas o ejemplos, así que puede ser inventada."
        if f.rule == "private_key":
            f.severity = REVISAR
    return f


def _apply_git(found: list[Finding]) -> None:
    """Un .env que Git deja fuera es justo donde deben estar las claves de un proyecto."""
    mine = [f for f in found if os.path.basename(f.path).lower().startswith(".env") and f.severity != EN_SU_SITIO
            and not (CLOUD_DIR.search(f.path) or EXPOSED_DIR.search(f.path))]
    out = historial.ignored(mine[0].path) if mine else None
    for f in mine:
        if out:
            f.severity = EN_SU_SITIO
            f.note = "Git deja fuera este archivo, así que no se sube con el proyecto. Es el sitio correcto, solo no lo compartas."
        elif out is False:
            f.note = "Git no deja fuera este archivo: si guardas el proyecto, la clave se guarda con él. " + (
                "Es un archivo de ejemplo, así que cambia la clave por un texto inventado."
                if EXAMPLE_FILE.search(os.path.basename(f.path)) else "Añádelo a .gitignore.")


def _in_trash(f: Finding, path: str, before: str) -> Finding:
    """Convierte el aviso en uno de la papelera, con la ruta que tenía el archivo antes de borrarlo."""
    f.path, f.guide = path, "trash"
    if before != path:
        f.shown = before
    f.note = (f.note + " " if f.note else "") + "Está en la papelera: sigue en el disco hasta que se borre del todo."
    return f


def _settings(text: str, path: str, area: str) -> list[Finding]:
    """Ajustes peligrosos y arranques automáticos que haya en un archivo de configuración."""
    from . import huecos
    return huecos.settings(area, path, text) + huecos.autorun(area, path, text)


# --- trabajadores -------------------------------------------------------------
class Worker:
    """Hace tareas sueltas. No sabe nada del resto de la búsqueda."""

    def __init__(self, skip: set[str], clean: set[int], bad_list: str | None = None):
        self.skip, self.clean, self.bad_list = skip, clean, bad_list

    def do(self, task: Task) -> Batch:
        """Hace un trozo de trabajo. Lo que falla se apunta como «sin mirar» y no detiene a los demás."""
        out = Batch(task)
        try:
            if task.kind == "folder":
                self._folder(task, out)
            elif task.kind == "files":
                self._files(task.files, task, out)
            elif task.kind == "git":
                self._git(task, out)
            elif task.kind == "packages":
                self._packages(task, out)
            elif task.kind == "env":
                self._environment(task, out)
            else:
                from . import huecos
                out.findings = huecos.audit(task.area)
        except Exception as e:
            out.error = type(e).__name__  # sin el mensaje: podría llevar texto del archivo
        return out

    def _folder(self, task: Task, out: Batch) -> None:
        """Mira una carpeta: reparte sus subcarpetas y sus archivos en trabajos nuevos."""
        folder = task.folder
        try:
            with os.scandir(folder) as it:
                entries = list(it)
        except OSError:
            out.unreadable.append(folder.lower())
            out.failed = task.root
            return
        names = {e.name for e in entries}
        if "Preferences" in names and names & {"Secure Preferences", "Network", "GPUCache"}:
            return  # interior de un navegador: miles de tokens internos que no son tuyos
        if "Local State" in names and any(n == "Default" or n.startswith("Profile ") for n in names):
            if any(os.path.isfile(os.path.join(folder, n, c)) for n in names if n == "Default" or n.startswith("Profile ")
                   for c in (r"Network/Cookies", "Cookies")):
                out.findings.append(_apply_location(Finding(folder, "browser_profile", "browser_profile", REVISAR, task.area,
                                                            reason=rules.reason("browser_profile"))))
            return
        if {"HEAD", "objects", "refs"} <= names:
            out.todo.append(Task("git", task.area, folder))  # repositorio sin archivos, solo el historial
            return
        parent = os.path.basename(folder).lower()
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
                            out.todo.append(Task("git", task.area, folder))
                    elif not (name in SKIP_DIRS or name == "extensions" and parent.startswith(".")
                              or name == "framework" and parent == "storage"
                              or name.startswith("python3") and parent == "lib"
                              or name == "cache" and parent in (".composer", "composer", ".yarn", "pip")
                              or name in ("plugins", "skills") and AI_DOCS.search(entry.path)):
                        out.todo.append(Task("folder", task.area, entry.path))
                    elif self.bad_list and paquetes.is_store(name, parent):
                        out.todo.append(Task("packages", task.area, entry.path))
                elif stat.S_ISREG(info.st_mode):
                    if not self.skip or os.path.normcase(entry.path) not in self.skip:
                        files.append((entry.path, (info.st_size, info.st_mtime_ns, getattr(info, "st_file_attributes", 0))))
            except OSError:
                out.unreadable.append(entry.path.lower())
        if self.bad_list:
            locks = [path for path, info in files if info and paquetes.is_lock(os.path.basename(path).lower())]
            if locks:
                out.todo.append(Task("packages", task.area, folder, locks))
        groups, size = [[]], 0
        for file in files:
            weight = min(file[1][0], MAX_BYTES) if file[1] else 0
            if groups[-1] and (len(groups[-1]) >= BATCH or size + weight > BATCH_BYTES):
                groups.append([])
                size = 0
            groups[-1].append(file)
            size += weight
        out.todo += [Task("files", task.area, folder, g) for g in groups[1:]]
        self._files(groups[0], task, out)

    def _files(self, files: list, task: Task, out: Batch) -> None:
        """Mira un grupo de archivos, uno a uno."""
        for path, info in files:
            out.files += 1
            try:
                self._file(path, info, task.area, out)
            except (OSError, RecursionError, MemoryError):  # hecho a propósito para estorbar: no puede parar la búsqueda entera
                out.unreadable.append(path.lower())

    def _file(self, path: str, info: tuple | None, area: str, out: Batch) -> None:
        """Mira un archivo: primero por su nombre y luego, si se puede leer, por su contenido."""
        trash = papelera.inside(path)
        label = papelera.original(path) if trash else path  # en la papelera los archivos pierden el nombre
        place = (lambda f: _in_trash(f, path, label)) if trash else _apply_location
        found = _file_findings(label, area)
        if label.lower().endswith(".bak") and found and not (info and info[2] & CLOUD_ONLY) and not _is_backup(path):
            found = []
        out.findings += [place(f) for f in found]
        name = os.path.basename(path).lower()
        ext = os.path.splitext(name)[1]
        container = ext in contenido.CONTAINERS
        if ext in SKIP_EXT and not container or ext in CERT_EXT or name in SKIP_NAMES or name.endswith((".min.js", ".min.css")):
            return
        if info is None:
            s = os.stat(path)
            info = s.st_size, s.st_mtime_ns, getattr(s, "st_file_attributes", 0)
        size, mtime, attributes = info
        if not size:
            return
        if attributes & CLOUD_ONLY:
            out.cloud_only += 1
            return
        if size > (contenido.most(ext) if container else MAX_BYTES) and ext != ".har" and not is_history(path):
            out.too_big += 1
            return
        mark = fingerprint(path, size, mtime)
        if mark in self.clean:
            out.unchanged += 1
            out.clean.append(mark)
            return
        if container:
            inside = self._container(path, label, ext, area)
        else:
            with open(path, "rb", buffering=0) as fh:
                text = _decode(fh.read(MAX_BYTES) if ext == ".har" else fh.read())
            inside = scan_text(text, label, area) + _settings(text, label, area) if text else []
        if inside:
            if any(f.rule == "password_export" for f in found):
                inside = []
            inside = [place(f) for f in inside]
            if not trash:
                _apply_git(inside)
            out.findings += inside
        else:
            out.clean.append(mark)

    @staticmethod
    def _container(path: str, label: str, ext: str, area: str) -> list[Finding]:
        """Mira dentro de un comprimido o un documento. Sale un solo aviso por tipo de clave."""
        found: dict[str, Finding] = {}
        where: dict[str, list[str]] = {}
        for name, text in contenido.texts(path, ext, readable, _decode):
            for f in scan_text(text, os.path.join(label, name), area):
                f.path, f.lines = path, []
                if f.guide == "log":
                    f.guide = "password"
                same = found.setdefault(f.rule, f)
                if same is not f:
                    same.count += f.count
                    same.marks |= f.marks
                    same.names += [n for n in f.names if n not in same.names][:5 - len(same.names)]
                if name not in where.setdefault(f.rule, []):
                    where[f.rule].append(name)
        if ext not in contenido.OFFICE:
            for rule, names in where.items():
                found[rule].note = ("Está dentro, en la tabla: " if ext in bases.EXTENSIONS else "Está dentro, en: ") + ", ".join(names[:3]) + (" y otros." if len(names) > 3 else ".")
        return list(found.values())

    def _git(self, task: Task, out: Batch) -> None:
        """Una clave por regla y repositorio: la misma suele repetirse en decenas de versiones."""
        repo = task.folder
        if not historial.available(repo):
            out.no_git = True
            return
        out.repos += 1
        found: dict[str, Finding] = {}
        values: dict[str, set[str]] = {}
        for git_dir in historial.git_dirs(repo):
            try:
                names = {oid: name for oid, name in historial.versions(git_dir).items() if readable(name)}
                marks = {oid: fingerprint("git:" + oid, 0, 0) for oid in names}
                out.clean += [m for m in marks.values() if m in self.clean]
                sizes = historial.sizes(git_dir, [oid for oid, m in marks.items() if m not in self.clean])
                out.versions += len(marks) - len(sizes)
                wanted = [oid for oid, size in sizes.items() if 0 < size <= historial.MAX_BLOB]
                for oid, data in historial.blobs(git_dir, wanted):
                    out.versions += 1
                    name, text = names[oid], _decode(data)
                    hits = {}
                    for f in self._version(text, os.path.join(repo, name), task.area, hits) if text else ():
                        same = found.setdefault(f.rule, f)
                        same.marks |= f.marks
                        values.setdefault(f.rule, set()).update(hits.get(f.rule, ()))
                        if name not in same.names and len(same.names) < 5:
                            same.names.append(name)
                        if len(same.refs) < historial.MAX_REFS:
                            same.refs.append(f"{git_dir}|{oid}|{name}")
                    if not hits:
                        out.clean.append(marks[oid])
            except (OSError, subprocess.SubprocessError):
                out.unreadable.append(repo.lower())
                continue
        host = historial.remote_host(historial.git_dirs(repo)[0])
        for rule, f in found.items():
            f.path, f.count = repo, len(values[rule]) or 1
            f.note = (f"Este proyecto tiene una copia en {host}: quien pueda verlo allí puede ver también las versiones antiguas."
                      if host else "Este proyecto no parece tener copia en internet, pero la clave viaja con él si lo compartes.")
            out.findings.append(f)

    @staticmethod
    def _version(text: str, path: str, area: str, hits: dict) -> list[Finding]:
        """Mira una versión antigua de un archivo guardada en Git."""
        test = bool(TEST_FILE.search(path))
        keep = []
        for f in scan_text(text, path, area, lambda rule, value, line, name: hits.setdefault(rule, set()).add(value)):
            if test and f.rule in ("generic", "url_password"):
                hits.pop(f.rule, None)  # contraseñas inventadas para las pruebas
                continue
            f.guide, f.lines, f.names = "git_history", [], []
            keep.append(f)
        for f in keep:
            hits.setdefault(f.rule, set())
        return keep

    def _packages(self, task: Task, out: Batch) -> None:
        """Compara los paquetes de un proyecto o de un almacén con la lista de maliciosos."""
        places = []
        for lock in task.files:
            try:
                places.append((lock, paquetes.read_lock(lock)))
            except (OSError, ValueError, AttributeError, TypeError, RecursionError):  # a medio escribir o con otro formato
                out.unreadable.append(lock.lower())
        if not task.files:
            try:
                places = paquetes.read_store(task.folder)
            except (OSError, ValueError, AttributeError, TypeError, RecursionError):
                out.unreadable.append(task.folder.lower())
        for path, found in places:
            out.packages += len(found)
            bad = paquetes.bad_ones(found, self.bad_list)
            if not bad:
                continue
            rule = "bad_extension" if bad[0][0] in ("vscode", "openvsx") else "bad_package"
            whole = all(reach == "todas" for *_, reach in bad)
            f = Finding(path, rule, rule, REVISAR, task.area, len(bad), [], [f"{name} {version}".strip() for _, name, version, *_ in bad][:8],
                        reason=rules.reason(rule), refs=[ref for *_, ref, _ in bad if ref][:8])
            f.note = "El proyecto lo pide, pero puede que no esté instalado." if task.files else "Está instalado."
            if rule == "bad_package":
                f.note += " La denuncia es contra todas sus versiones." if whole else " La denuncia es contra la versión que tienes."
            out.findings.append(f)

    @staticmethod
    def _environment(task: Task, out: Batch) -> None:
        """Mira las variables de entorno del usuario."""
        for name, value in user_environment().items():
            text, path = f"{name}={value}", f"Variable de entorno: {name}"
            for f in scan_text(text, path, task.area) + _settings(text, path, task.area):
                f.lines = []
                out.findings.append(f)


def _loop(worker: Worker, tasks, out, alive=lambda: True) -> None:
    """Va cogiendo trabajos de la cola hasta que se acaban o se cierra la ventana."""
    while True:
        try:
            task = tasks.get(timeout=2)
        except queue.Empty:
            if alive():
                continue
            return
        if task is None:
            return
        out.put(worker.do(task))


def _low_priority() -> None:
    """CPU y disco solo cuando nadie más los necesita."""
    if sys.platform != "win32":
        os.nice(19)
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetPriorityClass.argtypes = wintypes.HANDLE, wintypes.DWORD
    me = kernel.GetCurrentProcess()
    kernel.SetPriorityClass(me, 0x40)  # IDLE_PRIORITY_CLASS
    low = wintypes.ULONG(1)
    ntdll = ctypes.WinDLL("ntdll")
    ntdll.NtSetInformationProcess.argtypes = wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG
    ntdll.NtSetInformationProcess(me, 33, ctypes.byref(low), 4)  # ProcessIoPriority = baja


def _process(tasks, out, skip: set[str], clean_file: str | None, bad_list: str | None, salt: bytes) -> None:
    """Lo que ejecuta cada proceso de búsqueda: varios hilos que comparten la misma cola."""
    global _salt
    _salt = salt  # el mismo en todos los procesos: si no, no se verían las repetidas
    _low_priority()
    worker, alive = Worker(skip, load_clean(clean_file), bad_list), mp.parent_process().is_alive
    threads = [threading.Thread(target=_loop, args=(worker, tasks, out, alive), daemon=True) for _ in range(THREADS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


class Scanner:
    """Reparte el trabajo. `processes=0` lo hace todo en este proceso (para pruebas)."""

    def __init__(self, progress=None, cancel: threading.Event | None = None, clean_file: str | None = None,
                 processes: int | None = None, bad_list: str | None = None):
        self.progress = progress or (lambda files, found, where: None)
        self.cancel = cancel or threading.Event()
        self.clean_file = clean_file
        self.bad_list = bad_list if bad_list and os.path.isfile(bad_list) else None
        self.processes = max(1, min(4, (os.cpu_count() or 4) // 4)) if processes is None else processes
        self.result = Result()
        self._logs: dict[str, Finding] = {}

    def run(self, areas: list[Area]) -> Result:
        """Busca en todas las zonas y devuelve el resultado. No vuelve hasta que termina o se cancela."""
        global _salt
        _salt = os.urandom(16)
        r = self.result
        r.no_list = not self.bad_list
        pending: list[Task] = []
        for area in areas:
            r.areas.append(area.key)
            if area.kind == "programs":
                pending.append(Task("programs", area.key))
                if self.bad_list:
                    pending += [Task("packages", area.key, p) for p in paquetes.global_stores()]
            if area.kind == "terminal":
                pending.append(Task("env", area.key))
            files = [(p, None) for p in area.paths if os.path.isfile(p)]
            if files:
                pending.append(Task("files", area.key, "", files))
            for p in area.paths:
                if os.path.isdir(p):
                    pending.append(Task("folder", area.key, p, root=True))
                elif not os.path.isfile(p) and area.key not in r.failed_areas:
                    r.failed_areas.append(area.key)
        skip = {os.path.normcase(p) for t in pending if t.kind == "files" for p, _ in t.files}
        clean: set[int] = set()
        try:
            self._coordinate(pending[::-1], skip, clean)
        finally:
            # También si se cancela: lo ya mirado no hay que repetirlo la próxima vez.
            if self.clean_file and clean:
                clean |= load_clean(self.clean_file)
                save_clean(self.clean_file, clean if len(clean) < MAX_CLEAN else set())
        r.cancelled = self.cancel.is_set()
        order = {URGENTE: 0, REVISAR: 1, EN_SU_SITIO: 2}
        # Lista nueva y no .sort(): la ventana puede estar leyéndola desde otro hilo.
        r.findings = sorted(r.findings, key=lambda f: (order[f.severity], f.path.lower()))
        return r

    def _add(self, findings: list[Finding]) -> None:
        """Los registros o las sesiones de un programa van juntos: diez archivos iguales son un solo aviso."""
        for f in findings:
            if f.guide == "log" or f.severity == EN_SU_SITIO and f.path.endswith(".key"):
                f.path, f.lines = os.path.dirname(f.path), []
                same = self._logs.setdefault(f.id, f)
                if same is not f:
                    same.count += f.count
                    same.marks |= f.marks
                    same.names += [n for n in f.names if n not in same.names][:5 - len(same.names)]
                    continue
            self.result.findings.append(f)

    def _coordinate(self, pending: list[Task], skip: set[str], clean: set[int]) -> None:
        """Reparte los trabajos, recoge lo que encuentran los procesos y va contando el progreso."""
        r = self.result
        if self.processes:
            ctx = mp.get_context("spawn")
            tasks, out = ctx.Queue(), ctx.Queue()
            crew = [ctx.Process(target=_process, args=(tasks, out, skip, self.clean_file, self.bad_list, _salt), daemon=True)
                    for _ in range(self.processes)]
        else:
            tasks, out = queue.Queue(), queue.Queue()
            worker = Worker(skip, load_clean(self.clean_file), self.bad_list)
            crew = [threading.Thread(target=_loop, args=(worker, tasks, out), daemon=True) for _ in range(THREADS)]
        for member in crew:
            member.start()
        most = max(1, self.processes) * THREADS * 2
        busy, seen = 0, set()
        try:
            while (pending or busy) and not self.cancel.is_set():
                while pending and busy < most:
                    task = pending.pop()
                    if task.kind == "folder" or task.kind == "packages" and not task.files:
                        key = os.path.normcase(os.path.abspath(task.folder))
                        if key in seen:
                            continue
                        seen.add(key)
                    tasks.put(task)
                    busy += 1
                if not busy:
                    break
                try:
                    batch = out.get(timeout=.3)
                except queue.Empty:
                    if self.processes and not all(p.is_alive() for p in crew):
                        raise RuntimeError("un proceso de búsqueda se ha cerrado") from None
                    continue
                busy -= 1
                if batch.error:
                    raise RuntimeError(batch.error)
                pending += batch.todo
                self._add(batch.findings)
                r.unreadable.update(batch.unreadable)
                r.files += batch.files
                r.too_big += batch.too_big
                r.cloud_only += batch.cloud_only
                r.unchanged += batch.unchanged
                r.repos += batch.repos
                r.versions += batch.versions
                r.no_git |= batch.no_git
                r.packages += batch.packages
                clean.update(batch.clean)
                if batch.failed and batch.task.area not in r.failed_areas:
                    r.failed_areas.append(batch.task.area)
                self.progress(r.files, len(r.findings), batch.task.folder)
        finally:
            if self.processes:
                for p in crew:
                    p.terminate()  # solo leen: se pueden cortar en cualquier momento
                for p in crew:
                    p.join(3)  # con el PC muy cargado, Windows tarda en cerrarlos
                for q in (tasks, out):
                    q.cancel_join_thread()
                    q.close()
            else:
                for _ in crew:
                    tasks.put(None)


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
    """Las carpetas personales de cada Ubuntu u otro Linux instalado en Windows."""
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run([system("wsl.exe"), "-l", "-q"], capture_output=True, timeout=8,
                             env={**os.environ, "WSL_UTF8": "1"}, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode:
        return []
    names = [n.strip() for n in out.stdout.decode("utf-8", "replace").replace("\0", "").splitlines()]
    return [rf"\\wsl.localhost\{n}\home" for n in names if n and not n.startswith("docker-desktop")]


def default_areas() -> list[Area]:
    """Los sitios que se ofrecen en la pantalla «Dónde miro»."""
    home = Path.home()
    history = [home / n for n in sorted(HISTORY_NAMES)]
    appdata = os.environ.get("APPDATA")
    if appdata:
        history += sorted((Path(appdata) / "Microsoft/Windows/PowerShell/PSReadLine").glob("*.txt"))
    areas = [
        Area("programs", "Navegador y programas", "Sesiones abiertas, extensiones, puertos...", [], "programs"),
        Area("terminal", "Historial de la terminal", "Comandos que has escrito y variables guardadas",
             [str(p) for p in history if p.is_file()], "terminal"),
        Area("home", "Mis carpetas", "Documentos, Descargas, Escritorio...", [str(home)]),
    ]
    trash = papelera.folders()
    if trash:
        areas.append(Area("trash", "Papelera", "Lo que borraste y sigue en el disco", trash))
    own = {"windows", "program files", "program files (x86)", "programdata", "users", "perflogs", "recovery",
              "$recycle.bin", "system volume information", "documents and settings", "msocache", "$windows.~bt",
              "$winreagent", "windows.old"}
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    try:
        others = [e.path for e in os.scandir(drive)
                  if e.is_dir(follow_symlinks=False) and not e.is_junction() and e.name.lower() not in own
                  and not re.fullmatch(r"(?i)python3\d*", e.name)  # el propio Python, si se instaló para todos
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
