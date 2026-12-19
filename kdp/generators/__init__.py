"""Registre des générateurs de pages.

Un générateur est une fonction `(seed: int, params: dict) -> Page` enregistrée
sous un nom avec `@register("nom")`. Un livre les appelle par ce nom dans sa
fiche YAML.
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import Callable

from kdp.page import Page

Generator = Callable[[int, dict], Page]
_REGISTRY: dict[str, Generator] = {}


def register(name: str) -> Callable[[Generator], Generator]:
    def deco(fn: Generator) -> Generator:
        if name in _REGISTRY:
            raise ValueError(f"générateur déjà enregistré : {name}")
        _REGISTRY[name] = fn
        return fn

    return deco


def _load_all() -> None:
    for mod in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{mod.name}")


def get(name: str) -> Generator:
    if not _REGISTRY:
        _load_all()
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f"générateur inconnu : {name} (connus : {', '.join(sorted(_REGISTRY))})") from None


def available() -> list[str]:
    if not _REGISTRY:
        _load_all()
    return sorted(_REGISTRY)
