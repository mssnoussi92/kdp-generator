"""Outils géométriques communs."""

from __future__ import annotations

import shapely
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry


GRID_MM = 1e-2  # précision de calage : 10 microns, invisible à l'impression


def noded(lines: list[BaseGeometry], grid: float = GRID_MM) -> BaseGeometry:
    """Union des traits : coupe chaque trait à ses intersections (nœuds).

    Les coordonnées sont calées sur une grille fine pour que des sommets
    censés coïncider (calculés par des chemins différents) coïncident vraiment ;
    sinon ils créent des zones microscopiques.
    """
    geoms = [g.boundary if isinstance(g, Polygon) else g for g in lines]
    return shapely.union_all(shapely.set_precision(geoms, grid), grid_size=grid)


def regions_of(linework: BaseGeometry) -> list[Polygon]:
    """Zones fermées délimitées par les traits : ce que l'on peut colorier."""
    geoms = list(linework.geoms) if hasattr(linework, "geoms") else [linework]
    return list(shapely.polygonize(geoms).geoms)
