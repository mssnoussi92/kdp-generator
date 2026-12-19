"""Sources d'images pour les générateurs qui partent d'une œuvre existante.

Une référence est soit `aic:<id>` (œuvre du domaine public de l'Art Institute
of Chicago, téléchargée puis gardée en cache), soit un chemin de fichier local.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from kdp.sources import aic


def load_image(ref: str) -> tuple[Image.Image, dict]:
    """Image et métadonnées (title, artist, date, credit) d'une référence."""
    if ref.startswith("aic:"):
        return aic.fetch(int(ref.split(":", 1)[1]))
    path = Path(ref)
    if not path.exists():
        raise FileNotFoundError(f"image introuvable : {ref}")
    return Image.open(path).convert("RGB"), {"title": path.stem, "artist": "", "date": "", "credit": ""}
