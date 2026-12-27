# Persienne française — génération et export 3D

Application en Python pour définir une persienne à lames inclinées, calculer sa structure, visualiser un aperçu 3D et, selon les modules d’export installés, produire des fichiers destinés à d’autres logiciels.

## Fonctionnalités

- Saisie graphique des dimensions, de l’origine, de l’angle et du recouvrement.
- Validation des champs et affichage des erreurs de saisie.
- Calcul du biseau des lames et des traverses, de la profondeur inclinée, de l’espacement vertical et du nombre de lames.
- Aperçu 3D avec les résultats des calculs.
- Option pour intégrer les lames d’extrémité aux traverses.
- Exports prévus vers GLB, STEP et SKP, ainsi qu’un envoi vers SKraft et une visualisation web, sous réserve que les modules correspondants soient présents et configurés.

## Utilisation

Lancer l’application depuis le dossier du projet :

```bash
python main.py
```

Dans la fenêtre de saisie :

1. Renseignez l’origine et les dimensions de la persienne.
2. Indiquez l’épaisseur, l’angle et le recouvrement des lames.
3. Choisissez si les lames d’extrémité doivent être intégrées.
4. Cliquez sur **Valider**. En cas de saisie invalide, l’application affiche une boîte de dialogue explicative.
5. Consultez l’aperçu 3D et les résultats. Utilisez les boutons disponibles pour lancer un export ou une visualisation.

Les valeurs par défaut sont définies dans `ui.py`. Les plages acceptées pour la plupart des dimensions y sont également configurées.

## Paramètres et unités

Les dimensions saisies et les résultats affichés dans l’interface sont exprimés en centimètres ; l’angle est exprimé en degrés. Les coordonnées de l’origine peuvent être positives ou négatives.

Le calcul borne l’angle utilisé entre **0,1° et 89,9°**. La validation de l’interface autorise actuellement une saisie de **0° à 89°** ; une saisie de 0° sera donc ajustée à 0,1° lors du calcul.

Le module SKP convertit les coordonnées de centimètres en pouces. Le module SKraft convertit les profils en millimètres.

## Organisation du code

| Fichier ou module | Rôle |
|---|---|
| `main.py` | Crée la fenêtre de saisie et coordonne validation, calculs et aperçu. |
| `ui.py` | Définit les champs, les valeurs par défaut et la validation des paramètres. Contient aussi `LouverUIHandler`, un gestionnaire d’orchestration distinct. |
| `logic.py` | Représente les paramètres et effectue les calculs géométriques de la persienne. |
| `geometry.py` | Construit les pièces pour l’aperçu Matplotlib et présente les résultats et les commandes d’export. |
| `glb_exporter.py` | Construit une scène avec `trimesh` et l’exporte au format GLB. |
| `skp_exporter.py` | Crée les définitions de pièces et leurs instances pour l’export SKP. |
| `skraft_exporter.py` | Envoie les profils de pièces à SKraft par MCP. |
| `skraft_profiles.py` | Produit et oriente les profils 2D dans le plan YZ pour SKraft. |

Les boutons d’export chargent les modules correspondants au moment de leur utilisation. Ainsi, l’absence d’un module d’export ne bloque pas nécessairement l’ouverture de l’aperçu, mais l’action associée échouera.

## Installation et dépendances

Prévoir Python, avec Tkinter disponible dans l’installation de Python. Les modules tiers visibles dans le code comprennent :

```bash
python -m pip install numpy matplotlib trimesh openskp anyio mcp
```

Cette commande installe les bibliothèques Python identifiées dans les fichiers transmis. La disponibilité et l’installation de Tkinter dépendent de la distribution de Python utilisée.

L’export SKraft nécessite également l’application SKraft et sa prise en charge de MCP. Le chemin de l’exécutable est actuellement défini directement dans `skraft_exporter.py` :

```text
C:\Program Files\Skraft\skraft.exe
```

Il faudra l’adapter si SKraft est installé ailleurs.

## Conception et méthode

Le projet suit une séparation en trois étapes : **saisie et validation**, **calculs métier**, puis **construction et présentation de la géométrie**. Le modèle `Louver` centralise les paramètres et résultats de calcul ; les modules de visualisation et d’export s’appuient ensuite sur ce modèle.

Les pièces sont décrites comme des profils dans le plan YZ extrudés suivant X. Cette représentation est réutilisée dans l’aperçu et certains exports, tandis que les profils SKraft disposent d’un module dédié qui vérifie et oriente les contours. Les exports SKP réutilisent une définition de composant pour les lames répétées.

## Retour d’expérience

Le découpage entre validation, calculs et géométrie rend le projet plus facile à comprendre et à tester qu’une implémentation réunissant toute la logique dans l’interface. La représentation commune des pièces sous forme de profils extrudés facilite aussi la comparaison des résultats entre aperçu et exports.

Les adaptations propres à chaque format restent toutefois une source de complexité : orientation des profils, transformations des traverses et conversions d’unités doivent être cohérentes. Il est utile de contrôler les profils et les dimensions dans chaque format exporté, et pas seulement dans l’aperçu 3D.

Une amélioration importante serait de centraliser les transformations géométriques communes, puis de les valider avec des tests couvrant les deux valeurs de l’option d’intégration, plusieurs angles et dimensions limites. Il serait également préférable de déplacer le chemin de SKraft et les autres réglages dépendant de la machine dans une configuration.

Enfin, `main.py` appelle directement la validation, `Louver` et l’aperçu ; le `LouverUIHandler` présent dans `ui.py` n’est pas utilisé par ce flux. La persistance des préférences et l’orchestration proposées par ce gestionnaire ne sont donc pas, d’après les fichiers transmis, raccordées à l’interface principale.

## Éléments à compléter ou vérifier

Les boutons de l’interface référencent aussi des modules STEP et de visualisation web qui n’étaient pas inclus dans les fichiers transmis : `step_exporter.py` et `web_visualizer.py`. L’export SKraft dépend en outre de `skraft_geometry_diagnostics.py`, également référencé mais non fourni. Vérifiez que ces modules existent dans le projet avant de considérer ces fonctions comme opérationnelles.

Ce README décrit l’implémentation à partir des fichiers transmis ; les versions exactes de Python et des dépendances restent à préciser.

# Comparaison des exports — construction géométrique

> Ce document compare les implémentations transmises de `skp_exporter`, `glb_exporter` et `skraft_exporter`. Le code de `step_exporter` n’a pas été fourni : sa méthode de construction ne peut donc pas être évaluée sans supposition. La comparaison STEP ci-dessous indique les points à examiner lorsque son fichier sera disponible.

## Vue d’ensemble

| Exporteur | Construction des pièces | Repère et unités | Contrôles géométriques observés |
|---|---|---|---|
| `skp_exporter` | Construit des prismes fermés à partir de profils YZ, de sommets et de faces. Crée une définition réutilisable pour les lames et place des instances. | Sommets locaux en cm ; conversions en pouces lors de la création des faces et translations. | Oriente les profils, refuse les profils dégénérés, contrôle que le maillage est fermé et que les arêtes sont correctement partagées. |
| `glb_exporter` | Construit une scène `trimesh`. Les profils sont extrudés en prismes ; les faces polygonales sont triangulées avant la création des maillages. | Coordonnées directement placées dans la scène, en cm selon les paramètres du modèle. | Triangulation des faces, mais aucun contrôle explicite de fermeture, d’orientation cohérente ou de dégénérescence des faces avant export. |
| `skraft_exporter` | Envoie chaque profil YZ à SKraft et lui demande de créer un prisme extrudé suivant X. | Les profils sont exprimés en coordonnées monde YZ, converties de cm en mm. L’origine X est fournie aux points ; l’extrusion reçoit la longueur en mm. | Vérifie que chaque profil possède quatre sommets distincts et une aire non nulle ; contrôle l’axe d’extrusion et le nombre de pièces créé. Le diagnostic compare ensuite bornes et volumes. |
| `step_exporter` | Code non transmis. | À vérifier dans son implémentation. | À vérifier : fermeture des solides, orientation, tolérances, unités, repère et validation après export. |

## Analyse par exporteur

### `skp_exporter`

L’export SKP construit les pièces comme des prismes extrudés selon X. Pour chaque pièce, il crée les sommets et les faces, vérifie l’orientation du profil dans le plan YZ, puis contrôle la cohérence du maillage : chaque arête doit être partagée par deux faces dans des sens opposés. Les faces d’extrémité sont orientées de manière à fermer le prisme.

Les sommets sont d’abord définis localement. Les traverses et les lames reçoivent ensuite une translation distincte. Les lames partagent une même définition de composant, placée plusieurs fois dans l’assemblage.

**Avantages**
- Les vérifications de fermeture et d’orientation détectent plusieurs erreurs avant l’écriture du fichier.
- La séparation entre définition locale et placement facilite la répétition des lames.
- Une définition unique pour les lames répétées peut réduire la duplication des géométries dans le modèle SketchUp.
- Le contrôle de l’extension du fichier et la création du dossier de destination rendent l’export plus robuste côté fichier.

**Inconvénients et points d’attention**
- L’implémentation construit explicitement sommets, faces, définitions et instances : elle est plus détaillée et plus sensible aux erreurs d’indexation qu’un exporteur qui délègue davantage la création du solide à une bibliothèque géométrique.
- La conversion cm → pouces est effectuée dans le code d’export ; une erreur de conversion ou une incohérence entre coordonnées locales et translations pourrait produire un modèle mal dimensionné ou mal placé.
- La validation confirme la cohérence topologique du prisme, mais ne vérifie pas à elle seule que la géométrie respecte les dimensions fonctionnelles attendues.
- Le code utilise `rotate_x` pour la traverse haute, puis oriente le profil. Il faut donc vérifier dans SketchUp que cette rotation et la translation produisent bien la position attendue pour les deux variantes de l’option d’intégration.

### `glb_exporter`

L’export GLB reprend une construction similaire par profils et extrusion. Les faces polygonales, notamment les faces de prisme, sont décomposées en triangles avant d’être données à `trimesh`. Les pièces sont ajoutées à une scène et colorées par face.

À la différence de l’export SKP, les sommets comprennent directement les translations de chaque pièce. Le modèle est donc construit en coordonnées de scène plutôt qu’avec des définitions locales accompagnées d’instances.

**Avantages**
- `trimesh` fournit une représentation de scène adaptée à l’export de maillages.
- La triangulation rend explicite la conversion des faces polygonales en triangles, format couramment utilisé par les maillages 3D.
- La scène permet de regrouper plusieurs pièces et de leur attribuer des couleurs.
- La construction reste simple à suivre : chaque pièce est convertie en maillage puis ajoutée à la scène.

**Inconvénients et points d’attention**
- La triangulation par éventail relie chaque triangle au premier sommet de la face. Elle convient aux faces convexes simples utilisées ici, mais n’est pas une méthode générale pour trianguler des polygones concaves.
- Le maillage est créé avec `process=False` et le code fourni ne vérifie pas explicitement sa fermeture, l’orientation des faces, ses normales ou l’absence de faces dégénérées.
- Les pièces répétées sont créées comme géométries distinctes plutôt que comme instances partageant une définition commune ; cela peut accroître la taille du fichier pour un grand nombre de lames.
- Les unités ne sont pas converties dans le module fourni. Il faut confirmer que le logiciel destinataire interprète correctement les coordonnées du GLB, et documenter l’unité attendue pour éviter les erreurs d’échelle.
- La logique de construction des prismes est dupliquée dans plusieurs modules. Une correction appliquée à un exporteur pourrait ne pas être reportée aux autres.

### `skraft_exporter`

L’export SKraft ne construit pas directement les faces 3D dans Python : il prépare des profils dans le plan YZ, les envoie à SKraft par MCP, puis utilise l’outil de prisme de SKraft pour les extruder selon X. Le module `skraft_profiles.py` oriente les profils afin que leur normale soit dirigée vers +X. Les coordonnées YZ sont des coordonnées monde, et les valeurs sont converties de centimètres en millimètres avant l’envoi.

Avant l’envoi, chaque profil est contrôlé : quatre sommets sont attendus, les sommets consécutifs ne doivent pas être identiques et l’aire doit être non nulle. L’export vérifie aussi le verrouillage de l’axe d’extrusion et détecte si une seule nouvelle pièce a été créée. Le rapport géométrique compare les bornes et le volume retournés par SKraft avec les valeurs calculées.

**Avantages**
- La construction s’appuie sur l’outil de prisme natif de SKraft plutôt que sur un maillage créé manuellement dans ce module.
- Les profils font l’objet de contrôles avant envoi, et leur orientation est normalisée.
- Le contrôle de l’axe d’extrusion protège contre une création suivant le mauvais axe.
- La comparaison des bornes et des volumes fournit un retour utile pour détecter les écarts entre géométrie prévue et géométrie produite.
- Le processus attend que SKraft soit prêt entre les opérations, ce qui tient compte du caractère interactif de l’application.

**Inconvénients et points d’attention**
- L’export dépend de SKraft, de son exécutable, de son interface MCP et de la disponibilité des outils attendus. Il est donc plus dépendant de l’environnement utilisateur que les exports autonomes.
- La création repose sur une séquence d’entrées simulées — activation de l’outil, sélection de l’axe, points, validation et longueur — qui peut être sensible à un changement du comportement de SKraft.
- Le code impose quatre sommets : cette règle correspond aux profils rectangulaires/trapézoïdaux actuels, mais limite la réutilisation pour des profils d’un autre nombre de sommets.
- Le rapport diagnostique contient un point à vérifier : il construit les bornes X attendues de `0` à la longueur, alors que les points envoyés à SKraft ont une coordonnée X égale à `origin.x`. Pour une origine X différente de zéro, les bornes attendues devraient probablement tenir compte de cette origine. Il convient de confirmer le repère monde renvoyé par SKraft avant de conclure à une erreur.
- Les rapports sont imprimés dans la console ; ils ne sont pas présentés dans l’interface graphique.
- L’export affiche les profils 2D avant l’envoi par défaut. Ce contrôle visuel est utile, mais ajoute une étape d’interaction et dépend de l’affichage Matplotlib.

### `step_exporter`

Le fichier `step_exporter.py` n’a pas été transmis. Il n’est donc pas possible de déterminer si l’export STEP construit des solides B-rep, convertit des maillages, délègue la géométrie à une bibliothèque CAO ou réutilise les profils et prismes des autres exporteurs.

Pour le comparer correctement, il faudra examiner :
- la manière dont les profils et les solides sont créés ;
- si les pièces sont des solides fermés ou des maillages ;
- comment l’orientation des faces et les normales sont gérées ;
- les unités et le repère appliqués ;
- les validations avant et après export ;
- la prise en charge des pièces répétées et des assemblages ;
- le comportement en cas de géométrie invalide ou de fichier de sortie existant.

## Comparaison des choix de conception

**Maillage contre solide construit par application.** GLB est exporté sous forme de scène de maillages triangulés. SKP construit explicitement des faces et instances via sa bibliothèque. SKraft délègue l’extrusion à l’application cible. Ces stratégies ne garantissent pas les mêmes propriétés : un maillage visuellement correct n’est pas automatiquement un solide CAO fermé et exploitable pour des opérations de fabrication.

**Géométrie locale contre coordonnées monde.** SKP conserve des sommets locaux et sépare les translations. GLB incorpore les translations dans les sommets. SKraft reçoit des profils déjà translatés en Y et Z, ainsi qu’une origine X. Ces différences compliquent les comparaisons automatisées et augmentent le risque d’écart sur les origines.

**Validations.** SKP possède les contrôles topologiques les plus explicites dans le code reçu. SKraft ajoute des contrôles de profil et une comparaison des résultats obtenus. GLB effectue moins de vérifications géométriques explicites avant écriture. Il serait utile de partager des tests communs : nombres de pièces, dimensions, limites spatiales et volumes attendus.

## Bilan

Les trois implémentations partagent le principe géométrique de base — profils de pièces extrudés suivant X — mais ne construisent pas le modèle de la même manière. SKP privilégie des solides de prisme contrôlés et des instances réutilisables ; GLB privilégie une scène de maillages triangulés ; SKraft délègue l’extrusion à l’application et compense cette dépendance par des contrôles de profils et un diagnostic après création.

Le principal risque transversal est la duplication des formules de profils et des transformations dans plusieurs exporteurs. Une évolution des calculs de traverses ou de lames pourrait entraîner des résultats différents selon le format si chaque module n’est pas mis à jour. Une amélioration serait de centraliser la génération des profils et les transformations communes, puis de laisser chaque exporteur convertir cette géométrie vers sa représentation cible. Il faudrait enfin comparer STEP sur la base de son code réel avant de le classer par rapport aux autres formats.

