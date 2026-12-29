# Langues, pays et fonctionnement

[English version](ARCHITECTURE.en.md)

## Un moteur, des ressources

| Fichier | Rôle |
|---|---|
| `disque.py` | Lit le GEDCOM et les notes, calcule les Sosa, masque les vivants, assemble la page |
| `gabarit.html` | Dessin, filtres, fiches et recherche |
| `dossiernotes.js` | Dossier de notes Obsidian facultatif, depuis la page |
| `carnet.py`, `mesenquetes.js` | Carnet d’enquêtes : ligne de commande et saisie dans la page |
| `coherence.py`, `coherence.js` | Contrôles de cohérence et doublons potentiels, puis leur affichage |
| `export/` | [Impression, SVG et PDF](EXPORT.md) : script et police embarqués dans la page |
| `i18n/<code>.json` | Textes d’une langue : console, interface, dates, libellés des notes |
| `catalogues/<pays>.json` | Événements d’un pays, plus `int.json` pour l’international |
| `catalogues/territoires.json` | Territoires et dates de rattachement |

La page générée embarque toutes les langues et tous les catalogues : aucun accès réseau. Les données y sont indépendantes de la langue (dates GEDCOM brutes, statuts `priority`, `check`, `waiting`, `resolved`, `deadend`, champs `objective`, `evidence`, `question`, `next_action`, `checked`).

## Ajouter une langue

Copiez `i18n/fr.json` vers `i18n/<code>.json`, traduisez, relancez les tests. La langue apparaît dans la question de démarrage, l’option `--<code>` et la liste de la page. Le français est la référence : une clé absente s’affiche en français, et les tests signalent toute clé ou variable manquante. Les pluriels suivent les règles de `meta.locale` (`_one`, `_other` et, si la langue en a besoin, `_two`, `_few`, `_many`). Les noms d’événements et de territoires se traduisent dans les catalogues ; à défaut, le français s’affiche.

## Ajouter un pays ou un événement

Créez `catalogues/<pays>.json` avec `id`, `order`, `labels`, `events` et, pour reprendre un événement défini ailleurs, `include`. Chaque événement a un identifiant stable, des années `from` et `to`, des libellés, une `source` et un périmètre `scope` :

- `{"states": ["FR"]}` : lieux relevant de cet État pendant l’événement ;
- `{"territories": ["belgium"]}` : lieux situés dans cet espace géographique, quel que soit l’État ;
- `{"all": true}` : événement international.

Puis régénérez les démos avec `python3 outils/demos.py`.

## Limites des territoires

La situation d’un lieu repose sur son texte, à l’année près. Seuls les rattachements listés dans `territoires.json` sont connus : ils couvrent les principaux changements de frontière utiles aux catalogues fournis, pas toute l’histoire. Un lieu non reconnu, une année non couverte ou « Ville, France » sans département avant 1945 sont déclarés incertains, et l’utilisateur décide. Un ensemble partiellement concerné reste incertain (« Lorraine » sans département entre 1871 et 1918, Alpes-Maritimes avant 1860).

## Service local de modification

`notes_obsidian.py` contient les règles de lecture et d’écriture des notes, communes à `disque.py` et `compagnon.py`. Le service n’écoute que sur 127.0.0.1, ouvre la session par un lien à usage unique, puis exige cookie `HttpOnly`, hôte et origine exacts et jeton propre à la page. Les requêtes désignent un centre, un Sosa et une personne ; les chemins sont déduits par le serveur. `edition.html` est ajouté à la page servie seulement : **disque.html** ne contient ni panneau ni secret.

Avant d’écrire : empreinte des deux notes et du GEDCOM, relecture du résultat, refus des liens symboliques, copie vérifiée, puis remplacement atomique. Limites : les cookies ne distinguent pas les ports, un programme malveillant tournant sur le même ordinateur n’est pas écarté ; un bref intervalle subsiste entre le dernier contrôle et le remplacement ; le remplacement peut perdre des métadonnées propres au système (étiquettes, date de création).

## Lancement sans terminal et navigateur

Les démos s’ouvrent d’un double-clic. Pour son propre arbre, `lancer.command` et `lancer.bat` évitent de taper une commande, mais ouvrent une console pour les questions et exigent Python 3 (bibliothèque standard seulement).

Le GEDCOM n’est pas encore traité dans le navigateur. Le dessin, les filtres, les traductions et les territoires y fonctionnent déjà ; la lecture du GEDCOM, les Sosa, le masquage des vivants et les notes sont en Python. Une version web demande soit de les porter en JavaScript avec des tests de parité, soit d’embarquer un interpréteur Python (Pyodide), bien plus lourd. Cette étude reste à faire.

Les identifiants des personnes dans la page sont ceux de l’ordre du GEDCOM, valables pour cette page seulement. Le suivi conservé d’un export à l’autre utilise les clés stables du [carnet d’enquêtes](CARNET.md) (`carnet.py`).
