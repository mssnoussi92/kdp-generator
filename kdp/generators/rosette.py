"""Rosaces à symétrie de rotation (mandalas géométriques).

Démonstration du contrat générateur → moteur. Le dessin est construit par
anneaux concentriques ; les rayons sont pris sur une grille régulière pour
éviter les quasi-tangences qui créent des zones trop petites pour un crayon.
"""

from __future__ import annotations

import math
import random

from shapely import affinity

from kdp.generators import register
from kdp.geom.symmetry import circle, petal, regular_polygon, rotated_copies, star_polygon
from kdp.geom.utils import noded, regions_of
from kdp.page import Frame, Line, Page


@register("rosette")
def rosette(seed: int, params: dict, frame: Frame | None = None) -> Page:
    rnd = random.Random(seed)
    R = float(params.get("radius_mm", 90))
    levels = int(params.get("levels", 7))
    width = float(params.get("line_mm", 0.35))
    n = rnd.choice(params.get("folds", [8, 10, 12, 16]))

    shapes = [circle(R, folds=n)]
    radii = [R * j / levels for j in range(1, levels + 1)]
    step = 2 * math.pi / n
    prev = 0.0
    for j, r in enumerate(radii):
        kind = rnd.choice(["star", "petals", "petals", "polygon", "circle"]) if j else "polygon"
        phase = rnd.choice([0.0, step / 2])
        if kind == "star" and j >= 2:
            k = rnd.choice([k for k in range(2, n // 2) if math.gcd(n, k) == 1] or [2])
            shapes += star_polygon(n, k, r, phase=phase)
            shapes.append(circle(r, folds=n))
        elif kind == "petals":
            w = min(2 * math.pi * (prev + r) / 2 / n * rnd.uniform(0.7, 1.2), 0.55 * (r - prev))
            p = affinity.rotate(petal(prev, r, w), phase, origin=(0, 0), use_radians=True)
            shapes += rotated_copies(p, n)
            shapes.append(circle(r, folds=n))
        elif kind == "polygon":
            shapes.append(regular_polygon(n, r, phase=phase).exterior)
        else:
            shapes.append(circle(r, folds=n))
        prev = r

    lines = noded(shapes)
    lines = affinity.translate(lines, R, R)
    return Page(
        items=[Line(lines, width_mm=width)],
        size=(2 * R, 2 * R),
        regions=regions_of(lines),
        meta={"generator": "rosette", "seed": seed, "folds": n},
    )
