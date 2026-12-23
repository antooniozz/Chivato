"""La misma clave en varios sitios es un solo problema: se enseña junta.

Cada búsqueda marca las claves con un sello al azar que se tira al terminar. En la memoria solo quedan números de orden
(«estos dos avisos comparten la clave 3»), de los que no se puede sacar la clave.
"""

from .scanner import Finding


def unite(findings: list[Finding]) -> list[Finding]:
    """Un aviso por clave. Los otros sitios quedan en `also` del primero."""
    out, seen = [], {}
    for f in findings:
        f.also = ()
        first = seen.setdefault((f.severity, f.guide, f.marks), f) if f.marks else f
        if first is f:
            out.append(f)
        else:
            first.also += (f,)
    return out


def related(f: Finding, findings: list[Finding]) -> list[Finding]:
    """Otros sitios donde está alguna de las claves de este aviso."""
    paths, out = {f.path.lower()}, []
    for other in findings:
        if f.marks & other.marks and other.path.lower() not in paths:
            paths.add(other.path.lower())
            out.append(other)
    return out


def number(fresh: list[Finding], kept: list[Finding]) -> dict[str, list[int]]:
    """Cambia los sellos por números de orden. Solo apunta los avisos que comparten alguna clave."""
    keys: dict[tuple, set[str]] = {}
    for new, group in ((True, fresh), (False, kept)):
        for f in group:
            for m in f.marks:
                keys.setdefault((new, m), set()).add(f.id)
    shared = {i for ids in keys.values() if len(ids) > 1 for i in ids}
    out: dict[str, list[int]] = {}
    for n, ids in enumerate(ids for ids in keys.values() if ids & shared):
        for i in ids & shared:
            out.setdefault(i, []).append(n)
    return out
