"""Puertas abiertas que no son una clave escrita: sesiones del navegador, extensiones, puertos...

Chivato nunca abre las bases de datos de cookies ni de contraseñas del navegador, ni descifra nada. Mira solo si
existen, cuándo se usaron y la configuración. No hace falta más para avisar, y así no se comporta como lo que busca.
"""

import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from .rules import EN_SU_SITIO, REVISAR, URGENTE
from .scanner import Finding, scan_text

OLD_DAYS = 90
ALL_SITES = {"<all_urls>", "*://*/*", "http://*/*", "https://*/*"}
CHROMIUM = {
    "Chrome": r"Google\Chrome\User Data",
    "Edge": r"Microsoft\Edge\User Data",
    "Brave": r"BraveSoftware\Brave-Browser\User Data",
    "Vivaldi": r"Vivaldi\User Data",
    "Chromium": r"Chromium\User Data",
}
PORTS = {
    1433: "SQL Server", 2375: "Docker sin protección", 3306: "MySQL", 5432: "PostgreSQL", 5900: "VNC (control remoto)",
    6379: "Redis", 8888: "Jupyter", 9200: "Elasticsearch", 11211: "Memcached", 27017: "MongoDB",
}
DEBUG_PORTS = {9222: "depuración del navegador", 9229: "depuración de Node.js"}
DEBUG_FLAG = re.compile(r"--remote-debugging-(?:port|pipe)")


def _json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _days(path: Path) -> float | None:
    try:
        return (time.time() - path.stat().st_mtime) / 86400
    except OSError:
        return None


def _finding(area, path, rule, guide, severity, reason, names=(), note="", count=1) -> Finding:
    return Finding(str(path), rule, guide, severity, area, count, [], list(names), note, reason)


# --- navegadores --------------------------------------------------------------
def _extension_name(info: dict, profile: Path, key: str) -> str:
    manifest = info.get("manifest") or {}
    name = str(manifest.get("name") or key)
    if name.startswith("__MSG_"):
        path = Path(str(info.get("path") or ""))
        folder = path if path.is_absolute() else profile / "Extensions" / path
        texts = _json(folder / "_locales" / str(manifest.get("default_locale", "en")) / "messages.json")
        found = {k.lower(): v for k, v in texts.items()}.get(name[6:-2].lower())
        name = str(found.get("message", key)) if isinstance(found, dict) else key
    return name[:60]


def extensions(profile: Path) -> tuple[set[str], set[str]]:
    """(con acceso a todo y a las cookies, cargadas a mano) de un perfil."""
    settings: dict = {}
    for file in ("Preferences", "Secure Preferences"):
        found = (_json(profile / file).get("extensions") or {}).get("settings") or {}
        for key, info in found.items():
            if isinstance(info, dict):
                settings.setdefault(key, {}).update(info)
    powerful, manual = set(), set()
    for key, info in settings.items():
        # 5 y 10 son piezas del propio navegador; `state` 0 o un motivo es que está desactivada.
        if info.get("location") in (5, 10) or info.get("state") == 0 or info.get("disable_reasons"):
            continue
        manifest = info.get("manifest") or {}
        granted = info.get("active_permissions") or {}
        if not manifest and not granted:
            continue
        api = {p for p in [*(granted.get("api") or []), *(manifest.get("permissions") or [])] if isinstance(p, str)}
        hosts = {h for h in [*(granted.get("explicit_host") or []), *(granted.get("scriptable_host") or []),
                             *(manifest.get("host_permissions") or [])] if isinstance(h, str)} | api
        name = _extension_name(info, profile, key)
        if info.get("location") == 4:
            manual.add(name)
        elif api & {"cookies", "debugger"} and hosts & ALL_SITES:
            powerful.add(name)
    return powerful, manual


def chromium(area: str, browser: str, root: Path) -> list[Finding]:
    if not (root / "Local State").is_file():
        return []
    out, powerful, manual, open_, old = [], set(), set(), [], []
    try:
        profiles = [p for p in root.iterdir() if (p / "Preferences").is_file() and p.name != "System Profile"]
    except OSError:
        return []
    for p in profiles:
        days = next((d for d in (_days(p / "Network/Cookies"), _days(p / "Cookies")) if d is not None), None)
        if days is not None:
            (old if days > OLD_DAYS else open_).append(p.name)
        a, b = extensions(p)
        powerful |= a
        manual |= b
    if open_:
        out.append(_finding(area, root, "browser_session", "browser_session", EN_SU_SITIO,
                            f"{browser} tiene cookies de uso reciente.", sorted(open_), f"Navegador: {browser}.", len(open_)))
    if old:
        out.append(_finding(area, root, "browser_old", "browser_session", REVISAR,
                            f"Hay perfiles de {browser} con cookies que llevan más de {OLD_DAYS} días sin usarse.", sorted(old),
                            "Son perfiles olvidados: si no los usas, bórralos.", len(old)))
    if powerful:
        out.append(_finding(area, root, "extension", "extension", REVISAR,
                            f"Estas extensiones de {browser} ven todas las webs y además tus cookies o el control del navegador.",
                            sorted(powerful), f"Navegador: {browser}.", len(powerful)))
    if manual:
        out.append(_finding(area, root, "unpacked", "unpacked", REVISAR,
                            f"{browser} las tiene marcadas como cargadas desde una carpeta.", sorted(manual),
                            f"Navegador: {browser}.", len(manual)))
    try:
        port = int((root / "DevToolsActivePort").read_text("utf-8").split()[0])
        with socket.create_connection(("127.0.0.1", port), .3):
            out.append(_finding(area, root, "remote_debug", "remote_debug", URGENTE,
                                f"{browser} tiene abierto ahora mismo el puerto de depuración {port}."))
    except (OSError, ValueError, IndexError, OverflowError):
        pass
    return out


def firefox(area: str, root: Path) -> list[Finding]:
    ages = {p.parent.name: _days(p) for p in root.glob("*/cookies.sqlite")}
    if not ages:
        return []
    old = sorted(n for n, d in ages.items() if d and d > OLD_DAYS)
    out = []
    if len(old) < len(ages):
        out.append(_finding(area, root, "browser_session", "browser_session", EN_SU_SITIO, "Firefox tiene cookies de uso reciente.",
                            sorted(set(ages) - set(old)), "Navegador: Firefox.", len(ages) - len(old)))
    if old:
        out.append(_finding(area, root, "browser_old", "browser_session", REVISAR,
                            f"Hay perfiles de Firefox con cookies que llevan más de {OLD_DAYS} días sin usarse.", old,
                            "Son perfiles olvidados: si no los usas, bórralos.", len(old)))
    return out


def shortcuts(area: str, folders: list[Path]) -> list[Finding]:
    out = []
    for folder in folders:
        for link in folder.rglob("*.lnk") if folder.is_dir() else ():
            try:
                data = link.read_bytes()[:65536]
            except OSError:
                continue
            if any(DEBUG_FLAG.search(data[i:].decode("utf-16-le", "ignore")) for i in (0, 1)) or DEBUG_FLAG.search(
                    data.decode("latin-1")):
                out.append(_finding(area, link, "debug_link", "remote_debug", REVISAR,
                                    "Este acceso directo abre el navegador en modo de depuración remota."))
    return out


# --- programas ----------------------------------------------------------------
def programs(area: str, roaming: Path, local: Path) -> list[Finding]:
    out = []
    for file in sorted(roaming.glob("DBeaverData/workspace*/*/.dbeaver/credentials-config.json")):
        out.append(_finding(area, file, "dbeaver", "weak_store", REVISAR,
                            "DBeaver cifra este archivo con una clave que es pública, salvo que uses contraseña maestra."))
    for name in ("sitemanager.xml", "recentservers.xml"):
        file = roaming / "FileZilla" / name
        try:
            text = file.read_text("utf-8", "replace")
        except OSError:
            continue
        if re.search(r'<Pass(?![^>]*encoding="crypt")[^>]*>[^<]', text):
            out.append(_finding(area, file, "filezilla", "weak_store", REVISAR,
                                "FileZilla guarda aquí contraseñas sin cifrar, solo disfrazadas."))
    configs = [roaming / "Claude/claude_desktop_config.json", roaming / "Code/User/mcp.json", roaming / "Code/User/settings.json",
               roaming / "Cursor/User/settings.json", roaming / "Windsurf/User/settings.json",
               local / "github-copilot/apps.json", roaming / "Zed/settings.json",
               *sorted(roaming.glob("*/User/globalStorage/*/settings/*mcp*.json"))]
    for file in configs:
        try:
            text = file.read_text("utf-8-sig", "replace")
        except OSError:
            continue
        out += scan_text(text, str(file), area)
    return out


_SETTINGS = (
    (re.compile(r"(?i)(?:^|[\\/])\.gitconfig$|[\\/]\.git[\\/]config$"), (
        (re.compile(r"(?im)^\s*sslVerify\s*=\s*(?:false|0|no|off)\s*$"), "Git no comprueba con qué servidor habla (sslVerify = false)."),
        (re.compile(r"(?im)^\s*helper\s*=\s*store\b"), "Git guarda tus claves en un archivo sin cifrar (credential.helper = store)."))),
    (re.compile(r"(?i)[\\/]\.ssh[\\/]config$"), (
        (re.compile(r"(?im)^\s*StrictHostKeyChecking[\s=]+(?:no|off)\b"), "SSH acepta cualquier servidor sin avisar (StrictHostKeyChecking no)."),
        (re.compile(r"(?ims)^\s*Host\s+\*\s*$(?:(?!^\s*Host\s).)*?^\s*ForwardAgent[\s=]+yes\b"),
         "SSH presta tus claves a todos los servidores a los que entras (ForwardAgent yes)."))),
    (re.compile(r"(?i)[\\/]\.npmrc$"), (
        (re.compile(r"(?im)^\s*strict-ssl\s*=\s*false\b"), "npm no comprueba con qué servidor habla (strict-ssl=false)."),)),
    (re.compile(r"(?i)[\\/][._]curlrc$"), (
        (re.compile(r"(?im)^\s*(?:-k|--?insecure)\b"), "curl no comprueba con qué servidor habla (insecure)."),)),
    (re.compile(r"^Variable de entorno: "), (
        (re.compile(r"(?i)^(?:NODE_TLS_REJECT_UNAUTHORIZED=0|GIT_SSL_NO_VERIFY=(?:1|true)|PYTHONHTTPSVERIFY=0)$"),
         "Esta variable desactiva la comprobación de los servidores en todos los programas que la usan."),)),
)


def settings(area: str, path: str, text: str) -> list[Finding]:
    """Ajustes que quitan protección en Git, SSH, npm y curl."""
    reasons = [reason for file, checks in _SETTINGS if file.search(path) for check, reason in checks if check.search(text)]
    return [_finding(area, path, "unsafe_setting", "unsafe_setting", REVISAR, " ".join(reasons), count=len(reasons))] if reasons else []


def winscp(area: str) -> list[Finding]:
    import winreg
    base = r"Software\Martin Prikryl\WinSCP 2\Sessions"
    names = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as sessions:
            for i in range(winreg.QueryInfoKey(sessions)[0]):
                name = winreg.EnumKey(sessions, i)
                with winreg.OpenKey(sessions, name) as session:
                    if any(winreg.EnumValue(session, j)[0] == "Password" for j in range(winreg.QueryInfoKey(session)[1])):
                        names.append(name[:60])
    except OSError:
        pass
    return [_finding(area, "Ajustes de WinSCP", "winscp", "weak_store", REVISAR,
                     "WinSCP tiene conexiones con la contraseña guardada.", names, count=len(names))] if names else []


# --- Windows ------------------------------------------------------------------
def autologon(area: str) -> list[Finding]:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            # Solo interesa si hay algo; el valor no se guarda en ninguna variable.
            if not winreg.QueryValueEx(key, "DefaultPassword")[0]:
                return []
    except OSError:
        return []
    return [_finding(area, "Ajustes de inicio de Windows", "autologon", "autologon", URGENTE,
                     "Windows tiene una contraseña guardada en su registro para entrar sin preguntar.")]


def unattend(area: str, windows: Path) -> list[Finding]:
    out = []
    for name in ("Panther/Unattend.xml", "Panther/Unattend/Unattend.xml", "System32/Sysprep/unattend.xml"):
        try:
            text = (windows / name).read_text("utf-8", "replace")
        except OSError:
            continue
        if re.search(r"(?is)<(?:Administrator)?Password>\s*<Value>(?!\*SENSITIVE)[^<]+</Value>", text):
            out.append(_finding(area, windows / name, "unattend", "autologon", URGENTE,
                                "El archivo de instalación de Windows conserva una contraseña."))
    return out


def ports(area: str, listing: str) -> list[Finding]:
    """`listing` es la salida de netstat. Un puerto escucha si el otro extremo es 0."""
    network, debug = set(), set()
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) < 3 or not parts[0].upper().startswith("TCP") or parts[2] not in ("0.0.0.0:0", "[::]:0"):
            continue
        host, _, port = parts[1].rpartition(":")
        if not port.isdigit():
            continue
        if host in ("0.0.0.0", "[::]") and int(port) in PORTS:
            network.add(int(port))
        if int(port) in DEBUG_PORTS:
            debug.add(int(port))
    out = [_finding(area, f"Puerto {p} de este PC", f"port_{p}", "open_port", URGENTE if p == 2375 else REVISAR,
                    f"{PORTS[p]} acepta conexiones de otros equipos, no solo del tuyo.") for p in sorted(network)]
    out += [_finding(area, f"Puerto {p} de este PC", f"port_{p}", "remote_debug", REVISAR,
                     f"Está abierto el puerto que se usa para la {DEBUG_PORTS[p]}.") for p in sorted(debug)]
    return out


def shares(area: str) -> list[Finding]:
    import winreg
    names = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\LanmanServer\Shares") as key:
            names = [winreg.EnumValue(key, i)[0] for i in range(winreg.QueryInfoKey(key)[1])]
    except OSError:
        pass
    names = sorted(n for n in names if n and n.lower() != "print$")
    return [_finding(area, "Carpetas compartidas de Windows", "share", "share", REVISAR,
                     "Windows las tiene publicadas en la red.", names, count=len(names))] if names else []


def audit(area: str) -> list[Finding]:
    if sys.platform != "win32":
        return []
    local, roaming = Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("APPDATA", ""))
    out = []
    for browser, folder in CHROMIUM.items():
        out += chromium(area, browser, local / folder)
    out += chromium(area, "Opera", roaming / "Opera Software/Opera Stable")
    out += firefox(area, roaming / "Mozilla/Firefox/Profiles")
    menu = "Microsoft/Windows/Start Menu"
    out += shortcuts(area, [Path.home() / "Desktop", roaming / menu, Path(os.environ.get("PROGRAMDATA", "")) / menu,
                            roaming / "Microsoft/Internet Explorer/Quick Launch"])
    out += programs(area, roaming, local) + winscp(area) + autologon(area) + shares(area)
    out += unattend(area, Path(os.environ.get("SystemRoot", r"C:\Windows")))
    try:
        listing = subprocess.run(["netstat", "-an"], capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        out += ports(area, listing.stdout.decode("ascii", "ignore"))
    except (OSError, subprocess.SubprocessError):
        pass
    return out
