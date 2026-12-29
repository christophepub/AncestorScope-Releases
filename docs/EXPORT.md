# Imprimer et exporter

[English version](EXPORT.en.md)

Dans `disque.html`, le bouton **Imprimer / Exporter** ouvre un aperçu. Tout est calculé dans la page, sans connexion ni service de conversion. L’aperçu, l’impression, le SVG et le PDF viennent de la même composition (`export/export.js`).

- **Zone** : vue complète, vue cadrée à l’écran, ou branche de la case sélectionnée. Les filtres actifs atténuent les autres cases et sont écrits sous le titre.
- **Implexes** : si la page propose la vue regroupée (#21), les fichiers la reprennent (une case par personne, rubans, alertes par chemin), ou Sosa classique au choix (`implexes`: `ecran`, `classique`). Une branche sélectionnée est toujours en Sosa classique.
- **Thème** : clair pour l’impression, ou bleu nuit avec les teintes de l’écran (sans le halo ni le fond étoilé).
- **Format** : A4 à A0 ou sur mesure (en mm), portrait ou paysage, quatre marges. Ajustement à la page, ou diamètre du disque imposé.
- **PDF** : vectoriel, police DejaVu Sans embarquée, texte sélectionnable. En mosaïque : une page par feuille A4 ou A3, avec recouvrement, repères de coupe, plan d’assemblage et règle de 100 mm.
- **SVG** : toujours le dessin complet au format final, pour un reprographe. Les lettres sont tracées : aucune police à installer, mais le texte n’est pas sélectionnable.
- **Imprimer à la maison** : préférez le PDF, à 100 % et sans « ajuster à la page », puis mesurez la règle témoin.

## Vivants

Le réglage « Noms » (abrégés ou masqués) vaut aussi pour le centre et le sous-titre. Il ne retire pas les années : pour les vivants, utilisez « Masquer les vivants ».

« Masquer les vivants » remplace leurs noms par « Vivant », retire leurs années et leurs marques de recherche, y compris au centre et dans le sous-titre. Les fiches, notes et sources ne sont jamais exportées. **Le titre et le texte libre sont reproduits tels quels.** Masquer à l’export ne nettoie pas `disque.html` : pour partager la page elle-même, masquez à sa génération.

La recette pose un texte repère à chaque emplacement d’un arbre fictif (noms, dates, lieux, notes, autres champs GEDCOM, noms de fichiers) et vérifie que rien ne sort, puis que deux arbres ne différant que par leurs vivants donnent des fichiers masqués identiques. Restent visibles : l’existence et la place des cases « Vivant », les valeurs de filtre que vous avez choisies (années, événements, départements de défunts) et, à l’impression, les en-têtes que le navigateur peut ajouter (chemin du fichier) : désactivez-les.

## En ligne de commande

```bash
python3 outils/exporter.py disque.html --reglages export.json --sortie exports
```

`export.json` ne contient que les réglages à changer :

```json
{"format": "A2", "orientation": "paysage", "generations": 7, "masquer": true, "mosaique": true, "feuille": "A4"}
```

| Réglage | Valeurs (défaut en premier) |
|---|---|
| `vue` | `complete`, `cadree`, `selection` |
| `generations` | 0 (comme à l’écran), ou 3 et plus |
| `noms` | `complets`, `abreges`, `masques` |
| `theme` | `clair`, `nuit` |
| `masquer`, `marques`, `legende` | `false`, `true`, `true` |
| `titre`, `texte` | texte |
| `format` | `A4`, `A3`, `A2`, `A1`, `A0`, `perso` (avec `largeur`, `hauteur`) |
| `orientation` | `portrait`, `paysage` (formats A) |
| `haut`, `bas`, `gauche`, `droite` | 10 (mm) |
| `echelle` | `page`, `diametre` (avec `diametre` en mm) |
| `mosaique`, `feuille`, `sens`, `recouvrement` | `false`, `A4`, `portrait`, 10 |

Cet outil demande Playwright et son Chromium. Il n’a pas de filtres ni de sélection (rien n’est cliqué) : `selection` y donne la vue complète.

## Limites

- Police latine, grecque et cyrillique. Un caractère absent est signalé et remplacé par « ? ».
- Le bouton Imprimer dépend du navigateur (échelle, marges de l’imprimante). Seul Chromium sous Linux est testé. Ni Safari, ni Firefox, ni tirage papier.
- Les applications Mac et Windows (#4) n’existent pas encore.
