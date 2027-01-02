"""Lo único de Chivato que cambia algo en el PC, y solo después de que la persona lo confirme.

Antes de tocar nada se comprueba otra vez que el aviso sigue siendo cierto. No sigue enlaces, no toca los sitios donde
los programas guardan sus claves y nunca borra una carpeta, salvo perfiles de navegador, que van a la papelera.
"""

import os
import stat
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import bases, papelera
from .fuentes import extension, has_value, secrets
from .rules import EN_SU_SITIO
from .scanner import CODE_EXT, EXPECTED, MAX_BYTES, Finding, _file_findings, is_history, scan_text

REVOKE = {
    "github": ("GitHub", "https://github.com/settings/tokens"),
    "gitlab": ("GitLab", "https://gitlab.com/-/user_settings/personal_access_tokens"),
    "slack": ("Slack", "https://api.slack.com/apps"),
    "slack_hook": ("Slack", "https://api.slack.com/apps"),
    "stripe": ("Stripe", "https://dashboard.stripe.com/apikeys"),
    "anthropic": ("Anthropic", "https://console.anthropic.com/settings/keys"),
    "openai": ("OpenAI", "https://platform.openai.com/api-keys"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/settings/keys"),
    "groq": ("Groq", "https://console.groq.com/keys"),
    "huggingface": ("Hugging Face", "https://huggingface.co/settings/tokens"),
    "sendgrid": ("SendGrid", "https://app.sendgrid.com/settings/api_keys"),
    "aws": ("Amazon AWS", "https://console.aws.amazon.com/iam/home#/security_credentials"),
    "google_web": ("Google Cloud", "https://console.cloud.google.com/apis/credentials"),
    "google": ("Google Cloud", "https://console.cloud.google.com/apis/credentials"),
    "google_oauth": ("Google Cloud", "https://console.cloud.google.com/apis/credentials"),
    "digitalocean": ("DigitalOcean", "https://cloud.digitalocean.com/account/api/tokens"),
    "supabase_admin": ("Supabase", "https://supabase.com/dashboard"),
    "supabase_token": ("Supabase", "https://supabase.com/dashboard/account/tokens"),
    "docker_hub": ("Docker", "https://app.docker.com/settings"),
    "telegram": ("Telegram", "https://t.me/BotFather"),
}
# Páginas de la Configuración de Windows donde se cambia cada cosa.
SETTINGS = {"remote_desktop": "ms-settings:remotedesktop", "clipboard": "ms-settings:clipboard", "disk": "ms-settings:deviceencryption",
            "share": "ms-settings:network-advancedsettings", "old_windows": "ms-settings:windowsupdate"}
# Avisos en los que el archivo entero sobra, o puede sobrar.
_DELETE = {"recovery_codes", "wallet", "ai_chat", "log", "session_file", "password_export", "password_file", "dump", "trash", "certificate"}
_LOOSE = {"password", "account", "card", "iban", "token", "cloud", "url", "private_key"}
_BLANK = {"history", "ai_chat"}
_RULES_BY_NAME = {"recovery_codes", "wallet_file", "certificate", "password_file", "password_export", "dump"}


class CannotFix(Exception):
    """El mensaje se enseña tal cual a la persona."""


@dataclass(frozen=True)
class Fix:
    """Un botón para arreglar un aviso, con la pregunta que se hace antes."""
    key: str  # delete | blank | profile | cookies
    label: str
    question: str


def _plain(path: str) -> bool:
    """¿Es un archivo normal? Un enlace podría llevar a otro sitio."""
    return os.path.isfile(path) and not os.path.islink(path)


def fixes(f: Finding) -> list[Fix]:
    """Qué arreglos se ofrecen para un aviso. Si no es seguro tocarlo, ninguno."""
    out = []
    name = os.path.basename(f.shown or f.path)
    if f.guide in ("browser_session", "browser_profile") and f.path.startswith("\\\\"):
        return []
    if f.rule == "browser_session":
        return [Fix("cookies", "Cerrar mis sesiones",
                    "Voy a borrar las cookies de este navegador. Tendrás que volver a entrar en todas tus webs, pero no pierdes "
                    "marcadores, historial ni contraseñas guardadas.\n\nSi crees que alguien te ha robado una sesión, ciérrala "
                    "también desde la propia web.\n\nCierra antes el navegador. ¿Sigo?")]
    if f.rule in ("browser_old", "browser_profile") and f.severity != EN_SU_SITIO:
        what = "los perfiles " + ", ".join(f.names) if f.rule == "browser_old" else f"la carpeta «{name}»"
        return [Fix("profile", "Borrar perfil", f"Voy a mandar a la papelera {what}, con sus marcadores, contraseñas y sesiones.\n\n"
                    "Podrás recuperarlo hasta que vacíes la papelera.\n\nCierra antes ese navegador. ¿Sigo?")]
    if f.guide == "log" and os.path.isdir(f.path):
        return [Fix("delete", "Borrar registros", "Voy a borrar para siempre los registros de esta carpeta que tienen claves.\n\n"
                    "No afecta al programa: creará otros nuevos. ¿Sigo?")]
    if f.severity == EN_SU_SITIO or EXPECTED.search(f.path) or not _plain(f.path):
        return []
    if extension(f.path) in bases.EXTENSIONS and f.guide != "trash":
        return []  # borrar una base de datos por una clave es perder todo lo demás, y taparla a mano la rompe
    if f.guide in _BLANK and has_value(f):
        out.append(Fix("blank", "Tapar la clave", f"Voy a cambiar la clave por asteriscos dentro de «{name}». El resto del archivo "
                       "se queda igual.\n\nNo se puede deshacer. ¿Sigo?"))
    code = extension(f.path) in CODE_EXT or os.path.basename(f.path).lower() in ("config", ".npmrc", ".netrc")
    if f.guide in _DELETE or f.guide in _LOOSE and not code or f.rule == "debug_link":
        extra = {
            "ai_chat": "Perderás esta conversación o copia guardada del asistente.",
            "wallet": "Si es tu única copia de la cartera o de sus palabras, PERDERÁS EL DINERO. Apúntalas antes en papel.",
            "recovery_codes": "Guarda antes los códigos en otro sitio: los necesitarás si pierdes el móvil.",
            "certificate": "Si es tu certificado digital y no tienes otra copia, tendrás que pedir uno nuevo.",
            "trash": "Ya no podrás recuperarlo de la papelera.",
        }.get(f.guide, "Si algún programa o proyecto usa este archivo, dejará de funcionar." if f.guide in _LOOSE else "")
        out.append(Fix("delete", "Borrar archivo", f"Voy a borrar para siempre:\n\n{f.shown or f.path}\n\n{extra}\n"
                       "No pasa por la papelera y, si hay ahí una copia de este archivo, también la borro. No se puede deshacer.\n\n¿Sigo?"))
    return out


# --- comprobaciones -----------------------------------------------------------
def _still_true(f: Finding) -> bool:
    """Vuelve a mirar el archivo: puede haber cambiado desde la búsqueda."""
    if f.rule == "debug_link":
        return True
    label = papelera.original(f.path) if papelera.inside(f.path) else f.path
    if f.rule in _RULES_BY_NAME and any(x.rule == f.rule for x in _file_findings(label, f.area)):
        return True
    from .fuentes import texts
    return any(x.rule == f.rule for _, name, text, _ in texts(f) for x in scan_text(text, name, f.area))


def _check(f: Finding, key: str) -> None:
    """Impide aplicar un arreglo que ya no se ofrecería."""
    if key not in {x.key for x in fixes(f)}:
        raise CannotFix("El archivo ha cambiado o ya no está. Vuelve a buscar para ver cómo está ahora.")


def _remove(path: str) -> None:
    """Borra un archivo normal, aunque esté marcado como de solo lectura.

    Windows no deja borrar un archivo mientras alguien lo lee, y puede ser el propio Chivato preparando la ficha del aviso o el
    antivirus. Suele durar un instante, así que insiste hasta un segundo antes de rendirse.
    """
    if not _plain(path):
        raise CannotFix("No es un archivo normal, así que no lo toco.")
    try:
        os.remove(path)
    except PermissionError:
        for _ in range(20):
            try:
                os.chmod(path, stat.S_IWRITE)
                os.remove(path)
                return
            except FileNotFoundError:
                return  # se ha ido mientras tanto
            except PermissionError:
                time.sleep(.05)
        raise CannotFix("Windows no me deja: seguramente lo está usando un programa. Ciérralo y prueba otra vez.") from None


# --- arreglos -----------------------------------------------------------------
def delete(f: Finding, bins: list[str] | None = None) -> str:
    """Borra el archivo del aviso y las copias suyas que haya en la papelera."""
    _check(f, "delete")
    if f.guide == "log":
        files = list(dict.fromkeys(file for file, *_ in secrets(f)))
        for file in files:
            _remove(file)
        return f"Borrados {len(files)} registros." if len(files) != 1 else "Borrado un registro."
    if not _still_true(f):
        raise CannotFix("Ese archivo ya no tiene la clave, así que no lo borro. Vuelve a buscar para actualizar la lista.")
    if papelera.inside(f.path):
        try:
            papelera.purge(f.path)
        except PermissionError:
            raise CannotFix("Windows no me deja borrarlo de la papelera. Prueba a vaciarla tú.") from None
        return "Borrado de la papelera."
    _remove(f.path)
    copies = 0
    for item in papelera.copies_of(f.path, bins):
        try:
            papelera.purge(item)
            copies += 1
        except OSError:
            return "Archivo borrado, pero queda una copia en la papelera que no he podido quitar. Vacíala tú."
    return "Archivo borrado" + (", y también su copia de la papelera." if copies else ". En la papelera no había copia.")


def blank(f: Finding) -> str:
    """Cambia la clave por asteriscos en el sitio: mismo tamaño, mismos permisos y el resto intacto."""
    _check(f, "blank")
    path = f.path
    before = os.stat(path)
    if before.st_size > MAX_BYTES and not is_history(path):
        raise CannotFix("El archivo es demasiado grande para cambiarlo con seguridad.")
    data = Path(path).read_bytes()
    encoding = ("utf-16-le" if data[:2] == b"\xff\xfe" else "utf-16-be" if data[:2] == b"\xfe\xff" else "utf-8")
    try:
        data.decode(encoding)
    except UnicodeDecodeError:
        encoding = "cp1252"
    new, total = data, 0
    for value in sorted({value for _, value, *_ in secrets(f)}, key=len, reverse=True):
        old = value.encode(encoding)
        times = new.count(old)
        if len(value) < 6 or not times:
            raise CannotFix("No puedo separar la clave del resto del texto. Ábrelo y bórrala a mano.")
        total += times
        new = new.replace(old, b"".join("*".encode(encoding) for _ in range(len(old) // len("*".encode(encoding)))))
    if not total:
        raise CannotFix("Ya no encuentro la clave en ese archivo.")
    now = os.stat(path)
    if (now.st_size, now.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or len(new) != len(data):
        raise CannotFix("El archivo está cambiando ahora mismo. Cierra el programa que lo usa y prueba otra vez.")
    try:
        with open(path, "r+b") as out:
            out.write(new)
            out.flush()
            os.fsync(out.fileno())
    except PermissionError:
        raise CannotFix("Windows no me deja: seguramente lo está usando un programa. Ciérralo y prueba otra vez.") from None
    if any(True for _ in secrets(f)):
        raise CannotFix("He tapado una parte, pero el archivo sigue teniendo algo que parece una clave. Míralo a mano.")
    return "Clave tapada." if total == 1 else f"Clave tapada en {total} sitios."


def _in_use(folder: str) -> bool:
    """Chrome y compañía dejan abierto el archivo `lockfile` mientras funcionan."""
    lock = os.path.join(folder, "lockfile")
    if not os.path.exists(lock):
        return False
    try:
        os.remove(lock)
        return False
    except OSError:
        return True


CLOSE = "El navegador está abierto. Ciérralo del todo (también junto al reloj) y prueba otra vez."


def _profiles(f: Finding) -> list[str]:
    """Las carpetas de los perfiles del aviso. Comprueba que cada una está donde debe antes de tocar nada."""
    root = os.path.abspath(f.path)
    out = [os.path.abspath(os.path.join(root, n)) for n in f.names]
    if not out or any(os.path.dirname(p) != root or not os.path.isdir(p) or os.path.islink(p) or os.path.isjunction(p) for p in out):
        raise CannotFix("No encuentro ese perfil. Vuelve a buscar para actualizar la lista.")
    return out


def cookies(f: Finding) -> str:
    """Cierra las sesiones de un navegador borrando sus cookies. Marcadores y contraseñas se quedan."""
    _check(f, "cookies")
    if _in_use(f.path):
        raise CannotFix(CLOSE)
    done = 0
    for profile in _profiles(f):
        for name in ("Network/Cookies", "Network/Cookies-journal", "Cookies", "Cookies-journal",
                     "cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm"):
            file = os.path.join(profile, os.path.normpath(name))
            if os.path.exists(file):
                try:
                    os.remove(file)
                except PermissionError:
                    raise CannotFix(CLOSE) from None
                done += 1
    if not done:
        raise CannotFix("Ya no hay cookies que borrar.")
    return "Sesiones cerradas en este navegador."


def _to_bin(path: str) -> None:
    """Manda una carpeta a la papelera con la misma función que usa el Explorador."""
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("func", wintypes.UINT), ("source", ctypes.c_void_p), ("target", ctypes.c_void_p),
                    ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL), ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]
    source = ctypes.create_unicode_buffer(path + "\0")
    # Deshacer sí; sin preguntas ni ventanas; y si no cabe en la papelera, avisar en vez de borrar para siempre.
    op = Operation(None, 3, ctypes.addressof(source), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.aborted or os.path.exists(path):
        raise CannotFix("No he podido mandarlo a la papelera. " + CLOSE)


def profile(f: Finding, to_bin=_to_bin) -> str:
    """Manda a la papelera un perfil de navegador olvidado."""
    _check(f, "profile")
    if sys.platform != "win32":
        raise CannotFix("Esto solo funciona en Windows.")
    if _in_use(f.path):
        raise CannotFix(CLOSE)
    if f.rule == "browser_old":
        folders = _profiles(f)
    else:
        folders = [os.path.abspath(f.path)]
        if not os.path.isfile(os.path.join(folders[0], "Local State")) or os.path.isjunction(folders[0]):
            raise CannotFix("Esa carpeta ya no parece un perfil de navegador, así que no la toco.")
    for folder in folders:
        to_bin(folder)
    return "Perfil en la papelera. Vacíala cuando estés seguro de no necesitarlo."


def apply(f: Finding, key: str) -> str:
    """Hace el arreglo elegido y devuelve la frase que se enseña. Los fallos salen como `CannotFix`."""
    try:
        return {"delete": delete, "blank": blank, "cookies": cookies, "profile": profile}[key](f)
    except FileNotFoundError:
        raise CannotFix("Ese archivo ya no existe. Vuelve a buscar para actualizar la lista.") from None
    except PermissionError:
        raise CannotFix("Windows no me deja tocar ese archivo.") from None
    except OSError:
        raise CannotFix("No he podido hacerlo: el disco o la red han fallado.") from None
