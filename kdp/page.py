"""Le contrat entre un générateur et le moteur de livre.

Un générateur ne connaît pas KDP. Il reçoit la `Frame` : la taille réelle, en mm,
de la zone utile de la page (marges KDP déjà retirées). Il rend une `Page`
vectorielle en millimètres, faite d'éléments typés :

- `Fill`  : surface pleine (aplat de solution, couleur de couverture) ;
- `Line`  : trait, dont `width_mm` est l'épaisseur imprimée (elle ne suit pas
  la mise à l'échelle) ;
- `Label` : texte (numéros, légende, titre), en points imprimés.

Le moteur les dessine toujours dans cet ordre canonique : surfaces, traits, textes.

Une page `scalable` (rosace, labyrinthe…) est agrandie ou réduite pour remplir la
zone utile. Une page à l'italienne peut demander `rotation=90` : elle est alors
imprimée tournée d'un quart de tour (le haut du dessin vers la gauche). Une page non `scalable` (mosaïque à numéros) est imprimée à l'échelle
1:1 : ses numéros de 7 pt restent de 7 pt. Elle doit alors tenir dans la `Frame`.

Couleurs : niveaux CMYK de 0 à 1. Un intérieur noir et blanc n'utilise que K.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Union

from shapely.geometry import LineString, LinearRing, Polygon
from shapely.geometry.base import BaseGeometry

CMYK = tuple[float, float, float, float]


def gray(k: float) -> CMYK:
    """Noir à `k` (0 = blanc, 1 = noir plein)."""
    return (0.0, 0.0, 0.0, float(k))


BLACK: CMYK = gray(1.0)


@dataclass(frozen=True)
class Frame:
    """Zone utile de la page, en mm."""

    width: float
    height: float


@dataclass
class Line:
    geom: BaseGeometry  # LineString, LinearRing, Polygon ou collection
    width_mm: float = 0.35
    color: CMYK = BLACK


@dataclass
class Fill:
    geom: BaseGeometry  # Polygon ou MultiPolygon
    color: CMYK = BLACK


@dataclass
class Label:
    text: str
    x: float  # mm, point d'ancrage
    y: float
    size_pt: float = 7.0
    font: str = "sans"
    anchor: str = "middle"  # start | middle | end ; verticalement, centré sur la hauteur des chiffres
    hscale: float = 100.0  # resserrement horizontal en % (la hauteur reste size_pt)
    color: CMYK = BLACK
    within: Polygon | None = None  # zone qui doit contenir le texte (contrôle qualité)


Item = Union[Fill, Line, Label]


@dataclass
class Page:
    items: list[Item]
    size: tuple[float, float]  # largeur, hauteur du dessin en mm (origine en bas à gauche)
    scalable: bool = True
    rotation: int = 0  # 0, ou 90 : page à l'italienne, imprimée tournée d'un quart de tour
    regions: list[Polygon] | None = None  # zones à colorier, pour les contrôles
    solution: "Page | None" = None  # jeux, mosaïques : page de solution en fin de livre
    colored: "Page | None" = None  # version en couleur (couverture, fiche produit)
    meta: dict = field(default_factory=dict)

    @property
    def printed_size(self) -> tuple[float, float]:
        """Encombrement sur la feuille, rotation comprise."""
        w, h = self.size
        return (h, w) if self.rotation == 90 else (w, h)

    def of(self, kind: type) -> list:
        return [it for it in self.items if isinstance(it, kind)]

    @property
    def fills(self) -> list[Fill]:
        return self.of(Fill)

    @property
    def lines(self) -> list[Line]:
        return self.of(Line)

    @property
    def labels(self) -> list[Label]:
        return self.of(Label)

    def canonical(self) -> list[Item]:
        """Éléments dans l'ordre de dessin : surfaces, traits, textes."""
        return self.fills + self.lines + self.labels


def iter_paths(geom: BaseGeometry) -> Iterator[tuple[list[tuple[float, float]], bool]]:
    """Décompose une géométrie en chemins (coordonnées, fermé ?)."""
    if geom.is_empty:
        return
    if hasattr(geom, "geoms"):
        for g in geom.geoms:
            yield from iter_paths(g)
    elif isinstance(geom, Polygon):
        yield list(geom.exterior.coords), True
        for ring in geom.interiors:
            yield list(ring.coords), True
    elif isinstance(geom, LinearRing):
        yield list(geom.coords), True
    elif isinstance(geom, LineString):
        yield list(geom.coords), geom.is_closed
