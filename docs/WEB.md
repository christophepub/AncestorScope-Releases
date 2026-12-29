# Prototype Web local (#4)

**Non publié.** GitHub Pages reste désactivé. Ce prototype sert à mesurer l'option « moteur Python commun dans le navigateur » (Pyodide). La mise en production n'est pas décidée.

## Essayer

```
python3 outils/web.py --servir
```

Puis ouvrir http://127.0.0.1:8000/. La première exécution télécharge Pyodide 314.0.8 depuis le registre npm et vérifie son empreinte SHA-256. La page, elle, ne charge que des fichiers de son propre site. L'ouverture de `web-dist/index.html` par double-clic ne fonctionne pas : un serveur est nécessaire.

## Fonctionnement

| Fichier | Rôle |
|---|---|
| `disque.py`, `gabarit.html`, `i18n/`, `catalogues/` | Moteur commun, copié sans modification |
| `web/moteur_web.py` | Entrées et sorties en mémoire |
| `web/worker.js` | Exécute Pyodide hors du fil de l'interface |
| `web/app.js`, `web/index.html` | Choix du fichier, du centre, de la langue, du masquage |
| `web/vue.html` | Affiche le disque dans un cadre isolé, sans réseau ni stockage |

Dès qu'un autre disque est demandé (centre, langue, masquage, fichier), l'ancien est retiré et ne peut plus être enregistré. Un nouveau fichier retire l'ancien arbre dès sa sélection, avant sa lecture. En cas d'erreur, l'enregistrement reste indisponible. Avec le masquage, les personnes vivantes ne sont pas proposées comme centre : il faut choisir un centre vivant avant de masquer.

Aucun stockage navigateur n'est utilisé (#5) : fermer la page oublie le GEDCOM. Le nom du fichier n'est pas transmis au moteur. La politique de sécurité de la page limite le réseau au site lui-même. Elle est posée par des balises `meta`, car GitHub Pages ne permet pas d'en-têtes ; le moteur en hérite parce qu'il est démarré depuis un `blob:`. Cette politique ne bloque pas une navigation du cadre du disque : la protection repose alors sur l'échappement des noms par le moteur, vérifié par la recette avec un nom piégé.

## Hors périmètre

Carnet d'enquêtes (#5), notes Obsidian (#3), plusieurs centres de recherche, choix du pays des événements (France seule, comme le défaut en ligne de commande), saisie et export GEDCOM, mise en cache pour une réouverture hors connexion.

## Recette

```
pip install 'playwright==1.63.*'
python3 tests/navigateur_web.py --mesures
```

La parité compare, octet pour octet, la page produite dans le navigateur à celle du Python natif (Sosa, masquage, contenu du fichier enregistré), sur la démo et un arbre fictif de 2 000 personnes, en FR et EN, vivants affichés et masqués.

## Mesures

Chromium 159 sans interface, Linux, 4 cœurs, serveur local compressé en gzip, le 28 décembre 2026. **Safari, Firefox, Chrome de bureau, Edge et les mobiles ne sont pas testés.**

| Chargement | Valeur |
|---|---|
| Transféré au premier chargement | 6,38 Mo (13,67 Mo décompressés), 23 requêtes |
| Rechargement | 744 octets, 1 requête |
| Prêt à froid, à chaud | 2,4 s, 2,4 s (médianes de 5) |

Le cache n'accélère pas le démarrage ici : le temps est celui de l'initialisation, pas du transfert. En local, le transfert est presque gratuit ; à 10 Mbit/s, compter environ 5 s de plus à froid (calcul, non mesuré). Le cache simulé dure dix minutes.

| Personnes (arbre fictif) | Lecture | Disque affiché | Page produite | Python natif, sans affichage |
|---|---|---|---|---|
| 207 | 0,06 s | 0,21 s | 0,09 Mo | 0,01 s |
| 2 000 | 0,24 s | 0,37 s | 0,40 Mo | 0,07 s |
| 10 000 | 0,32 s | 0,82 s | 1,81 Mo | 0,26 s |
| 50 000 | 1,54 s | 3,83 s | 9,05 Mo | 1,87 s |

## Licences

L'assemblage embarque Pyodide (MPL-2.0) et CPython (licence PSF), signalés dans `web-dist/AVIS-TIERS.txt`. Les textes complets de ces licences seraient à joindre avant toute diffusion.
