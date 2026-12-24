# Export SKP de persienne

Ce module génère un modèle 3D de persienne (volet à lames) et l'exporte au format SketchUp `.skp` à l'aide de **hew-cli**, l'outil en ligne de commande livré avec l'application [Hew](https://hew3d.com). L'export se fait sans interface graphique et ne nécessite aucun paquet Python externe.

Ce document explique la logique de l'algorithme et les principes de conception, à la fois pour qui modifie le code (concepteur) et pour qui génère des fichiers (utilisateur). L'objectif est de pouvoir réappliquer ces principes à d'autres éléments paramétriques : grilles, cadres, claustras, garde-corps, etc.

---

## Vue d'ensemble

Le flux se déroule en trois étapes : on calcule la géométrie à partir de paramètres, on valide cette géométrie, puis on la traduit en commandes Hew exécutées dans une seule transaction.

| Élément | Rôle | Entrée | Sortie |
|---|---|---|---|
| `Louver` (module `logic`) | Porte les paramètres et les valeurs dérivées de la persienne | Dictionnaire de paramètres | Objets `params` et `calc` |
| `_make_parts` | Construit les pièces locales (traverses et lames) et leur position | `Louver` | Liste de `(nom, sommets en cm, faces, translation en cm)` |
| `_prism_vertices_faces` | Construit un prisme extrudé selon X et vérifie qu'il est fermé | Profil YZ, longueur, translation | Sommets et faces |
| `_check_closed_oriented_mesh` | Vérifie que le maillage est fermé et cohérent | Faces | Liste d'erreurs (vide si valide) |
| `_build_commands` | Traduit les pièces en commandes Hew | Liste des pièces | Liste de commandes JSON-RPC |
| `_run_hew` | Écrit le script JSONL, appelle `hew-cli run`, remonte les erreurs | Requêtes | Aucune, ou une exception |
| `export_skp` | Point d'entrée public | `Louver`, chemin, version | Chemin du fichier créé |

---

## Principes de conception

Ces principes sont indépendants de la persienne. Ils constituent la base à réutiliser dans un autre projet.

### Séparer les paramètres, les calculs et la sortie

Les paramètres saisis par l'utilisateur (dimensions, angle, espacements) sont distincts des grandeurs dérivées (profondeur inclinée, cosinus et sinus de l'angle, nombre de lames). Les dérivées sont calculées une seule fois dans `Louver.calc`, puis consommées par le générateur de géométrie. La géométrie ne dépend ainsi d'aucun détail de l'outil d'export.

### Construire chaque pièce à l'origine, puis la placer

Chaque pièce est d'abord définie dans son repère local, avec une section dans le plan YZ et une extrusion le long de X. Sa position dans l'assemblage n'est qu'une translation appliquée à la fin. Cette approche rend la géométrie facile à tester isolément et évite de mélanger forme et position.

### Réutiliser les définitions

Toutes les lames sont identiques. Le code ne crée donc qu'une seule définition (un composant) et des instances placées par translation. Dans SketchUp, cela réduit la taille du fichier et permet de modifier un composant pour mettre à jour toutes ses copies.

### Valider avant d'exporter

Avant tout appel à Hew, le maillage de chaque prisme est vérifié : chaque arête doit être partagée par exactement deux faces, parcourue dans des sens opposés. Une erreur est signalée avec un message explicite, ce qui évite d'envoyer une géométrie invalide à l'outil cible.

### Isoler l'adaptateur d'export

Tout ce qui dépend de Hew se trouve dans `_build_commands`, `_run_hew` et `export_skp`. Hew travaille en mètres alors que le modèle est en centimètres : la conversion est faite à cet endroit uniquement. Pour changer d'outil, seule cette couche doit être réécrite.

### Échouer tôt et clairement

Les erreurs de paramètres (profil dégénéré, `x_end <= x_start`, extension absente) lèvent des exceptions avec un message en français. Les erreurs renvoyées par Hew sont lues ligne par ligne dans la réponse JSON-RPC, et le message d'explication est remonté tel quel.

---

## Algorithme pas à pas

### 1. Calcul des grandeurs dérivées

À partir des paramètres, `Louver` fournit notamment :

- `sloped_depth` : profondeur d'une lame, mesurée le long de son inclinaison ;
- `cos_a` et `sin_a` : cosinus et sinus de l'angle `blade_angle` ;
- `tan_a` : tangente de cet angle, utilisée pour incliner la traverse haute ;
- `blade_bevel` et `rail_bevel` : biseaux qui assurent le raccord entre lames et traverses ;
- `num_blades` : nombre de lames, et `vertical_spacing` : pas vertical entre deux lames.

### 2. Géométrie des traverses

Il y a deux traverses, basse et haute. Chacune est un prisme dont la section YZ est un quadrilatère de hauteur `stile_height` et de profondeur `stile_depth`. La traverse haute reçoit une légère réduction (`rail_bevel`) et une inclinaison (`tan_a`). Elle est ensuite tournée de 180° autour de X, ce qui la fait pivoter sans modifier son profil. Les deux traverses sont placées :

- la traverse basse à `origin` ;
- la traverse haute décalée en Y de `stile_depth` et en Z de `max_height + 2 * stile_height`.

### 3. Géométrie des lames

Une lame est un prisme de section quadrilatère, avec un biseau à l'entrée et une face inclinée de `blade_angle`. Une seule définition locale est calculée. Les positions sont :

- `start_z = stile_height - blade_bevel` pour la première lame ;
- puis un pas de `vertical_spacing` entre chaque lame.

Si `integrated_blades` est vrai, la première et la dernière lame sont intégrées aux traverses et ne sont pas créées séparément (`range(1, num_blades - 1)`). Sinon, toutes les lames sont générées.

### 4. Construction et validation d'un prisme

`_prism_vertices_faces` procède ainsi :

1. Le profil est orienté dans le sens antihoraire (`_ensure_ccw`) afin que les normales restent cohérentes. Une rotation de 180° conserve cette orientation.
2. Les sommets sont générés pour l'extrémité de départ (`x_start`) puis celle d'arrivée (`x_end`).
3. Les faces sont composées de deux caps (le cap de départ est inversé pour pointer vers -X) et de quadrilatères latéraux.
4. Le maillage est vérifié. En cas d'échec, une `ValueError` détaille les arêtes problématiques.

### 5. Traduction en commandes Hew

Pour chaque pièce, `_build_commands` procède ainsi :

- **Première occurrence d'un nom** : création d'une esquisse fermée dans le plan `x = 0`, extrusion sur la longueur de la pièce, création d'un composant, renommage et déplacement vers sa position.
- **Occurrences suivantes** : placement d'une instance du composant existant avec une translation (`hew.component.place`).

Le profil est récupéré en prenant la première moitié des sommets, qui correspond à la section de départ. La longueur est déduite de la différence entre les deux extrémités.

### 6. Exécution et sauvegarde

Toutes les commandes sont écrites dans un fichier JSONL temporaire, une requête JSON-RPC par ligne, puis exécutées par `hew-cli run`. La séquence est :

1. `hew.meta.hello` : négociation du protocole ;
2. `hew.doc.new` : nouveau document ;
3. `hew.doc.transact` : toutes les commandes dans une seule transaction, annulable d'un bloc ;
4. `hew.doc.save` : enregistrement en centimètres, au format choisi.

Si une réponse contient une erreur, une `RuntimeError` est levée avec le message de Hew. Si le code de retour est non nul, la sortie d'erreur est affichée.

---

## Utilisation

### Prérequis

- Python 3.10 ou plus récent (la syntaxe `str | Path` l'exige).
- L'application Hew installée, avec `hew-cli` accessible.
- Le module `logic.py` contenant la classe `Louver`.

`hew-cli` est recherché dans cet ordre :

1. la variable d'environnement `HEW_CLI` ;
2. le `PATH` système ;
3. l'emplacement habituel : `/Applications/Hew.app/...` sur macOS, `%LOCALAPPDATA%\Hew\hew-cli.exe` sous Windows.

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
    "blade_angle": 48.192,
    "stile_depth": 3.5,
    "max_height": 67.5,
    "integrate_blades": True,
})

export_skp(louver, "sorties/persienne.skp", version="skp2021")
```

### Paramètres principaux

| Paramètre | Unité | Signification pour l'utilisateur |
|---|---|---|
| `origin_x`, `origin_y`, `origin_z` | cm | Position du coin de référence de la persienne dans le modèle |
| `blade_length` | cm | Longueur d'une lame, donc largeur de la persienne |
| `blade_angle` | degrés | Inclinaison des lames, qui contrôle l'occultation et la ventilation |
| `stile_depth` | cm | Profondeur des traverses |
| `stile_height` | cm | Hauteur des traverses |
| `max_height` | cm | Hauteur utile entre les traverses |
| `integrate_blades` | booléen | Si vrai, les lames extrêmes sont fondues dans les traverses |
| `version` | texte | Version du format `.skp` : `skp2017` par défaut, puis `skp2021`, `skp2026`, etc. |

Le fichier de sortie doit avoir l'extension `.skp`, sinon une `ValueError` est levée. Le dossier parent est créé s'il n'existe pas.

---

## Adapter ces principes à un autre cas

La même démarche s'applique à un autre élément à base de profils répétés :

- définir les paramètres de saisie et les grandeurs dérivées séparément ;
- construire une pièce à l'origine, avec une section et une extrusion ;
- identifier les pièces répétées et les transformer en composants réutilisables ;
- placer chaque instance par translation (et rotation si nécessaire) ;
- valider le maillage avant export ;
- isoler la traduction vers l'outil cible dans une couche dédiée.

---

## Limites et points à vérifier

- Le module `logic.py` n'était pas fourni. Il faut vérifier que les clés du bloc `__main__` (par exemple `integrate_blades`) correspondent bien à celles attendues par `Louver`. Le code utilise `integrated_blades` en interne.
- Le fichier ne contient pas de tests. Il serait utile de tester séparément `_signed_area_yz`, `_ensure_ccw`, `_check_closed_oriented_mesh` et `_make_parts`, avant tout appel à Hew.
- La validation du maillage s'arrête à la première erreur de face dégénérée. Elle peut donc masquer d'autres problèmes.
- Le format de la sortie dépend de la version de Hew installée. Une vérification manuelle du `.skp` dans SketchUp reste recommandée après une mise à jour.
