# kdp-generator

Livres de coloriage et d'activités pour Amazon KDP (broché), **générés entièrement
par code** : géométrie procédurale, sans IA générative, jusqu'aux PDF intérieur et
couverture prêts à envoyer.

## Démarrage

```bash
pip install -e '.[dev]'
kdp build books/rosaces.yaml             # → out/rosaces/interior.pdf, cover.pdf, previews/
kdp build books/mosaiques-oeuvres.yaml   # mosaïques par numéros tirées d'œuvres (réseau au 1er build)
kdp generators                           # liste des générateurs disponibles
pytest
```

## Architecture

Trois couches, du plus réutilisable au plus spécifique :

| Couche | Dossier | Rôle |
| --- | --- | --- |
| Primitives | `kdp/geom/` | briques géométriques partagées (symétries, pavages, graphes…), sans notion de page |
| Générateurs | `kdp/generators/` | un fichier par type de page : `(graine, paramètres, zone utile) → Page` vectorielle en mm |
| Moteur de livre | `kdp/book/`, `kdp/render/` | gabarit KDP, mise en page recto/verso, contrôles qualité, PDF, couverture |

Un livre n'est pas du code : c'est une fiche YAML dans `books/` qui choisit des
générateurs, leurs paramètres, le format et la couverture. Une section donne soit
`count` dessins tirés au hasard, soit une liste `items` (un dessin par élément,
par exemple une œuvre par page).

`kdp/sources/` fournit les images des générateurs qui partent d'une œuvre :
`aic:<id>` pour une œuvre du domaine public de l'Art Institute of Chicago (images
CC0, refusée si l'API ne la marque pas `is_public_domain`, gardée en cache dans
`~/.cache/kdp/aic` ou `$KDP_CACHE/aic`), ou un chemin de fichier local.

Pipeline de `kdp build` :

1. le nombre de pages fixe la marge intérieure KDP, donc la zone utile passée aux
   générateurs : on l'estime, on génère, puis on régénère si la marge réelle diffère ;
   chaque dessin a une graine déterministe (même fiche → même livre) ;
2. la séquence des pages est calculée (pages de titre, dessins au recto, versos
   blancs, solutions, complément jusqu'au minimum du papier et à un nombre pair) ;
   le build échoue s'il y a plus de 4 pages blanches consécutives au début ou au
   milieu, ou plus de 10 à la fin (règle KDP) ;
3. chaque dessin et sa solution sont contrôlés à leur échelle d'impression (traits
   de moins de 0,75 pt, textes de moins de 7 pt, gris de moins de 10 %, couleur dans
   un intérieur noir et blanc, numéros qui débordent de leur zone, zones trop petites,
   page 1:1 plus grande que la zone utile) et régénérés avec une autre graine si besoin ;
4. ReportLab écrit l'intérieur (noir 100 % K, polices embarquées), pikepdf pose
   TrimBox et BleedBox ;
5. la couverture est construite avec l'épaisseur de dos calculée (CMYK, zone de
   code-barres réservée, texte de dos à partir de 79 pages et seulement s'il atteint
   7 pt ; sinon le dos reste vide, avec un avertissement) ;
6. les deux PDF sont contrôlés (dimensions, nombre de pages, polices embarquées),
   puis des aperçus PNG sont produits.

## Ajouter un générateur

```python
# kdp/generators/mon_motif.py
from kdp.generators import register
from kdp.page import Frame, Label, Line, Page

@register("mon-motif")
def mon_motif(seed: int, params: dict, frame: Frame) -> Page:
    ...  # construire des géométries shapely en mm
    return Page(items=[Line(lignes, width_mm=0.35)], size=(largeur, hauteur), regions=zones)
```

Le contrat (`kdp/page.py`) :

- `frame` donne la zone utile réelle de la page, en mm (marges KDP retirées) ;
- une `Page` est faite d'éléments typés : `Fill` (aplat), `Line` (trait, épaisseur
  imprimée) et `Label` (texte en points, avec `within` : la zone qui doit le
  contenir) ; le moteur les dessine toujours dans l'ordre surfaces, traits, textes ;
- `scalable=True` (défaut) : le dessin est agrandi pour remplir la zone utile ;
  `scalable=False` : impression 1:1, la page doit tenir dans `frame` (indispensable
  dès qu'il y a des numéros de 7 pt) ; `rotation=90` pour une page à l'italienne ;
- `regions` : les zones à colorier, contrôlées par le moteur ; `solution` : la page
  regroupée en fin de livre ; `colored` : une version en couleur, utilisable en
  couverture (`cover.art.layer: colored`).

## Mosaïques tirées d'œuvres (`mosaic-art`)

L'image est découpée en tesselles d'environ 3,6 mm qui suivent les contours (SLIC
sur une trame de 8 pixels par mm), chaque tesselle prend la couleur majoritaire de
ses pixels dans une palette de 36 couleurs nommées (`kdp/geom/palette.py`), puis
une tesselle trop petite pour son numéro de 7 pt est fusionnée avec une voisine, de
même couleur si possible (`kdp/geom/tessellate.py`). Les numéros vont de 1 (couleur
la plus fréquente de la page) au plus rare ; les numéros à deux chiffres sont
resserrés à 75 % en largeur, toujours en 7 pt. Environ 10 s par page.

Choix d'œuvres : domaine public en Europe (artiste mort avant 1956) et aux
États-Unis (publiée avant 1931). Les estampes japonaises, les affiches et les
portraits à aplats donnent les meilleurs résultats ; les traits fins et le
pointillisme se perdent.

## Specs KDP

Les valeurs du gabarit sont dans `kdp/book/spec.py`, avec les liens vers l'aide KDP
d'où elles viennent (nombre de pages par papier, trait de 0,75 pt, corps de 7 pt,
gris de 10 %, pages blanches consécutives). Celles qui n'y figurent pas sont
marquées **HYPOTHÈSE** (taille de la zone code-barres, surface minimale d'une zone)
et doivent être validées sur une copie d'épreuve. Le papier « groundwood » n'est
pas encore pris en charge.

## Polices

`assets/fonts/` contient DejaVu (licence Bitstream Vera, redistribuable, voir
`LICENSE-DejaVu.txt`).
