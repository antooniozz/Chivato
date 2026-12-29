"""¿Sigue funcionando esta clave? Es lo único que envía una clave entera por internet, y solo cuando se pulsa el botón.

La clave se envía únicamente a la web oficial de su propio servicio, con una consulta que no cambia nada. No se siguen
redirecciones, para que no acabe en otro sitio.
"""

import base64
import json
import ssl
import urllib.error
import urllib.request

from .fuentes import secrets
from .scanner import Finding

ACTIVE, DEAD, UNKNOWN = "activa", "anulada", "sin saber"


def _bearer(key: str) -> dict:
    """La cabecera con la que casi todos los servicios reciben la clave."""
    return {"Authorization": "Bearer " + key}


SERVICES = {
    "github": ("GitHub", "https://api.github.com/user", _bearer),
    "gitlab": ("GitLab", "https://gitlab.com/api/v4/user", _bearer),
    "slack": ("Slack", "https://slack.com/api/auth.test", _bearer),
    "openai": ("OpenAI", "https://api.openai.com/v1/models", _bearer),
    "anthropic": ("Anthropic", "https://api.anthropic.com/v1/models",
                  lambda key: {"x-api-key": key, "anthropic-version": "2023-06-01"}),
    "groq": ("Groq", "https://api.groq.com/openai/v1/models", _bearer),
    "huggingface": ("Hugging Face", "https://huggingface.co/api/whoami-v2", _bearer),
    "stripe": ("Stripe", "https://api.stripe.com/v1/balance",
               lambda key: {"Authorization": "Basic " + base64.b64encode((key + ":").encode()).decode()}),
    "sendgrid": ("SendGrid", "https://api.sendgrid.com/v3/scopes", _bearer),
    "npm": ("npm", "https://registry.npmjs.org/-/whoami", _bearer),
    "digitalocean": ("DigitalOcean", "https://api.digitalocean.com/v2/account", _bearer),
}


class _Stay(urllib.request.HTTPRedirectHandler):
    """No sigue redirecciones: la clave podría acabar en otro servidor."""

    def redirect_request(self, *args):
        """Responde siempre que no."""
        return None


def _get(url: str, headers: dict, limit: int = 20000, data: bytes | None = None) -> tuple[int, bytes]:
    """Hace la consulta por una conexión segura. Devuelve el código de respuesta y el texto."""
    opener = urllib.request.build_opener(_Stay, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    request = urllib.request.Request(url, data, headers={"User-Agent": "Chivato", "Accept": "application/json", **headers})
    try:
        with opener.open(request, timeout=10) as answer:
            return answer.status, answer.read(limit)
    except urllib.error.HTTPError as e:
        return e.code, b""


def can_check(f: Finding) -> bool:
    """¿Es una clave de un servicio al que se le puede preguntar?"""
    return f.rule in SERVICES


def check(rule: str, key: str, get=_get) -> str:
    """Pregunta por una clave: activa, anulada o sin saber."""
    _, url, headers = SERVICES[rule]
    try:
        status, body = get(url, headers(key))
    except (OSError, ValueError):
        return UNKNOWN
    if rule == "slack" and status == 200:  # Slack contesta 200 aunque la clave no valga
        try:
            answer = json.loads(body)
        except ValueError:
            return UNKNOWN
        dead = {"invalid_auth", "account_inactive", "token_revoked", "token_expired"}
        return ACTIVE if answer.get("ok") else DEAD if answer.get("error") in dead else UNKNOWN
    # 403: la clave existe, pero no tiene permiso para esta consulta.
    return ACTIVE if status in (200, 403) else DEAD if status == 401 else UNKNOWN


def check_all(f: Finding, get=_get) -> str:
    """Una frase para la persona, con todas las claves distintas del aviso."""
    keys = list(dict.fromkeys(value for _, value, *_ in secrets(f)))[:5]
    if not keys:
        return "Ya no encuentro la clave en ese archivo."
    name = SERVICES[f.rule][0]
    states = [check(f.rule, key, get) for key in keys]
    active = states.count(ACTIVE)
    if active:
        text = "Sigue activa" if len(keys) == 1 else f"{active} de {len(keys)} siguen activas"
        return f"⚠ {text}. Anúlala en {name} cuanto antes."
    if UNKNOWN in states:
        return f"No lo he podido saber: {name} no ha dado una respuesta clara."
    return f"{name} ya no la acepta: está anulada o caducada."
