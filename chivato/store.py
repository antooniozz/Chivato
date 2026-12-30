"""La memoria de Chivato: último escaneo, zonas elegidas y avisos descartados.

Guarda rutas, líneas y tipos de clave. Nunca la clave, ni entera, ni en parte, ni cifrada.
"""

import json
import os
from datetime import datetime
from pathlib import Path

from . import cebo, nota, paquetes, repetidas
from .rules import EN_SU_SITIO, REVISAR, URGENTE
from .scanner import Finding, Result, version


def data_dir() -> Path:
    """La carpeta de la memoria. Las pruebas usan otra con CHIVATO_HOME."""
    return Path(os.environ.get("CHIVATO_HOME") or Path.home() / ".chivato")


class Store:
    """Lo que Chivato recuerda entre una vez y otra: avisos, descartados y sitios marcados. Ninguna clave."""

    def __init__(self, folder: Path | None = None):
        self.folder = folder or data_dir()
        self.file = self.folder / "memoria.json"
        self.data = {"last": None, "known": [], "scanned": [], "ignored": {}, "quiet": [], "selected": None, "folders": [],
                     "offered": ["terminal", "home", "drive", "wsl"], "rules": "",
                     "same": {}, "history": [], "bait": None, "emergency": [], "ai": {"when": "", "summary": "", "opinions": {}}}
        self.recovered = False
        try:
            loaded = json.loads(self.file.read_text("utf-8"))
            for f in loaded.get("known", []):
                Finding(**f)
            self.data.update(loaded)
            if self.last and not self.data["history"]:  # memoria de una versión sin nota
                self.data["history"] = [nota.point(counts(self.united()), self.last["when"])]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError):
            self.recovered = True

    @property
    def clean_file(self) -> str:
        """Huellas de los archivos sin nada raro: si no cambian, no se vuelven a leer. No contiene rutas."""
        return str(self.folder / "sin_novedad.bin")

    @property
    def bad_list(self) -> str:
        """Dónde está la lista de paquetes maliciosos."""
        return str(self.folder / paquetes.FILE)

    def save(self) -> None:
        """Escribe primero en otro archivo: si se corta la luz a medias, la memoria anterior sigue entera."""
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, self.file)

    @property
    def last(self) -> dict | None:
        """Los datos de la última búsqueda, o nada si es la primera vez."""
        return self.data["last"]

    def findings(self) -> list[Finding]:
        """Avisos conocidos que no se han descartado."""
        return [f for f in self._known() if not self.is_ignored(f)]

    def united(self) -> list[Finding]:
        """Lo mismo, con las claves repetidas en un solo aviso."""
        return repetidas.unite(self.findings())

    def _known(self) -> list[Finding]:
        """Los avisos guardados, con los números que dicen cuáles comparten clave."""
        out = [Finding(**d) for d in self.data["known"]]
        for f in out:
            f.marks = frozenset(self.data["same"].get(f.id, ()))
        return out

    def points(self) -> list[dict]:
        """La nota de cada búsqueda y, si ha cambiado algo desde la última, la de ahora."""
        now = nota.point(counts(self.united()), datetime.now().isoformat(timespec="seconds"))
        return nota.line(self.data["history"], now)

    def opinion(self, f: Finding) -> dict | None:
        """Lo que dijo Claude de este aviso, si no ha cambiado desde entonces."""
        said = self.data["ai"]["opinions"].get(f.id)
        return said if said and said["count"] == f.count else None

    def add_opinions(self, summary: str, opinions: dict[str, dict], findings: list[Finding]) -> None:
        """Guarda lo que ha dicho Claude, junto a cuántas claves había: si cambian, la opinión ya no vale."""
        count = {f.id: f.count for f in findings}
        ai = self.data["ai"]
        self.data["ai"] = {"when": datetime.now().isoformat(timespec="seconds"), "summary": summary,
                           "opinions": {**ai["opinions"], **{i: {**o, "count": count[i]} for i, o in opinions.items()}}}
        self.save()

    def solve(self, f: Finding) -> None:
        """Quita un aviso que ya se ha arreglado."""
        self.data["known"] = [d for d in self.data["known"] if Finding(**d).id != f.id]
        self.data["last"]["new"] = [i for i in self.data["last"]["new"] if i != f.id]
        self.save()

    def is_ignored(self, f: Finding) -> bool:
        """¿Lo ha descartado la persona, o es su clave cebo?"""
        if cebo.is_bait(self.data["bait"], f.path):
            return True
        if any(matches(rule, f) for rule in self.data["quiet"]):
            return True
        # Si en el mismo archivo aparecen más claves que cuando se descartó, vuelve a avisar.
        return f.count <= self.data["ignored"].get(f.id, 0)

    def ignore(self, f: Finding) -> None:
        """«Está bien, no avisar»: descarta el aviso y los demás sitios de la misma clave."""
        for one in (f, *f.also):
            self.data["ignored"][one.id] = one.count
        self.save()

    def ignore_similar(self, rule: dict) -> None:
        """Descarta todos los avisos de una carpeta que cumplen la regla, también los que salgan más adelante."""
        if rule not in self.data["quiet"]:
            self.data["quiet"].append(rule)
        self.save()

    def restore_ignored(self) -> None:
        """Vuelve a enseñar todo lo descartado."""
        self.data["ignored"], self.data["quiet"] = {}, []
        self.save()

    def record(self, result: Result, now: datetime | None = None) -> dict:
        """Compara con lo anterior y lo guarda. Lo que no se ha podido mirar no cuenta como resuelto."""
        known = {f.id: f for f in self._known()}
        current = {f.id: f for f in result.findings}
        checked = set(result.areas) - set(result.failed_areas)
        before = set(self.data["scanned"])
        # Con filtros nuevos, que un aviso aparezca o desaparezca no dice nada de tu PC: no se compara.
        updated = bool(known) and self.data["rules"] != version()

        def gone(f: Finding) -> bool:
            path = f.path.lower()
            return f.area in checked and not any(path == u or path.startswith(u.rstrip("\\/") + os.sep)
                                                 for u in result.unreadable)

        missing = {i: f for i, f in known.items() if i not in current}
        resolved = [f for f in missing.values() if gone(f)]
        kept = [f for f in missing.values() if not gone(f)]
        new = [i for i, f in current.items() if i not in known and f.area in before and not updated and not self.is_ignored(f)]

        merged = list(current.values()) + kept
        order = {URGENTE: 0, REVISAR: 1, EN_SU_SITIO: 2}
        merged.sort(key=lambda f: (order[f.severity], f.path.lower()))
        self.data["known"] = [f.to_dict() for f in merged]
        self.data["same"] = repetidas.number(list(current.values()), kept)
        alive = {f.id for f in merged}
        self.data["ai"]["opinions"] = {i: o for i, o in self.data["ai"]["opinions"].items() if i in alive}
        self.data["scanned"] = sorted(before | checked)
        self.data["rules"] = version()
        self.data["last"] = {
            "when": (now or datetime.now()).isoformat(timespec="seconds"),
            "files": result.files,
            "new": new,
            "resolved": 0 if updated else len([f for f in resolved if not self.is_ignored(f)]),
            "updated": updated,
            "unchanged": result.unchanged,
            "unreadable": len(result.unreadable),
            "too_big": result.too_big,
            "cloud_only": result.cloud_only,
            "failed": result.failed_areas,
            "repos": result.repos,
            "versions": result.versions,
            "no_git": result.no_git,
            "packages": result.packages,
            "no_list": result.no_list,
        }
        self.data["history"] = [*self.data["history"], nota.point(counts(self.united()), self.data["last"]["when"], updated)][-nota.MOST:]
        self.save()
        return self.data["last"]


_DANGER = {"autorun", "bad_package", "bad_extension"}  # pueden ejecutar algo en el PC: «todo» no los incluye
_WEIGHT = {EN_SU_SITIO: 0, REVISAR: 1, URGENTE: 2}


def similar(f: Finding, folder: str, any_kind: bool = False) -> dict:
    """La regla para descartar los avisos como este de una carpeta. Nunca tapa algo más grave que lo que se está descartando."""
    return {"folder": folder, "rule": "*" if any_kind else f.rule, "guide": f.guide, "most": REVISAR if any_kind else f.severity}


def matches(rule: dict, f: Finding) -> bool:
    """¿Está este aviso entre los que descarta la regla?"""
    path, folder = f.path.lower(), rule["folder"].lower().rstrip("\\/")
    # Una contraseña en un archivo y la misma en el historial de Git comparten regla, pero son problemas distintos.
    kind = f.rule not in _DANGER if rule["rule"] == "*" else (f.rule, f.guide) == (rule["rule"], rule["guide"])
    return (kind and _WEIGHT[f.severity] <= _WEIGHT[rule["most"]]
            and (path == folder or path.startswith((folder + "\\", folder + "/"))))


# Ahí acaban las claves olvidadas: silenciarlas enteras taparía justo lo que hay que ver.
_NEVER = {"downloads", "descargas", "desktop", "escritorio", "documents", "documentos", "dropbox", "google drive", "mi unidad"}


def folders(f: Finding) -> list[str]:
    """Las carpetas que se pueden descartar enteras: la del archivo y la de su proyecto. Nunca el disco, la carpeta personal ni Descargas."""
    path = Path(f.path)
    if not path.is_absolute():  # un programa o una variable, no un archivo
        return []
    first = path if os.path.isdir(path) else path.parent
    project = next((p for p in (first, *first.parents) if os.path.exists(p / ".git")), first)  # con os.path, una carpeta sin permiso no da error
    home = Path.home()

    def small(p: Path) -> bool:
        inside = p.relative_to(p.anchor).parts
        if p.name.lower() in _NEVER or p.name.lower().startswith("onedrive"):
            return False
        return bool(inside) and p != home and p not in home.parents and not (inside[0].lower() in ("home", "users") and len(inside) <= 2)
    return [str(p) for p in dict.fromkeys((first, project)) if small(p)]


def counts(findings: list[Finding]) -> dict[str, int]:
    """Cuántos avisos hay de cada gravedad."""
    out = {URGENTE: 0, REVISAR: 0, EN_SU_SITIO: 0}
    for f in findings:
        out[f.severity] += 1
    return out


def ago(iso: str, now: datetime | None = None) -> str:
    """Hace cuánto fue, dicho como lo diría una persona."""
    seconds = ((now or datetime.now()) - datetime.fromisoformat(iso)).total_seconds()
    if seconds < 90:
        return "hace un momento"
    for size, one, many in ((86400, "día", "días"), (3600, "hora", "horas"), (60, "minuto", "minutos")):
        if seconds >= size:
            n = int(seconds // size)
            return f"hace {n} {one if n == 1 else many}"
    return "hace un momento"


def coverage_note(last: dict) -> str:
    """Dice con claridad qué se ha quedado sin mirar."""
    parts = []
    if last["failed"]:
        parts.append("alguna zona no estaba disponible")
    if last["unreadable"]:
        parts.append(f"{last['unreadable']} sin permiso de lectura")
    if last["too_big"]:
        parts.append(f"{last['too_big']} demasiado grandes")
    if last.get("no_git"):
        parts.append("el historial de los proyectos, porque no encuentro Git")
    if last.get("no_list"):
        parts.append("los paquetes y extensiones, porque falta descargar la lista")
    if last["cloud_only"]:
        parts.append(f"{last['cloud_only']} que solo están en la nube")
    return "Sin mirar: " + ", ".join(parts) + "." if parts else ""
