"""Paquetes de npm y Python y extensiones de editores que alguien ha denunciado como maliciosos.

La lista se descarga entera y se compara aquí: nadie se entera de qué hay instalado. Solo se descarga si se pide.
De los paquetes solo se leen nombres y versiones; nunca se ejecuta nada suyo.

Lo que tarda en cargar se importa donde se usa: el freno de Git arranca Chivato en cada guardado.
"""

import json
import os
import queue
import re
import sys
import time
from contextlib import closing
from datetime import date
from pathlib import Path

FILE = "maliciosos.db"
SIZE = "unos 250 MB"
OLD = 30  # días a partir de los que conviene actualizar
_OSV = "https://storage.googleapis.com/osv-vulnerabilities/"
ZIPS = {"npm": _OSV + "npm/all.zip", "PyPI": _OSV + "PyPI/all.zip"}
MICROSOFT = "https://main.vscode-cdn.net/extensions/marketplace.json"
REMOVED = "https://raw.githubusercontent.com/microsoft/vsmarketplace/main/RemovedPackages.md"
OPEN_VSX = "https://raw.githubusercontent.com/open-vsx/publish-extensions/master/extension-control/extensions.json"
_MAX_DOWNLOAD, _MAX_RECORD, _MAX_LOCK = 900 * 2 ** 20, 2 ** 20, 60 * 2 ** 20
_BAD_KINDS = ("malware", "malicious", "untrustworthy", "typo", "impersonation")
LOCKS = {"package-lock.json", "npm-shrinkwrap.json", ".package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "poetry.lock",
         "uv.lock", "pipfile.lock"}


# --- qué hay instalado --------------------------------------------------------
def is_lock(name: str) -> bool:
    """¿Es un archivo con los paquetes que pide un proyecto? El nombre, en minúsculas."""
    return name in LOCKS or name.startswith("requirements") and name.endswith(".txt")


def is_store(name: str, parent: str) -> bool:
    """¿Es una carpeta donde se guardan paquetes o extensiones? Los nombres, en minúsculas."""
    return (name in ("node_modules", "site-packages", "venv", ".venv", ".venvs", ".vscode-server")
            or name == "extensions" and parent.startswith(".") or name.startswith("python3") and parent == "lib")


def _npm_name(key: str) -> str:
    """El nombre del paquete a partir de su carpeta."""
    return key.rpartition("node_modules/")[2]


def _npm_lock(data: dict) -> set:
    """Los paquetes de un `package-lock.json`, en su formato nuevo o antiguo."""
    out = set()
    for key, info in (data.get("packages") or {}).items():
        if "node_modules/" in key and not info.get("link") and not str(info.get("resolved", "")).startswith(("file:", "git")):
            out.add(("npm", info.get("name") or _npm_name(key), str(info.get("version", ""))))
    if not data.get("packages"):  # formato antiguo
        todo = [data.get("dependencies") or {}]
        while todo:
            for name, info in todo.pop().items():
                version = str(info.get("version", ""))
                alias = re.fullmatch(r"npm:(@?[^@]+)@(.+)", version)
                if alias:
                    out.add(("npm", alias[1], alias[2]))
                elif re.match(r"\d", version):
                    out.add(("npm", name, version))
                todo.append(info.get("dependencies") or {})
    return out


def _yarn(text: str) -> set:
    """Los paquetes de un `yarn.lock`, que tiene su propio formato."""
    out, name = set(), ""
    for line in text.splitlines():
        if line and not line[0].isspace() and line.endswith(":") and "@workspace:" not in line:
            spec = line.strip('":').split(",")[0].strip('" ')
            alias = re.search(r"@npm:(@?[^@]+)@", spec)
            name = alias[1] if alias else spec[:spec.find("@", 1)]
        elif name and (m := re.match(r'\s+version:?\s+"?([^"\s]+)', line)):
            out.add(("npm", name, m[1]))
            name = ""
    return out


def read_lock(path: str) -> set[tuple[str, str, str]]:
    """(origen, nombre, versión) de todo lo que pide un proyecto."""
    name = os.path.basename(path).lower()
    if os.path.getsize(path) > _MAX_LOCK:
        return set()
    text = Path(path).read_text("utf-8-sig", "replace")
    if name in ("package-lock.json", "npm-shrinkwrap.json", ".package-lock.json"):
        return _npm_lock(json.loads(text))
    if name == "yarn.lock":
        return _yarn(text)
    if name == "pnpm-lock.yaml":
        return {("npm", *m) for m in re.findall(r"(?m)^  ['\"]?/?((?:@[^/@\s]+/)?[^@/\s'\"(]+)[@/](\d[^\s:'\"(_]*)", text)}
    if name == "bun.lock":
        return {("npm", *m) for m in re.findall(r'(?m)^\s+"[^"]+": \["((?:@[^/"]+/)?[^@"/]+)@(\d[^"]*)"', text)}
    if name in ("poetry.lock", "uv.lock"):
        import tomllib
        return {("PyPI", p.get("name", ""), p.get("version", "")) for p in tomllib.loads(text).get("package", [])}
    if name == "pipfile.lock":
        data = json.loads(text)
        return {("PyPI", n, str(i.get("version", "")).lstrip("=")) for part in ("default", "develop") for n, i in data.get(part, {}).items()}
    out = set()
    for line in text.splitlines():
        m = re.match(r"\s*([A-Za-z0-9][\w.\-]*)(?:\[[^\]]*\])?\s*(?:===?\s*([\w.!+\-]+)|[<>~!;#,]|$)", line)
        if m:
            out.add(("PyPI", m[1], m[2] or ""))
    return out


def _node_modules(folder: str, depth: int = 0) -> set:
    """Los paquetes de npm que están instalados en una carpeta."""
    lock = os.path.join(folder, ".package-lock.json")
    if os.path.isfile(lock):
        return read_lock(lock)
    out = set()
    with os.scandir(folder) as it:
        entries = [e for e in it if e.is_dir(follow_symlinks=False) and not e.is_junction()]
    for e in entries:
        if e.name == ".pnpm":
            for name in os.listdir(e.path):
                m = re.match(r"((?:@[^+]+\+)?[^@]+)@(\d[^_(]*)", name)
                if m:
                    out.add(("npm", m[1].replace("+", "/"), m[2]))
        elif e.name.startswith("@"):
            with os.scandir(e.path) as it:
                entries += [x for x in it if x.is_dir(follow_symlinks=False) and not x.is_junction()]
        elif not e.name.startswith("."):
            try:
                info = json.loads(Path(e.path, "package.json").read_text("utf-8-sig", "replace"))
                out.add(("npm", str(info["name"]), str(info.get("version", ""))))
            except (OSError, ValueError, KeyError, TypeError):
                pass
            inner = os.path.join(e.path, "node_modules")
            if depth < 6 and os.path.isdir(inner):
                out |= _node_modules(inner, depth + 1)
    return out


def _site_packages(folder: str) -> set:
    """Los paquetes de Python instalados en una carpeta."""
    found = (re.match(r"(.+?)-(\d[^-]*)(?:-py[\d.]+)?\.(?:dist|egg)-info$", n) for n in os.listdir(folder))
    return {("PyPI", m[1], m[2]) for m in found if m}


def _extensions(folder: str) -> set:
    """Las extensiones de un editor."""
    # Cada editor tiene su tienda, y el mismo nombre puede ser de otra persona en la otra.
    shop = "vscode" if os.path.basename(os.path.dirname(folder)).lower().startswith(".vscode") else "openvsx"
    try:
        listed = json.loads(Path(folder, "extensions.json").read_text("utf-8"))
        return {(shop, e["identifier"]["id"], str(e.get("version", ""))) for e in listed}
    except (OSError, ValueError, KeyError, TypeError):
        found = (re.match(r"([\w\-]+\.[\w\-.]+?)-(\d+\.\d+[^\s]*)$", n) for n in os.listdir(folder))
        return {(shop, m[1], m[2]) for m in found if m}


def read_store(folder: str) -> list[tuple[str, set]]:
    """(carpeta, paquetes) de cada almacén que haya dentro."""
    name = os.path.basename(folder).lower()
    if name == "node_modules":
        return [(folder, _node_modules(folder))]
    if name in ("site-packages", "dist-packages"):
        return [(folder, _site_packages(folder))]
    if name == "extensions":
        return [(folder, _extensions(folder))]
    if name == ".vscode-server":
        inner = [os.path.join(folder, "extensions")]
    elif name == ".venvs":
        inner = [os.path.join(folder, n) for n in os.listdir(folder)]
        return [x for p in inner if os.path.isdir(p) for x in _environment(p)]
    elif name.startswith("python3"):
        inner = [os.path.join(folder, n) for n in ("site-packages", "dist-packages")]
    else:
        return _environment(folder)
    return [x for p in inner if os.path.isdir(p) for x in read_store(p)]


def _environment(folder: str) -> list[tuple[str, set]]:
    """Los paquetes de un entorno virtual de Python."""
    places = [Path(folder, "Lib", "site-packages"), *Path(folder, "lib").glob("python3*/site-packages")]
    return [(str(p), _site_packages(str(p))) for p in places if p.is_dir()]


def global_stores() -> list[str]:
    """Lo instalado para todo el PC, que está en carpetas donde Chivato no entra."""
    if sys.platform != "win32":
        return []
    roaming, local = Path(os.environ.get("APPDATA", "")), Path(os.environ.get("LOCALAPPDATA", ""))
    drive = Path(os.environ.get("SystemDrive", "C:") + "\\")
    found = [roaming / "npm/node_modules", *roaming.glob("nvm/v*/node_modules"), *roaming.glob("Python/Python3*/site-packages"),
             *local.glob("Programs/Python/Python3*/Lib/site-packages"), *drive.glob("Python3*/Lib/site-packages")]
    return [str(p) for p in found if p.is_dir()]


# --- comparar con la lista ----------------------------------------------------
def _key(version: str) -> tuple:
    """Convierte una versión en algo que se puede ordenar: 1.10 va después de 1.9, y 2.0-beta antes de 2.0."""
    main, _, pre = version.lstrip("vV").partition("+")[0].partition("-")
    numbers = [int(n) for n in re.findall(r"\d+", main)][:6]
    while numbers and not numbers[-1]:
        numbers.pop()
    return numbers, not pre, [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")]


def _hit(version: str, versions: list, ranges: list) -> str:
    """'una' si señala esta versión, 'todas' si las señala todas, '' si no la señala."""
    if version and version in versions:
        return "una"
    if any(start == "0" and not fixed and not last for start, fixed, last in ranges):
        return "todas"
    if version:
        v = _key(version)
        for start, fixed, last in ranges:
            if _key(start) <= v and (not fixed or v < _key(fixed)) and (not last or v <= _key(last)):
                return "una"
    return ""


def clean_name(origin: str, name: str) -> str:
    """El nombre tal como está en la lista. Python, por ejemplo, no distingue entre guiones y puntos."""
    return re.sub(r"[-_.]+", "-", name).lower() if origin == "PyPI" else name if origin == "npm" else name.lower()


def _open(file: str):
    """Abre la lista solo para leer."""
    import sqlite3
    return closing(sqlite3.connect(Path(file).resolve().as_uri() + "?mode=ro", uri=True))


def bad_ones(packages: set, file: str) -> list[tuple[str, str, str, str, str]]:
    """(origen, nombre, versión, ficha, alcance) de los que están en la lista."""
    out = []
    with _open(file) as db:
        for origin, name, version in sorted(packages):
            key = clean_name(origin, name)
            keys = (key, key.split(".")[0] + ".") if origin in ("vscode", "openvsx") else (key, key)
            for ref, versions, ranges in db.execute("SELECT ref, versions, ranges FROM bad WHERE origin = ? AND name IN (?, ?)",
                                                    (origin, *keys)):
                reach = _hit(version, json.loads(versions), json.loads(ranges))
                if reach:
                    out.append((origin, name, version, ref, reach))
                    break
    return out


def info(folder) -> tuple[date, int] | None:
    """Fecha y tamaño de la lista descargada."""
    import sqlite3
    try:
        with _open(os.path.join(folder, FILE)) as db:
            when, total = db.execute("SELECT day, total FROM info").fetchone()
        return date.fromisoformat(when), total
    except (OSError, sqlite3.Error, TypeError, ValueError):
        return None


# --- descargar ----------------------------------------------------------------
def _fetch(url: str, file: Path, tell=lambda part: None) -> None:
    """Descarga un archivo, con un tope de tamaño y sin seguir redirecciones."""
    import ssl
    import urllib.request

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    opener = urllib.request.build_opener(Stay, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(urllib.request.Request(url, headers={"User-Agent": "Chivato"}), timeout=30) as answer, open(file, "wb") as out:
        total, done = int(answer.headers.get("Content-Length") or 0), 0
        while chunk := answer.read(2 ** 18):
            done += len(chunk)
            if done > _MAX_DOWNLOAD:
                raise ValueError("demasiado grande")
            out.write(chunk)
            if total:
                tell(done / total)
    if total and done != total:
        raise ValueError("descarga incompleta")


def _records(file: Path, origin: str, tell=lambda part: None):
    """Las denuncias del ZIP de OSV, ya convertidas en filas de la lista."""
    import zipfile
    with zipfile.ZipFile(file) as z:
        members = [m for m in z.infolist() if m.filename.startswith("MAL-") and m.file_size < _MAX_RECORD]
        for n, member in enumerate(members):
            if not n % 2000:
                tell(n / len(members))
            record = json.loads(z.read(member))
            if record.get("withdrawn"):  # denuncias retiradas por error
                continue
            for a in record.get("affected", []):
                package = a.get("package", {})
                if package.get("ecosystem") != origin:
                    continue
                ranges = []
                for r in a.get("ranges", []):
                    if r.get("type") == "GIT":
                        continue
                    for event in r.get("events", []):
                        if "introduced" in event:
                            ranges.append([event["introduced"], "", ""])
                        elif ranges and "fixed" in event:
                            ranges[-1][1] = event["fixed"]
                        elif ranges and "last_affected" in event:
                            ranges[-1][2] = event["last_affected"]
                yield origin, clean_name(origin, package.get("name", "")), record["id"], json.dumps(a.get("versions", [])), json.dumps(ranges)


def _shops(microsoft: str, removed: str, open_vsx: str):
    """Las extensiones denunciadas o retiradas de cada tienda, como filas de la lista."""
    every = json.dumps([["0", "", ""]])
    for shop, text in (("vscode", microsoft), ("openvsx", open_vsx)):
        for name in json.loads(text)["malicious"]:
            if isinstance(name, str):  # sin punto es un autor entero
                yield shop, name.lower() if "." in name else name.lower() + ".", "", "[]", every
    for name, kind in re.findall(r"(?m)^\|\s*([\w\-]+\.[\w\-.]+)\s*\|[^|]*\|\s*([^|]+?)\s*\|", removed):
        if any(bad in kind.lower() for bad in _BAD_KINDS):
            yield "vscode", name.lower(), "", "[]", every


def build(folder: Path, tell=lambda text: None, fetch=None) -> None:
    """Descarga las listas y se queda solo con nombres y versiones. Si algo falla, la lista anterior no se toca."""
    import sqlite3
    fetch = fetch or _fetch
    folder.mkdir(parents=True, exist_ok=True)
    download, new = folder / "descarga.tmp", folder / "lista.tmp"
    try:
        new.unlink(missing_ok=True)
        with closing(sqlite3.connect(new)) as db:
            db.execute("PRAGMA journal_mode = OFF")
            db.execute("CREATE TABLE bad (origin TEXT, name TEXT, ref TEXT, versions TEXT, ranges TEXT)")
            tell("Extensiones")
            texts = []
            for url in (MICROSOFT, REMOVED, OPEN_VSX):
                fetch(url, download)
                texts.append(download.read_text("utf-8"))
            sources = [("vscode", _shops(*texts))]
            for origin, url in reversed(ZIPS.items()):
                sources.append((origin, (origin, url)))
            for origin, rows in sources:
                if isinstance(rows, tuple):
                    fetch(rows[1], download, lambda part: tell(f"Descargando {origin}: {part:.0%}"))
                    rows = _records(download, origin, lambda part: tell(f"Preparando {origin}: {part:.0%}"))
                db.executemany("INSERT INTO bad VALUES (?, ?, ?, ?, ?)", rows)
                if not db.execute("SELECT 1 FROM bad WHERE origin = ? LIMIT 1", (origin,)).fetchone():
                    raise ValueError("lista vacía")
            db.execute("CREATE INDEX by_name ON bad (origin, name)")
            total, = db.execute("SELECT count(*) FROM bad").fetchone()
            db.execute("CREATE TABLE info (day TEXT, total INTEGER)")
            db.execute("INSERT INTO info VALUES (?, ?)", (date.today().isoformat(), total))
            db.commit()
        for attempt in range(60):
            try:
                os.replace(new, folder / FILE)
                break
            except PermissionError:  # una búsqueda la está leyendo
                if attempt == 59:
                    raise
                time.sleep(.5)
    finally:
        clean(folder)


def clean(folder: Path) -> None:
    """Borra lo que haya dejado a medias una descarga."""
    for name in ("descarga.tmp", "lista.tmp"):
        try:
            (folder / name).unlink(missing_ok=True)
        except OSError:
            pass


def _work(folder: str, out) -> None:
    """Lo que ejecuta el proceso de descarga."""
    from .scanner import _low_priority
    _low_priority()
    try:
        build(Path(folder), lambda text: out.put(("tell", text)))
        out.put(("done", ""))
    except Exception as e:
        out.put(("error", type(e).__name__))


class Download:
    """La descarga, en un proceso aparte para que la ventana no dé tirones."""

    def __init__(self, folder):
        import multiprocessing as mp
        ctx = mp.get_context("spawn")
        self.folder, self.out, self.text = Path(folder), ctx.Queue(), "Empezando"
        self.process = ctx.Process(target=_work, args=(str(folder), self.out), daemon=True)
        self.process.start()

    def state(self) -> str:
        """'' mientras sigue; 'done' o 'error' al acabar."""
        alive = self.process.is_alive()
        try:
            while True:
                kind, text = self.out.get_nowait()
                if kind != "tell":
                    return kind
                self.text = text
        except queue.Empty:
            return "" if alive else "error"

    def cancel(self) -> None:
        """Corta la descarga y borra lo que llevaba."""
        self.process.terminate()
        self.process.join(3)
        clean(self.folder)
