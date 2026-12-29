"""La guía para hackeos: qué hacer primero, con las claves que Chivato ya sabe que están en este PC."""

from dataclasses import dataclass

from .arreglar import REVOKE
from .scanner import Finding


@dataclass(frozen=True)
class Step:
    """Un paso del plan, con sus enlaces si los tiene."""
    key: str
    title: str
    text: str
    links: tuple[tuple[str, str], ...] = ()


FIRST = (
    Step("net", "Desconecta este PC de internet", "Quita el wifi o el cable. Si hay un programa espía, deja de enviar datos. "
         "Haz los pasos siguientes desde el móvil u otro ordenador."),
    Step("mail", "Protege tu correo", "Es la cuenta más importante: con ella se recuperan las demás. Cambia la contraseña, cierra todas las "
         "sesiones y mira que no haya reenvíos ni teléfonos que no conozcas.",
         (("Google", "https://myaccount.google.com/security"), ("Microsoft", "https://account.microsoft.com/security"))),
    Step("bank", "Llama a tu banco", "Si guardabas la tarjeta o ves cargos raros, pide que la bloqueen. Usa el teléfono que viene en la "
         "tarjeta, nunca el de un mensaje."),
)
LAST = (
    Step("sessions", "Cierra las sesiones abiertas", "Quien copia tus sesiones entra sin contraseña. En redes, mensajería y tiendas busca "
         "«Cerrar sesión en todos los dispositivos»."),
    Step("clean", "Limpia el PC", "Haz un análisis sin conexión con el antivirus de Windows antes de volver a escribir contraseñas en él. "
         "Ante la duda, reinstala Windows.", (("Abrir el antivirus", "windowsdefender://threat"),)),
    Step("rest", "Cambia las demás contraseñas", "Empieza por las que guardaba el navegador y por las que repetías. Una distinta para cada "
         "sitio, y activa la verificación en dos pasos."),
    Step("report", "Guarda pruebas y denuncia", "Haz capturas de los cargos y los mensajes. En España, el 017 de INCIBE te ayuda gratis, y "
         "puedes denunciar en la Policía o la Guardia Civil.", (("INCIBE 017", "https://www.incibe.es/linea-de-ayuda-en-ciberseguridad"),)),
)


def steps(findings: list[Finding]) -> list[Step]:
    """El plan, con un paso por cada servicio del que hay claves en este PC. Las que están en su sitio también se roban."""
    services: dict[tuple[str, str], int] = {}
    for f in findings:
        if f.rule in REVOKE:
            services[REVOKE[f.rule]] = services.get(REVOKE[f.rule], 0) + 1
    keys = [Step("key:" + name, f"Anula tus claves de {name}",
                 f"Tengo {n} {'aviso' if n == 1 else 'avisos'} con claves suyas. Bórralas allí y crea otras cuando el PC esté limpio.", ((name, url),))
            for (name, url), n in sorted(services.items(), key=lambda s: (-s[1], s[0]))]
    return [*FIRST, *keys, *LAST]
