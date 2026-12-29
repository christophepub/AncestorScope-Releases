# Compléter, corriger, exporter et mettre à jour son arbre

[English version](ARBRE.en.md)

Le GEDCOM d’origine n’est **jamais modifié**. Vos ajouts et corrections sont enregistrés à part, dans un fichier de travail privé ; l’export produit un nouveau fichier `.ged`.

Sources et pièces rattachées aux événements et aux filiations : [SOURCES.md](SOURCES.md).

Filiations biologique et adoptive, certitude des liens : [FILIATIONS.md](FILIATIONS.md).

Incohérences et doublons potentiels : [COHERENCE.md](COHERENCE.md).

## Depuis le disque

Double-cliquez sur `modifier-arbre.command` (Mac) ou `modifier-arbre.bat` (Windows), ou lancez `python3 atelier.py`. La page s’ouvre sur `127.0.0.1` : rien n’est envoyé sur le réseau. Python 3 suffit, sans Obsidian ni carnet. Arrêt : Ctrl+C.

- **Ajouter un père ou une mère** : ouvrez la fiche de l’enfant. Créez une personne ou reliez-en une déjà présente. La saisie peut rester partielle.
- **Parent inconnu d’après un acte** : cochez « déclaré inconnu dans les actes » et indiquez la référence de l’acte. Aucune personne n’est créée. La fiche de l’enfant garde la provenance ; elle peut être retirée.
- **Modifier les informations** : depuis la fiche. Une valeur vidée est effacée.
- **Vérifier** puis **Enregistrer** : rien n’est écrit avant. Chaque enregistrement est aussitôt sur le disque et garde une copie de l’état précédent.
- Le panneau « Mes enquêtes » n’apparaît pas dans cet atelier : utilisez-le dans `disque.html`.
- **Exporter en GEDCOM** : le fichier complet, à relire avec votre logiciel de généalogie.
- **Mettre à jour cet arbre** : choisissez le nouvel export. Le bilan s’affiche avant toute modification.

Les dates acceptent `1870`, `12/03/1870`, `12 MAR 1870`, `vers 1870`, `avant 1870`, `après 1870`, `entre 1868 et 1872`. Sur le disque : `~1870`, `<1870`, `>1870`, `1868/1872`. Les filtres ne tiennent jamais une date « vers » pour certaine et annoncent les correspondances possibles.

## En ligne de commande

`disque.py` affiche l’arbre enrichi dès que le fichier de travail existe. Les commandes qui modifient montrent d’abord un aperçu ; ajoutez `--appliquer`.

| Besoin | Commande |
|---|---|
| Trouver la référence d’une personne | `python3 arbre.py chercher dupont` |
| Ajouter un parent | `python3 arbre.py ajouter @I4@ pere --prenoms Ancel --nom Essai --naissance "vers 1840"` |
| Relier une personne présente | `python3 arbre.py relier @I3@ pere @A1@` |
| Corriger ou effacer | `python3 arbre.py modifier @I4@ --naissance 1872 --lieu-deces ""` |
| Exporter | `python3 arbre.py exporter nouveau.ged` (`--masquer-vivants` au besoin) |
| Mettre à jour | `python3 arbre.py mettre-a-jour nouvel-export.ged` |
| Revenir à une révision | `python3 arbre.py restaurer mon-arbre.ancestorscope-tree.revision-1.json` |

Ajoutez `--en` pour l’anglais (`find`, `add`, `link`, `edit`, `export`, `update`, `restore`).

## Parent inconnu d’après un acte

`python3 arbre.py attester @I4@ pere --acte "Reims, 1870, acte 12"`, et `retirer` pour l’enlever. Un nom « Inconnu », un décès, une impasse ou l’absence de parent ne prouvent rien. L’attestation est liée à l’enfant, à sa famille et au rôle, et écrite dans le GEDCOM par une extension propre à AncestorScope, sous la filiation :

```
1 FAMC @F1@
2 _ANCS_UNKNOWN HUSB
3 _ANCS_SOURCE Reims, 1870, acte 12
```

`WIFE` désigne la mère. Une famille sans parent est créée si besoin. **Un autre logiciel peut ignorer ou supprimer cette extension** : conservez le fichier de travail. Essai avec Gramps 5.1.6 : les deux lignes ne sont pas comprises, et Gramps les recopie dans une note de la personne, référence de l’acte comprise. Après ce passage, la branche n’est plus fermée et la référence se trouve dans une note ordinaire. L’export sans les vivants retire les notes qui contiennent `_ANCS_`. Si un parent est identifié ensuite, l’attestation reste et la fiche signale le conflit. Après une mise à jour où la famille concernée ne peut plus être désignée avec certitude, l’attestation reste en attente dans le fichier de travail (signalée par ⚠) : saisissez-la de nouveau sur la bonne famille. Dans l’export sans les vivants, la provenance est retirée (texte libre) ; l’attestation d’une personne décédée reste.

## Mise à jour depuis un nouveau GEDCOM

Pour chaque champ corrigé, l’origine, votre saisie et la valeur reçue sont comparées. L’ancienne valeur réimportée ne défait pas votre correction ; une valeur identique à la vôtre la classe ; une troisième valeur ouvre un conflit, et la vôtre reste en place jusqu’à votre choix. Vos ajouts absents du nouveau fichier sont conservés. S’ils y réapparaissent, ils sont rapprochés par leur identifiant ou après votre confirmation, sans doublon. Un fichier tronqué ou sans rapport avec l’arbre est refusé. Un carnet d’enquêtes actif suit les personnes corrigées ou renumérotées.

## Fichiers

- `mon-arbre.ancestorscope-tree.json` : ajouts, corrections, conflits ; des repères (nom, dates, parents) sur les personnes concernées.
- `mon-arbre.ancestorscope-tree.sources/` : copie des GEDCOM utilisés.
- `…revision-N.json` : états précédents.

Ils contiennent des données familiales : gardez-les privés et sauvegardez-les **ensemble**. Pour revenir au seul GEDCOM, retirez la ligne `"arbre_travail"` de `reglages.json`.

## Formats, confidentialité et limites

- GEDCOM 5.5 et 5.5.1 en UTF-8, UTF-16 avec BOM, ou ANSI (Windows-1252). ANSEL avec accents est refusé. GEDCOM 7 n’est pas testé. Les lignes non modifiées sont recopiées à l’identique, sources, médias, notes et extensions comprises.
- Les médias restent des références : aucun fichier n’est copié ni téléchargé.
- Export privé : complet, vivants compris. Si les vivants sont masqués, ou sur demande, ils sont réduits à « Vivant » avec leurs liens ; leurs détails, notes, sources et médias sont retirés, y compris les pièces rattachées indirectement. Une note ou un média partagé avec une autre personne est retiré aussi ; une source partagée reste citée (titre, auteur, dépôt, page) sans ses notes, textes ni médias. Les pièces qu’aucune personne ne cite, les blocs sans référence, le déposant et les notes d’en-tête sont retirés, comme les relations, témoins et notes écrits sous un renvoi vers un vivant. Les textes libres des autres personnes ne sont pas analysés : **relisez le fichier avant de le partager**.
- Lecteur indépendant vérifié : Gramps 5.1.6 sous Linux (GEDCOM 5.5.1 fictif : citation, vue et média restent rattachés au bon mariage). Aucun autre logiciel n’est vérifié. macOS, Windows, Safari et Firefox restent à tester.
- Pas encore : suppression d’une personne ou d’un lien importé, ajout d’un conjoint ou d’un enfant, saisie sans le service local.
