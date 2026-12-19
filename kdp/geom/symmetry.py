"""Primitives à symétrie de rotation : étoiles, pétales, anneaux, copies tournées."""

from __future__ import annotations

import math

from shapely import affinity
from shapely.geometry import LinearRing, LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry


def regular_polygon(n: int, r: float, cx: float = 0, cy: float = 0, phase: float = 0) -> Polygon:
    return Polygon(
        [(cx + r * math.cos(phase + 2 * math.pi * i / n), cy + r * math.sin(phase + 2 * math.pi * i / n)) for i in range(n)]
    )


def star_polygon(n: int, k: int, r: float, cx: float = 0, cy: float = 0, phase: float = 0) -> list[LineString]:
    """Étoile {n/k} : n sommets sur un cercle, chacun relié au k-ième suivant."""
    pts = [(cx + r * math.cos(phase + 2 * math.pi * i / n), cy + r * math.sin(phase + 2 * math.pi * i / n)) for i in range(n)]
    return [LineString([pts[i], pts[(i + k) % n]]) for i in range(n)]


def circle(r: float, cx: float = 0, cy: float = 0, folds: int = 1, min_segments: int = 256) -> LinearRing:
    """Cercle approché par un polygone dont le nombre de côtés est un multiple
    de 2 x `folds` : les sommets des étoiles et polygones de même symétrie
    tombent alors exactement sur ceux du cercle (pas de zones parasites)."""
    unit = 2 * folds
    n = unit * max(1, math.ceil(min_segments / unit))
    return regular_polygon(n, r, cx, cy).exterior


def rotated_copies(geom: BaseGeometry, n: int, cx: float = 0, cy: float = 0, mirror: bool = False) -> list[BaseGeometry]:
    """n copies tournées autour de (cx, cy) ; `mirror` ajoute les symétriques (groupe diédral)."""
    base = [geom]
    if mirror:
        base.append(affinity.scale(geom, xfact=1, yfact=-1, origin=(cx, cy)))
    out = []
    for i in range(n):
        for g in base:
            out.append(affinity.rotate(g, 360.0 * i / n, origin=(cx, cy)))
    return out


def petal(r_in: float, r_out: float, width: float) -> LinearRing:
    """Pétale en lentille (deux arcs de cercle) posé sur l'axe x, de r_in à r_out.

    Les pointes sont aiguës : elles croisent proprement les cercles voisins au
    lieu de leur être tangentes, ce qui évite les zones minuscules.
    """
    length, sag = r_out - r_in, width / 2
    rho = (length**2 / 4 + sag**2) / (2 * sag)
    mid, off = (r_in + r_out) / 2, rho - sag
    lens = Point(mid, -off).buffer(rho, quad_segs=64).intersection(Point(mid, off).buffer(rho, quad_segs=64))
    return lens.exterior
