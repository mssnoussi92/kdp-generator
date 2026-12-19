"""Écriture PDF avec ReportLab : chemins vectoriels, CMYK, polices embarquées."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import CMYKColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from kdp.book.spec import Rect
from kdp.page import Page, iter_paths
from kdp.units import inch_to_pt, mm_to_pt

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
FONTS = {"sans": "DejaVuSans.ttf", "serif-bold": "DejaVuSerif-Bold.ttf"}
BLACK = CMYKColor(0, 0, 0, 1)


def register_fonts() -> None:
    for name, file in FONTS.items():
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(FONTS_DIR / file)))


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
    )


def cmyk(values) -> CMYKColor:
    c, m, y, k = values
    return CMYKColor(c, m, y, k)


def fit(page: Page, area: Rect) -> tuple[float, float, float]:
    """Échelle et décalage (en pt) pour centrer le dessin dans `area`."""
    w_mm, h_mm = page.size
    aw, ah = inch_to_pt(area.w), inch_to_pt(area.h)
    s = min(aw / mm_to_pt(w_mm), ah / mm_to_pt(h_mm))  # sans unité : agrandissement
    dw, dh = mm_to_pt(w_mm) * s, mm_to_pt(h_mm) * s
    return s, inch_to_pt(area.x) + (aw - dw) / 2, inch_to_pt(area.y) + (ah - dh) / 2


def draw_page(c: Canvas, page: Page, area: Rect, color: CMYKColor = BLACK) -> float:
    """Dessine `page` centrée dans `area`. Renvoie l'agrandissement appliqué."""
    s, ox, oy = fit(page, area)
    k = mm_to_pt(1) * s
    c.saveState()
    c.setLineJoin(1)
    c.setLineCap(1)
    for stroke in page.strokes:
        path = c.beginPath()
        for coords, closed in iter_paths(stroke.geom):
            x0, y0 = coords[0]
            path.moveTo(ox + x0 * k, oy + y0 * k)
            for x, y in coords[1:]:
                path.lineTo(ox + x * k, oy + y * k)
            if closed:
                path.close()
        if stroke.role == "fill":
            c.setFillColor(color)
            c.drawPath(path, stroke=0, fill=1)
        else:
            c.setStrokeColor(color)
            c.setLineWidth(mm_to_pt(stroke.width_mm))  # épaisseur imprimée, non mise à l'échelle
            c.drawPath(path, stroke=1, fill=0)
    c.restoreState()
    return s
