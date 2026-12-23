"""Informe HTML local. No carga nada de internet ni contiene ninguna clave."""

import base64
from html import escape
from pathlib import Path

from .rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE
from .store import Store, coverage_note, counts

IMG = Path(__file__).with_name("img")
LABELS = {URGENTE: "Urgente", REVISAR: "Por revisar", EN_SU_SITIO: "En su sitio"}

CSS = """
:root{color-scheme:light dark;--bg:#edf6f4;--card:#fff;--tx:#17312e;--mut:#4d6663;--line:#d3e4e0;
--urgente:#b8321f;--revisar:#855000;--en_su_sitio:#1c6b37;--urgente-s:#fde6e1;--revisar-s:#fdf0d0;--en_su_sitio-s:#def3e4}
@media(prefers-color-scheme:dark){:root{--bg:#0f1f1d;--card:#182c29;--tx:#e6f2ef;--mut:#a3bbb6;--line:#2b4541;
--urgente:#ff9d8c;--revisar:#f3c65f;--en_su_sitio:#84d79e;--urgente-s:#4a211b;--revisar-s:#42330f;--en_su_sitio-s:#1b3f28}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.55 "Segoe UI",sans-serif}
main{max-width:780px;margin:auto;padding:36px 20px 60px}p{margin:.5em 0}.mut{color:var(--mut)}
header{display:flex;gap:20px;align-items:center}header img{width:96px;height:96px}h1{margin:0;font-size:30px;line-height:1.2}
.tip{background:var(--card);border-radius:14px;padding:12px 18px;margin:22px 0}
.sum{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.sum a{border-radius:14px;padding:14px;text-align:center;
text-decoration:none;font-weight:600}.sum b{display:block;font-size:28px;line-height:1.2}
.urgente{color:var(--urgente);background:var(--urgente-s)}.revisar{color:var(--revisar);background:var(--revisar-s)}
.en_su_sitio{color:var(--en_su_sitio);background:var(--en_su_sitio-s)}h2{margin:36px 0 10px;font-size:21px}
details{background:var(--card);border:1px solid var(--line);border-radius:14px;margin:10px 0;padding:14px 18px}
summary{cursor:pointer;font-weight:600}.path{font:14px/1.5 Consolas,monospace;overflow-wrap:anywhere}
h3{font-size:16px;margin:16px 0 2px}ol{margin:4px 0;padding-left:24px}li{margin:4px 0}
@media(max-width:480px){header img{width:72px;height:72px}h1{font-size:24px}.sum{gap:8px}.sum a{padding:10px 4px;font-size:14px}}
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
    face = base64.b64encode((IMG / f"{'aviso' if total[URGENTE] else 'contento'}-144.png").read_bytes()).decode()
    body = [f"<header><img alt='' src='data:image/png;base64,{face}'><div><h1>Esto es lo que he encontrado</h1>"
            f"<p class=mut>{escape(last['when'].replace('T', ' '))} · {last['files']} archivos revisados. "
            f"{escape(coverage_note(last))}</p></div></header>",
            "<p class=tip>Aquí no aparece ninguna clave, solo dónde está. Aun así, no compartas este informe.</p>",
            "<nav class=sum>" + "".join(f"<a class={s} href='#{s}'><b>{total[s]}</b>{label}</a>" for s, label in LABELS.items())
            + "</nav>"]
    for severity, label in LABELS.items():
        body.append(f"<h2 id={severity}>{label}</h2>")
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
                f"<h3>Qué es</h3><p>{escape(g.what)}</p><h3>Qué puede pasar</h3><p>{escape(g.risk)}</p>"
                f"<h3>Qué hacer</h3><ol>{steps}</ol></details>")
    html = ("<!doctype html><html lang=es><meta charset=utf-8>"
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">"
            f"<meta name=viewport content='width=device-width'><title>Informe de Chivato</title><style>{CSS}</style><main>{''.join(body)}</main></html>")
    store.folder.mkdir(parents=True, exist_ok=True)
    out = store.folder / "informe.html"
    out.write_text(html, "utf-8")
    return out
