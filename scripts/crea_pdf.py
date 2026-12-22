#!/usr/bin/env python3
"""Crea il PDF di una ricerca (data/archivio.json -> pdf/<id>.pdf).

Uso: python3 scripts/crea_pdf.py [--radice PERCORSO]
Richiede reportlab. Il carattere DejaVu Sans (se presente) copre accenti e lettere greche;
senza, si usa Helvetica e le lettere greche sono scritte per esteso.
"""
import argparse
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer
except ImportError:  # reportlab assente: si salta la creazione
    SimpleDocTemplate = None

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/Library/Fonts"]
GRECO = {"α": "alfa", "β": "beta", "γ": "gamma", "δ": "delta", "κ": "kappa", "τ": "tau", "μ": "mu", "π": "pi",
         "ħ": "h", "≥": ">=", "≤": "<=", "↗": "", "−": "-", "×": "x", "±": "+/-", "²": "2", "ó": "o", "ö": "o"}
STATI = {"ok": "verificata", "no": "non verificata", "ass": "fonte non reperita"}


def carica_font():
    for d in FONT_DIRS:
        d = Path(d)
        n, b, i = d / "DejaVuSans.ttf", d / "DejaVuSans-Bold.ttf", d / "DejaVuSans-Oblique.ttf"
        if n.exists() and b.exists():
            pdfmetrics.registerFont(TTFont("DV", str(n)))
            pdfmetrics.registerFont(TTFont("DV-B", str(b)))
            pdfmetrics.registerFont(TTFont("DV-I", str(i if i.exists() else n)))
            pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-B")
            return "DV", "DV-B", "DV-I", True
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", False


def stato(f):
    i = str((f or {}).get("id", "")).strip()
    if not i or i.lower() == "fonte non reperita":
        return "ass"
    return "ok" if f.get("verificata") is True else "no"


def crea(r, destinazione):
    fn, fb, fi, ttf = carica_font()

    def t(x):
        x = str(x if x is not None else "")
        if not ttf:
            x = "".join(GRECO.get(c, c) for c in x)
        return escape(x)

    S = {
        "t": ParagraphStyle("t", fontName=fb, fontSize=17, leading=21, spaceAfter=4),
        "m": ParagraphStyle("m", fontName=fn, fontSize=9, leading=12, textColor=colors.HexColor("#5d676d"), spaceAfter=8),
        "h": ParagraphStyle("h", fontName=fb, fontSize=12.5, leading=16, spaceBefore=14, spaceAfter=5, textColor=colors.HexColor("#1f5f8b")),
        "p": ParagraphStyle("p", fontName=fn, fontSize=9.5, leading=13.2, spaceAfter=3),
        "v": ParagraphStyle("v", fontName=fn, fontSize=9.5, leading=13.2, leftIndent=8, borderPadding=2, spaceAfter=1),
        "s": ParagraphStyle("s", fontName=fn, fontSize=8, leading=10.5, leftIndent=8, textColor=colors.HexColor("#5d676d"), spaceAfter=7),
    }

    def fonte_txt(f):
        st = stato(f)
        if st == "ass":
            return "fonte non reperita"
        base = f"{t(f.get('tipo', ''))} {t(f.get('id', ''))} · {STATI[st]}"
        u = f.get("url")
        if isinstance(u, str) and re.match(r"^https?://", u):
            return f'<link href="{escape(u, {chr(34): "&quot;"})}" color="#1f5f8b">{base}</link>'
        return base

    el = [Paragraph(t(r["argomento"]), S["t"]),
          Paragraph(t(f"{r['categoria']} › {r['sottocategoria']} · {r['data']}"), S["m"]),
          Paragraph(t(r["sommario"]), S["p"])]
    a = r.get("affermazione_iniziale")
    if a:
        el.append(Paragraph(f"<b>Affermazione di partenza</b> ({t(a.get('esito', ''))}): {t(a.get('testo', ''))}", S["p"]))
        if a.get("motivo"):
            el.append(Paragraph(t(a["motivo"]), S["s"]))
    for sez in r["sezioni"]:
        el.append(Paragraph(t(sez["titolo"]), S["h"]))
        for v in sez.get("voci", []):
            blocco = [Paragraph(f"{t(v['testo'])} <i>[{t(v.get('livello', ''))}]</i>", S["v"])]
            extra = (t(v["prova"]) + " — " if v.get("prova") else "") + fonte_txt(v.get("fonte"))
            blocco.append(Paragraph(extra, S["s"]))
            el.append(KeepTogether(blocco))
    if r.get("tentativi"):
        el.append(Paragraph("Storia dei tentativi", S["h"]))
        for x in r["tentativi"]:
            el.append(KeepTogether([
                Paragraph(f"<b>{t(x.get('cosa', ''))}</b> <i>[{t(x.get('esito', ''))}]</i> {t(x.get('ragione', ''))}", S["v"]),
                Paragraph(fonte_txt(x.get("fonte")), S["s"])]))
    if r.get("buchi"):
        el.append(Paragraph("Buchi residui", S["h"]))
        for b in r["buchi"]:
            el.append(Paragraph(f"<b>{t(b['domanda'])}</b>", S["v"]))
            el.append(Paragraph(f"<b>Verdetto:</b> {t(b['verdetto'])}", S["v"]))
            for k, e in (("verifica", "Verifica"), ("disegno", "Disegno"), ("falsificazione", "Falsificazione")):
                el.append(Paragraph(f"<b>{e}:</b> {t(b.get(k, ''))}", S["v"]))
            fl = " · ".join(fonte_txt(f) for f in b.get("fonti", []))
            el.append(Paragraph(fl or "", S["s"]))
    if r.get("note"):
        el.append(Paragraph("Note", S["h"]))
        el.append(Paragraph(t(r["note"]), S["p"]))

    def piede(c, doc):
        c.saveState()
        c.setFont(fn, 7.5)
        c.setFillColor(colors.HexColor("#5d676d"))
        c.drawString(18 * mm, 10 * mm, "Rassegna della letteratura, non consulenza medica.")
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"pagina {doc.page}")
        c.restoreState()

    destinazione.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(destinazione), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm, title=r["argomento"], author="Piattaforma di ricerca",
                            invariant=1)
    doc.build(el, onFirstPage=piede, onLaterPages=piede)


def crea_tutti(radice, ricerche):
    """Crea pdf/<id>.pdf per ogni ricerca; restituisce il numero di PDF creati (0 se manca reportlab)."""
    if SimpleDocTemplate is None:
        print("ATTENZIONE: reportlab non è installato, i PDF non sono stati creati", file=sys.stderr)
        return 0
    cart = Path(radice) / "pdf"
    ids = set()
    for r in ricerche:
        crea(r, cart / f"{r['id']}.pdf")
        ids.add(f"{r['id']}.pdf")
    for p in cart.glob("*.pdf"):  # toglie i PDF di ricerche non più presenti
        if p.name not in ids:
            p.unlink()
    return len(ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--radice", default=str(Path(__file__).resolve().parent.parent))
    radice = Path(ap.parse_args().radice)
    ric = json.loads((radice / "data" / "archivio.json").read_text(encoding="utf-8"))["ricerche"]
    print(f"PDF creati: {crea_tutti(radice, ric)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
