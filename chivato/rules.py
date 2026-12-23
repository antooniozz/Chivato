"""Qué busca Chivato y cómo se lo explica a alguien que no es técnico."""

import math
import re
from dataclasses import dataclass

URGENTE, REVISAR, EN_SU_SITIO = "urgente", "revisar", "en_su_sitio"


@dataclass(frozen=True)
class Guide:
    title: str
    what: str
    risk: str
    steps: tuple[str, ...]


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    guide: str
    pattern: re.Pattern
    # Buscar un texto fijo es muchísimo más rápido que una regex: si no aparece ninguno, no se ejecuta.
    # Se comparan tal cual, salvo en las reglas de historial, que miran el texto en minúsculas.
    keywords: tuple[str, ...]
    group: int = 0
    history_only: bool = False


GUIDES = {
    "cloud": Guide(
        "Clave de un servicio en la nube",
        "Es como la llave de tu cuenta en un servicio de internet (Amazon, Google, Azure...). "
        "Los programas la usan para entrar sin preguntarte nada.",
        "Quien la copie puede usar el servicio en tu nombre y dejarte la factura a ti.",
        (
            "Entra en la web del servicio y busca el apartado de claves de acceso o API keys.",
            "Desactiva esta clave y crea una nueva. Borrar el archivo no basta: la clave seguiría funcionando.",
            "Guarda la nueva en un gestor de contraseñas y borra la vieja de este archivo.",
        ),
    ),
    "token": Guide(
        "Token de acceso",
        "Un token es una contraseña larga que un servicio (GitHub, Slack, Stripe...) crea para que un "
        "programa entre en tu cuenta.",
        "Quien lo tenga puede entrar sin saber tu contraseña y, muchas veces, sin la verificación en dos pasos.",
        (
            "Entra en el servicio y busca Tokens, API keys o Aplicaciones conectadas.",
            "Revoca (anula) este token y crea otro solo si lo necesitas.",
            "Borra el antiguo de este archivo.",
        ),
    ),
    "private_key": Guide(
        "Clave privada",
        "Es un archivo que demuestra que eres tú al conectarte a servidores o firmar cosas. "
        "La parte privada nunca debe compartirse.",
        "Quien la copie puede hacerse pasar por ti en los servidores que confían en ella.",
        (
            "Si está en la carpeta .ssh es lo normal: solo comprueba que tiene contraseña.",
            "Si está en otro sitio, muévela a un lugar protegido.",
            "Si la has enviado o subido a internet, crea una nueva y retira la vieja de los servidores.",
        ),
    ),
    "certificate": Guide(
        "Certificado o almacén de claves",
        "Este tipo de archivo suele guardar un certificado digital junto con su clave privada, "
        "por ejemplo el que se usa para firmar trámites.",
        "Con el archivo y su contraseña, otra persona podría firmar o identificarse como tú.",
        (
            "Comprueba si aún lo necesitas y si está protegido con una buena contraseña.",
            "Guárdalo en un sitio cifrado (gestor de contraseñas o USB cifrado), no en una carpeta suelta.",
            "Si crees que alguien lo ha copiado, pide a quien lo emitió que lo revoque.",
        ),
    ),
    "password": Guide(
        "Contraseña escrita en un archivo",
        "Parece una contraseña o clave guardada como texto normal, sin proteger.",
        "Cualquier persona o programa que abra este archivo puede leerla.",
        (
            "Ábrelo y comprueba si es una contraseña real o solo un ejemplo.",
            "Si es real, cámbiala en el servicio donde se usa y guarda la nueva en un gestor de contraseñas.",
            "Si es de un proyecto, asegúrate de que el archivo no se sube a Git.",
        ),
    ),
    "url": Guide(
        "Dirección con la contraseña dentro",
        "Es una dirección de conexión (a una base de datos o una web) que lleva el usuario y la contraseña escritos.",
        "Al copiar o compartir esa dirección, compartes también la contraseña.",
        (
            "Cambia la contraseña de esa conexión.",
            "Guarda la nueva fuera del código, en una variable de entorno o un gestor de contraseñas.",
        ),
    ),
    "history": Guide(
        "Contraseña en el historial de la terminal",
        "La terminal recuerda los comandos que escribes. En uno de ellos parece haber una contraseña.",
        "Queda guardada como texto normal, aunque cierres la ventana.",
        (
            "Cambia esa contraseña o token en el servicio donde la usaste.",
            "Abre el archivo del historial y borra esa línea.",
            "La próxima vez, deja que el programa te la pida en vez de escribirla en el comando.",
        ),
    ),
    "password_file": Guide(
        "Posible lista de contraseñas",
        "Por su nombre, este documento podría guardar contraseñas. Chivato no ha mirado lo que hay dentro.",
        "Si es una lista de contraseñas, quien abra el archivo las tendría todas a la vez.",
        (
            "Ábrelo y comprueba qué contiene.",
            "Si son contraseñas, pásalas a un gestor de contraseñas y borra el documento.",
        ),
    ),
    "dump": Guide(
        "Copia de una base de datos",
        "Este archivo parece una copia o exportación de una base de datos.",
        "Puede incluir datos personales o contraseñas de usuarios.",
        ("Si ya no lo necesitas, bórralo.", "Si lo necesitas, guárdalo en una carpeta cifrada."),
    ),
}

_B = r"(?<![A-Za-z0-9_])"
_E = r"(?![A-Za-z0-9_])"


def _r(id, severity, guide, pattern, *keywords, group=0, history_only=False):
    return Rule(id, severity, guide, re.compile(pattern), keywords, group, history_only)


# El orden importa: lo concreto va primero y lo genérico no repite lo ya encontrado.
RULES = (
    _r("private_key", URGENTE, "private_key",
       r"-----BEGIN (?:[A-Z]{2,10} ){0,2}PRIVATE KEY(?: BLOCK)?-----(?:\\r|\\n|\s){1,6}[A-Za-z0-9+/=:, \-]{16}",
       "PRIVATE KEY"),
    _r("aws", URGENTE, "cloud", _B + r"(?:AKIA|ASIA)[A-Z2-7]{16}" + _E, "AKIA", "ASIA"),
    _r("google", URGENTE, "cloud", _B + r"AIza[\w\-]{35}(?![\w\-])", "AIza"),
    _r("azure_storage", URGENTE, "cloud", r"AccountKey=([A-Za-z0-9+/]{60,100}={0,2})", "AccountKey=", group=1),
    _r("github", URGENTE, "token", _B + r"(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_\w{50,255})", "ghp_", "gho_",
       "ghu_", "ghs_", "ghr_", "github_pat_"),
    _r("gitlab", URGENTE, "token", _B + r"glpat-[\w\-]{20,60}", "glpat-"),
    _r("slack", URGENTE, "token", _B + r"xox[abprs]-[A-Za-z0-9\-]{20,200}", "xox"),
    _r("stripe", URGENTE, "token", _B + r"[sr]k_live_[A-Za-z0-9]{20,200}", "k_live_"),
    _r("ai", URGENTE, "token", _B + r"sk-(?:ant-|proj-|svcacct-)[\w\-]{24,250}", "sk-ant-", "sk-proj-", "sk-svcacct-"),
    _r("huggingface", URGENTE, "token", _B + r"hf_[A-Za-z0-9]{30,60}" + _E, "hf_"),
    _r("npm", URGENTE, "token", _B + r"npm_[A-Za-z0-9]{36}" + _E, "npm_"),
    _r("sendgrid", URGENTE, "token", _B + r"SG\.[\w\-]{16,32}\.[\w\-]{32,64}", "SG."),
    _r("telegram", URGENTE, "token", _B + r"\d{8,10}:AA[\w\-]{33}(?![\w\-])", ":AA"),
    _r("docker", REVISAR, "token", r'"auth"\s*:\s*"([A-Za-z0-9+/]{16,}={0,2})"', '"auth"', group=1),
    _r("url_password", URGENTE, "url",
       r"(?<=[a-zA-Z][a-zA-Z0-9+.\-])://[^\s:/@\"'<>]{0,80}:([^\s/@\"'<>]{3,200})@[\w.\-\[]", "://", group=1),
    _r("history_password", URGENTE, "history",
       r"(?i)(?:--?(?:password|passwd|pwd|token|secret|api-?key|clave)[ =]+|sshpass\s+-p\s*|"
       r"\bmysql(?:dump)?\b[^\r\n|;]{0,120}?\s-p(?=\S)|\bcurl\b[^\r\n|;]{0,200}?\s(?:-u|--user)\s+[\"']?[^\s:\"']+:|"
       r"Bearer\s+|ConvertTo-SecureString\s+(?:-String\s+)?)[\"']?([^\s\"'\-][^\s\"']{3,300})",
       "pass", "pwd", "token", "secret", "key", "clave", "mysql", "curl", "bearer", "securestring",
       group=1, history_only=True),
    _r("jwt", REVISAR, "token", _B + r"eyJ[\w\-]{10,2000}\.eyJ[\w\-]{10,4000}\.[\w\-]{20,1000}", "eyJ"),
)

# Palabras que delatan una asignación (`DB_PASSWORD = ...`), en minúsculas.
_WORDS = ("password", "passwd", "pwd", "passphrase", "contraseña", "contrasena", "clave", "secret", "token")
_BEFORE_KEY = re.compile(r"(?i)(?:api|access|private|auth)[_\-]?\Z")
# \Z y no $: con $ el nombre podría arrastrar la línea anterior, que quizá lleva una clave.
_NAME_START = re.compile(r"[\w.\-]*\Z")
_ASSIGNMENT = re.compile(
    r"([\w.\-]{0,20})[\"']?[ \t]{0,4}(?::=|=>|=|:)[ \t]{0,4}"
    r"(?:\"([^\"\r\n]{6,200})\"|'([^'\r\n]{6,200})'|([^\s\"',;]{6,200}))"
)


def assignments(text: str, low: str):
    """Da (nombre, valor, entre comillas, inicio, fin) de cada `nombre = valor` con nombre sospechoso.

    Salta de palabra en palabra con `str.find` y solo entonces usa la regex. `low` es `text` en minúsculas y
    debe medir lo mismo.
    """
    spots = []
    for word in _WORDS:
        i = low.find(word)
        while i >= 0:
            spots.append((i, i + len(word)))
            i = low.find(word, i + 1)
    i = low.find("key")
    while i >= 0:
        before = _BEFORE_KEY.search(text, max(0, i - 8), i)
        if before:
            spots.append((before.start(), i + 3))
        i = low.find("key", i + 1)
    done = 0
    for start, end in sorted(spots):
        if start < done:
            continue
        m = _ASSIGNMENT.match(text, end)
        if not m:
            continue
        first = _NAME_START.search(text, max(done, start - 41), start).start()
        if start - first > 40:
            continue
        done = m.end()
        idx = 2 if m.group(2) is not None else 3 if m.group(3) is not None else 4
        yield text[first:m.end(1)], m.group(idx), idx != 4, m.start(idx), m.end(idx)


_PASSWORD_NAME = re.compile(r"(?i)passw|pwd|passphrase|contrase")
_BORING_NAME = re.compile(
    r"(?i)(?:tokens|name|type|field|label|count|limit|length|size|url|uri|path|file|expir\w*|_at|placeholder|policy|"
    r"hash|algorithm|error|message|regex|pattern|input|title|text|hint|version|public[_\-]?key|_id|\.id)$"
)
_PLACEHOLDER = re.compile(
    r"(?i)example|ejemplo|changeme|change_me|cambiar|cambiame|placeholder|dummy|redacted|your[_\-]?|"
    r"tu[_\-](?:clave|token|pass|contra)|x{4,}|\*{3,}|\.{3}|•|_here\b|^(?:password|passwd|secret|token|null|none|"
    r"undefined|true|false|string|required|optional|contraseña)$|^(.)\1+$"
)
_REFERENCE = re.compile(r"(?i)^[$%@&]|\$\{|\$\(|\{\{|[<>()]|\benv[.:\[]|environ|getenv|^(?:/|[a-z]:\\|\.{1,2}/|https?://)")


def entropy(value: str) -> float:
    n = len(value)
    return -sum(c / n * math.log2(c / n) for c in (value.count(ch) for ch in set(value))) if n else 0.0


def is_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.search(value) or _REFERENCE.search(value))


def generic_is_real(name: str, value: str, quoted: bool, code: bool) -> bool:
    """Filtro contra falsos positivos: `password = getPassword()` no es una contraseña."""
    if _BORING_NAME.search(name) or is_placeholder(value):
        return False
    if code and not quoted:
        return False
    if _PASSWORD_NAME.search(name):
        return not code or (" " not in value and bool(re.search(r"[^A-Za-z_.\-]", value)))
    return (len(value) >= 16 and " " not in value and entropy(value) >= 3.2
            and bool(re.search(r"\d", value)) and bool(re.search(r"[A-Za-z]", value)))
