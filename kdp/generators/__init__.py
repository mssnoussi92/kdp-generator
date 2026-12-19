"""Registre des générateurs de pages.

Un générateur est une fonction `(seed: int, params: dict, frame: Frame) -> Page`
enregistrée sous un nom avec `@register("nom")`. Un livre les appelle par ce nom
dans sa fiche YAML. `frame` est la zone utile réelle de la page, en mm.
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import Callable

from kdp.page import Frame, Page

Generator = Callable[[int, dict, Frame], Page]
_REGISTRY: dict[str, Generator] = {}
_loaded = False


def register(name: str) -> Callable[[Generator], Generator]:
    def deco(fn: Generator) -> Generator:
        if name in _REGISTRY:
            raise ValueError(f"générateur déjà enregistré : {name}")
        _REGISTRY[name] = fn
        return fn

    return deco


def _load_all() -> None:
    # Un indicateur, et non « registre vide » : un générateur enregistré ailleurs
    # (un test, un plugin) ne doit pas empêcher le chargement des modules intégrés.
    global _loaded
    if _loaded:
        return
    for mod in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{mod.name}")
    _loaded = True


def get(name: str) -> Generator:
    _load_all()
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f"générateur inconnu : {name} (connus : {', '.join(sorted(_REGISTRY))})") from None


def available() -> list[str]:
    _load_all()
    return sorted(_REGISTRY)
