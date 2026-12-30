"""Casos inventados para medir los filtros: claves que tienen que salir y textos que no son una clave.

Las claves se fabrican al azar, siempre las mismas, y sus comienzos van partidos para que ni Chivato ni GitHub las confundan
con una de verdad. Al tocar un filtro conviene añadir aquí el caso que lo motivó, en los dos sentidos.

Para ver el resultado:  python -m tests.casos
"""

import base64
import json
import random
import string
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from chivato.rules import EN_SU_SITIO, REVISAR, URGENTE
from chivato.scanner import _apply_location, scan_text

BASE62 = string.digits + string.ascii_uppercase + string.ascii_lowercase
HEX = "0123456789abcdef"
_azar = random.Random(2026)
CASA = "C:\\Users\\Ana\\"
WEB = CASA + "web\\"


def azar(n: int, letras: str = BASE62) -> str:
    """Un texto al azar que lleva letras y números."""
    while True:
        s = "".join(_azar.choice(letras) for _ in range(n))
        if any(c.isdigit() for c in s) and any(c.isalpha() for c in s):
            return s


def github(cuerpo: str = "", tipo: str = "p") -> str:
    """Una clave con la forma de las de GitHub y su número de control bien calculado."""
    cuerpo = cuerpo or azar(30)
    n, control = zlib.crc32(cuerpo.encode()), ""
    while n:
        n, resto = divmod(n, 62)
        control = BASE62[resto] + control
    return "gh" + tipo + "_" + cuerpo + control.rjust(6, "0")


def jwt(**datos) -> str:
    """Un token de sesión con esos datos dentro."""
    parte = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return ".".join((parte({"alg": "HS256", "typ": "JWT"}), parte(datos), azar(43)))


def tarjeta(comienzo: str, largo: int = 16) -> str:
    """Un número con la forma de los de las tarjetas y su número de control bien calculado."""
    cuerpo = comienzo + azar(largo, string.digits + "a").replace("a", "7")[:largo - 1 - len(comienzo)]
    suma = sum(sum(divmod(2 * int(d), 10)) if i % 2 == 0 else int(d) for i, d in enumerate(reversed(cuerpo)))
    return cuerpo + str(-suma % 10)


def grupos(numero: str) -> str:
    """El número como sale en la tarjeta, de cuatro en cuatro."""
    return " ".join(numero[i:i + 4] for i in range(0, 16, 4))


def iban(pais: str, resto: str) -> str:
    """Un número de cuenta inventado, con sus dos números de control bien calculados."""
    control = 98 - int("".join(str(int(c, 36)) for c in resto + pais + "00")) % 97
    return f"{pais}{control:02}{resto}"


CUENTA = iban("ES", "2100" + azar(40, string.digits + "a").replace("a", "")[:16])
CLAVE = "Tr3bol" + "-Verde!92"
PEM = "-----BEGIN RSA " + "PRIVATE KEY-----\n" + azar(64) + "\n" + azar(64) + "\n-----END RSA " + "PRIVATE KEY-----\n"
UUID = "7c9e6679-7425-40de-944b-e07fc1f90ae7"

COPIA = CASA + ".claude\\file-history\\0a1b\\2c3d@v2"  # Claude guarda aquí los archivos que cambia, sin su nombre
PRUEBA = "    def test_entrar(self):\n        pass\n"

# (qué es, archivo, texto, gravedad mínima)
REALES = [
    ("copia de un ajuste que guarda Claude", COPIA, 'db_pass' + 'word = "Gato-Pardo-3391"', REVISAR),
    ("copia de un programa con una sola prueba", COPIA, PRUEBA + 'db_pass' + 'word = "Gato-Pardo-3391"', REVISAR),
    ("clave de GitHub en la copia de una prueba", COPIA, PRUEBA + PRUEBA + 'token = "' + github() + '"', URGENTE),
    ("contraseña de verdad en un Docker", WEB + "docker-compose.yml", "POSTGRES_PASS" + "WORD: prueba-Kx83mQ", REVISAR),
    ("«prueba» en un ajuste que no es de Docker", WEB + "a.env", "DB_PASS" + "WORD=prueba", REVISAR),
    ("contraseña con un igual dentro", WEB + "a.env", "DB_PASS" + "WORD=Kx83=mQ_7z", REVISAR),
    ("contraseña que empieza por «tu»", WEB + "a.env", "DB_PASS" + "WORD=tu-Gato-3391", REVISAR),
    ("GitHub en el código", WEB + "a.py", f'T = "{github()}"', URGENTE),
    ("GitHub en una nota", CASA + "nota.txt", github(tipo="o"), URGENTE),
    ("GitHub pegada a otro texto", CASA + "nota.txt", github() + "abc", URGENTE),
    ("GitHub en una prueba", WEB + "tests\\test_a.py", f'T = "{github()}"', URGENTE),
    ("Amazon", WEB + "config.yml", "id: AK" + "IA" + "Q7ZT4MWX2LPV5SBN", URGENTE),
    ("clave secreta de Amazon", WEB + "config.ini", "aws_secret_access_key = " + azar(40), REVISAR),
    ("Google", WEB + "mapas.js", 'const k = "AI' + "za" + azar(35) + '"', URGENTE),
    ("OpenAI", WEB + ".env", "OPENAI_API_KEY=sk-" + "proj-" + azar(48), URGENTE),
    ("Anthropic", WEB + "a.ts", 'key: "sk-' + "ant-api03-" + azar(90) + '"', URGENTE),
    ("Slack", WEB + "a.rb", "'xo" + "xb-" + azar(40) + "'", URGENTE),
    ("Stripe de verdad", WEB + "pago.php", "'sk_" + "live_" + azar(24) + "'", URGENTE),
    ("npm", CASA + "nota.txt", "np" + "m_" + azar(36), URGENTE),
    ("clave privada", WEB + "server.txt", PEM, URGENTE),
    ("clave privada en una prueba", WEB + "tests\\server.pem", PEM, REVISAR),
    ("almacén de Azure", WEB + "a.config", "Account" + "Key=" + azar(86) + "==", URGENTE),
    ("llave maestra de Supabase", WEB + "a.ts", 'k = "' + jwt(iss="supabase", role="service_role", exp=9999999999) + '"', URGENTE),
    ("token de sesión", CASA + "nota.txt", jwt(sub="ana", exp=9999999999), REVISAR),
    ("contraseña en .env", WEB + ".env", "DB_PASSWORD=" + CLAVE, REVISAR),
    ("contraseña solo con letras en .env", WEB + ".env", "DB_PASSWORD=trebolverde", REVISAR),
    ("contraseña fácil en .env", WEB + ".env", "ADMIN_PASSWORD=admin2024", REVISAR),
    ("contraseña de números", WEB + "app.ini", "password = 48151623", REVISAR),
    ("contraseña en una nota", CASA + "nota.txt", "contraseña: " + CLAVE, REVISAR),
    ("contraseña en el código", WEB + "a.py", f'password = "{CLAVE}"', REVISAR),
    ("contraseña en Docker", WEB + "docker-compose.yml", "      POSTGRES_PASSWORD: " + CLAVE, REVISAR),
    ("contraseña en Terraform", WEB + "main.tf", f'  password = "{CLAVE}"', REVISAR),
    ("contraseña en Kubernetes", WEB + "secret.yaml", "  password: " + CLAVE, REVISAR),
    ("contraseña en una conversación", CASA + ".claude\\projects\\x\\a.jsonl", '{"text":"password: ' + CLAVE + '"}', REVISAR),
    ("contraseña en un ajuste en español", WEB + "es.json", '{"smtp_password": "' + azar(20) + '"}', REVISAR),
    ("secreto en JSON", WEB + "a.json", f'{{"client_secret": "{azar(36)}"}}', REVISAR),
    ("secreto en hexadecimal", WEB + ".env", "APP_SECRET=" + azar(64, HEX), REVISAR),
    ("clave de un servicio sin prefijo", WEB + "a.yml", "api_key: " + azar(32, HEX), REVISAR),
    ("clave con forma de identificador", WEB + "a.yml", "api_key: " + UUID, REVISAR),
    ("dirección con contraseña", WEB + ".env", f"DATABASE_URL=postgres://ana:{CLAVE}@db.empresa.com/x", URGENTE),
    ("dirección local con contraseña propia", WEB + ".env", f"DATABASE_URL=postgres://ana:{CLAVE}@localhost/x", REVISAR),
    ("orden con contraseña", CASA + ".bash_history", "tool --password " + CLAVE, URGENTE),
    ("cabecera con token", CASA + ".bash_history", 'curl -H "Authorization: Bearer ' + azar(40) + '"', URGENTE),
    ("configuración de Codex", CASA + ".codex\\config.toml", f'GITHUB_TOKEN = "{github()}"', EN_SU_SITIO),
    ("frase de una cartera", CASA + "nota.txt", "seed phrase: " + " ".join(
        "river stone cloud tiger lemon chair ocean bread candle forest window silver".split()), URGENTE),
    # Las siguientes se parecen a algo inofensivo y no lo son.
    ("nombre que contiene «change»", WEB + ".env", "EXCHANGE_PASSWORD=trebolverde", REVISAR),
    ("nombre que contiene «help»", WEB + ".env", "HELPDESK_PASSWORD=trebolverde", REVISAR),
    ("nombre que contiene «show»", WEB + "a.ini", "showroom_password = trebolverde", REVISAR),
    ("nombre que contiene «digest»", WEB + "a.ini", "digest_password = " + CLAVE, REVISAR),
    ("contraseña nueva de verdad", WEB + "a.yml", "reset_password: " + CLAVE, REVISAR),
    ("ajustes en la carpeta de idiomas", WEB + "lang\\config.php", f"'db_password' => '{CLAVE}'", REVISAR),
    ("clave en la carpeta de idiomas", WEB + "i18n\\crowdin.yml", "api_token: " + azar(40, HEX), REVISAR),
    ("contraseña con barra", WEB + ".env", "DB_PASSWORD=ab/Tr3bol92", REVISAR),
    ("contraseña con letras en Docker", WEB + "docker-compose.yml", "  MYSQL_PASSWORD: trebolverde", REVISAR),
    ("contraseña que empieza por «data.»", WEB + ".env", "DB_PASSWORD=data.Tr3bol92", REVISAR),
    ("contraseña que empieza por «secret:»", WEB + ".env", "APP_PASSWORD=secret:Tr3bol92", REVISAR),
    ("contraseña que empieza por 12345678", WEB + ".env", "DB_PASSWORD=12345678Ab", REVISAR),
    ("dirección en un archivo de idioma", WEB + "it.yml", f"db: mysql://ana:{CLAVE}@db.empresa.com/x", URGENTE),
    ("servidor que se llama test", WEB + "a.py", f"'postgres://ana:{CLAVE}@test.empresa.com/x'", URGENTE),
    ("dirección de un proyecto en tu PC", WEB + ".env", f"U=postgres://ana:{CLAVE}@db.miweb.test/x", REVISAR),
    ("dirección que empieza como la de un manual", WEB + ".env", f"U=postgres://ana:{CLAVE}@example.com.mx/x", URGENTE),
    ("OpenAI junto a Firebase", WEB + "fb.js", "authDomain:'x' sk-" + "proj-" + azar(48), URGENTE),
    ("Google dentro de Firebase", WEB + "fb.js", "authDomain:'x' AI" + "za" + azar(35), REVISAR),
    ("contraseña en una carpeta que acaba en «_files»", WEB + "static_files\\config.js", f'password = "{CLAVE}"', REVISAR),
    ("GitHub en una web guardada", CASA + "Mi panel_files\\a.js", f'T = "{github()}"', URGENTE),
    ("Google en tu propia web", WEB + "public\\mapa.html", 'k="AI' + "za" + azar(35) + '"', URGENTE),
    ("clave privada en tus pruebas", WEB + "lib\\test\\server.pem", PEM, REVISAR),
    ("contraseña con nombre «Pwd»", WEB + "a.ini", "DbPwd = " + CLAVE, REVISAR),
    ("tarjeta con su código", CASA + "nota.txt", "visa " + grupos(tarjeta("45")) + " 12/29 cvv 123", URGENTE),
    ("tarjeta suelta en una nota", CASA + "nota.txt", grupos(tarjeta("52")), REVISAR),
    ("tarjeta en un JSON", WEB + "pago.json", '{"card_number":"' + tarjeta("45") + '"}', REVISAR),
    ("tarjeta en una tabla", CASA + "gastos.csv", "nombre,tarjeta\n" + "Ana,1\n" * 60 + "Ana," + tarjeta("45"), REVISAR),
    ("American Express", CASA + "nota.txt", "amex " + tarjeta("37", 15), REVISAR),
    ("tarjeta en una conversación", CASA + ".claude\\projects\\x\\a.jsonl", '{"text":"mi tarjeta es ' + grupos(tarjeta("45")) + '"}', REVISAR),
    ("tarjeta en un Word", CASA + "viaje.docx\\word\\document.xml", grupos(tarjeta("52")), REVISAR),
    ("correo:contraseña", CASA + "nota.txt", "ana@" + "correo.es:" + CLAVE, REVISAR),
    ("correo y contraseña debajo", CASA + "nota.txt", "Netflix\nana@" + "correo.es\n" + CLAVE + "\n", REVISAR),
    ("correo y «pass»", CASA + "nota.txt", "ana@" + "correo.es pass trebol92", REVISAR),
    ("correo y «contra» debajo", CASA + "nota.txt", "correo: ana@" + "correo.es\r\ncontra: trebol92", REVISAR),
    ("correo y contraseña en un Excel", CASA + "a.xlsx\\xl\\sharedStrings.xml", "ana@" + "correo.es\nTr3bol92", REVISAR),
    ("tarjeta con el código dos líneas más abajo", CASA + "nota.txt", "visa\n" + grupos(tarjeta("45")) + "\n12/29\nCVV: 123", URGENTE),
    ("cuenta de banco", CASA + "nota.txt", "mi cuenta " + CUENTA, REVISAR),
    ("cuenta de banco en grupos", CASA + "nota.txt", " ".join(CUENTA[i:i + 4] for i in range(0, 24, 4)) + " Ana", REVISAR),
    ("cuenta de banco en un JSON", WEB + "a.json", '{"iban":"' + CUENTA + '"}', REVISAR),
    ("cuenta de otro país", CASA + "nota.txt", iban("DE", "50010517" + "5407324931"), REVISAR),
    ("nota suelta con un hueco en medio", CASA + "nota.txt", "Netflix\nana@" + "correo.es\n\n\nTrebol92\n", REVISAR),
    ("nota suelta con otra línea en medio", CASA + "nota.txt", "ana@" + "correo.es\nplan familiar\nTrebol92", REVISAR),
    ("nota suelta sin mayúsculas", CASA + "nota.txt", "ana@" + "correo.es\ntrebol92", REVISAR),
    ("nota suelta con «contra» y solo letras", CASA + "nota.txt", "ana@" + "correo.es\nplan familiar\ncontra: trebolverde", REVISAR),
    ("varias cuentas en una nota", CASA + "nota.txt", "ana@" + "correo.es\n600123456\neva@" + "correo.es\nTrebol92", REVISAR),
    ("GitHub de una aplicación", WEB + "a.txt", github(tipo="s"), URGENTE),
]

# (qué es, archivo, texto)
FALSOS = [
    ("copia de una prueba que guarda Claude", COPIA, PRUEBA + 'db_pass' + 'word = "Gato-Pardo-3391"\n' + PRUEBA),
    ("copia de una prueba de JavaScript", COPIA, "it('entra', () => {\n  const pass" + "word = 'Gato-Pardo-3391'\n})\ntest('sale', () => {})"),
    ("base de datos de prueba en este PC", WEB + "docker-compose.yml", "environment: { POSTGRES_PASS" + "WORD: prueba }"),
    ("contraseña de la documentación de Python", "C:\\programa\\Lib\\urllib\\request.py", "user='klem',\npasswd='geheim$" + "parole')"),
    ("relleno en español", WEB + "a.env", "DB_PASS" + "WORD=tu-secreto-local"),
    ("contraseña vacía y la variable siguiente", WEB + "a.jsonl", "DB_PASS" + "WORD= SESSION_DRIVER=database2"),
    ("GitHub de relleno", WEB + "a.md", "gh" + "p_" + "1234567890" * 3 + "123456"),
    ("GitHub inventada", WEB + "tests\\test_a.py", 'T = "gh' + "p_" + "a8Kq2ZrT7mWx4LpV9sBn3YcD6fHj1GtE5uQo" + '"'),
    ("GitHub con el abecedario", WEB + "a.md", "gh" + "p_" + "abcdefghijklmnopqrstuvwxyz0123456789"),
    ("OpenAI de relleno", WEB + "a.md", "sk-" + "proj-" + "abcdefghijklmnopqrstuvwxyz1234567890"),
    ("Slack de relleno", WEB + "a.md", "xo" + "xb-" + "123456789012-1234567890123-" + "abcdefghijklmnopqrstuvwx"),
    ("Stripe repetida", WEB + "a.md", "sk_" + "live_" + "abc123" * 5),
    ("Amazon de la documentación", WEB + "README.md", "AK" + "IA" + "IOSFODNN7EXAMPLE"),
    ("almacén de pruebas de Azure", WEB + "a.json", "Account" + "Key=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq"
     "/K1SZFPTOtr/KBHBeksoGMGw=="),
    ("token de ejemplo de jwt.io", WEB + "a.md", jwt(sub="1234567890", name="John Doe", iat=1516239022)),
    ("Supabase en tu PC", WEB + "a.ts", 'k = "' + jwt(iss="supabase-demo", role="service_role", exp=9999999999) + '"'),
    ("clave pública de Supabase", WEB + "a.ts", 'k = "' + jwt(iss="supabase", role="anon", exp=9999999999) + '"'),
    ("token caducado", CASA + "a.log", jwt(sub="ana", exp=1000)),
    ("traducción de un formulario", WEB + "es.json", '{"password":"Contraseña","forgot_password":"Recuperar"}'),
    ("traducción en otra carpeta", WEB + "locales\\es\\login.json", '{"passwordHelp":"Mínimo 8","resetPassword":"Restablecer"}'),
    ("traducción al inglés", WEB + "i18n\\en.yml", "change_password: Change\nshow_password: Reveal"),
    ("etiqueta de un formulario", WEB + "form.json", '{"confirmPassword": "Confirmar"}'),
    ("tipo de un campo", WEB + "a.json", '{"password": "varchar"}'),
    ("esquema de una API", WEB + "openapi.yml", "password: string\ntoken: string"),
    ("frase de ayuda", WEB + "a.py", 'password = "La contraseña no es válida"'),
    ("variable de Terraform", WEB + "main.tf", "  password = var.db_password"),
    ("recurso de Terraform", WEB + "main.tf", "  password = random_password.db.result"),
    ("local de Terraform", WEB + "main.tf", "  token = local.api_token_v2_prod"),
    ("referencia de CloudFormation", WEB + "a.yml", "MasterUserPassword: !Ref DBPassword"),
    ("referencia de Ansible", WEB + "a.yml", "db_password: !vault |"),
    ("referencia de 1Password", WEB + ".env", "DB_PASSWORD=op://casa/postgres/password"),
    ("referencia de Amazon", WEB + "a.yml", "password: arn:aws:secretsmanager:eu-west-1:123456789012:secret:db-a1b2c3"),
    ("secreto de GitHub Actions", WEB + "ci.yml", "token: ${{ secrets.GITHUB_TOKEN }}"),
    ("nombre de un secreto de Kubernetes", WEB + "a.yml", "secretName: mi-web-certificado-2026"),
    ("clave de un secreto de Kubernetes", WEB + "a.yml", "tokenSecretRef: credenciales-pago-2026"),
    ("identificador de un token", WEB + "a.json", f'{{"tokenId": "{UUID}"}}'),
    ("identificador de documentación", WEB + "a.yml", "api_key: 123e4567-e89b-12d3-a456-426614174000"),
    ("identificador vacío", WEB + "a.yml", "api_key: 00000000-0000-0000-0000-000000000000"),
    ("huella de un archivo", WEB + "a.json", f'{{"token_sha256": "{azar(64, HEX)}"}}'),
    ("huella con otro nombre", WEB + "a.json", f'{{"secret_checksum": "{azar(64, HEX)}"}}'),
    ("huella con prefijo", WEB + "a.yml", "secret: sha256:" + azar(64, HEX)),
    ("contraseña cifrada", WEB + "a.yml", "password: $2b$12$" + azar(53)),
    ("contraseña cifrada sin dólares", WEB + "a.ini", "password = pbkdf2_sha256$600000$" + azar(22) + "$" + azar(43)),
    ("Docker en tu PC", WEB + "docker-compose.yml", "      POSTGRES_PASSWORD: postgres"),
    ("Docker en tu PC, raíz", WEB + "docker-compose.dev.yaml", "      - MYSQL_ROOT_PASSWORD=secret"),
    ("almacén de Docker", WEB + "compose.yml", "      MINIO_ROOT_PASSWORD: minioadmin"),
    ("base de datos local", WEB + ".env", "DATABASE_URL=postgres://postgres:postgres@localhost:5432/a"),
    ("dirección de documentación", WEB + "a.py", 'u = "https://user:pass@example.com/x"'),
    ("archivo de ejemplo", WEB + ".env.example", "API_KEY=" + azar(32)),
    ("clave pública de Stripe", WEB + "a.json", '{"stripe_api_key": "pk_' + "live_" + azar(24) + '"}'),
    ("clave pública de Supabase nueva", WEB + "a.yml", "supabase_key: x\nsupabase_api_key: sb_publishable_" + azar(30)),
    ("clave pública en el navegador", WEB + ".env", "NEXT_PUBLIC_API_KEY=" + azar(32)),
    ("variable de entorno", WEB + "a.js", "const token = process.env.API_TOKEN"),
    ("llamada a una función", WEB + "a.py", "password = get_password()"),
    ("nombre de una clase", WEB + "a.php", "'auth.password' => 'Illuminate\\\\Auth\\\\Passwords'"),
    ("ruta a un archivo", WEB + "a.ini", "private_key = keys/servidor2026.pem"),
    ("límite de palabras", WEB + "a.json", '{"max_tokens": 4096000}'),
    ("orden sin contraseña", CASA + ".bash_history", "ssh -p 2222 ana@web.es"),
    ("validación de un formulario", WEB + "src\\lang\\en.ts", 'password: "Password must have 8 characters",'),
    ("regla de un corrector", WEB + ".eslintrc.json", '{"no-secrets/token": "error"}'),
    ("casilla de un secreto de Helm", WEB + "values.yaml", 'existingSecretPasswordKey: "postgres-password"'),
    ("otra casilla de Helm", WEB + "values.yaml", "passwordKey: redis-password"),
    ("ajuste de Spring", WEB + "application.properties", "spring.datasource.password=${DB_PASS:}"),
    ("casilla de una web", WEB + "a.html", '<input type="password" name="password" autocomplete="current-password">'),
    ("modelo de IA", WEB + "config.json", '{"tokenizer_class": "LlamaTokenizerFast2026"}'),
    ("firma pública de .NET", WEB + "app.config", 'publicKeyToken="31bf3856ad364e35" culture="neutral"'),
    ("color de un diseño", WEB + "tokens.json", '{"token": "color.primary.500.default"}'),
    ("secreto en Azure", WEB + "a.json", '{"password":"@Microsoft.KeyVault(SecretUri=https://x)"}'),
    ("ejemplo en español", WEB + "README.md", "password: tu-contraseña-aquí"),
    ("hueco para rellenar", WEB + "README.md", "export TOKEN=<tu token>"),
    ("constante de un programa", WEB + "a.lua", 'token = "TK_IDENTIFIER_01"'),
    ("enlace a un esquema", WEB + "s.json", '{"secret":"#/definitions/secret-v1-2026"}'),
    ("reCAPTCHA de pruebas", WEB + "a.yml", "secret_key: 6LeIxAcTAAAAAGG-" + "vFI1TnRWxMZNFuojJ4WifJWe"),
    ("método de acceso", WEB + "a.json", '{"token_endpoint_auth_method":"client_secret_basic"}'),
    ("Google en una web guardada", CASA + "Reloj - Tienda_files\\iframe.js.descarga", 'k="AI' + "za" + azar(35) + '"'),
    ("código de una web guardada", CASA + "Reloj - Tienda_files\\login.js", 'e.pass' + 'word="registro-clave-2"'),
    ("página guardada", CASA + "Luz LED.html", "<!DOCTYPE html>\n<!-- saved from url=(0021)https://tienda.es/x -->\nrandomToken: \"" + azar(20) + '"'),
    ("dirección en un comentario de Tcl", CASA + "http.tm", "# http://jschmoe:xyzzy@" + "www.bogus.net:8000/foo"),
    ("clave de las pruebas de Python", "C:\\programa\\Lib\\test\\badcert.pem", PEM),
    ("netrc de las pruebas de Python", "C:\\programa\\Lib\\test\\test_netrc.py", "machine a.com login log1 password pass1"),
    ("documentación de Python", "C:\\programa\\Lib\\urllib2.py", "add_password(user='klem', passwd='kadidd!ehopper')"),
    ("textos de un instalador", CASA + "0x0409.ini", "Password=Type the password"),
    ("letras sueltas de un texto cifrado", CASA + "a.nb", "x81PWdBnD=" + azar(20)),
    ("tarjeta de pruebas", CASA + "nota.txt", "tarjeta 4242 4242 4242 4242 cvv 123"),
    ("tarjeta de pruebas de Stripe", WEB + "README.md", "card number: 4000 0025 0000 3155"),
    ("tarjeta que no cuadra", CASA + "nota.txt", "visa " + grupos(tarjeta("45")[:-1] + "x").replace("x", "") + "a"),
    ("tarjeta en una prueba", WEB + "tests\\datos.json", '{"card_number":"' + tarjeta("45") + '"}'),
    ("identificador con largo de tarjeta", WEB + "a.json", '{"id":"' + tarjeta("45") + '"}'),
    ("número de pedido", CASA + "nota.txt", "pedido " + tarjeta("45")),
    ("cuenta de banco de un manual", CASA + "nota.txt", "IBAN ES91 2100 0418 4502 0005 1332"),
    ("cuenta de banco que no cuadra", CASA + "nota.txt", "IBAN " + CUENTA[:-1] + str((int(CUENTA[-1]) + 1) % 10)),
    ("matrícula o referencia", CASA + "nota.txt", "cuenta ES12 ABCD 1234"),
    ("palabras que empiezan como «contra» y «pass»", CASA + "nota.txt", "ana@" + "correo.es\ncontratos-viejos\npassport2024x y más"),
    ("«contra» en una frase", CASA + "nota.txt", "ana@" + "correo.es\ncontra reembolso"),
    ("firma de un correo", CASA + "nota.txt", "ana@" + "correo.es\nTel. 600 123 456\nCalle Mayor 5\nwww.correo.es"),
    ("contraseña demasiado lejos", CASA + "nota.txt", "ana@" + "correo.es\nuna\ndos\ntres\nTrebol92"),
    ("versión debajo de un correo", CASA + "nota.txt", "ana@" + "correo.es\nv2.10.31"),
    ("lista de referencias en un Excel", CASA + "a.xlsx\\xl\\sharedStrings.xml", "ana@" + "correo.es\nMadrid\nPedido2024A"),
    ("número de tarjeta detrás de letras", CASA + "nota.txt", "ES12 " + grupos(tarjeta("45")) + " 1234"),
    ("tarjeta tapada", CASA + "nota.txt", "visa **** **** **** 1938"),
    ("dirección de Git", WEB + "a.txt", "git@" + "github.com:ana/web2.git"),
    ("copiar a un servidor", WEB + "a.sh", "scp a ana@" + "web.es:copia2.zip"),
    ("puerto de un servidor", WEB + "a.txt", "ana@" + "web.es:22022"),
    ("correo y teléfono", CASA + "nota.txt", "ana@" + "correo.es\n600123456"),
    ("correo y dirección", CASA + "nota.txt", "ana@" + "correo.es\nCalle Mayor 5B"),
    ("tabla de pedidos", CASA + "a.csv", "correo;pedido;n\nana@" + "correo.es;Pedido12A;3"),
    ("correo de ejemplo", WEB + "README.md", "ana@" + "example.com:Tr3bol92"),
    ("correo en una frase", CASA + "nota.txt", "Escribe a ana@" + "correo.es: contesta en 24h"),
    ("correo y huella", WEB + "a.txt", "ana@" + "correo.es:" + azar(32, HEX)),
    ("Google de relleno", WEB + "a.md", "AI" + "zaSyA1234567890abcdefghijklmnopqrstuv"),
    ("Discord de relleno", WEB + "a.md", "https://discord.com/api/webhooks/123456789012345678/" + string.ascii_letters + "0123456789"),
]


def gravedad(archivo: str, texto: str) -> str:
    """La gravedad más alta que da Chivato, o nada si no avisa."""
    salen = {_apply_location(f).severity for f in scan_text(texto, archivo, "")}
    return next((g for g in (URGENTE, REVISAR, EN_SU_SITIO) if g in salen), "")


def medir() -> tuple[list[tuple], list[tuple]]:
    """(claves que se escapan, falsas alarmas), cada una con la gravedad que ha dado."""
    peso = {"": 0, EN_SU_SITIO: 1, REVISAR: 2, URGENTE: 3}
    fallan = [(que, g) for que, archivo, texto, minimo in REALES if peso[g := gravedad(archivo, texto)] < peso[minimo]]
    return fallan, [(que, g) for que, archivo, texto in FALSOS if (g := gravedad(archivo, texto))]


if __name__ == "__main__":
    fallan, sobran = medir()
    print(f"Claves encontradas: {len(REALES) - len(fallan)} de {len(REALES)}")
    print(f"Falsas alarmas: {len(sobran)} de {len(FALSOS)}, {sum(g == URGENTE for _, g in sobran)} urgentes")
    for titulo, lista in (("Se escapan", fallan), ("Sobran", sobran)):
        for que, g in lista:
            print(f"  {titulo}: {que} ({g or 'sin aviso'})")
