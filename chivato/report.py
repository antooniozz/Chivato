"""Informe HTML local. No carga nada de internet ni contiene ninguna clave."""

from html import escape
from pathlib import Path

from .rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE
from .store import Store, coverage_note, counts

LABELS = {URGENTE: "Urgente", REVISAR: "Por revisar", EN_SU_SITIO: "En su sitio"}

CSS = """
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--tx:#1b2330;--mut:#5b6675;--line:#dfe3e8}
@media(prefers-color-scheme:dark){:root{--bg:#14181f;--card:#1d232d;--tx:#e8ecf2;--mut:#a0abba;--line:#323b48}}
body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 "Segoe UI",sans-serif}
main{max-width:820px;margin:auto;padding:32px 20px}h1{margin:0}p{margin:.4em 0}.mut{color:var(--mut)}
details{background:var(--card);border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:12px 16px}
summary{cursor:pointer;font-weight:600}.path{font-family:Consolas,monospace;font-size:14px;overflow-wrap:anywhere}
"""


def where(f) -> str:
    text = f.path
    if f.lines:
        text += (" · línea " if len(f.lines) == 1 else " · líneas ") + ", ".join(map(str, f.lines))
        if f.count > len(f.lines):
            text += "..."
    return text


def write_report(store: Store) -> Path:
    findings, last = store.findings(), store.last
    total = counts(findings)
    body = [f"<h1>Informe de Chivato</h1><p class=mut>{escape(last['when'].replace('T', ' '))} · "
            f"{last['files']} archivos revisados. {escape(coverage_note(last))}</p>",
            "<p>Aquí no aparece ninguna clave, solo dónde está. Aun así, no compartas este informe.</p>"]
    for severity, label in LABELS.items():
        body.append(f"<h2>{label} ({total[severity]})</h2>")
        items = [f for f in findings if f.severity == severity]
        if not items:
            body.append("<p class=mut>Nada por aquí.</p>")
        for f in items:
            g = GUIDES[f.guide]
            names = f"<p>Nombre: {escape(', '.join(f.names))}</p>" if f.names else ""
            note = f"<p><b>{escape(f.note)}</b></p>" if f.note else ""
            steps = "".join(f"<li>{escape(s)}</li>" for s in g.steps)
            body.append(
                f"<details><summary>{escape(g.title)}<div class='path mut'>{escape(where(f))}</div></summary>{note}{names}"
                f"<p><b>Qué es.</b> {escape(g.what)}</p><p><b>Qué puede pasar.</b> {escape(g.risk)}</p>"
                f"<p><b>Qué hacer</b></p><ol>{steps}</ol></details>")
    html = ("<!doctype html><html lang=es><meta charset=utf-8>"
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>Informe de Chivato</title><style>{CSS}</style><main>{''.join(body)}</main></html>")
    store.folder.mkdir(parents=True, exist_ok=True)
    out = store.folder / "informe.html"
    out.write_text(html, "utf-8")
    return out
