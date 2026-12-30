"""¿Está mi correo o alguna contraseña en una filtración conocida? Solo se conecta cuando se pulsa el botón.

- Contraseñas: Have I Been Pwned. Solo se envían 5 caracteres de su huella, que comparten miles de contraseñas; la respuesta se
  compara aquí. La contraseña no sale del PC.
- Claves de servicios: HasMySecretLeaked, de GitGuardian, que vigila lo que se publica en GitHub. Se envía la huella completa, porque
  con solo el comienzo el límite diario no da ni para diez claves. Son claves largas y al azar: de su huella no se pueden sacar.
- Correo: XposedOrNot. Aquí sí hay que enviar el correo.

Ni el correo, ni las contraseñas, ni los resultados se guardan.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from urllib.parse import quote

from .comprobar import _get
from .fuentes import has_value, secrets
from .scanner import Finding

PASSWORDS, EMAILS, KEYS = "Have I Been Pwned", "XposedOrNot", "GitGuardian"
_RANGE = "https://api.pwnedpasswords.com/range/"
_EMAIL = "https://api.xposedornot.com/v1/breach-analytics?email="
_KEYS = "https://api.hasmysecretleaked.com/v1/hashes"
_SALT = hashlib.sha256(b"GitGuardian").digest()  # la pide el servicio, es pública
RULES = {"generic", "account", "url_password", "history_password", "wifi", "netrc", "nuget"}  # las que pone una persona, no un servicio
MOST = 100  # contraseñas distintas en una sola comprobación
_DATA = {"passwords": "contraseña", "phone numbers": "teléfono", "physical addresses": "dirección", "dates of birth": "fecha de nacimiento",
         "government issued ids": "documento de identidad", "social security numbers": "documento de identidad", "credit cards": "tarjeta",
         "partial credit card data": "parte de la tarjeta", "financial transactions": "movimientos de dinero", "auth tokens": "sesión abierta",
         "private messages": "mensajes", "names": "nombre", "ip addresses": "conexión"}


class Failed(Exception):
    """El mensaje se enseña tal cual a la persona."""


@dataclass
class Leak:
    """Una filtración en la que aparece el correo."""
    name: str
    year: str
    data: list[str]
    password: bool
    readable: bool  # la contraseña estaba sin proteger o casi


@dataclass
class Check:
    """El resultado de comprobar todas las contraseñas y claves de los avisos."""
    passwords: int = 0  # cuántas distintas se han mirado
    keys: int = 0
    left: int = 0  # las que no han cabido en esta vez
    found: list[tuple[Finding, str, int, str]] = field(default_factory=list)  # aviso, clave, veces, enlace si lo hay
    failed: list[str] = field(default_factory=list)  # lo que no se ha podido mirar, para decirlo


def _ask(url: str, headers: dict, limit: int, get, name: str, data: bytes | None = None) -> bytes:
    """Hace la consulta y convierte cualquier fallo en una frase para la persona."""
    try:
        status, body = get(url, headers, limit, data)
    except (OSError, ValueError):
        raise Failed(f"No he podido conectar con {name}. Comprueba la conexión y prueba otra vez.") from None
    if status == 429:
        raise Failed(f"{name} me pide esperar: he hecho muchas consultas seguidas. Prueba más tarde.")
    if status != 200:
        raise Failed(f"{name} no responde bien ahora mismo. Prueba más tarde.")
    return body


def password(value: str, get=_get) -> int:
    """Cuántas veces aparece en filtraciones. 0 si no está en las conocidas."""
    seal = hashlib.sha1(value.encode("utf-8", "surrogatepass")).hexdigest().upper()  # lo pide el servicio; no protege nada aquí
    # Con relleno, el tamaño de la respuesta tampoco da pistas.
    body = _ask(_RANGE + seal[:5], {"Add-Padding": "true", "Accept": "text/plain"}, 1_000_000, get, PASSWORDS)
    lines = body.decode("ascii", "replace").split()
    if not lines or not re.fullmatch(r"[0-9A-F]{35}:\d+", lines[0]):
        raise Failed(f"No entiendo la respuesta de {PASSWORDS}. Prueba más tarde.")
    return next((int(n) for tail, _, n in (line.partition(":") for line in lines) if tail == seal[5:]), 0)


def is_email(text: str) -> bool:
    """¿Parece un correo completo?"""
    return bool(re.fullmatch(r"[^\s@/?#]{1,64}@[^\s@/?#]+\.[^\s@/?#.]{2,}", text)) and len(text) <= 254


def email(address: str, get=_get) -> list[Leak]:
    """Filtraciones donde aparece: primero las que llevan la contraseña y, dentro, las más recientes."""
    body = _ask(_EMAIL + quote(address, safe=""), {}, 5_000_000, get, EMAILS)
    try:
        exposed = json.loads(body)["ExposedBreaches"]
        out = []
        for b in exposed["breaches_details"] if exposed else ():
            data = [t.strip().lower() for t in str(b.get("xposed_data") or "").split(";")]
            out.append(Leak(str(b["breach"])[:60], str(b.get("xposed_date") or "")[:4], list(dict.fromkeys(_DATA[t] for t in data if t in _DATA)),
                            "passwords" in data, b.get("password_risk") in ("plaintext", "easytocrack")))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Failed(f"No entiendo la respuesta de {EMAILS}. Prueba más tarde.") from None
    return sorted(sorted(out, key=lambda x: x.year, reverse=True), key=lambda x: not x.password)


def is_random(value: str) -> bool:
    """Larga y al azar: nadie puede dar con ella probando, así que su huella no la descubre."""
    return (len(value) >= 20 and not re.search(r"\s", value) and len(set(value)) >= 12
            and bool(re.search(r"\d", value)) and bool(re.search(r"[a-zA-Z]", value)))


def _no_words(value: str) -> bool:
    """Una contraseña larga que ha pensado una persona sí se podría adivinar: esas no van."""
    return len(value) >= 24 and len(re.findall(r"\d+", value)) >= 3 and not re.search(r"[a-z]{5}|[A-Z]{5}", value)


def is_key(f: Finding, value: str) -> bool:
    """¿Se puede enviar su huella a GitGuardian? Solo si es larga y al azar."""
    if f.rule in ("seed", "docker", "card", "iban"):  # una cartera, usuario con contraseña, una tarjeta y una cuenta
        return False
    return is_random(value) and (f.rule not in RULES or _no_words(value))


def keys(values: list[str], get=_get) -> dict[str, tuple[int, str]]:
    """Cuáles se han publicado en GitHub: clave -> (veces, enlace a un sitio donde está, o vacío)."""
    seals = {hashlib.scrypt(v.encode("utf-8", "surrogatepass"), salt=_SALT, n=2048, r=8, p=1, dklen=32).hex(): v for v in values}
    if not seals:
        return {}
    body = _ask(_KEYS, {"Content-Type": "application/json"}, 5_000_000, get, KEYS, json.dumps({"hashes": list(seals)}).encode())
    out = {}
    try:
        for hit in json.loads(body)["secrets"]:
            url = str((hit.get("location") or {}).get("u") or "")
            if hit["hash"] in seals and int(hit["count"]) > 0:
                out[seals[hit["hash"]]] = (int(hit["count"]), url if url.startswith("https://github.com/") or url.startswith("https://gist.github.com/") else "")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Failed(f"No entiendo la respuesta de {KEYS}. Prueba más tarde.") from None
    return out


def mine(findings: list[Finding], get=_get) -> Check:
    """Mira las contraseñas y las claves de los avisos. Si un servicio falla, lo dice y sigue con el otro."""
    people: dict[str, Finding] = {}
    random: dict[str, Finding] = {}
    for f in findings:
        if not has_value(f):
            continue
        try:
            for _, value, *_ in secrets(f):
                if f.rule in RULES:
                    people.setdefault(value, f)
                if is_key(f, value):
                    random.setdefault(value, f)
        except Exception:  # un archivo que ya no está o dañado no impide mirar los demás
            continue
    # Primero las de servicios conocidos; las demás contraseñas largas, después.
    order = sorted(random, key=lambda v: random[v].rule in RULES)
    out = Check(left=max(len(people) - MOST, 0) + max(len(order) - MOST, 0))
    seen: dict[str, tuple[Finding, int, str]] = {}
    try:
        for value, f in list(people.items())[:MOST]:
            if times := password(value, get):
                seen[value] = (f, times, "")
            out.passwords += 1
    except Failed as e:
        out.failed.append(str(e))
    try:
        for value, (times, url) in keys(order[:MOST], get).items():
            seen[value] = (random[value], max(times, seen[value][1] if value in seen else 0), url)
        out.keys = len(order[:MOST])
    except Failed as e:
        out.failed.append(str(e))
    out.found = sorted(((f, value, times, url) for value, (f, times, url) in seen.items()), key=lambda x: -x[2])
    return out
