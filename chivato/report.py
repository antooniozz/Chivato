"""Informe HTML y exportación a JSON. No cargan nada de internet ni contienen ninguna clave."""

import base64
import json
from html import escape
from pathlib import Path

from .lista import describe
from .rules import EN_SU_SITIO, GUIDES, REVISAR, URGENTE, reason
from .store import Store, coverage_note, counts

IMG = Path(__file__).with_name("img")
LABELS = {URGENTE: "Urgente", REVISAR: "Por revisar", EN_SU_SITIO: "En su sitio"}

CSS = """
:root{color-scheme:light dark;--bg:#edf6f4;--card:#fff;--tx:#17312e;--mut:#4d6663;--line:#d3e4e0;--main:#0f766e;
--urgente:#b42318;--revisar:#8f5300;--en_su_sitio:#1a6b45;--urgente-s:#feecea;--revisar-s:#fff3d9;--en_su_sitio-s:#e3f5ea}
@media(prefers-color-scheme:dark){:root{--bg:#0f1f1d;--card:#182c29;--tx:#e6f2ef;--mut:#a3bbb6;--line:#2b4541;--main:#5fd0c0;
--urgente:#ff9d8c;--revisar:#f3c65f;--en_su_sitio:#84d79e;--urgente-s:#4a211b;--revisar-s:#42330f;--en_su_sitio-s:#1b3f28}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.55 "Segoe UI",sans-serif}
main{max-width:780px;margin:auto;padding:36px 20px 60px}p{margin:.5em 0}.mut{color:var(--mut)}
header{display:flex;gap:20px;align-items:center}header img{width:96px;height:96px}h1{margin:0;font-size:30px;line-height:1.2}
.tip{background:var(--card);border-radius:14px;padding:12px 18px;margin:22px 0}
.sum{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.sum a{border-radius:14px;padding:14px;text-align:center;
text-decoration:none;font-weight:600}.sum b{display:block;font-size:28px;line-height:1.2}
.urgente{color:var(--urgente);background:var(--urgente-s)}.revisar{color:var(--revisar);background:var(--revisar-s)}
.en_su_sitio{color:var(--en_su_sitio);background:var(--en_su_sitio-s)}h2{margin:36px 0 10px;font-size:21px}
.group{background:var(--card);border:1px solid var(--line);border-radius:14px;margin:10px 0}
summary{cursor:pointer;display:flex;align-items:center;gap:12px;padding:14px 18px;font-size:17px;font-weight:600;list-style:none}
summary::-webkit-details-marker{display:none}summary span{flex:1}summary b{border-radius:99px;padding:1px 11px;font-size:14px}
summary:after{content:"";width:8px;height:8px;border:solid var(--mut);border-width:0 2px 2px 0;transform:rotate(-45deg)}
[open]>summary:after{transform:rotate(45deg)}.in{padding:0 18px 14px}
article{border-top:1px solid var(--line);padding:12px 0}article h3{margin:0;font-size:16px;overflow-wrap:anywhere}article+h4{border-top:1px solid var(--line);padding-top:14px}
h4{font-size:16px;margin:14px 0 2px}main{user-select:text}.save{display:inline-block;background:var(--main);color:var(--card);
border-radius:12px;padding:10px 18px;text-decoration:none;font-weight:600;margin-top:8px}
a:focus-visible,summary:focus-visible{outline:3px solid var(--tx);outline-offset:2px;border-radius:12px}.path{font:14px/1.5 Consolas,monospace;overflow-wrap:anywhere}
ol{margin:4px 0;padding-left:24px}li{margin:4px 0}
@media(max-width:480px){header img{width:72px;height:72px}h1{font-size:24px}.sum{gap:8px}.sum a{padding:10px 4px;font-size:14px}}
"""


def where(f) -> str:
    """El sitio del aviso con sus líneas, en una frase."""
    text = f.shown or f.path
    if f.lines:
        text += (" · línea " if len(f.lines) == 1 else " · líneas ") + ", ".join(map(str, f.lines))
        if f.count > len(f.lines):
            text += "..."
    return text


def export(store: Store) -> dict:
    """Los avisos como datos, para guardarlos en JSON."""
    last = store.last
    new = set(last["new"])
    findings = store.united()
    return {
        "programa": "Chivato",
        "fecha": last["when"],
        "archivos_revisados": last["files"],
        "sin_mirar": {"sin_permiso": last["unreadable"], "demasiado_grandes": last["too_big"], "solo_en_la_nube": last["cloud_only"]},
        "nota": store.points()[-1]["note"],
        "resumen": {LABELS[k]: n for k, n in counts(findings).items()},
        "avisos": [{
            "gravedad": LABELS[f.severity],
            "titulo": GUIDES[f.guide].title,
            "tipo": f.rule,
            "motivo": f.reason or reason(f.rule),
            "contexto": f.note,
            "donde": f.path,
            "lineas": f.lines,
            "misma_clave_en": [where(o) for o in f.also],
            "veces": f.count,
            "nombres": f.names,
            "nuevo": f.id in new,
            "guia": {"que_es": GUIDES[f.guide].what, "que_puede_pasar": GUIDES[f.guide].risk, "que_hacer": list(GUIDES[f.guide].steps)},
        } for f in findings],
    }


def export_text(store: Store) -> str:
    """El JSON, listo para escribir en un archivo."""
    return json.dumps(export(store), ensure_ascii=False, indent=2)


def _article(f) -> str:
    """Un aviso en HTML. Todo lo que viene del PC va escapado."""
    name, place = describe(f)
    names = f"<p>Nombre: {escape(', '.join(f.names))}</p>" if f.names else ""
    note = f"<p><b>{escape(f.note)}</b></p>" if f.note else ""
    same = f"<p>La misma clave está también en:</p>{''.join(f'<div class=\'path mut\'>{escape(where(o))}</div>' for o in f.also)}" if f.also else ""
    # Fuera de <summary>: ahí el navegador no deja seleccionar texto.
    return (f"<article><h3>{escape(name)}</h3><div class='path mut'>{escape(where(f))}</div>"
            f"<p>{escape(f.reason or reason(f.rule))}</p>{names}{note}{same}</article>")


def write_report(store: Store) -> Path:
    """Escribe el informe en la carpeta de Chivato y devuelve dónde está."""
    findings, last = store.united(), store.last
    total = counts(findings)
    face = base64.b64encode((IMG / f"{'aviso' if total[URGENTE] else 'contento'}-144.png").read_bytes()).decode()
    data = base64.b64encode(export_text(store).encode()).decode()
    body = [f"<header><img alt='' src='data:image/png;base64,{face}'><div><h1>Esto es lo que he encontrado</h1>"
            f"<p class=mut>{escape(last['when'].replace('T', ' '))} · {last['files']} archivos revisados. "
            f"{escape(coverage_note(last))}</p><p><b>Nota: {store.points()[-1]['note']} de 100</b></p></div></header>",
            "<p class=tip>Aquí no aparece ninguna clave, solo dónde está. Aun así, no compartas este informe.</p>",
            "<nav class=sum>" + "".join(f"<a class={s} href='#{s}'><b>{total[s]}</b>{label}</a>" for s, label in LABELS.items())
            + "</nav>",
            f"<p><a class=save download='chivato-avisos.json' href='data:application/json;base64,{data}'>Guardar todo en JSON</a></p>"]
    for severity, label in LABELS.items():
        body.append(f"<h2 id={severity}>{label}</h2>")
        items = [f for f in findings if f.severity == severity]
        if not items:
            body.append("<p class=mut>Nada por aquí.</p>")
        groups: dict[str, list] = {}
        for f in items:
            groups.setdefault(f.guide, []).append(f)
        for n, (guide, group) in enumerate(groups.items()):
            g = GUIDES[guide]
            steps = "".join(f"<li>{escape(s)}</li>" for s in g.steps)
            body.append(f"<details class=group{' open' if not n else ''}><summary><span>{escape(g.title)}</span>"
                        f"<b class={severity}>{len(group)}</b></summary><div class=in>")
            body.extend(_article(f) for f in group)
            body.append(f"<h4>Qué es</h4><p>{escape(g.what)}</p><h4>Qué puede pasar</h4><p>{escape(g.risk)}</p>"
                        f"<h4>Qué hacer</h4><ol>{steps}</ol></div></details>")
    html = ("<!doctype html><html lang=es><meta charset=utf-8>"
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">"
            f"<meta name=viewport content='width=device-width'><title>Informe de Chivato</title><style>{CSS}</style><main>{''.join(body)}</main></html>")
    store.folder.mkdir(parents=True, exist_ok=True)
    out = store.folder / "informe.html"
    out.write_text(html, "utf-8")
    return out
