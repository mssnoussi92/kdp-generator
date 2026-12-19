# kdp-generator

Livres de coloriage et d'activités pour Amazon KDP (broché), **générés entièrement
par code** : géométrie procédurale, sans IA générative, jusqu'aux PDF intérieur et
couverture prêts à envoyer.

## Démarrage

```bash
pip install -e '.[dev]'
kdp build books/rosaces.yaml      # → out/rosaces/interior.pdf, cover.pdf, previews/
kdp generators                    # liste des générateurs disponibles
pytest
```

## Architecture

Trois couches, du plus réutilisable au plus spécifique :

| Couche | Dossier | Rôle |
| --- | --- | --- |
| Primitives | `kdp/geom/` | briques géométriques partagées (symétries, pavages, graphes…), sans notion de page |
| Générateurs | `kdp/generators/` | un fichier par type de page : `(graine, paramètres) → Page` vectorielle en mm |
| Moteur de livre | `kdp/book/`, `kdp/render/` | gabarit KDP, mise en page recto/verso, contrôles qualité, PDF, couverture |

Un livre n'est pas du code : c'est une fiche YAML dans `books/` qui choisit des
générateurs, leurs paramètres, le format et la couverture.

Pipeline de `kdp build` :

1. chaque dessin est généré avec une graine déterministe (même fiche → même livre) ;
2. la séquence des pages est calculée (pages de titre, dessins au recto, versos
   blancs, solutions, complément jusqu'à 24 pages et nombre pair) ;
3. le nombre de pages fixe la marge intérieure KDP, donc l'échelle de chaque dessin ;
   chaque dessin est contrôlé à cette échelle (traits trop fins, zones trop petites
   pour un crayon, trop ou trop peu de zones) et régénéré avec une autre graine si besoin ;
4. ReportLab écrit l'intérieur (noir 100 % K, polices embarquées), pikepdf pose
   TrimBox et BleedBox ;
5. la couverture est construite avec l'épaisseur de dos calculée (CMYK, zone de
   code-barres réservée, texte de dos à partir de 79 pages) ;
6. les deux PDF sont contrôlés (dimensions, nombre de pages, polices embarquées),
   puis des aperçus PNG sont produits.

## Ajouter un générateur

```python
# kdp/generators/mon_motif.py
from kdp.generators import register
from kdp.page import Page, Stroke

@register("mon-motif")
def mon_motif(seed: int, params: dict) -> Page:
    ...  # construire des géométries shapely en mm
    return Page(strokes=[Stroke(lignes, width_mm=0.35)], size=(largeur, hauteur), regions=zones)
```

Un générateur ne connaît ni le format du livre ni KDP. S'il renvoie `regions`
(les zones à colorier, par exemple avec `kdp.geom.utils.regions_of`), le moteur
les contrôle. Pour un jeu, il renvoie aussi `solution` : le moteur regroupe les
solutions en fin de livre.

## Specs KDP

Les valeurs du gabarit sont dans `kdp/book/spec.py`, avec les liens vers l'aide KDP
d'où elles viennent. Celles qui n'y figurent pas sont marquées **HYPOTHÈSE**
(épaisseur de trait minimale, taille de la zone code-barres, surface minimale d'une
zone) et doivent être validées sur une copie d'épreuve.

## Polices

`assets/fonts/` contient DejaVu (licence Bitstream Vera, redistribuable, voir
`LICENSE-DejaVu.txt`).
