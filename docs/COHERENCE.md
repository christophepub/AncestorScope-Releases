# Cohérence et doublons potentiels

[English version](COHERENCE.en.md)

AncestorScope relit les dates et les liens de l’arbre et signale ce qui ne tient pas. **Rien n’est corrigé ni fusionné.**

## Où les voir

Le bouton **Cohérence** du disque ouvre un tableau : gravité, constat, faits écrits, personnes (avec leur nombre de sources). Un nom ouvre la fiche, avec ses sources et pièces ; si la personne n’est pas sur le disque, elle passe au centre. La fiche reprend les constats de la personne et un point marque sa case. En ligne de commande : `python3 arbre.py coherence`.

## Gravités

| Gravité | Sens |
|---|---|
| Erreur certaine | impossible quelles que soient les précisions des dates écrites |
| Improbable | impossible si une date « vers, estimée, calculée » est exacte, ou contradiction à vérifier |
| Donnée insuffisante | un intervalle « entre … et … » empêche de trancher, ou la date est illisible |
| Doublon potentiel | deux fiches avec des indices communs |

`avant`, `après` et `entre` sont pris comme des bornes ; aucune marge n’est ajoutée à `vers`. Un jour qui n’existe pas (31 avril, 29 février 1900) est signalé sans être corrigé ; le calendrier est grégorien, et une date d’un autre calendrier est « illisible ».

## Ce qui est contrôlé

- Naissance, baptême, décès, inhumation et mariage dans un ordre possible.
- Liens biologiques ou de nature non précisée : enfant né avant un parent, né après la mort de la mère, ou plus d’un an après celle du père (à l’année près).
- Deux pères ou deux mères biologiques ; parent déclaré inconnu sur acte mais identifié ; personne qui est son propre ancêtre.
- Deux écritures incompatibles d’un même fait, dates illisibles.

Une filiation adoptive n’a aucune contrainte d’âge. Un lien réfuté est ignoré.

**Âges atypiques**, toujours signalés comme improbables (seuils décidés dans le ticket #36, réunis dans `SEUILS` de `coherence.py`) : mère de moins de 15 ans ou de plus de 50 ans à la naissance, père de moins de 15 ans ou de plus de 70 ans, mariage avant 15 ans, décès au-delà de 105 ans. Les âges sont en années révolues et l’écart doit être certain d’après les dates écrites : des années seules qui laissent le doute ne signalent rien.

## Doublons potentiels

Deux fiches sont rapprochées quand leurs noms sont identiques (accents et ordre ignorés) et qu’au moins un indice le confirme : année de naissance ou de décès, parent ou conjoint commun ou de même nom, identifiant d’origine. Un lieu seul ne suffit pas. Des prénoms en partie communs demandent deux indices. Sont écartés : sexes différents, dates exactes incompatibles, ancêtre et descendant, noms « inconnu ». Un ancêtre atteint par deux chemins (implexe) est **une seule fiche** : il ne forme jamais de doublon.

Ce sont des indices, pas une identification : des cousins de même nom peuvent ressortir, et un doublon dont le nom est écrit différemment échappe au contrôle.

## Justifier un constat

Dans l’atelier, **Justifier** demande un motif. En ligne de commande :

```
python3 arbre.py coherence
python3 arbre.py justifier CLE --motif "Registre postérieur" --appliquer
```

Le constat reste affiché, marqué « justifié », avec toutes les justifications successives et leur date. Si les dates ou les indices changent ensuite, il redevient « à revoir ».

## Conservation et compatibilité

Les constats sont recalculés à chaque affichage et ne sont enregistrés nulle part. Les justifications sont dans le **fichier de travail** (clé `justifications`), rattachées aux identifiants stables des personnes : elles suivent une mise à jour depuis un nouveau GEDCOM. **Elles ne sont pas exportées en GEDCOM** : un autre logiciel ne les verra pas, et un arbre reconstruit à partir du seul export les perd. Une version plus ancienne d’AncestorScope refuse un fichier de travail qui contient cette clé.

## Sans les vivants

Les contrôles portent alors sur ce que contiendrait l’export public, sans les vivants ni les fiches marquées `RESN privacy` ou `confidential` : aucun constat, compteur ou repère ne les concerne. Les justifications, texte libre, ne sont ni affichées ni modifiables. Un constat entre un défunt et un vivant disparaît aussi.
