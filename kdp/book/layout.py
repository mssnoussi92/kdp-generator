"""Séquence des pages du livre : pages fixes, dessins, versos blancs, solutions."""

from __future__ import annotations

from dataclasses import dataclass

from kdp.book.config import BookConfig
from kdp.book.spec import MAX_BLANK_RUN, MAX_BLANK_RUN_END, min_pages
from kdp.page import Page


@dataclass
class Slot:
    kind: str  # title | copyright | art | blank | solutions_title | solution
    page: Page | None = None
    item: int | None = None  # rang du dessin dans le livre (pour régénérer)
    label: str = ""


def sequence(cfg: BookConfig, arts: list[Page]) -> list[Slot]:
    slots: list[Slot] = [Slot(k) for k in cfg.front_matter]

    def to_recto():
        if len(slots) % 2:  # l'indice pair (0, 2, …) est un recto
            slots.append(Slot("blank"))

    for i, page in enumerate(arts):
        if cfg.blank_backs:
            to_recto()
        slots.append(Slot("art", page, item=i))
        if cfg.blank_backs:
            slots.append(Slot("blank"))

    solved = [(i, p.solution) for i, p in enumerate(arts) if p.solution is not None]
    if solved:
        to_recto()
        slots.append(Slot("solutions_title"))
        for i, sol in solved:
            slots.append(Slot("solution", sol, item=i, label=f"Solution {i + 1}"))

    while len(slots) < min_pages(cfg.paper) or len(slots) % 2:
        slots.append(Slot("blank"))
    return slots


def blank_run_problems(slots: list[Slot]) -> list[str]:
    """Règle KDP : au plus 4 pages blanches consécutives au début ou au milieu,
    au plus 10 à la fin."""
    problems, run, start = [], 0, 0
    for i, s in enumerate(slots + [Slot("end")]):
        if s.kind == "blank":
            if run == 0:
                start = i
            run += 1
            continue
        if run:
            at_end = s.kind == "end"
            limit = MAX_BLANK_RUN_END if at_end else MAX_BLANK_RUN
            if run > limit:
                where = "à la fin" if at_end else f"à partir de la page {start + 1}"
                problems.append(f"{run} pages blanches consécutives {where} (KDP : {limit} au plus)")
        run = 0
    return problems
