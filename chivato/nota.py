"""La nota de seguridad, de 0 a 100, y cómo cambia de una búsqueda a otra."""

from .rules import REVISAR, URGENTE

MOST = 60  # búsquedas que se recuerdan


def losses(c: dict[str, int]) -> tuple[int, int]:
    """Puntos que quitan los urgentes (hasta 70) y los de por revisar (hasta 30).

    Los primeros pesan más que los siguientes: así la nota también se mueve cuando hay decenas de avisos.
    """
    return round(70 * c[URGENTE] / (c[URGENTE] + 8)), round(30 * c[REVISAR] / (c[REVISAR] + 30))


def score(c: dict[str, int]) -> int:
    """La nota: 100 menos lo que quitan los avisos."""
    return 100 - sum(losses(c))


def word(note: int) -> str:
    """La nota en palabras."""
    return "Muy bien" if note >= 90 else "Bien" if note >= 70 else "Mejorable" if note >= 40 else "Necesita atención"


def point(c: dict[str, int], when: str, updated: bool = False) -> dict:
    """Lo que se guarda de cada búsqueda para dibujar la evolución."""
    return {"when": when, "note": score(c), "urgent": c[URGENTE], "review": c[REVISAR], "updated": updated}


def line(history: list[dict], now: dict) -> list[dict]:
    """Las búsquedas y, si se ha arreglado algo desde la última, cómo está ahora."""
    same = history and all(history[-1][k] == now[k] for k in ("note", "urgent", "review"))
    return history if same else [*history, now]


def change(points: list[dict]) -> int:
    """Lo que ha subido o bajado. Si cambiaron los filtros de Chivato, comparar no diría nada."""
    return 0 if len(points) < 2 or points[-1]["updated"] else points[-1]["note"] - points[-2]["note"]
