# Carnet d’enquêtes

[English version](CARNET.en.md)

Le carnet est un fichier JSON privé, par exemple `Mes enquêtes.ancestorscope.json`, qui conserve le suivi des recherches hors du navigateur et le retrouve après un réexport du GEDCOM ou sur un autre ordinateur. Le GEDCOM reste séparé et suffit toujours à consulter le disque.

## Dans la page : « Mes enquêtes »

Le bouton **Mes enquêtes** du disque permet de créer ou d’ouvrir un carnet, puis de modifier dans chaque fiche le statut, le motif, l’objectif, les preuves, la question ouverte, la prochaine action et la date de vérification. La liste montre les enquêtes avec leur centre et leur ancêtre, et celles qui restent à confirmer. Un carnet ouvert est la seule source des repères affichés.

- **Chrome et Edge** : « Enregistrement automatique » écrit dans le fichier choisi après chaque modification. Il demande d’abord un second fichier où copier la version présente sur le disque. « Enregistré », avec le nom et l’heure, n’apparaît qu’après relecture du fichier. Un fichier modifié ailleurs n’est pas écrasé. Pour un carnet neuf, choisissez un nom encore inutilisé.
- **Safari, Firefox, ou après un refus** : « Enregistrer / Exporter » télécharge le carnet. Il reste « Export demandé » tant que « Vérifier la copie » n’a pas relu le fichier avec la dernière révision.
- **Importer** (JSON ou Markdown) affiche les ajouts, doublons, conflits et personnes à confirmer avant toute modification, et peut être annulé. « Version précédente » télécharge l’état d’avant la dernière modification.
- Le navigateur ne conserve rien : ni carnet, ni accès au fichier. Il faut rouvrir le carnet à chaque visite. La page avertit avant de quitter avec des modifications non enregistrées.
- Si les vivants sont masqués, la page ne contient aucun repère d’identité et « Mes enquêtes » est désactivé.

La page reste produite par `disque.py` : le GEDCOM n’est pas lu dans le navigateur. Après un nouveau GEDCOM, régénérez-la.

## Dossier de notes Obsidian (facultatif)

Dans un navigateur qui permet de choisir un dossier (Chrome, Edge), « Mes enquêtes » propose **Choisir un dossier de notes** : le coffre, ou son dossier `Disque généalogique`. Le carnet JSON reste la référence ; rien n’est synchronisé tout seul.

- Le dossier s’ouvre en lecture seule, uniquement après votre clic. Seules les notes `Priorités et statuts.md` et `Fiches.md` des centres du disque sont demandées, par leur nom : le coffre n’est pas parcouru. Aucune note ni aucun dossier d’enquête n’est créé. L’accès n’est pas mémorisé ; « Déconnecter » l’oublie. Pour retirer aussi la permission, passez par les réglages du site dans le navigateur.
- **Reprendre les notes dans le carnet** ouvre le même aperçu qu’un import : ajouts, doublons, conflits, puis vos choix ou l’annulation.
- **Comparer avec les notes**, dans une fiche, montre l’arbre, le centre, la personne, les fichiers et les lignes qui changeraient. L’écriture n’est autorisée qu’après « Écrire dans les notes ». Chaque fichier modifié est d’abord copié, et la copie relue, dans `Sauvegardes AncestorScope` à côté des notes. Une note modifiée entre-temps n’est pas écrasée.
- Seules les lignes visées changent ; le reste est conservé à l’octet près. Le motif n’est pas écrit, et un champ ou des statuts absents du carnet ne sont pas effacés des notes. Si une ligne de statut à retirer ou remplacer porte un motif, rien n’est écrit (l’unique statut d’une personne peut changer : il garde son motif). Une structure ambiguë ou une valeur sur plusieurs lignes est refusée : utilisez alors l’export Markdown.
- Pour restaurer, renommez la copie `….md.bak` à la place de la note.
- Vivants masqués : la fonction est désactivée.

Essayé avec un dossier simulé sous Chromium, pas avec un vrai sélecteur de dossier ni avec l’application Obsidian. Le navigateur ne permet pas de verrouiller un fichier : évitez de modifier la même note dans Obsidian pendant l’écriture.

## Fiches Markdown

« Exporter en Markdown », ou `python3 carnet.py exporter fiches.md --dans mes.json`, écrit une fiche par enquête :

```
<!-- ancestorscope-markdown 1 -->

## Nom de la personne

<!-- enquete {"id":"…","tree":"…","centre":"…","person":"…","path":"00"} -->
- statuses: priority, check
- reason: Parents à trouver
- objective: Première ligne
  suite, indentée de deux espaces
<!-- /enquete -->
```

Les clés sont `statuses`, `reason` (répétable), `objective`, `evidence`, `question`, `next_action` et `checked`. Modifiez les valeurs, pas les commentaires. Le texte hors des blocs est ignoré à l’import, et votre fichier n’est jamais réécrit. Les fiches ne complètent qu’un carnet qui connaît déjà les mêmes personnes : le JSON reste la sauvegarde complète.

## Commandes

Depuis le dossier du programme. Ajoutez `--en` pour l’anglais ; les commandes ont aussi un nom anglais (`export`, `check`, `import`, `restore`, `link`, `use`).

| Besoin | Commande |
|---|---|
| Créer un carnet depuis les notes Obsidian (ou copier le carnet actif) | `python3 carnet.py exporter mes.ancestorscope.json` |
| Vérifier un fichier et ses rattachements | `python3 carnet.py verifier mes.ancestorscope.json` |
| Apercevoir un import | `python3 carnet.py importer autre.json --dans mes.ancestorscope.json` |
| Confirmer l’import | la même commande avec `--appliquer` |
| Reporter les notes Obsidian dans le carnet | `python3 carnet.py importer --notes --dans mes.ancestorscope.json` |
| Afficher le carnet sur le disque | `python3 carnet.py activer mes.ancestorscope.json` puis relancer le disque |
| Revenir à une copie | `python3 carnet.py restaurer mes.ancestorscope.revision-1.json --dans mes.ancestorscope.json --appliquer` |

**Sur un poste neuf**, copiez le programme, votre GEDCOM et le carnet, puis lancez `activer` et `disque.py`. En usage privé, les vivants sont affichés ; ajoutez `--masquer-vivants` pour les masquer. Un choix déjà enregistré dans `reglages.json` est conservé.

`exporter` et `activer` ne remplacent jamais un fichier existant. `importer`, `restaurer` et `rattacher` n’écrivent qu’avec `--appliquer` ; avant de remplacer un carnet, ils en gardent une copie `….revision-N.json`. L’écriture est atomique et abandonnée si le fichier a changé entre-temps. Aucune commande n’écrit dans le coffre Obsidian.

Une fois un carnet activé, le disque lit **le carnet et non plus les notes** : après une modification dans Obsidian, lancez `importer --notes`. Pour revenir aux notes, retirez la ligne `"carnet"` de `reglages.json`.

## Conflits et personnes à confirmer

L’aperçu liste les ajouts, les doublons et les conflits, champ par champ. S’il reste un conflit, choisissez `--conflits garder` (le carnet actuel) ou `--conflits remplacer` (la source). L’import n’enlève jamais une enquête : une ligne effacée des notes reste dans le carnet.

Une personne est rattachée d’office si le GEDCOM n’a pas changé, si un identifiant persistant unique (`_UID`, `UID`, `_FSFTID`, `_FID`) la désigne, ou si nom, sexe, date et lieu de naissance et noms des parents désignent une seule personne. Un numéro Sosa, un nom seul ou la référence GEDCOM `@I12@` après réexport ne suffisent pas. Sinon l’enquête est **conservée mais non affichée** jusqu’à votre confirmation :

```
python3 carnet.py rattacher --dans mes.json --personne IDENTIFIANT=@I12@ --appliquer
python3 carnet.py rattacher --dans mes.json --chemin ENQUETE=010 --appliquer
```

`verifier` donne les identifiants, les candidats et les chemins possibles. Deux homonymes aux mêmes repères sont à confirmer après chaque modification du GEDCOM, tant qu’il n’a pas d’identifiants persistants.

Si le GEDCOM est un autre arbre, `importer --notes --arbre nouveau` l’ajoute au carnet sans le fusionner. Un carnet à plusieurs arbres demande `--arbre`.

## Format, version 1

Exemple entièrement fictif, lié à `exemple-fictif.ged` : [exemple-fictif.ancestorscope.json](exemple-fictif.ancestorscope.json).

JSON en UTF-8. Les clés et les codes sont indépendants de la langue ; les textes saisis sont conservés.

| Champ | Contenu |
|---|---|
| `format` | `ancestorscope.notebook` |
| `schema_version` | `1` |
| `notebook_id` | identifiant stable du carnet (UUID) |
| `revision` | entier croissant à chaque modification du contenu |
| `exported_at` | date ISO 8601 (UTC) de la révision |
| `trees[]` | `id`, `people[]`, `centres[]` (identifiants de personnes, le principal en premier à la création) |
| `trees[].people[]` | `id`, `xref`, `gedcom_sha256` (empreinte de l’arbre lu), `gedcom_ids[]`, `clues` |
| `clues` | `name`, `sex`, `birth_date`, `birth_place`, `death_date`, `father_name`, `mother_name` |
| `investigations[]` | `id`, `tree`, `centre`, `person`, `path`, `statuses[]`, `reasons[]`, `fields` |
| `path` | filiation depuis le centre : `0` père, `1` mère (`""` : le centre ; `010` : Sosa 10) |
| `statuses` | `priority`, `check`, `waiting`, `resolved`, `deadend` |
| `fields` | `objective`, `evidence`, `question`, `next_action`, `checked` (tous facultatifs) |

Seules les personnes suivies et les centres figurent dans le carnet. Un fichier est refusé en entier s’il est tronqué, d’une autre version, incohérent ou s’il contient un champ inconnu : rien n’est ignoré puis perdu à la réécriture. Tout nouveau champ impose une nouvelle version et une migration testée.

## Confidentialité et limites

- Le carnet peut nommer des personnes, y compris vivantes, même si elles sont masquées sur le disque. Gardez-le privé. Rien n’est transmis sur le réseau.
- Des notes Obsidian, seuls les statuts, leur motif et les cinq champs des fiches passent dans le carnet. Le reste du texte libre demeure uniquement dans le coffre.
- Dans la page, vider tous les champs retire l’enquête, et « Supprimer les enquêtes de cet arbre » propose d’abord une sauvegarde.
- Une seule version du schéma existe : aucune migration n’est encore nécessaire ni écrite.
- Vérifié sous Linux avec Chromium seulement. Les sélecteurs de fichiers et les pannes d’écriture sont simulés. Safari, Firefox, Edge, Chrome réel, macOS et Windows restent à essayer.
