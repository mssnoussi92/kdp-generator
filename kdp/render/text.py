"""Mesure des textes (pour placer les numéros et contrôler qu'ils tiennent dans leur case)."""

from __future__ import annotations

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from shapely.geometry import box

from kdp.units import pt_to_mm

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
FONTS = {"sans": "DejaVuSans.ttf", "serif-bold": "DejaVuSerif-Bold.ttf"}
DIGIT_HEIGHT = 0.73  # hauteur des chiffres et capitales DejaVu, en fraction du corps


def register_fonts() -> None:
    for name, file in FONTS.items():
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(FONTS_DIR / file)))


def text_width_mm(text: str, font: str, size_pt: float, hscale: float = 100.0) -> float:
    register_fonts()
    return pt_to_mm(pdfmetrics.stringWidth(text, font, size_pt)) * hscale / 100.0


def label_box(label):
    """Rectangle (mm) occupé par les chiffres/capitales d'un `Label`."""
    w = text_width_mm(label.text, label.font, label.size_pt, label.hscale)
    h = pt_to_mm(label.size_pt * DIGIT_HEIGHT)
    x0 = {"start": label.x, "middle": label.x - w / 2, "end": label.x - w}[label.anchor]
    return box(x0, label.y - h / 2, x0 + w, label.y + h / 2)
