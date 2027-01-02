"""Qué busca Chivato y cómo se lo explica a alguien que no es técnico."""

import base64
import json
import math
import re
import time
import zlib
from dataclasses import dataclass

URGENTE, REVISAR, EN_SU_SITIO = "urgente", "revisar", "en_su_sitio"


@dataclass(frozen=True)
class Guide:
    """La explicación de un tipo de problema: qué es, qué puede pasar y qué hacer, paso a paso."""
    title: str
    what: str
    risk: str
    steps: tuple[str, ...]


@dataclass(frozen=True)
class Rule:
    """Una clave que se reconoce por su formato."""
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
    "account": Guide(
        "Correo con su contraseña",
        "Hay un correo y, muy cerca, lo que parece su contraseña.",
        "Quien lo lea tiene las dos cosas que hacen falta para entrar en la cuenta. Además probará la misma pareja en otras webs.",
        (
            "Comprueba si es una contraseña tuya y de qué web es.",
            "Cámbiala allí y en cualquier otro sitio donde uses la misma. Activa también la verificación en dos pasos.",
            "Guarda la nueva en un gestor de contraseñas y borra esta de aquí.",
        ),
    ),
    "iban": Guide(
        "Número de cuenta del banco",
        "Es un IBAN, el número que identifica una cuenta. Sale en facturas y contratos, así que muchas veces es normal que esté.",
        "Solo con él no te pueden sacar dinero del cajero, pero sí intentar cobrarte un recibo o hacerse pasar por tu banco.",
        (
            "Mira si es tuyo o de otra persona, y si necesitas guardar este archivo.",
            "Si está suelto en una nota con más datos tuyos, bórralo o guárdalo en un gestor de contraseñas.",
            "Revisa los recibos de tu cuenta. Los que no reconozcas se pueden devolver desde tu banco.",
        ),
    ),
    "card": Guide(
        "Tarjeta de banco",
        "Es un número que cumple la fórmula de las tarjetas de crédito y débito, escrito sin proteger.",
        "Con el número, la caducidad y el código de seguridad se puede comprar por internet en tu nombre.",
        (
            "Comprueba si es una tarjeta tuya y si sigue en vigor.",
            "Borra el número de aquí. Si necesitas tenerlo a mano, guárdalo en un gestor de contraseñas.",
            "Si alguien ha podido verlo, bloquea la tarjeta desde la aplicación de tu banco y pide otra.",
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
        "Por su nombre, este documento podría guardar contraseñas. Chivato te avisa por el nombre, no por lo que hay dentro.",
        "Si es una lista de contraseñas, quien abra el archivo las tendría todas a la vez.",
        (
            "Ábrelo y comprueba qué contiene.",
            "Si son contraseñas, pásalas a un gestor de contraseñas y borra el documento.",
        ),
    ),
    "ssh_open": Guide(
        "Clave SSH sin contraseña",
        "Es la clave con la que entras en servidores o en GitHub, y no está protegida con contraseña.",
        "Quien copie el archivo puede usarla directamente, sin saber nada más.",
        (
            "Ponle una contraseña con: ssh-keygen -p -f y la ruta del archivo.",
            "Usa el agente de SSH para no tener que escribirla cada vez.",
        ),
    ),
    "ai_chat": Guide(
        "Clave en una conversación con una IA",
        "Los asistentes como Claude, Codex, Gemini u OpenCode guardan en tu PC las conversaciones, y en esta parece haber una clave.",
        "Queda escrita como texto normal, y las copias suelen acumularse durante meses.",
        (
            "Comprueba si la clave es real. Si lo es, cámbiala en su servicio.",
            "Borra esa conversación desde el propio asistente.",
            "La próxima vez, dile en qué archivo está la clave en vez de pegarla.",
        ),
    ),
    "log": Guide(
        "Clave en el registro de un programa",
        "Un programa o juego ha apuntado una clave en su archivo de registro (log).",
        "Muchas caducan en horas, pero algunas siguen funcionando, y los registros se suelen enviar al pedir ayuda.",
        ("Borra los registros antiguos de ese programa.", "No los envíes a nadie ni los subas a un foro sin revisarlos."),
    ),
    "session_file": Guide(
        "Sesión iniciada guardada en un archivo",
        "Este archivo contiene cookies o permisos de una sesión web. Se crea al exportar cookies o al grabar el tráfico "
        "del navegador para pedir soporte.",
        "Con él se puede entrar en tu cuenta sin contraseña y sin la verificación en dos pasos.",
        (
            "Cierra la sesión en esa web: así las cookies guardadas suelen dejar de servir.",
            "Borra el archivo y vacía la papelera.",
            "Si lo has enviado a alguien, cierra todas las sesiones desde los ajustes de tu cuenta.",
        ),
    ),
    "password_export": Guide(
        "Contraseñas exportadas de un navegador o gestor",
        "Es la copia que se crea al exportar tus contraseñas. Están todas juntas y sin proteger.",
        "Quien abra este archivo tiene todas tus cuentas a la vez.",
        (
            "Comprueba que ya las has importado donde querías.",
            "Borra el archivo y vacía la papelera.",
            "Si ha estado en la nube o en otro PC, cambia al menos las del correo y el banco.",
        ),
    ),
    "browser_session": Guide(
        "Sesiones abiertas en el navegador",
        "Tu navegador recuerda en qué webs has entrado para no pedirte la contraseña cada vez. Es lo normal.",
        "Un virus que robe esas sesiones puede entrar en tus cuentas sin contraseña ni verificación en dos pasos.",
        (
            "Cierra la sesión del banco, el correo y las webs de trabajo cuando termines.",
            "Revisa de vez en cuando los dispositivos conectados de tus cuentas y cierra los que no reconozcas.",
            "Borra los perfiles del navegador que ya no uses y bloquea el PC al levantarte (Windows + L).",
        ),
    ),
    "browser_profile": Guide(
        "Navegador con sesiones fuera de su sitio",
        "Es un perfil de navegador que no está en la carpeta habitual. Suelen crearlo programas de automatización o de IA, "
        "o alguien al hacer una copia.",
        "Si has entrado en alguna web con él, tu sesión sigue ahí, aunque ya no te acuerdes.",
        ("Si reconoces el programa y lo usas, cierra las sesiones que no necesites.", "Si ya no lo usas, borra la carpeta."),
    ),
    "extension": Guide(
        "Extensiones con mucho poder",
        "Estas extensiones pueden leer todas las webs que visitas y además tus cookies o controlar el navegador.",
        "Muchas son de fiar, pero si una se vende o la atacan, podría robar tus sesiones con una actualización.",
        (
            "Escribe chrome://extensions (o edge://extensions) en la barra del navegador y quita las que no uses.",
            "En las demás, limita el acceso a los sitios donde haga falta.",
        ),
    ),
    "unpacked": Guide(
        "Extensiones instaladas a mano",
        "Estas extensiones no vienen de la tienda oficial: se cargaron desde una carpeta de tu PC.",
        "Nadie las ha revisado, y cualquier programa que cambie esa carpeta cambia la extensión.",
        ("Si la estás programando tú, es normal.", "Si no la reconoces, quítala ya desde la página de extensiones."),
    ),
    "remote_debug": Guide(
        "Navegador que se puede controlar desde fuera",
        "El modo de depuración remota deja que otros programas manejen el navegador.",
        "Mientras está activo, cualquier programa de tu PC puede leer tus sesiones abiertas.",
        (
            "Cierra ese navegador del todo y ábrelo de la forma normal.",
            "Si es un acceso directo, quita de su destino la parte que empieza por --remote-debugging.",
            "Si lo necesitas para programar, usa un perfil aparte sin tus cuentas.",
        ),
    ),
    "weak_store": Guide(
        "Contraseñas guardadas con poca protección",
        "Este programa guarda las contraseñas de tus conexiones de forma que se pueden recuperar con facilidad.",
        "Quien copie el archivo puede sacar las contraseñas de tus servidores o bases de datos.",
        (
            "Busca en los ajustes del programa la opción de contraseña maestra y actívala.",
            "Si no la tiene, dile que no guarde la contraseña y que te la pida cada vez.",
        ),
    ),
    "autologon": Guide(
        "Contraseña de Windows a la vista",
        "Windows tiene guardada una contraseña para arrancar o instalarse sin preguntarla.",
        "Otros programas del PC podrían leer la contraseña de tu usuario.",
        (
            "Desactiva el inicio de sesión automático (la herramienta Autologon de Microsoft lo hace).",
            "Después cambia la contraseña de Windows.",
        ),
    ),
    "open_port": Guide(
        "Servicio abierto a tu red",
        "Un programa de tu PC, como una base de datos, acepta conexiones de otros equipos y no solo del tuyo.",
        "En una wifi compartida, otra persona podría intentar conectarse. El cortafuegos de Windows quizá ya lo impida.",
        (
            "Si no lo usas, cierra ese programa.",
            "Si es para programar, configúralo para escuchar solo en 127.0.0.1. En Docker, usa 127.0.0.1:puerto:puerto.",
            "Comprueba que tiene una contraseña que no sea la de fábrica.",
        ),
    ),
    "share": Guide(
        "Carpetas compartidas en la red",
        "Tu PC comparte estas carpetas con otros equipos de la red.",
        "Según los permisos, otras personas de tu red podrían ver o cambiar lo que hay dentro.",
        ("Abre las propiedades de la carpeta, pestaña Compartir, y mira quién tiene acceso.", "Deja de compartir las que no uses."),
    ),
    "git_history": Guide(
        "Clave en el historial de un proyecto",
        "Git guarda todas las versiones antiguas de cada archivo. En alguna de ellas hay una clave, aunque hoy ya no se vea.",
        "Borrarla del archivo no basta: quien tenga el proyecto puede recuperarla en segundos.",
        (
            "Lo primero y más importante: anula la clave en su servicio y crea otra. Así la antigua deja de servir.",
            "Guarda la nueva fuera del código, en un archivo .env que esté en .gitignore.",
            "Si además quieres limpiar el historial, usa git filter-repo. Cambia todo el proyecto: haz antes una copia y "
            "avisa a tu equipo.",
        ),
    ),
    "trash": Guide(
        "Clave en la papelera",
        "Borraste este archivo, pero Windows lo guarda en la papelera por si quieres recuperarlo.",
        "Cualquier persona o programa de tu PC puede sacarlo de ahí.",
        ("Bórralo del todo desde aquí o vacía la papelera.", "Si la clave era real, anúlala también en su servicio."),
    ),
    "unsafe_setting": Guide(
        "Ajuste que quita protección",
        "Un programa está configurado para saltarse una comprobación de seguridad o guardar claves sin cifrar.",
        "En una red poco segura, alguien podría hacerse pasar por el servidor o leer lo que envías.",
        ("Abre el archivo y borra esa línea, salvo que sepas por qué está.", "Vuelve a probar el programa: lo normal es que funcione igual."),
    ),
    "bad_package": Guide(
        "Paquete denunciado como malicioso",
        "Un paquete de npm o de Python que usa este proyecto está en la lista pública de paquetes maliciosos.",
        "Estos paquetes suelen robar claves y sesiones en cuanto se instalan. A veces la lista se equivoca y retira la denuncia.",
        (
            "No ejecutes ese proyecto hasta aclararlo.",
            "Pulsa Ver la denuncia y comprueba que habla de tu versión.",
            "Si es cierto, quita el paquete del proyecto y borra la carpeta donde está instalado.",
            "Pasa el antivirus y, desde otro dispositivo, cambia las claves y cierra las sesiones que tuvieras en este PC.",
        ),
    ),
    "bad_extension": Guide(
        "Extensión denunciada como maliciosa",
        "Una extensión de tu editor está en la lista de las retiradas por peligrosas o por hacerse pasar por otra.",
        "Una extensión puede leer tus archivos y proyectos y ejecutar programas sin avisarte.",
        (
            "Abre el editor, entra en Extensiones, búscala y desinstálala.",
            "Reinicia el editor y comprueba que no ha vuelto.",
            "Si era maliciosa, pasa el antivirus y, desde otro dispositivo, cambia las claves que tuvieras en tus proyectos.",
        ),
    ),
    "wallet": Guide(
        "Carteras de criptomonedas",
        "Es una cartera de criptomonedas o las palabras que permiten recuperarla.",
        "Quien tenga esas palabras o el archivo de la cartera puede llevarse el dinero, y no hay forma de recuperarlo.",
        (
            "Si son las palabras de recuperación, apúntalas en papel y borra el archivo.",
            "Si alguien ha podido verlas, crea una cartera nueva y pasa allí el dinero cuanto antes.",
            "Protege la cartera con una contraseña larga que no uses en otro sitio.",
        ),
    ),
    "recovery_codes": Guide(
        "Códigos de recuperación de una cuenta",
        "Por su nombre, este archivo guarda los códigos que sirven para entrar si pierdes el móvil o la contraseña.",
        "Con ellos se puede saltar la verificación en dos pasos.",
        ("Guárdalos en un gestor de contraseñas o en papel, y borra el archivo.", "Si alguien ha podido verlos, genera otros nuevos en esa cuenta."),
    ),
    "app_session": Guide(
        "Programas con tu sesión abierta",
        "Estos programas recuerdan tu cuenta para no pedirte la contraseña. Es lo normal.",
        "Son de lo primero que busca un virus: copiando sus archivos podría entrar en tu cuenta.",
        (
            "Revisa de vez en cuando los dispositivos conectados en cada cuenta y cierra los que no reconozcas.",
            "Activa el código de bloqueo en Telegram y la verificación en dos pasos en todos.",
        ),
    ),
    "autorun": Guide(
        "Proyecto que ejecuta cosas al abrirlo",
        "Esta carpeta tiene un ajuste que lanza un comando solo con abrirla en el editor o en un asistente de IA.",
        "Algunos virus usan este truco para volver a activarse. También lo usan proyectos normales para prepararse.",
        (
            "Abre el archivo y mira qué comando ejecuta.",
            "Si lo pusiste tú o tu equipo, no pasa nada: descarta el aviso.",
            "Si no lo reconoces, no abras el proyecto en el editor, borra esa parte y cambia tus claves.",
        ),
    ),
    "disk": Guide(
        "Disco sin cifrar",
        "Windows indica que este disco no está cifrado con BitLocker.",
        "Si te roban el PC, pueden leer todos tus archivos conectando el disco a otro ordenador, sin tu contraseña.",
        (
            "Abre Configuración, Privacidad y seguridad, Cifrado de dispositivo o BitLocker, y actívalo.",
            "Guarda la clave de recuperación fuera del PC: sin ella podrías perder tus archivos.",
        ),
    ),
    "remote_desktop": Guide(
        "Escritorio remoto activado",
        "Tu PC acepta que alguien lo maneje desde otro ordenador con tu usuario y contraseña.",
        "Es una de las entradas más usadas en los ataques, sobre todo con contraseñas fáciles.",
        ("Si no lo usas, desactívalo en Configuración, Sistema, Escritorio remoto.", "Si lo usas, no lo abras a internet: conéctate con una VPN."),
    ),
    "windows_weak": Guide(
        "Protección de Windows desactivada",
        "Windows tiene apagada una protección que viene activada de fábrica.",
        "Un programa malicioso lo tendría más fácil para controlar el PC o pasar a otros de tu red.",
        ("Vuelve a activarla, salvo que un programa antiguo la necesite así.", "Reinicia el PC para que el cambio funcione."),
    ),
    "old_windows": Guide(
        "Windows sin actualizaciones de seguridad",
        "Microsoft ya no arregla los fallos de esta versión de Windows.",
        "Cada fallo nuevo que se descubre se queda abierto para siempre, y los virus los aprovechan.",
        (
            "Abre Configuración, Windows Update, y busca actualizaciones. Si te ofrece una versión nueva, instálala.",
            "Si tienes Windows 10 y el PC no admite Windows 11, mira ahí mismo si puedes apuntarte a las actualizaciones ampliadas (ESU).",
            "Antes de cambiar de versión, haz una copia de tus archivos.",
        ),
    ),
    "clipboard": Guide(
        "Portapapeles compartido con la nube",
        "Windows envía a tu cuenta de Microsoft todo lo que copias, para pegarlo en otros dispositivos.",
        "Si copias una contraseña, también viaja y queda guardada unas horas.",
        ("Desactívalo en Configuración, Sistema, Portapapeles.", "O elige que no se sincronice lo que copias de forma automática."),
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
    """Atajo para escribir las reglas de la tabla en pocas líneas."""
    return Rule(id, severity, guide, re.compile(pattern), keywords, group, history_only)


def _fast(pattern: str, words: tuple[str, ...]) -> str:
    """Si la regex empieza por un texto fijo, el motor salta de una aparición a otra en vez de probar letra a letra."""
    word = re.escape(words[0])
    if len(words) == 1 and pattern.startswith(word):
        return f"{word}(?<![A-Za-z0-9_]{word}){pattern[len(word):]}"
    return _B + pattern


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
    _r("anthropic", URGENTE, "token", _B + r"sk-ant-[\w\-]{24,250}", "sk-ant-"),
    _r("openai", URGENTE, "token", _B + r"sk-(?:(?:proj|svcacct|admin)-[\w\-]{24,250}|[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20})",
       "sk-"),
    _r("huggingface", URGENTE, "token", _B + r"hf_[A-Za-z0-9]{30,60}" + _E, "hf_"),
    _r("npm", URGENTE, "token", _B + r"npm_[A-Za-z0-9]{36}" + _E, "npm_"),
    _r("sendgrid", URGENTE, "token", _B + r"SG\.[\w\-]{16,32}\.[\w\-]{32,64}", "SG."),
    _r("telegram", URGENTE, "token", _B + r"\d{8,10}:AA[\w\-]{33}(?![\w\-])", ":AA"),
    *(_r(id, URGENTE, guide, _fast(pattern, words) + (_E if pattern[-1] in "}]" else ""), *words) for id, guide, pattern, *words in (
        ("openrouter", "token", r"sk-or-v1-[0-9a-f]{64}", "sk-or-v1-"),
        ("groq", "token", r"gsk_[A-Za-z0-9]{40,60}", "gsk_"),
        ("xai", "token", r"xai-[A-Za-z0-9]{70,90}", "xai-"),
        ("perplexity", "token", r"pplx-[A-Za-z0-9]{40,60}", "pplx-"),
        ("replicate", "token", r"r8_[A-Za-z0-9]{37,40}", "r8_"),
        ("google_oauth", "cloud", r"GOCSPX-[\w\-]{28}", "GOCSPX-"),
        ("digitalocean", "cloud", r"do[opr]_v1_[a-f0-9]{64}", "_v1_"),
        ("databricks", "cloud", r"dapi[a-f0-9]{32}(?:-\d)?", "dapi"),
        ("heroku", "cloud", r"HRKU-[\w\-]{36,80}", "HRKU-"),
        ("netlify", "cloud", r"nfp_[A-Za-z0-9]{36,40}", "nfp_"),
        ("supabase_token", "cloud", r"(?:sbp_[a-f0-9]{40}|sb_secret_[\w\-]{24,60})", "sbp_", "sb_secret_"),
        ("planetscale", "cloud", r"pscale_(?:pw|tkn|oauth)_[\w\-.]{32,64}", "pscale_"),
        ("terraform", "cloud", r"[A-Za-z0-9]{14}\.atlasv1\.[\w\-]{60,70}", ".atlasv1."),
        ("pulumi", "cloud", r"pul-[a-f0-9]{40}", "pul-"),
        ("vault", "cloud", r"hvs\.[\w\-]{90,120}", "hvs."),
        ("doppler", "cloud", r"dp\.(?:pt|st|sa|ct)\.[\w.\-]{40,60}", "dp."),
        ("tailscale", "cloud", r"tskey-(?:auth|api|client)-[\w\-]{20,80}", "tskey-"),
        ("grafana", "token", r"(?:glsa_[A-Za-z0-9]{32}_[A-Fa-f0-9]{8}|glc_[A-Za-z0-9+/]{32,400}={0,2})", "glsa_", "glc_"),
        ("newrelic", "token", r"NRAK-[A-Z0-9]{27}", "NRAK-"),
        ("sentry", "token", r"sntr[yu]s?_[A-Za-z0-9+/=_\-]{60,250}", "sntry"),
        ("docker_hub", "token", r"dckr_(?:pat|oat)_[\w\-]{27,40}", "dckr_"),
        ("pypi", "token", r"pypi-AgEIcHlwaS5vcmc[\w\-]{50,1000}", "pypi-AgEI"),
        ("rubygems", "token", r"rubygems_[a-f0-9]{48}", "rubygems_"),
        ("atlassian", "token", r"ATATT3[A-Za-z0-9_\-=]{180,220}", "ATATT3"),
        ("notion", "token", r"ntn_[A-Za-z0-9]{40,60}", "ntn_"),
        ("linear", "token", r"lin_(?:api|oauth)_[A-Za-z0-9]{40,64}", "lin_"),
        ("figma", "token", r"figd_[\w\-]{40,60}", "figd_"),
        ("postman", "token", r"PMAK-[a-f0-9]{24}-[a-f0-9]{34}", "PMAK-"),
        ("airtable", "token", r"pat[A-Za-z0-9]{14}\.[a-f0-9]{64}", "pat"),
        ("shopify", "token", r"shp(?:at|ca|pa|ss)_[a-fA-F0-9]{32}", "shp"),
        ("square", "token", r"sq0(?:atp|csp)-[\w\-]{22,43}", "sq0"),
        ("brevo", "token", r"xkeysib-[a-f0-9]{64}-[A-Za-z0-9]{16}", "xkeysib-"),
        ("age", "private_key", r"AGE-SECRET-KEY-1[0-9A-Z]{58}", "AGE-SECRET-KEY-1"),
        ("onepassword", "token", r"ops_eyJ[A-Za-z0-9+/=]{200,2000}", "ops_eyJ"),
    )),
    _r("slack_hook", REVISAR, "token", r"hooks\.slack\.com/(?:services|workflows)/([A-Za-z0-9+/]{40,60})", "hooks.slack.com/", group=1),
    _r("discord_hook", REVISAR, "token", r"discord(?:app)?\.com/api/webhooks/\d{17,20}/([\w\-]{60,80})", "/api/webhooks/", group=1),
    _r("netrc", REVISAR, "password", r"(?m)^[ \t]*machine\s+\S+\s+login\s+\S+\s+password\s+(\S{3,200})", "machine ", group=1),
    _r("wifi", REVISAR, "password", r"(?s)<protected>false</protected>\s*<keyMaterial>([^<]{8,64})</keyMaterial>", "<keyMaterial>", group=1),
    _r("nuget", REVISAR, "password", r'(?i)key="ClearTextPassword"\s+value="([^"%]{3,300})"', "ClearTextPassword", group=1),
    _r("seed", URGENTE, "wallet",
       r"(?i)\b(?:seed[ _\-]?phrase|recovery[ _\-]phrase|mnemonic|frase (?:semilla|de recuperaci[oó]n)|palabras de recuperaci[oó]n)\b"
       r"[\"'\s:=\-]{1,12}((?:[a-z]{3,8}[ ,]{1,2}){11,23}[a-z]{3,8})\b",
       "phrase", "Phrase", "PHRASE", "nemonic", "MNEMONIC", "rase ", "alabras de ", group=1),
    _r("docker", REVISAR, "token", r'"auth"\s*:\s*"([A-Za-z0-9+/]{16,}={0,2})"', '"auth"', group=1),
    _r("url_password", URGENTE, "url",
       r"://(?<=[a-zA-Z][a-zA-Z0-9+.\-]://)[^\s:/@\"'<>]{0,80}:([^\s/@\"'<>]{3,200})@[\w.\-\[]", "://", group=1),
    _r("history_password", URGENTE, "history",
       r"(?i)(?:--?(?:password|passwd|pwd|token|secret|api-?key|clave)[ =]+|sshpass\s+-p\s*|"
       r"\bmysql(?:dump)?\b[^\r\n|;]{0,120}?\s-p(?=\S)|\bcurl\b[^\r\n|;]{0,200}?\s(?:-u|--user)\s+[\"']?[^\s:\"']+:|"
       r"Bearer\s+|ConvertTo-SecureString\s+(?:-String\s+)?)[\"']?([^\s\"'\-][^\s\"']{3,300})",
       "pass", "pwd", "token", "secret", "key", "clave", "mysql", "curl", "bearer", "securestring",
       group=1, history_only=True),
    _r("jwt", REVISAR, "token", r"eyJ(?<![A-Za-z0-9_]eyJ)[\w\-]{10,2000}\.eyJ[\w\-]{10,4000}\.[\w\-]{20,1000}", "eyJ"),
)

# Palabras que delatan una asignación (`DB_PASSWORD = ...`), en minúsculas.
_WORDS = ("password", "passwd", "pwd", "passphrase", "contraseña", "contrasena", "clave", "secret", "token",
          *(a + sep + "key" for a in ("api", "access", "private", "auth") for sep in ("", "_", "-")))
# Una regex por palabra: al empezar por un texto fijo, el motor salta directamente de una aparición a otra.
_SPOTS = tuple((w, re.compile(re.escape(w) + r"(?=[\w.\-]{0,20}\\{0,7}[\"']?[ \t]{0,4}(?::|=))")) for w in _WORDS)
# \Z y no $: con $ el nombre podría arrastrar la línea anterior, que quizá lleva una clave.
_NAME_START = re.compile(r"[\w.\-]*\Z")
_ASSIGNMENT = re.compile(
    r"([\w.\-]{0,20})\\{0,7}[\"']?[ \t]{0,4}(?::=|=>|=|:)[ \t]{0,4}"
    r"(?:\"([^\"\r\n]{6,200})\"|'([^'\r\n]{6,200})'|\\{1,7}\"([^\"\\\r\n]{6,200})\\|([^\s\"',;]{6,200}))"
)
# Un texto guardado dentro de otro (las conversaciones de los asistentes) lleva los saltos de línea escritos como \n.
_ESCAPED_END = re.compile(r"\\+(?:[nrt]|\Z)")


def assignments(text: str, low: str):
    """Da (nombre, valor, entre comillas, inicio, fin) de cada `nombre = valor` con nombre sospechoso.

    Salta de palabra en palabra con `str.find` y solo entonces usa la regex. `low` es `text` en minúsculas y
    debe medir lo mismo.
    """
    spots = [m.span() for word, spot in _SPOTS if word in low for m in spot.finditer(low)]
    done = 0
    for start, end in sorted(spots):
        if start < done:
            continue
        m = _ASSIGNMENT.match(text, end)
        if not m:
            continue
        first = _NAME_START.search(text, max(done, start - 41), start).start()
        if first < start and text[first] in "nrt" and text[first - 1:first] == "\\":
            first += 1
        if start - first > 40:
            continue
        done = m.end()
        idx = next(i for i in (2, 3, 4, 5) if m.group(i) is not None)
        value = m.group(idx)
        if idx == 5:
            value = _ESCAPED_END.split(value, maxsplit=1)[0]
            if len(value) < 6:
                done = m.start(idx) + len(value)
                continue
        yield text[first:m.end(1)], value, idx != 5, m.start(idx), m.start(idx) + len(value)


_PASSWORD_NAME = re.compile(r"(?i)passw|pwd|passphrase|contrase")
_BORING_NAME = re.compile(
    r"(?i)(?:tokens|name|type|field|label|count|limit|length|size|url|uri|path|file|expir\w*|_at|placeholder|policy|"
    r"hash|algorithm|error|message|regex|pattern|input|title|text|hint|version|public[_\-]?key|_id|\.id|date|time|"
    r"encryption|validators?|hashers?|required|broker|hash_token|csrf\w*|xsrf\w*|recovery_token|uuid|guid|ref|arn|(?-i:Id)|"
    r"checksum|digest|fingerprint|huella|etag|sha\d{1,3}|md5)$|csrf|tokeniz|publicKeyToken|"  # las huellas sirven para comparar, no para entrar
    r"(?:NEXT_PUBLIC|EXPO_PUBLIC|REACT_APP|VITE|NUXT_PUBLIC|GATSBY)_"  # estas viajan al navegador: son públicas
)
_PLACEHOLDER = re.compile(
    r"(?i)example|ejemplo|changeme|change_me|cambiar|cambiame|placeholder|dummy|redacted|your[_\-]?|"
    r"tu[_\-](?:clave|token|pass|contra|secret)|x{4,}|\*{3,}|\.{3}|•|_here\b|^(?:password|passwd|secret|token|null|none|"
    r"undefined|true|false|string|required|optional|contraseña)$|^(.)\1+$"
)
_REFERENCE = re.compile(
    r"(?i)^[$%@&]|\$\{|\$\(|\{\{|^\{\w*\}|[<>()\[\]]|\benv[.:\[]|environ|getenv|^(?:/|[a-z]:\\|\.{1,2}/|https?://)|"
    r"^\d{4}-\d\d-\d\d(?:[T ]|$)|^\\{0,4}[A-Za-z]+(?:\\{1,4}[A-Za-z]+)+$|::|"  # fechas y nombres de clases
    r"^(?-i:(?:var|local|module|data|random_\w+|aws_\w+|azurerm_\w+|google_\w+)(?:\.[a-z_][a-z0-9_]*)+)$|^!(?:vault|ref|sub|getatt|secret|env|reference)\b|"
    r"^(?:op|vault|ssm|secretsmanager|keyring|awssm|gcpsm|akv|file)://|^arn:aws|"  # guardadas en un gestor de claves
    r"^[\w.\-]*[/\\][\w./\\\-]*\.(?:pem|key|crt|cer|p12|pfx|jks|json|ya?ml|txt|env|conf)$"  # la ruta de un archivo
)
# Valores que no abren nada: huellas, contraseñas ya cifradas, claves hechas para ser públicas y las de los manuales.
_HARMLESS = re.compile(
    r"(?i)^(?:sha\d{1,3}|md5)[:\-]|^(?:pbkdf2|argon2|bcrypt|scrypt)\w*\$|^(?:pk_(?:live|test)_|sb_publishable_|pk\.eyJ|phc_)|"
    r"^123e4567-e89b-|^550e8400-e29b-41d4-a716-446655440000$|"
    r"^6LeIxAcTAAAAA|"  # la de pruebas de reCAPTCHA
    r"^kadidd!ehopper$|^geheim\$parole$|"  # las de la documentación de Python
    r"^Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1|^C2y6yDjf5/R\+ob0N8A7Cgv30VRDJIWEHLM"  # las que traen los simuladores de Azure
)
# `"forgot_password": "Recuperar"` es el texto de un botón, y `password: varchar` el tipo de un campo.
# Palabras enteras y sin mayúsculas seguidas: EXCHANGE_PASSWORD o HELPDESK_PASSWORD sí son contraseñas.
_FORM_NAME = re.compile(
    r"(?:^|[_.\-]|(?<=[a-z])(?=[A-Z]))(?:[Ff]orgot|[Rr]eset|[Oo]lvid\w+?|[Rr]ecuperar|[Rr]establecer|[Cc]hange|[Cc]ambiar|[Ss]how|[Hh]ide|"
    r"[Mm]ostrar|[Oo]cultar|[Cc]onfirm(?:ar)?|[Rr]epeat|[Rr]epetir|[Hh]elp|[Aa]yuda)(?=[_.\-A-Z]|$)"
)
# `#/definitions/secret`, `color.primary.500` o `TK_IDENTIFIER_01`: nombres de otras cosas, aunque sean largos.
_IDENTIFIER = re.compile(r"#/|[a-z]+(?:\.(?:[a-z]+|\d{1,4})){2,}$|[A-Z]{2,}(?:_(?:[A-Z]+|\d{1,3}))+$")
_ONLY_LETTERS = re.compile(r"[^\W\d_]+")
_TYPE = re.compile(r"(?i)varchar|integer|boolean|nullable|hidden|masked|encrypted|sensitive")
# Textos traducidos: `locales/es/login.json`, `es-ES.json`...
TRANSLATION = re.compile(
    r"(?i)[\\/](?:locales?|lang|languages|i18n|l10n|translations?|traducciones)[\\/]|"
    r"[\\/]0x[0-9a-f]{4}\.ini$|"  # los textos de un instalador: 0x0409.ini es el inglés
    r"[\\/](?:es|en|fr|de|it|pt|ca|gl|eu|nl|pl|ru|ja|zh|ko|tr|ar|sv|da|fi|cs|hu|ro|uk)(?:[_\-][a-z]{2,4})?\.(?:json|ya?ml|php|[jt]s|po|properties)$"
)
COMPOSE = re.compile(r"(?i)[\\/](?:docker-)?compose[\w.\-]*\.ya?ml$")
# Las de los tutoriales: `secret`, `postgres`, `admin123`, `mysecretpassword`...
_TRIVIAL = re.compile(
    r"(?i)^(?:my|your|the|super|strong|some|new|old)?[_\-]?(?:secret|password|passwd|pass|pwd|admin|root|user|postgres|"
    r"mysql|mongo|redis|minio|test|testing|pruebas?|demo|dev|local|guest|foo|bar|hunter|scott|tiger|abc|qwerty|hello)?[_\-]?"
    r"(?:password|pass|pwd|key|token|secret|admin)?[_\-!@#]?(?:\d{0,3}|1234\d{0,5})[!@#]?$"
)
# `DB_PASSWORD=` vacía y, detrás, `SESSION_DRIVER=file`: lo que sigue es la variable siguiente, no la contraseña.
_NEXT_VARIABLE = re.compile(r"[A-Z]+(?:_[A-Z]+)+=")
# Dónde está escrito cambia lo que hace falta para creérselo.
CONFIG, CODE, PROSE = "config", "code", "prose"


def entropy(value: str) -> float:
    """Lo desordenado que está un texto. Las claves hechas al azar dan un número alto; las palabras, bajo."""
    n = len(value)
    return -sum(c / n * math.log2(c / n) for c in (value.count(ch) for ch in set(value))) if n else 0.0


def is_placeholder(value: str) -> bool:
    """¿Es un ejemplo o una referencia a otra variable, en vez de una clave de verdad?"""
    return bool(_PLACEHOLDER.search(value) or _REFERENCE.search(value) or _HARMLESS.search(value))


def is_filler(value: str) -> bool:
    """¿Está escrita a mano para rellenar? `ghp_1234567890...` o `abc123abc123abc123`: al azar no sale nunca."""
    run = 1
    for a, b in zip(value, value[1:]):
        run = run + 1 if ord(b) - ord(a) == 1 or a == "9" and b == "0" else 1
        if run == 8:
            return True
    m = re.search(r"(.{1,10}?)\1{3,}", value) if len(value) <= 100 else None  # las muy largas llevan rellenos propios
    return bool(m and len(m[0]) >= 16)


_BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def is_impossible(rule: str, value: str) -> bool:
    """Las claves de GitHub acaban en un número de control. Si no cuadra, GitHub nunca la ha creado."""
    if rule != "github" or not re.fullmatch(r"gh[pousr]_[A-Za-z0-9]{36}", value):
        return False
    number = 0
    for ch in value[-6:]:
        number = number * 62 + _BASE62.index(ch)
    return number != zlib.crc32(value[4:-6].encode())


def is_trivial(value: str) -> bool:
    """¿Es un valor que no protege nada, como «true» o «none»?"""
    return bool(_TRIVIAL.match(value))


def jwt_claims(token: str) -> dict:
    """Un JWT lleva en claro para qué sirve y cuándo caduca."""
    try:
        part = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        return claims if isinstance(claims, dict) else {}
    except (ValueError, IndexError):
        return {}


def harmless_jwt(claims: dict, path: str) -> bool:
    """Caducado, de un manual, la clave pública de Supabase (o las de su versión de pruebas) o la muestra de la librería Cesium."""
    exp = claims.get("exp")
    return (isinstance(exp, (int, float)) and exp < time.time()
            or claims.get("sub") == "1234567890" or claims.get("iss") == "supabase-demo"
            or claims.get("role") == "anon" and "supabase" in str(claims.get("iss"))
            or "cesium.com" in str(claims.get("iss")) and bool(re.search(r"(?i)[\\/]cesium[\\/]", path)))


_COMMON = {"the", "and", "for", "are", "was", "has", "not", "its", "from", "with", "your", "which", "word", "words", "que", "los",
           "las", "del", "una", "con", "por", "para"}


def is_seed(value: str) -> bool:
    """Las frases de una cartera tienen 12, 15, 18, 21 o 24 palabras sueltas, y ninguna es un artículo."""
    words = re.split(r"[ ,]+", value.lower())
    return len(words) in (12, 15, 18, 21, 24) and not _COMMON & set(words) and len(set(words)) > 8


def ssh_is_open(block: str) -> bool:
    """¿Está sin contraseña esta clave privada? El propio formato lo indica en la cabecera."""
    if "OPENSSH" in block[:40]:
        body = re.sub(r"\\[nr]|\s", "", block.split("-----")[2] if block.count("-----") > 1 else "")[:64]
        try:
            raw = base64.b64decode(body[:len(body) // 4 * 4])
        except ValueError:
            return False
        return raw.startswith(b"openssh-key-v1\0\0\0\0\x04none")
    return "ENCRYPTED" not in block[:200] and "PGP" not in block[:40]


def looks_random(value: str) -> bool:
    """¿Parece hecho por una máquina? Largo, sin espacios y con letras y números revueltos."""
    return (len(value) >= 16 and " " not in value and entropy(value) >= 3.2
            and bool(re.search(r"\d", value)) and bool(re.search(r"[A-Za-z]", value)))


def generic_is_real(name: str, value: str, quoted: bool, style: str, test: bool = False) -> bool:
    """Filtro contra falsos positivos: `password = getPassword()` no es una contraseña."""
    if _BORING_NAME.search(name) or is_placeholder(value):
        return False
    if not quoted and (style == CODE or _NEXT_VARIABLE.match(value)):
        return False
    if any(m[0] not in ("pwd", "PWD", "Pwd") for m in re.finditer(r"(?i)pwd", name)):
        return False  # tres letras de un texto cifrado, como «81PWdBnD»
    if (test or style == PROSE) and is_trivial(value):
        return False
    if re.search(r"(?i)password[_\-]?key$", name) and not re.search(r"\d", value):
        return False  # el nombre de la casilla donde está, no la contraseña
    if _TYPE.fullmatch(value) or _FORM_NAME.search(name) and _ONLY_LETTERS.fullmatch(value):
        return False
    if _PASSWORD_NAME.search(name):
        if " " in value and not re.search(r"\d", value):
            return False  # una frase o la traducción de un formulario
        if style == CONFIG:
            return True
        if style == PROSE and not (value[0].isalnum() and re.search(r"[0-9]", value) and not re.search(r"[\\|`*]", value)):
            return False
        return " " not in value and bool(re.search(r"[^A-Za-z_.\-]", value))
    return looks_random(value) and not is_filler(value) and not _IDENTIFIER.match(value)


REASONS = {
    "generic": "Un nombre que suena a contraseña o clave va seguido de un valor que parece real.",
    "card": "Tiene la longitud, el comienzo y el número de control de una tarjeta, y está escrito como tal o junto a palabras que hablan de ella.",
    "iban": "Tiene la longitud que usa ese país y sus números de control cuadran.",
    "account": "Junto a un correo, o unas líneas más abajo, hay un texto con la forma de una contraseña.",
    "google_web": "Es una clave de Google dentro de la configuración de Firebase. Esas van a la vista en las webs y las aplicaciones: "
                  "comprueba en Google Cloud que solo sirva para lo que usas.",
    "private_key": "Tiene la cabecera y el contenido de una clave privada.",
    "ssh_open": "La cabecera de la clave indica que no está cifrada.",
    "url_password": "Hay una dirección con la forma usuario:contraseña@servidor.",
    "history_password": "Un comando lleva la contraseña o el token escritos al lado.",
    "jwt": "Hay un token de sesión (JWT) que no consta como caducado.",
    "supabase_admin": "Es la clave maestra de Supabase (service_role): lee y cambia toda la base de datos sin permisos.",
    "wifi": "Es una red wifi exportada con la contraseña a la vista.",
    "nuget": "NuGet guarda aquí una contraseña sin cifrar.",
    "seed": "Hay una lista de palabras con la forma de una frase de recuperación.",
    "recovery_codes": "El nombre del archivo habla de códigos de recuperación.",
    "bad_package": "Su nombre y su versión coinciden con una denuncia de la lista pública OSV.",
    "bad_extension": "Su nombre coincide con el de una extensión retirada por peligrosa.",
    "wallet_file": "El nombre es el que usan los archivos de una cartera.",
    "docker": "El archivo de Docker guarda el acceso a un registro de imágenes.",
    "certificate": "La extensión del archivo es la de un certificado con clave privada.",
    "password_file": "El nombre del archivo habla de contraseñas.",
    "dump": "Es una copia de base de datos en Descargas o en el Escritorio.",
    "password_export": "Las columnas o el nombre son los de una exportación de contraseñas.",
    "har": "Es una grabación de tráfico web que incluye cookies o permisos de acceso.",
    "cookies": "Tiene el formato de las cookies exportadas de un navegador.",
    "storage_state": "Guarda cookies de sesión para automatizar un navegador.",
    "rdp": "Es un acceso a Escritorio remoto con la contraseña guardada.",
    "browser_profile": "La carpeta tiene la estructura de un navegador y contiene cookies.",
}


def reason(rule: str) -> str:
    """Por qué se avisa, para enseñarlo junto al aviso."""
    return REASONS.get(rule, "El texto tiene el formato exacto de las claves de este servicio.")
