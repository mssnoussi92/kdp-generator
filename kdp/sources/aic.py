"""Œuvres de l'Art Institute of Chicago (https://www.artic.edu/open-access).

Les images des œuvres du domaine public y sont publiées sous licence CC0 :
usage commercial permis, crédit demandé mais non obligatoire. On refuse toute
œuvre que l'API ne marque pas `is_public_domain`.

Règle de sélection du projet (à vérifier œuvre par œuvre) : artiste mort avant
1956 (domaine public en Europe) et œuvre publiée avant 1931 (domaine public aux
États-Unis).

Les fichiers sont gardés dans `$KDP_CACHE/aic` (par défaut `~/.cache/kdp/aic`) :
un livre se reconstruit à l'identique sans réseau.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

from PIL import Image

API = "https://api.artic.edu/api/v1/artworks/{id}?fields=id,title,artist_title,date_display,image_id,is_public_domain,credit_line"
IIIF = "https://www.artic.edu/iiif/2/{image_id}/full/{width},/0/default.jpg"
WIDTHS = (1686, 843)  # 1686 px n'est pas servi pour toutes les œuvres
USER_AGENT = "kdp-generator (open-access image fetch)"


def cache_dir() -> Path:
    root = Path(os.environ.get("KDP_CACHE", Path.home() / ".cache" / "kdp"))
    d = root / "aic"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def metadata(art_id: int) -> dict:
    path = cache_dir() / f"{art_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = json.loads(_get(API.format(id=art_id)))["data"]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


def fetch(art_id: int) -> tuple[Image.Image, dict]:
    meta = metadata(art_id)
    if not meta.get("is_public_domain") or not meta.get("image_id"):
        raise ValueError(f"aic:{art_id} ({meta.get('title')}) n'est pas une image du domaine public")
    img_path = cache_dir() / f"{art_id}.jpg"
    if not img_path.exists():
        last = None
        for w in WIDTHS:
            try:
                img_path.write_bytes(_get(IIIF.format(image_id=meta["image_id"], width=w)))
                break
            except OSError as e:  # urllib.error.HTTPError hérite d'OSError
                last = e
        else:
            raise RuntimeError(f"téléchargement impossible pour aic:{art_id} : {last}")
    info = {
        "title": meta.get("title", ""),
        "artist": meta.get("artist_title") or "",
        "date": meta.get("date_display") or "",
        "credit": "Art Institute of Chicago, CC0",
    }
    return Image.open(img_path).convert("RGB"), info
