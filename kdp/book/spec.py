"""Gabarit KDP pour les livres brochés (paperback).

Toutes les valeurs viennent de l'aide KDP, relevée le 2026-12-18 :
- gabarit et fond perdu : https://kdp.amazon.com/en_US/help/topic/G201834260
- marges et formats    : https://kdp.amazon.com/help/topic/G201857950
- couverture et dos    : https://kdp.amazon.com/en_US/help/topic/G201953020
- nombre de pages par papier et format : https://kdp.amazon.com/en_US/help/topic/GVBQ3CMEQW3W2VL6

Les valeurs marquées HYPOTHÈSE ne figurent pas dans cette aide et sont à confirmer.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

BLEED = 0.125  # pouces, ajouté sur le bord extérieur, en haut et en bas
MIN_PAGES = 24  # minimum général ; la couleur standard demande davantage (voir min_pages)
MIN_PAGES_SPINE_TEXT = 79
SPINE_TEXT_MARGIN = 0.0625  # marge entre le texte du dos et les plis
# Qualité d'impression (G201857950) : corps, trait et gris minimaux
MIN_FONT_PT = 7.0
MIN_LINE_PT = 0.75
MIN_GRAY = 0.10  # un gris plus clair que 10 % risque de ne pas s'imprimer
# Pages blanches consécutives tolérées (G201834260)
MAX_BLANK_RUN = 4  # au début ou au milieu du livre
MAX_BLANK_RUN_END = 10  # à la fin
COVER_SAFE = 0.125  # texte de 1re et 4e à au moins 0,125" du bord rogné

# (nombre de pages maximal de la tranche, marge intérieure en pouces)
_GUTTER_TABLE = [(150, 0.375), (300, 0.5), (500, 0.625), (700, 0.75), (828, 0.875)]

OUTSIDE_MARGIN_NO_BLEED = 0.25
OUTSIDE_MARGIN_BLEED = 0.375

# HYPOTHÈSE : zone réservée au code-barres sur la 4e de couverture (taille non
# donnée par l'aide KDP, à vérifier avec le gabarit téléchargeable).
BARCODE_W, BARCODE_H, BARCODE_MARGIN = 2.0, 1.2, 0.25


class Paper(str, Enum):
    WHITE = "white"  # noir et blanc, papier blanc
    CREAM = "cream"  # noir et blanc, papier crème
    STANDARD_COLOR = "standard_color"
    PREMIUM_COLOR = "premium_color"


SPINE_PER_PAGE = {
    Paper.WHITE: 0.002252,
    Paper.CREAM: 0.0025,
    Paper.STANDARD_COLOR: 0.002252,
    Paper.PREMIUM_COLOR: 0.002347,
}

# Nombre de pages minimal par papier (la couleur standard impose 72 pages).
MIN_PAGES_BY_PAPER = {Paper.STANDARD_COLOR: 72}

# Nombre de pages maximal connu par (format, papier). Seul le 8,5 x 11 a été
# relevé ; les autres formats doivent être ajoutés après vérification.
MAX_PAGES = {
    ((8.5, 11.0), Paper.WHITE): 590,
    ((8.5, 11.0), Paper.CREAM): 550,
    ((8.5, 11.0), Paper.STANDARD_COLOR): 600,
    ((8.5, 11.0), Paper.PREMIUM_COLOR): 590,
}


def min_pages(paper: Paper) -> int:
    return MIN_PAGES_BY_PAPER.get(paper, MIN_PAGES)


def spine_text_size(spine_w: float, text_w_at_1pt: float, spine_h: float, max_pt: float = 14.0) -> float | None:
    """Corps du texte de dos, ou None s'il ne peut pas atteindre MIN_FONT_PT.

    `text_w_at_1pt` : longueur du texte (pouces) pour un corps de 1 pt. Le texte
    tourne de 90° : sa hauteur doit tenir dans la largeur du dos moins les marges,
    sa longueur dans la hauteur du dos moins les marges.
    """
    room = (spine_w - 2 * SPINE_TEXT_MARGIN) * 72.0
    size = min(max_pt, room * 0.7)  # corps ≈ 1,4 x la hauteur des capitales
    if text_w_at_1pt > 0:
        size = min(size, (spine_h - 2 * COVER_SAFE) / text_w_at_1pt)
    return size if size >= MIN_FONT_PT else None


def gutter_for(page_count: int) -> float:
    """Marge intérieure minimale imposée par KDP pour ce nombre de pages."""
    for limit, gutter in _GUTTER_TABLE:
        if page_count <= limit:
            return gutter
    raise ValueError(f"{page_count} pages dépasse le maximum KDP (828)")


def spine_width(page_count: int, paper: Paper) -> float:
    return page_count * SPINE_PER_PAGE[paper]


@dataclass(frozen=True)
class Rect:
    """Rectangle en pouces, origine en bas à gauche."""

    x: float
    y: float
    w: float
    h: float

    @property
    def x1(self) -> float:
        return self.x + self.w

    @property
    def y1(self) -> float:
        return self.y + self.h

    def inset(self, d: float) -> "Rect":
        return Rect(self.x + d, self.y + d, self.w - 2 * d, self.h - 2 * d)


@dataclass(frozen=True)
class InteriorSpec:
    trim_w: float = 8.5
    trim_h: float = 11.0
    paper: Paper = Paper.WHITE
    bleed: bool = False
    page_count: int = MIN_PAGES

    def __post_init__(self):
        if self.page_count % 2:
            raise ValueError("le nombre de pages doit être pair")
        if self.page_count < min_pages(self.paper):
            raise ValueError(f"KDP exige au moins {min_pages(self.paper)} pages sur ce papier")
        mx = MAX_PAGES.get(((self.trim_w, self.trim_h), self.paper))
        if mx is not None and self.page_count > mx:
            raise ValueError(f"KDP limite ce format à {mx} pages")

    @property
    def page_w(self) -> float:
        return self.trim_w + (BLEED if self.bleed else 0.0)

    @property
    def page_h(self) -> float:
        return self.trim_h + (2 * BLEED if self.bleed else 0.0)

    @property
    def gutter(self) -> float:
        return gutter_for(self.page_count)

    @property
    def outside(self) -> float:
        return OUTSIDE_MARGIN_BLEED if self.bleed else OUTSIDE_MARGIN_NO_BLEED

    @staticmethod
    def is_recto(index: int) -> bool:
        """Page d'indice 0 = page 1 = page de droite (recto), reliure à gauche."""
        return index % 2 == 0

    def trim_box(self, index: int) -> Rect:
        """Zone rognée de la page, dans le repère de la page PDF."""
        if not self.bleed:
            return Rect(0, 0, self.trim_w, self.trim_h)
        x = 0.0 if self.is_recto(index) else BLEED  # fond perdu côté extérieur
        return Rect(x, BLEED, self.trim_w, self.trim_h)

    def live_area(self, index: int) -> Rect:
        """Zone où le contenu doit rester (marges KDP appliquées)."""
        t = self.trim_box(index)
        o, g = self.outside, self.gutter
        left, right = (g, o) if self.is_recto(index) else (o, g)
        return Rect(t.x + left, t.y + o, t.w - left - right, t.h - 2 * o)


@dataclass(frozen=True)
class CoverSpec:
    trim_w: float
    trim_h: float
    page_count: int
    paper: Paper = Paper.WHITE

    @property
    def spine(self) -> float:
        return spine_width(self.page_count, self.paper)

    @property
    def width(self) -> float:
        return 2 * BLEED + 2 * self.trim_w + self.spine

    @property
    def height(self) -> float:
        return 2 * BLEED + self.trim_h

    @property
    def back(self) -> Rect:
        return Rect(BLEED, BLEED, self.trim_w, self.trim_h)

    @property
    def spine_rect(self) -> Rect:
        return Rect(BLEED + self.trim_w, BLEED, self.spine, self.trim_h)

    @property
    def front(self) -> Rect:
        return Rect(BLEED + self.trim_w + self.spine, BLEED, self.trim_w, self.trim_h)

    @property
    def spine_text_allowed(self) -> bool:
        return self.page_count >= MIN_PAGES_SPINE_TEXT

    @property
    def barcode(self) -> Rect:
        b = self.back
        return Rect(b.x1 - BARCODE_MARGIN - BARCODE_W, b.y + BARCODE_MARGIN, BARCODE_W, BARCODE_H)
