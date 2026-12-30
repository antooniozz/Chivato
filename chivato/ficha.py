"""Lo que se sabe de una clave: de qué servicio es, qué se puede hacer con ella, cuándo caduca y si ya está en internet.

Todo sale del propio PC. Como la pista, solo va a la pantalla: ni a la memoria, ni al informe, ni al JSON.
"""

import os
import time

from . import contenido, historial, papelera
from .fuentes import ENV, extension, secrets
from .rules import jwt_claims
from .scanner import Finding, _decode

_AI = "gastar tu saldo o tu cuota y, según el servicio, ver lo que le has pedido"
_MAIL = "enviar correos en tu nombre"
_CLOUD = "entrar en tus servidores y datos, borrarlos o gastar a tu costa"
_CODE = "leer tus proyectos privados y, si tiene permiso, cambiarlos"
_PUBLISH = "publicar paquetes en tu nombre, que otros instalarían"
_SERVER = "ver o cambiar tus bases de datos y proyectos"
_NOTES = "leer lo que guardas allí y, si tiene permiso, cambiarlo"
_WATCH = "ver los datos y errores de tus programas"
_VAULT = "leer las demás claves que guardas en ese servicio"
_CHAT = "leer mensajes y escribir en tu nombre"
_SHOP = "ver clientes y pedidos, y según sus permisos, cambiarlos"
# Regla -> (servicio, lo que se puede hacer con ella). Depende de sus permisos, que solo se ven en el propio servicio.
POWER = {
    "aws": ("Amazon AWS", _CLOUD), "google": ("Google Cloud", "usar los servicios de Google a tu costa"),
    "google_web": ("Google Firebase", "usar tu proyecto de Google, si no la has limitado"),
    "google_oauth": ("Google", "hacerse pasar por tu aplicación"), "azure_storage": ("Azure", "leer, cambiar o borrar tus archivos en Azure"),
    "github": ("GitHub", _CODE), "gitlab": ("GitLab", _CODE), "atlassian": ("Atlassian (Jira, Bitbucket)", _NOTES),
    "slack": ("Slack", _CHAT), "telegram": ("Telegram", "manejar tu bot: leer sus mensajes y escribir con él"),
    "slack_hook": ("Slack", "escribir mensajes en un canal"), "discord_hook": ("Discord", "escribir mensajes en un canal"),
    "stripe": ("Stripe", "ver tus cobros y clientes y, según sus permisos, hacer devoluciones"),
    "square": ("Square", "ver tus cobros y clientes"), "shopify": ("Shopify", _SHOP),
    "anthropic": ("Anthropic (Claude)", _AI), "openai": ("OpenAI", _AI), "openrouter": ("OpenRouter", _AI), "groq": ("Groq", _AI),
    "xai": ("xAI", _AI), "perplexity": ("Perplexity", _AI), "replicate": ("Replicate", _AI),
    "huggingface": ("Hugging Face", "usar tus modelos privados y, si tiene permiso, cambiarlos"),
    "npm": ("npm", _PUBLISH), "pypi": ("PyPI", _PUBLISH), "rubygems": ("RubyGems", _PUBLISH), "docker_hub": ("Docker Hub", _PUBLISH),
    "docker": ("un registro de Docker", "descargar tus imágenes privadas y, si tiene permiso, cambiarlas"),
    "sendgrid": ("SendGrid", _MAIL), "brevo": ("Brevo", _MAIL),
    "digitalocean": ("DigitalOcean", _CLOUD), "heroku": ("Heroku", _CLOUD), "netlify": ("Netlify", "cambiar tus webs"),
    "databricks": ("Databricks", _SERVER), "supabase_token": ("Supabase", _SERVER), "planetscale": ("PlanetScale", _SERVER),
    "supabase_admin": ("Supabase", "leer, cambiar o borrar toda la base de datos, sin límites"),
    "terraform": ("Terraform", _CLOUD), "pulumi": ("Pulumi", _CLOUD), "tailscale": ("Tailscale", "entrar en tu red privada"),
    "vault": ("HashiCorp Vault", _VAULT), "doppler": ("Doppler", _VAULT), "onepassword": ("1Password", _VAULT),
    "grafana": ("Grafana", _WATCH), "newrelic": ("New Relic", _WATCH), "sentry": ("Sentry", _WATCH),
    "notion": ("Notion", _NOTES), "linear": ("Linear", _NOTES), "figma": ("Figma", _NOTES), "airtable": ("Airtable", _NOTES),
    "postman": ("Postman", _NOTES),
}


def _since(when: float, now: float) -> str:
    """Hace cuánto, en días, meses o años."""
    days = int((now - when) / 86400)
    if days < 1:
        return "hoy"
    n, one, many = (days, "día", "días") if days < 60 else (days // 30, "mes", "meses") if days < 730 else (days // 365, "año", "años")
    return f"hace {n} {one if n == 1 else many}"


def _day(when: float) -> str:
    """La fecha, como 03/05/2026."""
    return time.strftime("%d/%m/%Y", time.localtime(when))


def expiry(values: list[str], now: float) -> str:
    """Cuándo caducan los tokens de sesión, que lo llevan escrito dentro."""
    ends = [claims.get("exp") for claims in map(jwt_claims, values) if claims]
    if not ends:
        return ""
    dates = [e for e in ends if isinstance(e, (int, float)) and 0 < e < 32503680000]  # hasta el año 3000
    if len(dates) < len(ends):
        return "No tiene fecha de caducidad: funcionará hasta que alguien la anule."
    return f"Ya ha caducado: el {_day(max(dates))}." if max(dates) < now else f"Caduca sola el {_day(max(dates))}."


def online(f: Finding, values: list[str]) -> str:
    """¿Está la clave en la copia del proyecto que hay en internet? Lo sabe el propio Git, sin conectarse."""
    if f.guide == "git_history":
        places = [ref.split("|", 2) for ref in f.refs]
        if not places or not historial.branches(places[0][0]):
            return ""
        host = historial.remote_host(places[0][0]) or "internet"
        if any(historial.uploaded(git_dir, oid) for git_dir, oid, _ in places[:6]):
            return f"Ya está subida a {host}: quien pueda ver el proyecto puede verla. Anúlala, aunque la borres."
        return f"No consta que se haya subido a {host}. Aún estás a tiempo de quitarla antes de subir el proyecto."
    if f.path.startswith(ENV) or papelera.inside(f.path) or not os.path.isfile(f.path):
        return ""
    git_dir, copies = historial.online_copies(f.path)
    if not git_dir:
        return ""
    host = historial.remote_host(git_dir) or "internet"
    if extension(f.path) in contenido.CONTAINERS:  # comprimida no se puede buscar: solo se sabe si es el mismo archivo
        with open(f.path, "rb") as file:
            there = bool(copies) and file.read() in copies
        if not there:
            return ""
    else:
        there = any(v in text for text in map(_decode, copies) if text for v in values)
    if there:
        return f"Ya está subida a {host}: quien pueda ver el proyecto puede verla. Anúlala, aunque la borres."
    return f"No la veo en lo último que se subió a {host}."


def about(f: Finding, now: float | None = None) -> list[str]:
    """Las frases de la ficha. Lo que no se puede saber no sale. Lanza OSError si el archivo no se puede leer."""
    now = time.time() if now is None else now
    values = list(dict.fromkeys(value for _, value, *_ in secrets(f)))
    if not values:
        return []
    out = []
    if f.rule in POWER:
        service, power = POWER[f.rule]
        out.append(f"Es de {service}. Quien la tenga puede {power}.")
    out.append(expiry(values, now) if f.rule in ("jwt", "supabase_admin") else "")
    if f.guide != "git_history" and os.path.isfile(f.path) and not papelera.inside(f.path):
        when = os.path.getmtime(f.path)
        out.append(f"El archivo se cambió por última vez el {_day(when)}, {_since(when, now)}.")
    out.append(online(f, values))
    return [line for line in out if line]
