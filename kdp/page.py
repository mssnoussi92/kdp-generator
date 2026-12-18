"""Le contrat entre un générateur et le moteur de livre.

Un générateur ne connaît ni le format du livre ni KDP : il rend une `Page`
vectorielle en millimètres. Le moteur la met à l'échelle dans la zone utile.
L'épaisseur des traits (`width_mm`) est l'épaisseur imprimée : elle ne change
pas avec la mise à l'échelle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

from shapely.geometry import LineString, LinearRing, Polygon
from shapely.geometry.base import BaseGeometry


@dataclass
class Stroke:
    geom: BaseGeometry  # LineString, LinearRing, Polygon ou collection
    width_mm: float = 0.35
    role: str = "line"  # line | fill | number | label


@dataclass
class Page:
    strokes: list[Stroke]
    size: tuple[float, float]  # largeur, hauteur du dessin en mm (origine en bas à gauche)
    regions: list[Polygon] | None = None  # zones à colorier, pour les contrôles
    solution: "Page | None" = None  # jeux : labyrinthes, points à relier…
    meta: dict = field(default_factory=dict)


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
