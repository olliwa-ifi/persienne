<<<<<<< HEAD
# Comparaison entre deux méthodes différentes pour piloter skraft  
=======
>>>>>>> 30386ae7b38a81bf42b5d1e1a304f795f0c2354f
Le **cycle de vie de SKraft** : `stdio` avec `--mcp --remote` ne signifie pas nécessairement que le script possède ou démarre une instance autonome. Dans ton cas, cette commande se connecte à une instance SKraft existante. Le script peut tenter de lancer SKraft avec `SKRAFT_CONTROL=1` si aucune instance ne répond, mais il doit ensuite vérifier que la connexion MCP fonctionne.

| Aspect | HTTP local | MCP stdio avec `--remote` |
|---|---|---|
| **Connexion** | Lit `current.port` et `{port}.token`, puis appelle `http://127.0.0.1:<port>/call`. | Lance `skraft.exe --mcp --remote` et échange avec le processus par stdio ; cette commande se raccorde à l’instance distante locale existante. |
| **Démarrage de SKraft** | Suppose que le serveur HTTP de SKraft fonctionne déjà. Le script ne le démarre pas. | Peut être intégré au script qui démarre SKraft si nécessaire. Attention : démarrer le client MCP ne garantit pas à lui seul que SKraft démarre. Il faut gérer l’échec de connexion, lancer SKraft avec `SKRAFT_CONTROL=1`, puis établir ou rétablir la session MCP. |
| **Accès à plusieurs clients** | Adapté à plusieurs clients qui partagent le serveur déjà actif. | Chaque client a sa session stdio, mais les opérations agissent sur l’instance SKraft à laquelle `--remote` se raccorde. |
| **Authentification et exposition** | Utilise le jeton Bearer et `X-Skraft`. `127.0.0.1` limite la connexion à la boucle locale, sous réserve de la configuration réelle du serveur. Il faut protéger le jeton et éviter de le journaliser. | Pas de jeton HTTP à lire ou transmettre par le script. La communication utilise les flux locaux du processus, mais le script lance l’exécutable avec les droits de l’utilisateur courant. |
| **Robustesse du code montré** | `urlopen(req)` n’a pas de délai d’attente ; un appel peut donc bloquer. Le script lit le port et le jeton une seule fois et ne traite pas explicitement les fichiers absents, expirés ou mal formés. | Le script a un délai de requête MCP et une boucle de disponibilité bornée. Mais la gestion de lancement n’est pas complète si l’établissement de la session stdio échoue avant d’arriver à `wait_ready()`. |
| **Document de modélisation** | Il faut créer ou sélectionner un document avant `tool.input`. L’outil découvert est `app.docs` avec `action="new"` pour en créer un. | Même prérequis : appeler `app_docs` avec `{"action": "new"}` avant `tool_input`, ou réutiliser un document existant. |

Dans le script HTTP fourni, ajoute donc la création du document avant le dessin et un délai d’attente HTTP. Par exemple :

```python
with urllib.request.urlopen(req, timeout=30) as r:
    body = r.read()
```

Puis, avant `tool.input` :

```python
skraft("app.docs", action="new")
skraft("tool.input", inputs=[...])
skraft("app.wait", idle=True, timeout_ms=120000)
```

Pour comparer les transports, les opérations doivent être équivalentes. Les noms d’outils diffèrent selon la forme utilisée (`tool.input` côté HTTP, `tool_input` côté MCP), mais le dessin doit suivre le même ordre, avec les mêmes paramètres, le même traitement du document et une attente après l’opération. Dans le script HTTP, la requête envoie les gestes groupés en une seule invocation ; c’est aussi ce que fait l’appel MCP `tool_input` avec une liste `inputs`.

**Choix pratique :** garde stdio si le script doit prendre en charge le démarrage de SKraft ; choisis HTTP si SKraft est déjà actif et que des clients doivent partager l’instance. Dans les deux cas, le code doit explicitement créer ou sélectionner le document et borner ses attentes.