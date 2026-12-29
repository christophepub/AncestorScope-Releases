# Sources et pièces justificatives

[English version](SOURCES.en.md)

Depuis une fiche, on rattache un acte, une photo ou un document à **un événement** (naissance, baptême, décès, inhumation, mariage) ou à **une filiation** (père ou mère). Le GEDCOM seul suffit pour les lire ; en ajouter passe par l’arbre de travail ([ARBRE.md](ARBRE.md)). Le GEDCOM d’origine n’est jamais modifié.

## Depuis le disque

Lancez l’atelier (`modifier-arbre.command` ou `.bat`), ouvrez une fiche, puis **Ajouter une source ou une pièce**.

- Choisissez ce que la source établit, puis saisissez son titre (seul champ exigé), l’auteur, le dépôt, la cote, la vue ou page, la date et le lieu **qu’elle indique**, la transcription, l’analyse et la fiabilité.
- Une source déjà saisie se réutilise pour une autre citation : elle n’est écrite qu’une fois, comme la pièce jointe.
- La date enregistrée de l’événement ne change pas. Si deux citations donnent des dates ou des lieux différents, la fiche les montre côte à côte avec la mention « Sources contradictoires ».
- **Retirer** détache un rattachement ajouté ici. Les citations venues du GEDCOM ne s’effacent pas depuis AncestorScope.

## Références et fichiers

- Un fichier joint (JPG, PNG, GIF, WebP, TIFF, PDF, TXT, 20 Mo au plus) est copié dans `mon-arbre.ancestorscope-tree.pieces/`. **Sauvegardez ce dossier avec l’arbre.**
- Un lien `http(s)` est conservé tel quel. **Rien n’est jamais téléchargé.**
- La fiche indique pour chaque pièce : fichier disponible, fichier indisponible, ou lien distant.

## En ligne de commande

```
python3 arbre.py citer @I4@ naissance --titre "Acte fictif" --depot "Archives" --cote "3 E 7" --vue "vue 12" --date 1870 --piece scan.jpg --appliquer
python3 arbre.py sources @I4@
python3 arbre.py retirer-citation IDENTIFIANT --appliquer
```

`--conjoint @I3@` désigne le mariage quand il y en a plusieurs. En anglais : `cite`, `list-sources`, `uncite`.

## Dans le GEDCOM

Les citations sont des structures GEDCOM 5.5.1 ordinaires (`SOUR`, `PAGE`, `DATA/TEXT`, `QUAY`, `NOTE`, `OBJE`, `REPO/CALN`). Trois extensions sont propres à AncestorScope :

| Extension | Où | Rôle |
|---|---|---|
| `_ANCS_CITE HUSB\|WIFE` | sous `FAMC` | preuve d’une filiation (père ou mère) : GEDCOM 5.5.1 n’a pas de place standard |
| `_ANCS_DATE` | sous une citation | date que cette source indique |
| `_ANCS_PLAC` | sous une citation | lieu que cette source indique |

**Un autre logiciel peut ignorer ou supprimer ces extensions.** Les preuves de filiation et les dates ou lieux indiqués par source peuvent alors être perdus, ou recopiés dans une note. Gardez le fichier de travail. Les citations d’événements, standard, restent lisibles ailleurs. Les fichiers joints ne sont pas dans le `.ged` : copiez le dossier `.pieces` à côté de lui, sinon ils apparaissent indisponibles. 

Essai avec Gramps 5.1.6 sous Linux (GEDCOM fictif, import puis réexport) :

- conservés sur les événements : source, titre, dépôt, cote, vue, fiabilité, transcription et analyse ;
- **perdus** : les preuves de filiation, la date et le lieu indiqués par chaque source. Gramps les recopie dans une note de la personne (l’export sans les vivants retire cette note) ;
- **déformé** : un lien distant est traité comme un chemin de fichier local ;
- les fichiers joints ne sont repris que si le dossier `.pieces` est à côté du `.ged` importé.

Aucun autre logiciel n’est vérifié.

## Mise à jour depuis un nouveau GEDCOM

Les rattachements suivent la personne, et la famille pour un mariage ou une filiation. Une preuve de filiation ne passe jamais à un autre parent. Si la cible ne peut plus être désignée avec certitude, la citation reste **en attente** dans le fichier de travail et n’est pas exportée. Une citation que le nouveau fichier contient déjà n’est pas doublée.

## Confidentialité

- Vivants masqués : la page ne contient **aucune** source ni pièce, pour personne. Titres, transcriptions et pièces sont des textes libres qui peuvent nommer un vivant.
- Export sans les vivants : les règles d’[ARBRE.md](ARBRE.md) s’appliquent. Citations et pièces d’un vivant, de son union, ou d’une filiation qui le touche sont retirées ; une source partagée ne garde que titre, auteur, dépôt et cote. Les textes libres des citations de personnes décédées restent : **relisez avant de partager**.
- Cet export sert aussi de sortie publique. Il retire en plus les faits marqués `RESN privacy` ou `confidential` dans le GEDCOM (une personne marquée ainsi est masquée comme un vivant) et les chemins qui décrivent votre machine (absolus, `C:\…`, `file:`, `~`, `..`). Les chemins relatifs et les liens `http(s)` restent. L’export privé garde tout.
- Disque avec les vivants masqués : la naissance ou le décès marqués `RESN privacy` ou `confidential` n’affichent ni date ni lieu, et une fiche ou un nom marqué ainsi est masqué comme un vivant.
