# Export SKP de persienne

Ce module génère un modèle 3D de persienne (volet à lames) et l'exporte au format SketchUp `.skp` à l'aide de **hew-cli**, l'outil en ligne de commande livré avec l'application [Hew](https://hew3d.com). L'export se fait sans interface graphique et sans paquet Python externe.

Ce document explique la logique de l'algorithme et les principes de conception, pour qui modifie le code (concepteur) comme pour qui génère des fichiers (utilisateur). Le but est de réappliquer ces principes à d'autres éléments paramétriques : grilles, cadres, claustras, garde-corps, etc.

---

## Vue d'ensemble

Le flux se compose de trois couches : les paramètres et les calculs (`logic.py`), la géométrie et sa validation (`skp_exporter.py`), puis la traduction en commandes Hew exécutées dans une seule transaction.

| Élément | Rôle | Entrée | Sortie |
|---|---|---|---|
| `Louver` (`logic.py`) | Lit, valide et convertit les paramètres, puis calcule les grandeurs dérivées | Dictionnaire de paramètres en cm et en degrés | Objets `params` (`LouverParams`) et `calc` (`LouverCalculations`) |
| `Louver.real_blade_count` | Donne le nombre de lames réellement créées | `Louver` | Entier |
| `_make_parts` | Construit les pièces locales (traverses et lames) et leur position | `Louver` | Liste de `(nom, sommets en cm, faces, translation en cm)` |
| `_prism_vertices_faces` | Construit un prisme extrudé selon X et vérifie qu'il est fermé | Profil YZ, longueur, translation | Sommets et faces |
| `_check_closed_oriented_mesh` | Vérifie que le maillage est fermé et cohérent | Faces | Liste d'erreurs, vide si le maillage est valide |
| `_build_commands` | Traduit les pièces en commandes Hew | Liste des pièces | Liste de commandes JSON-RPC |
| `_run_hew` | Écrit le script JSONL, appelle `hew-cli run`, remonte les erreurs | Requêtes | Aucune, ou une exception |
| `export_skp` | Point d'entrée public | `Louver`, chemin, version | Chemin du fichier créé |

---

## Principes de conception

Ces principes ne dépendent pas de la persienne. Ils constituent la base à réutiliser dans un autre projet.

### Séparer la saisie, les calculs et la géométrie

Les paramètres saisis par l'utilisateur sont convertis une seule fois en objets immuables (`LouverParams`, `@dataclass(frozen=True)`). Les grandeurs dérivées (cosinus, profondeur inclinée, biseau, nombre de lames) sont rassemblées dans `LouverCalculations`. La géométrie ne lit que ces objets et ne revient jamais sur la saisie brute. Un calcul ne peut donc pas être modifié par accident en cours de route.

### Nommer les paramètres d'après leur rôle physique

Le code interne utilise des noms métier (`stile_height`, `thickness`, `angle_deg`, `integrated_blades`), tandis que l'interface expose des clés plus techniques (`rail_height`, `blade_thickness`, `blade_angle`, `integrate_blades`). La conversion est faite une seule fois, dans `_parse_params`. Il est important de respecter cette correspondance lors de l'ajout de nouveaux paramètres.

### Calculer le nombre d'éléments à partir d'un espacement minimal

Plutôt que de demander à l'utilisateur le nombre de lames, le code déduit ce nombre d'un espacement minimal, puis répartit les lames uniformément sur la hauteur disponible. C'est un principe général : l'utilisateur donne une contrainte physique (hauteur, recouvrement), et le modèle en déduit la quantité d'éléments.

### Construire chaque pièce à l'origine, puis la placer

Chaque pièce est définie dans son repère local : section dans le plan YZ, extrusion le long de X. Sa position dans l'assemblage n'est qu'une translation appliquée à la fin. La forme peut ainsi être testée isolément, sans connaître sa place finale.

### Réutiliser les définitions identiques

Toutes les lames sont identiques. Une seule définition est créée dans Hew, puis instanciée par translation. Dans SketchUp, cela réduit la taille du fichier et permet de modifier un composant pour mettre à jour toutes ses copies.

### Valider avant d'exporter

Chaque prisme est vérifié avant tout appel à Hew : chaque arête doit être partagée par exactement deux faces, parcourue dans des sens opposés. Une erreur est signalée avec un message explicite.

### Isoler l'adaptateur d'export

Tout ce qui dépend de Hew se trouve dans `_build_commands`, `_run_hew` et `export_skp`. Hew travaille en mètres alors que le modèle est en centimètres : la conversion se fait uniquement à cet endroit. Pour changer d'outil, seule cette couche doit être réécrite.

### Échouer tôt, avec un message clair

Les valeurs invalides provoquent une exception en français (espacement non positif, moins de deux lames, profil dégénéré, extension incorrecte). Les erreurs renvoyées par Hew sont lues dans la réponse JSON-RPC, et le message d'explication est remonté tel quel.

---

## Algorithme pas à pas

### 1. Lecture des paramètres

`_parse_params` convertit chaque valeur en nombre flottant et regroupe les coordonnées d'origine dans un `Point3D`. Le drapeau `integrated_blades` n'est vrai que si la valeur vaut exactement `True`.

### 2. Calcul trigonométrique

L'angle est d'abord borné à l'intervalle [0,1 ; 89,9] degrés, pour éviter les cas dégénérés (angle nul ou droit). Les grandeurs suivantes sont ensuite calculées :

- `cos_a`, `sin_a`, `tan_a` : fonctions trigonométriques de l'angle ;
- `blade_bevel = thickness / cos_a` : biseau de lame, qui compense l'épaisseur vue dans la direction verticale ;
- `sloped_depth = stile_depth / cos_a` : profondeur d'une lame le long de son inclinaison ;
- `rail_bevel = stile_depth * tan_a` : décalage vertical de la traverse haute, qui suit l'inclinaison.

### 3. Espacement minimal et nombre de lames

L'espacement minimal brut vaut :

`spacing_raw = rail_bevel + blade_bevel - overlap`

Si cette valeur n'est pas strictement positive, une `ValueError` est levée. Le nombre de lames est ensuite :

`num_blades = ceil((max_height + blade_bevel - overlap) / spacing_raw) + 1`

Le `+ 1` compte la première lame. Il faut au moins deux lames, sinon une erreur est levée.

Le pas réel est enfin réparti sur toute la hauteur :

`vertical_spacing = (max_height + blade_bevel) / (num_blades - 1)`

Avec cette formule, la première lame commence à `stile_height - blade_bevel` et la dernière se termine à `stile_height + max_height`. Les lames couvrent donc exactement la hauteur utile entre les deux traverses.

### 4. Lames réellement créées

`real_blade_count` vaut `num_blades` si les lames ne sont pas intégrées, et `num_blades - 2` sinon. Dans ce second cas, la première et la dernière lame sont fondues dans les traverses : la géométrie des traverses est alors élargie de `blade_bevel`.

### 5. Géométrie des traverses

Deux traverses sont construites, basse et haute. Chacune est un prisme dont la section YZ est un quadrilatère de profondeur `stile_depth`. La traverse haute est réduite de `rail_bevel` et inclinée selon `tan_a`, puis tournée de 180° autour de X. Les traverses sont placées :

- la traverse basse à l'origine ;
- la traverse haute décalée de `stile_depth` en Y et de `max_height + 2 * stile_height` en Z.

### 6. Géométrie des lames

Une seule lame est définie : un prisme de section quadrilatère, avec un biseau d'entrée et une face inclinée. Ses instances sont placées à `stile_height - blade_bevel + i * vertical_spacing` en Z, pour les indices retenus.

### 7. Construction et validation d'un prisme

`_prism_vertices_faces` procède ainsi :

1. Le profil est orienté dans le sens antihoraire (`_ensure_ccw`).
2. Les sommets sont générés pour l'extrémité de départ, puis pour celle d'arrivée.
3. Les faces comprennent deux caps (le cap de départ est inversé pour pointer vers -X) et des quadrilatères latéraux.
4. Le maillage est vérifié. En cas d'échec, une `ValueError` détaille les arêtes en cause.

### 8. Traduction en commandes Hew

Pour chaque pièce, `_build_commands` procède ainsi :

- **Première occurrence d'un nom** : esquisse fermée dans le plan `x = 0`, extrusion sur la longueur de la pièce, création d'un composant, renommage et déplacement.
- **Occurrences suivantes** : placement d'une instance du composant existant par translation (`hew.component.place`).

### 9. Exécution et sauvegarde

Les commandes sont écrites dans un fichier JSONL temporaire, une requête JSON-RPC par ligne, puis exécutées par `hew-cli run`. La séquence est la suivante :

1. `hew.meta.hello` : négociation du protocole ;
2. `hew.doc.new` : nouveau document ;
3. `hew.doc.transact` : toutes les commandes dans une seule transaction ;
4. `hew.doc.save` : enregistrement en centimètres, au format choisi.

Si une réponse contient une erreur, une `RuntimeError` est levée avec le message de Hew.

---

## Utilisation

### Prérequis

- Python 3.10 ou plus récent, requis par les annotations `Mapping[str, Any] | None` et `str | Path`.
- L'application Hew installée, avec `hew-cli` accessible.
- Les fichiers `logic.py` et `skp_exporter.py` dans le même dossier.

`hew-cli` est recherché dans cet ordre :

1. la variable d'environnement `HEW_CLI` ;
2. le `PATH` système ;
3. l'emplacement habituel : `/Applications/Hew.app/...` sous macOS, `%LOCALAPPDATA%\Hew\hew-cli.exe` sous Windows.

### Lancement rapide

```bash
python skp_exporter.py persienne.skp
```

### Utilisation dans un script

```python
from logic import Louver
from skp_exporter import export_skp

louver = Louver({
    "origin_x": 60.0,
    "origin_y": 60.0,
    "origin_z": 60.0,
    "blade_length": 30.0,
    "blade_thickness": 1.2,
    "blade_angle": 48.192,
    "stile_depth": 3.5,
    "rail_height": 10.0,
    "max_height": 67.5,
    "overlap": 0.7,
    "integrate_blades": True,
})

print(louver.calc.num_blades, louver.real_blade_count)
export_skp(louver, "sorties/persienne.skp", version="skp2021")
```

### Paramètres

| Clé d'entrée | Unité | Attribut interne | Signification pour l'utilisateur |
|---|---|---|---|
| `origin_x`, `origin_y`, `origin_z` | cm | `params.origin` | Position du coin de référence de la persienne |
| `blade_length` | cm | `blade_length` | Longueur d'une lame, donc largeur de la persienne |
| `blade_thickness` | cm | `thickness` | Épaisseur d'une lame |
| `blade_angle` | degrés | `angle_deg` | Inclinaison des lames, bornée entre 0,1 et 89,9 |
| `stile_depth` | cm | `stile_depth` | Profondeur des traverses |
| `rail_height` | cm | `stile_height` | Hauteur des traverses |
| `max_height` | cm | `max_height` | Hauteur utile entre les traverses |
| `overlap` | cm | `overlap` | Recouvrement entre deux lames successives |
| `integrate_blades` | booléen | `integrated_blades` | Si vrai, les lames extrêmes sont fondues dans les traverses |
| `version` (export) | texte | n/a | Format `.skp` : `skp2017` par défaut, puis `skp2021`, `skp2026`, etc. |

Le fichier de sortie doit avoir l'extension `.skp`, sinon une `ValueError` est levée. Le dossier parent est créé s'il n'existe pas.

---

## Adapter ces principes à un autre cas

La démarche s'applique à tout élément formé de profils répétés :

- définir les paramètres de saisie, puis les grandeurs dérivées, dans des objets immuables ;
- déduire le nombre d'éléments d'une contrainte physique (espacement minimal, recouvrement), plutôt que de le demander directement ;
- construire une pièce à l'origine, avec une section et une extrusion ;
- transformer les pièces répétées en composants réutilisables, placés par translation ;
- valider le maillage avant export ;
- isoler la traduction vers l'outil cible dans une couche dédiée.

---

## Limites et points à vérifier

- **Recouvrement non garanti** : `vertical_spacing` est calculé après l'arrondi vers le haut du nombre de lames. Le pas réel peut donc être supérieur ou inférieur à `spacing_raw`, et le recouvrement effectif entre lames n'est pas strictement celui demandé. Il faut le vérifier sur des cas limites.
- **Bornage silencieux de l'angle** : un `blade_angle` hors de [0,1 ; 89,9] est corrigé sans avertissement. Un log serait préférable.
- **Booléen strict** : `integrate_blades` n'est pris en compte que s'il vaut exactement `True`. La valeur `1`, `"true"` ou `"oui"` est silencieusement interprétée comme `False`.
- **Méthode inutilisée** : `cm_to_in` convertit en pouces, alors que le projet travaille en centimètres. Elle n'est appelée nulle part et peut être supprimée.
- **Journalisation** : le `_ConsoleLogger` affiche les messages avec `print`. Il convient de le remplacer par le module `logging` dans un projet réel.
- **Commentaires hérités** : le code mentionne une version Ruby. Les commentaires sur le bornage de l'angle et le pas de la traverse doivent être relus en conséquence.
- **Validation partielle** : `_check_closed_oriented_mesh` s'arrête à la première face dégénérée, ce qui peut masquer d'autres erreurs.
- **Absence de tests** : il serait utile de tester séparément le calcul de `num_blades` et `vertical_spacing`, `_ensure_ccw`, `_check_closed_oriented_mesh` et `_make_parts`, avant tout appel à Hew.
- **Vérification du fichier** : le rendu du `.skp` dépend de la version de Hew. Une vérification manuelle dans SketchUp reste recommandée après une mise à jour.
