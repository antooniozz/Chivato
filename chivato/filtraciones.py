"""¿Está mi correo o alguna contraseña en una filtración conocida? Solo se conecta cuando se pulsa el botón.

- Contraseñas: Have I Been Pwned. Solo se envían 5 caracteres de su huella, que comparten miles de contraseñas; la respuesta se
  compara aquí. La contraseña no sale del PC.
- Correo: XposedOrNot. Aquí sí hay que enviar el correo.

Ni el correo, ni las contraseñas, ni los resultados se guardan.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from urllib.parse import quote

from .comprobar import _get
from .fuentes import has_value, secrets
from .scanner import Finding

PASSWORDS, EMAILS = "Have I Been Pwned", "XposedOrNot"
_RANGE = "https://api.pwnedpasswords.com/range/"
_EMAIL = "https://api.xposedornot.com/v1/breach-analytics?email="
RULES = {"generic", "url_password", "history_password", "wifi", "netrc", "nuget"}  # las que pone una persona, no un servicio
MOST = 100  # contraseñas distintas en una sola comprobación
_DATA = {"passwords": "contraseña", "phone numbers": "teléfono", "physical addresses": "dirección", "dates of birth": "fecha de nacimiento",
         "government issued ids": "documento de identidad", "social security numbers": "documento de identidad", "credit cards": "tarjeta",
         "partial credit card data": "parte de la tarjeta", "financial transactions": "movimientos de dinero", "auth tokens": "sesión abierta",
         "private messages": "mensajes", "names": "nombre", "ip addresses": "conexión"}


class Failed(Exception):
    """El mensaje se enseña tal cual a la persona."""


@dataclass
class Leak:
    name: str
    year: str
    data: list[str]
    password: bool
    readable: bool  # la contraseña estaba sin proteger o casi


def _ask(url: str, headers: dict, limit: int, get, name: str) -> bytes:
    try:
        status, body = get(url, headers, limit)
    except (OSError, ValueError):
        raise Failed(f"No he podido conectar con {name}. Comprueba la conexión y prueba otra vez.") from None
    if status == 429:
        raise Failed(f"{name} me pide esperar: he hecho muchas consultas seguidas. Prueba dentro de una hora.")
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


def mine(findings: list[Finding], get=_get) -> tuple[int, list[tuple[Finding, str, int]]]:
    """Comprueba las contraseñas de los avisos. Da (cuántas distintas ha mirado, [(aviso, contraseña, veces)])."""
    values: dict[str, Finding] = {}
    for f in findings:
        if f.rule not in RULES or not has_value(f):
            continue
        try:
            for _, value, *_ in secrets(f):
                values.setdefault(value, f)
        except Exception:  # un archivo que ya no está o dañado no impide mirar los demás
            continue
    chosen = list(values.items())[:MOST]
    found = [(f, value, times) for value, f in chosen if (times := password(value, get))]
    return len(chosen), sorted(found, key=lambda x: -x[2])
