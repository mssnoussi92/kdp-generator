"""Fiche livre (YAML) : tout ce qui définit un livre, sans code."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from kdp.book.spec import MIN_FONT_PT, MIN_LINE_PT, Paper


@dataclass
class Section:
    """Une suite de dessins d'un même générateur.

    `items` (facultatif) donne un dessin par élément : chaque élément complète
    `params` (par exemple une œuvre différente par page). Sinon, `count` dessins
    sont tirés avec des graines différentes.
    """

    generator: str
    count: int = 0
    params: dict = field(default_factory=dict)
    items: list[dict] | None = None

    def __post_init__(self):
        if self.items is not None:
            self.count = len(self.items)
        if self.count <= 0:
            raise ValueError(f"section {self.generator} : count ou items requis")

    def params_for(self, k: int) -> dict:
        return {**self.params, **(self.items[k] if self.items else {})}


@dataclass
class QAConfig:
    min_line_mm: float = MIN_LINE_PT * 25.4 / 72  # 0,75 pt (aide KDP)
    min_label_pt: float = MIN_FONT_PT
    min_region_mm2: float = 4.0  # HYPOTHÈSE : zone de 2 x 2 mm, adultes
    min_regions: int = 0
    max_regions: int = 100_000
    max_attempts: int = 25


@dataclass
class CoverConfig:
    background: list[float] = field(default_factory=lambda: [0, 0, 0, 0])  # CMYK 0..1
    ink: list[float] = field(default_factory=lambda: [0, 0, 0, 1])
    art_generator: str | None = None
    art_params: dict = field(default_factory=dict)
    art_seed: int = 1
    art_color: list[float] | None = None  # None : couleurs du dessin
    art_layer: str = "page"  # page | colored (version en couleur fournie par le générateur)
    back_text: str = ""


@dataclass
class BookConfig:
    title: str
    sections: list[Section]
    subtitle: str = ""
    author: str = ""
    seed: int = 1
    trim: tuple[float, float] = (8.5, 11.0)
    paper: Paper = Paper.WHITE
    bleed: bool = False
    front_matter: list[str] = field(default_factory=lambda: ["title", "copyright"])
    blank_backs: bool = True  # un dessin par recto, verso blanc
    copyright_text: str = ""
    qa: QAConfig = field(default_factory=QAConfig)
    cover: CoverConfig = field(default_factory=CoverConfig)

    @classmethod
    def load(cls, path: str | Path) -> "BookConfig":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, d: dict) -> "BookConfig":
        d = dict(d)
        fmt = d.pop("format", {}) or {}
        cover = d.pop("cover", {}) or {}
        art = cover.pop("art", None)
        if art:
            cover.update(
                art_generator=art["generator"],
                art_params=art.get("params", {}),
                art_seed=art.get("seed", 1),
                art_color=art.get("color"),
                art_layer=art.get("layer", "page"),
            )
        return cls(
            sections=[Section(**s) for s in d.pop("sections")],
            trim=tuple(fmt.get("trim", (8.5, 11.0))),
            paper=Paper(fmt.get("paper", "white")),
            bleed=bool(fmt.get("bleed", False)),
            qa=QAConfig(**(d.pop("qa", {}) or {})),
            cover=CoverConfig(**cover),
            **d,
        )
