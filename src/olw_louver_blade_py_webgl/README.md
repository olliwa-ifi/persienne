# Persienne — configurateur et aperçu 3D

Application web de calcul et de visualisation 3D d’une persienne. La logique de calcul Python est exécutée dans le navigateur avec Pyodide, et la géométrie est affichée avec Three.js et WebGL.

## Fonctionnalités

- Formulaire de paramètres avec les champs suivants :
  - origine X, Y et Z;
  - hauteur totale et longueur des lames;
  - épaisseur, angle et recouvrement des lames;
  - profondeur et hauteur des traverses;
  - option d’intégration des extrémités des lames.
- Validation des données et calculs effectués par les modules Python chargés dans Pyodide.
- Aperçu 3D interactif avec rotation, zoom et déplacement de la caméra grâce à OrbitControls.
- Génération de plusieurs objets : chaque clic sur **Générer l’aperçu** ajoute un nouvel objet à la scène sans supprimer ceux qui sont déjà affichés.
- Bouton **Effacer puis générer l’aperçu** : efface les objets et les résultats précédents, puis calcule un nouvel aperçu avec les paramètres courants. Aucune confirmation n’est demandée.
- Résultats affichés pour le calcul le plus récent.
- Historique des actions avec l’heure et les paramètres utilisés ou modifiés lors des générations.
- Mise en page adaptative : paramètres à gauche, aperçu et résultats au centre, historique à droite. Sur les écrans plus étroits, les panneaux sont empilés.

## Structure du projet

```text
.
├── index.html
├── src/
│   ├── main.js
│   ├── ui.js
│   ├── viewer3d.js
│   └── styles.css
└── python/
    ├── logic.py
    └── validation.py
```

- `index.html` contient la structure de la page, le formulaire, l’aperçu et l’historique.
- `src/main.js` initialise Pyodide, charge les modules Python et coordonne les calculs et l’affichage.
- `src/ui.js` gère la lecture du formulaire, les résultats, les erreurs et l’historique des actions.
- `src/viewer3d.js` construit et affiche les modèles Three.js, gère la caméra et permet d’ajouter ou d’effacer les objets.
- `src/styles.css` définit l’apparence et la mise en page adaptative.
- `python/validation.py` valide et prépare les paramètres fournis par le formulaire.
- `python/logic.py` contient la logique de calcul et la classe `Louver`.

## Fonctionnement technique

Au démarrage, `src/main.js` charge `validation.py` et `logic.py` dans le système de fichiers virtuel de Pyodide. Les valeurs du formulaire sont ensuite transmises à Python au format JSON. Le résultat de `Louver.to_dict()` est également sérialisé en JSON afin que JavaScript puisse l’utiliser pour afficher les calculs et créer la géométrie 3D.

Dans `src/viewer3d.js`, les profils des lames et des traverses sont extrudés en prismes avec `THREE.BufferGeometry`. Chaque génération ajoute un groupe d’objets à la scène. Les contrôles OrbitControls permettent d’explorer le modèle.

L’historique est conservé dans la page pendant la session. Il indique l’heure de chaque action, les paramètres associés aux générations et les éventuelles erreurs de calcul.

## Lancer l’application en local

L’application doit être servie par un serveur HTTP, car le navigateur charge les fichiers Python avec `fetch`. À la racine du projet, lancez par exemple :

```bash
python -m http.server 8000
```

Puis ouvrez cette adresse dans un navigateur :

```text
http://localhost:8000
```

Une connexion Internet est nécessaire pour charger Pyodide et Three.js, importés depuis des CDN dans `index.html`.

## Utilisation

1. Attendez que le statut indique que Python WebAssembly est prêt.
2. Modifiez les paramètres du formulaire.
3. Cliquez sur **Générer l’aperçu** pour ajouter le modèle calculé à la scène.
4. Consultez les résultats du calcul le plus récent et les événements dans l’historique.
5. Cliquez sur **Effacer puis générer l’aperçu** pour vider la scène et les résultats, puis créer un modèle à partir des paramètres courants.

Un premier aperçu est généré automatiquement au chargement avec les valeurs initiales du formulaire. Le premier clic ultérieur sur **Générer l’aperçu** ajoute donc un autre objet, sauf si vous avez d’abord utilisé le bouton d’effacement.

## Déploiement

Le projet est un site statique et peut être hébergé sur GitHub Pages. Publiez les fichiers du projet en conservant leur structure et vérifiez que les chemins relatifs vers `src/` et `python/` fonctionnent depuis l’adresse publiée.

Le site doit être accessible en HTTPS pour le déploiement public. Pyodide et Three.js sont chargés depuis des CDN; le navigateur doit donc pouvoir accéder à ces services.

## Limites actuelles

Les fonctions d’export du programme Tkinter d’origine — GLB, STEP, SKP et SKraft — ne sont pas portées dans l’application web.

# Demo avec github pages
[Persienne WebGL](https://olliwa-ifi.github.io/persienne/)