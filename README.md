![Version](https://img.shields.io/badge/version-1.0.11-blue)
![Platform](https://img.shields.io/badge/platform-SketchUp-orange)
![Language](https://img.shields.io/badge/language-Ruby-red)

## Aperçu du résultat
Voici un exemple de volume généré avec les paramètres par défaut):

<p align="center">
  <img src="assets/images/readme.png" alt="Rendu SketchUp Persienne à la Française" width="500">
</p>

# 🪵 Générateur de Persienne à la française pour SketchUp 

Plugin écrit en Ruby pour SketchUp qui génère automatiquement une persienne à la française, incluant les traverses hautes et basses.

Ce plugin automatise la création de séries de lames de persiennes. Plutôt que de dessiner et dupliquer manuellement chaque élément, l'utilisateur définit les dimensions, l'angle et la hauteur totale. Le plugin calcule alors dynamiquement le nombre de lames optimal et gère leur placement ainsi que celui des traverses structurelles.

## 📦 Installation

### Méthode Automatique  (Fichier .rbz)
1. Aller dans la section **Releases** de ce dépôt.
2. Télécharger le fichier `.rbz` le plus récent.
3. Dans SketchUp : `Fenêtre` $\rightarrow$ `Gestionnaire d'extensions` $\rightarrow$ `Installer l'extension`.
4. Sélectionner le fichier `.rbz`.


## 🚀 Fonctionnalités
<p align="center">
  <img src="assets/images/ui.png" alt="Rendu SketchUp Persienne à la Française" width="500">
</p>

- **Génération Paramétrique** : Contrôle sur la largeur, l'épaisseur, l'angle et le recouvrement des lames.
- **Calcul Dynamique** : Calcul automatique du nombre de lames et de l'espacement vertical basé sur la hauteur totale.
- **Options Structurelles** : Gestion des traverses (hautes et basses) avec option d'intégration des lames aux extrémités.
- **Validation Intégrée** : Système de vérification des saisies pour empêcher les valeurs aberrantes ou négatives avant la génération.
- **Conversion d'Unités** : Gestion transparente des conversions entre centimètres (Saisie UI) et pouces (API SketchUp).
- **Journalisation (Logging)** : Système de logs détaillé (`LouverLogger`) pour suivre le processus de génération et faciliter le débogage.
- **Persistance de Session** : Mémorisation des derniers paramètres utilisés pour un flux de travail accéléré.


<p align="center">
  <img src="assets/images/composants.png" alt="Composants" width="500">
</p>

## 📋 Prérequis
- **SketchUp 2020** ou version ultérieure.
- **Ruby** (intégré à SketchUp).

## 📄 Licence
Ce projet est distribué sous la licence MIT. Voir le fichier `LICENSE` pour plus de détails.

# EDIT:
Depuis la publication de ce plugin, des codes python et javascript ont vu le jour:

- [Lire le README du module Python](src/olw_louver_blade_python/README.md)
    
    Code python avec les mêmes fonctionnalités que celles du plugin sketchup permettant de visualiser et d'exporter le resultat dans les formats glb ou skp
    Il permet également d'exporter vers skraft en mode pilotage 

- [Lire le README du module WebGL](src/olw_louver_blade_py_webgl/README.md)
  