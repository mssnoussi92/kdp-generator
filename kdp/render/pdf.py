"""Écriture PDF avec ReportLab : chemins vectoriels, CMYK, polices embarquées."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import CMYKColor
from reportlab.pdfgen.canvas import Canvas

from kdp.book.spec import Rect
from kdp.page import Fill, Label, Line, Page, iter_paths
from kdp.render.text import DIGIT_HEIGHT, register_fonts, text_width_mm
from kdp.units import inch_to_pt, mm_to_pt

BLACK = CMYKColor(0, 0, 0, 1)


def new_canvas(path: Path, width_in: float, height_in: float) -> Canvas:
    """Canevas dont la police initiale est embarquée.

    Par défaut ReportLab déclare Helvetica (non embarquée) sur chaque page, ce
    que KDP risque de refuser : on la remplace dès la création.
    """
    register_fonts()
    return Canvas(
        str(path),
        pagesize=(inch_to_pt(width_in), inch_to_pt(height_in)),
        initialFontName="sans",
        initialFontSize=10,
        pageCompression=1,
        invariant=1,  # même entrée, même fichier, octet pour octet
    )


def cmyk(values) -> CMYKColor:
    c, m, y, k = values
    return CMYKColor(c, m, y, k)


def fit(page: Page, area: Rect) -> tuple[float, float, float]:
    """Échelle et décalage (en pt) pour centrer le dessin dans `area`.

    Une page non `scalable` garde l'échelle 1:1 (elle peut alors déborder : le
    contrôle qualité le signale avant le rendu).
    """
    w_mm, h_mm = page.printed_size
    aw, ah = inch_to_pt(area.w), inch_to_pt(area.h)
    s = min(aw / mm_to_pt(w_mm), ah / mm_to_pt(h_mm)) if page.scalable else 1.0
    dw, dh = mm_to_pt(w_mm) * s, mm_to_pt(h_mm) * s
    return s, inch_to_pt(area.x) + (aw - dw) / 2, inch_to_pt(area.y) + (ah - dh) / 2


def _path(c: Canvas, geom, ox: float, oy: float, k: float):
    path = c.beginPath()
    for coords, closed in iter_paths(geom):
        x0, y0 = coords[0]
        path.moveTo(ox + x0 * k, oy + y0 * k)
        for x, y in coords[1:]:
            path.lineTo(ox + x * k, oy + y * k)
        if closed:
            path.close()
    return path


def draw_page(c: Canvas, page: Page, area: Rect, color=None) -> float:
    """Dessine `page` centrée dans `area`, surfaces puis traits puis textes.

    `color` (CMYK) remplace la couleur des traits et des textes (dessin de
    couverture monochrome). Renvoie l'agrandissement appliqué.
    """
    s, ox, oy = fit(page, area)
    k = mm_to_pt(1) * s
    c.saveState()
    if page.rotation == 90:
        # (x, y) du dessin → (ox + H - y, oy + x) : le haut du dessin passe à gauche
        c.translate(ox + mm_to_pt(page.size[1]) * s, oy)
        c.rotate(90)
        ox = oy = 0.0
    elif page.rotation:
        raise ValueError(f"rotation non prise en charge : {page.rotation}")
    c.setLineJoin(1)
    c.setLineCap(1)
    for it in page.canonical():
        if isinstance(it, Fill):
            c.setFillColor(cmyk(it.color))
            c.drawPath(_path(c, it.geom, ox, oy, k), stroke=0, fill=1, fillMode=0)
        elif isinstance(it, Line):
            c.setStrokeColor(cmyk(color or it.color))
            c.setLineWidth(mm_to_pt(it.width_mm))  # épaisseur imprimée, non mise à l'échelle
            c.drawPath(_path(c, it.geom, ox, oy, k), stroke=1, fill=0)
        elif isinstance(it, Label):
            size = it.size_pt * (s if page.scalable else 1.0)
            w = mm_to_pt(text_width_mm(it.text, it.font, it.size_pt, it.hscale)) * (s if page.scalable else 1.0)
            x = ox + it.x * k
            x -= {"start": 0.0, "middle": w / 2, "end": w}[it.anchor]
            t = c.beginText()
            t.setFont(it.font, size)
            t.setHorizScale(it.hscale)
            t.setFillColor(cmyk(color or it.color))
            t.setTextOrigin(x, oy + it.y * k - size * DIGIT_HEIGHT / 2)
            t.textOut(it.text)
            c.drawText(t)
    c.restoreState()
    return s
