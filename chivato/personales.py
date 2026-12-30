"""Datos de una persona que no son claves de un programa: tarjetas, cuentas de banco y correos con su contraseña cerca.

Ninguno lleva un comienzo fijo que los delate, como sí lo llevan las claves de GitHub. Por eso se exigen varias señales a la vez.
"""

import re

from .rules import is_filler, is_placeholder

# --- tarjetas ------------------------------------------------------------------
# Visa, Mastercard y Discover (4-4-4-4) y American Express (4-6-5), seguidas o separadas siempre igual.
# Empieza por los números y mira hacia atrás después: al revés tarda ocho veces más.
# Delante no puede haber otro grupo de números ni el principio de un IBAN: sería un trozo de algo más largo.
_CARD = re.compile(
    r"[2-6]\d{3}(?<![\w.\-+]\d{4})(?<!\d{4} \d{4})(?<![A-Z]{2}\d\d \d{4})"
    r"(?:(?<=3[47]\d\d)([ -]?)\d{6}\1\d{5}|(?<=4\d{3}|5[1-5]\d\d|2[2-7]\d\d|6011|65\d\d)([ -]?)\d{4}\2\d{4}\2\d{4})(?![\w\-]|\.\d)")
_CARD_WORDS = ("card", "tarjeta", "visa", "amex", "american express", "cvv", "cvc")  # si no sale ninguna, no se busca más
_CARD_NAME = re.compile(r"(?i)tarjetas?(?![a-z])|\bvisa\b|mastercard|\bamex\b|american express|credit[ _\-]?card|card[ _\-]?(?:num|no\b)|\bcv[vc]2?\b")
_CODE = re.compile(r"(?i)(?<![a-z])(?:cv[vc]2?|c[oó]digo de seguridad|security code|pin)[\"']?[ \t]{0,4}[:= ][ \t]{0,4}[\"']?\d{3,4}(?!\d)")
# Las que publican los bancos y las pasarelas de pago para hacer pruebas. No son de nadie.
_TEST_CARDS = {
    "4012888888881881", "4532015112830366", "4539578763621486", "4556737586899855", "4916338506082832", "4539148803436467", "5105105105105100",
    "5200828282828210", "5425233430109903", "2223003122003222", "2222405343248877", "6011000990139424", "6011111111111117", "4917610000000000",
    "378282246310005", "371449635398431", "378734493671000", "374245455400126", "4263982640269299", "5425230000004415", "4242424242424242"}


def _adds_up(number: str) -> bool:
    """El último número de una tarjeta sale de los demás (fórmula de Luhn). Uno al azar solo cuadra una de cada diez veces."""
    return sum(int(d) if i % 2 else sum(divmod(2 * int(d), 10)) for i, d in enumerate(number, len(number) % 2)) % 10 == 0


def cards(text: str, low: str, notes: bool, header: str = ""):
    """Da (inicio, fin, ¿va con su código de seguridad?) de cada tarjeta.

    Un número suelto puede ser un pedido o un identificador: solo cuenta si cerca se habla de tarjetas. En un documento (`notes`)
    basta con que esté escrito en grupos de cuatro. `header` es la primera línea de una tabla.
    """
    if not notes and not any(word in low for word in _CARD_WORDS):
        return
    named = bool(_CARD_NAME.search(header))
    for m in _CARD.finditer(text):
        number = re.sub(r"\D", "", m[0])
        if number in _TEST_CARDS or number.startswith("40000") or len(set(number)) < 5 or is_filler(number) or not _adds_up(number):
            continue
        around = text[max(0, m.start() - 80):m.start()] + " " + text[m.end():m.end() + 100]
        if named or notes and len(m[0]) > len(number) or _CARD_NAME.search(around):
            yield *m.span(), bool(_CODE.search(around))


# --- cuentas de banco ----------------------------------------------------------
_IBAN = re.compile(r"[A-Z]{2}\d\d(?<![A-Za-z0-9]....)[ \-]?[A-Z0-9]{4}(?=[ \-]?[A-Z0-9])")
_IBAN_SIZE = {"ES": 24, "PT": 25, "FR": 27, "IT": 27, "DE": 22, "GB": 22, "IE": 22, "NL": 18, "BE": 16, "LU": 20, "AT": 20, "CH": 21, "AD": 24,
              "PL": 28, "RO": 24, "SE": 24, "DK": 18, "NO": 15, "FI": 18, "GR": 27, "LT": 20}  # LT: la de muchas cuentas de Revolut
_MANUAL_IBANS = {"ES9121000418450200051332", "ES7921000813610123456789", "DE89370400440532013000", "GB82WEST12345698765432", "GB29NWBK60161331926819",
                 "FR1420041010050500013M02606", "NL91ABNA0417164300", "BE68539007547034", "IT60X0542811101000000123456", "PT50000201231234567890154"}


def ibans(text: str, low: str, notes: bool):
    """Da (inicio, fin) de cada número de cuenta. Los dos números del principio salen de los demás: al azar cuadra uno de cada 97."""
    if not notes and "iban" not in low and "cuenta" not in low:
        return
    for m in _IBAN.finditer(text):
        size, end, number = _IBAN_SIZE.get(m[0][:2], 0), m.start(), ""
        while len(number) < size and end < len(text):
            ch = text[end]
            if ch.isascii() and ch.isalnum():
                number += ch
            elif ch not in " -" or text[end - 1] in " -":
                break
            end += 1
        if not size or len(number) < size or text[end:end + 1].isalnum() or number in _MANUAL_IBANS or len(set(number[4:])) < 4:
            continue
        if number.isupper() and int("".join(str(int(ch, 36)) for ch in number[4:] + number[:4])) % 97 == 1:
            yield m.start(), end


# --- correo y contraseña --------------------------------------------------------
_LABEL = r"(?:contrase(?:ñ|n)a|contra|clave|password|passwd|pass|pwd|pw)(?![^\W\d_])"  # la palabra entera: «contratos» no es «contra»
# Se busca desde la arroba, que es rara, y no desde la primera letra del correo, que puede ser cualquiera.
_ACCOUNT = re.compile(
    r"@(?P<host>(?:[\w\-]{1,63}\.){1,4}[a-zA-Z]{2,24})(?![\w.\-]*\w)[\"']?(?:"
    r"(?P<tight>:|[ \t]{0,4}[|;\t][ \t]{0,4})(?=[^\s:])|"  # ana@ejemplo.com:Clave1
    r"(?P<named>[ \t]{0,4}[,;|/\-]?\s{0,4}(?i:" + _LABEL + r")[ \t]{0,4}[:=]?[ \t]{0,4})(?=\S)|"  # ana@ejemplo.com / pass Clave1
    r"(?P<below>[ \t]{0,4}:[ \t]{0,4})(?=\S))"  # ana@ejemplo.com: Clave1
    r"(?P<value>[^\s\"'<>]{6,64})")
_EMAIL = re.compile(r"@(?P<host>(?:[\w\-]{1,63}\.){1,4}[a-zA-Z]{2,24})(?![\w.\-]*\w)")
_LINE = re.compile(r"(?i)(?:[\W_]{0,4}(?P<label>" + _LABEL + r")[ \t]{0,4}(?P<sign>[:=]?)[ \t]{0,4})?(?P<value>[^\s\"'<>]{6,64})")
NEAR = 3  # líneas escritas, sin contar las vacías, entre el correo y su contraseña
_LOCAL = re.compile(r"[\w.+\-]{1,64}\Z")
_FAKE_HOST = re.compile(r"(?i)^(?:[\w\-]+\.)*(?:example|ejemplo|test|domain|dominio|email|localhost)\.\w+$|\.(?:test|example|invalid|local)$")
_NOT_PASSWORD = re.compile(
    r"(?i)[/\\~]|^v?\d+(?:\.\d+)+|^[0-9a-f\-]{32,}$|^\d+(?:[.,:\-]\d+)*$|@[\w\-]+\.[a-z]|^\+?\d[\d().\-]{6,}$|"  # rutas, huellas, fechas, teléfonos y correos
    r"\.(?:git|com|es|net|org|io|txt|json|csv|zip|pdf|log|html?|js|py|sh|sql)$|[=(){}\[\]]")


def _strong(value: str) -> bool:
    """Mayúsculas, minúsculas y números juntos: un nombre o un número de pedido no suele ser así."""
    return all(re.search(kind, value) for kind in ("[a-z]", "[A-Z]", "[0-9]"))


def _bad(value: str) -> bool:
    """¿Es algo que seguro que no es una contraseña?"""
    return len(value) < 6 or is_placeholder(value) or is_filler(value) or bool(_NOT_PASSWORD.search(value))


def _whose(text: str, m: re.Match) -> bool:
    """¿Es un correo de verdad, y no uno de ejemplo o la dirección de un servidor?"""
    name = _LOCAL.search(text, max(0, m.start() - 64), m.start())
    return bool(name) and name[0] != "git" and not _FAKE_HOST.search(m["host"])


def _below(text: str, loose: bool):
    """Notas sueltas: el correo en una línea y la contraseña, sola en la suya, un poco más abajo."""
    for m in _EMAIL.finditer(text):
        at = text.find("\n", m.end(), m.end() + 200) + 1
        if not at or not _whose(text, m):
            continue
        seen = 0
        while seen < NEAR and 0 < at < len(text):
            end = text.find("\n", at, at + 200)
            line = text[at:end if end >= 0 else at + 200]
            if line.strip():
                seen += 1
                if _EMAIL.search(line):
                    break  # empieza otra cuenta
                hit = _LINE.fullmatch(line.strip())
                value = hit["value"] if hit else ""
                mixed = re.search(r"\d", value) and re.search(r"[a-zA-Z]", value)
                if value and not _bad(value) and (hit["sign"] or hit["label"] and mixed or _strong(value) and (seen == 1 or len(value) >= 8) or loose and seen == 1 and mixed):
                    start = at + line.index(value, line.index(hit[0]) + hit.start("value"))
                    yield start, start + len(value)
                    break
                if not loose:
                    break  # en una hoja de cálculo cada casilla es una línea: más abajo ya es de otra cosa
            at = end + 1 if end >= 0 else 0


def accounts(text: str, notes: bool, loose: bool = False):
    """Da (inicio, fin) de cada contraseña escrita junto a su correo. Cuanto menos claro está el sitio, más se le exige.

    `notes` es un documento y `loose`, además, uno de los que se usan para apuntar cosas: ahí se mira también unas líneas más abajo.
    """
    if "@" not in text:
        return
    if notes:
        yield from _below(text, loose)
    for m in _ACCOUNT.finditer(text):
        value = m["value"].rstrip(".,;)")
        if _bad(value) or not _whose(text, m):
            continue
        rest = text[m.end():m.end() + 40].split("\n")[0]
        if m["named"]:
            good = bool(re.search(r"[^a-zA-Z_.\-:]", value))
        elif m["tight"] == ":":
            good = bool(re.search(r"\d", value) and re.search(r"[a-zA-Z]", value))
        elif m["tight"]:
            good = _strong(value) and not re.search(r"[|;,]", value) and not rest.strip()  # más columnas: es una tabla de otra cosa
        else:  # con un espacio detrás de los dos puntos podría ser una frase
            good = notes and _strong(value) and not rest.strip()
        if good:
            yield m.start("value"), m.start("value") + len(value)
