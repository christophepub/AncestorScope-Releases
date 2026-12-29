# Filiations biologique et adoptive

[English version](FILIATIONS.en.md)

AncestorScope navigue dans **deux filiations seulement** : biologique et adoptive. Une personne peut avoir les deux, chaque lien gardant sa certitude, ses preuves et son historique.

## Sur le disque

- La filiation **biologique** s’affiche par défaut. Quand les deux sont renseignées, la fiche de l’enfant propose **Voir la filiation adoptive**, puis de revenir. La personne au centre ne change pas ; la fiche et le bandeau latéral disent quelle filiation est affichée.
- La nature vient de ce qui est écrit, jamais de l’ordre des liens dans le fichier. Sans mention, la fiche dit « nature non précisée » ou ne dit rien.
- Une adoption seule s’affiche, signalée comme adoptive.
- Un lien contesté ou réfuté reste affiché avec cette mention : rien n’est supprimé et aucune famille n’est inventée.
- « Parent inconnu d’après l’acte » porte sur la filiation biologique uniquement.
- Les enquêtes et statuts d’un chemin biologique ne s’appliquent pas à la branche adoptive affichée à sa place.

## Saisir

Dans l’atelier : **Ajouter le père / la mère** demande la nature ; **Ajouter un père adoptif / une mère adoptive** ; **Préciser le lien** (nature, certitude) ; une source peut viser le lien biologique ou adoptif. Chaque précision s’ajoute à l’historique du fichier de travail.

```
python3 arbre.py ajouter @I4@ pere --prenoms Ancel --nom Essai --nature adoptive --appliquer
python3 arbre.py qualifier @I4@ pere --certitude contestee --appliquer
python3 arbre.py qualifier @I4@ pere --adoptive --certitude etablie --appliquer
python3 arbre.py citer @I4@ pere --adoptive --titre "Jugement fictif" --appliquer
```

## Ce qui est lu dans le GEDCOM

| Mention | Lecture |
|---|---|
| `FAMC` / `PEDI birth` | biologique |
| `FAMC` / `PEDI adopted` | adoptive (les deux parents de la famille) |
| `ADOP` / `FAMC` / `ADOP HUSB\|WIFE\|BOTH` | adoptive, pour ce ou ces parents |
| `CHIL` / `_FREL`, `_MREL` | `Natural`, `Birth` : biologique ; `Adopted` : adoptive ; autre : écarté |
| `FAMC` / `STAT proven\|challenged\|disproven` | certitude |
| Aucune | nature non précisée, comportement inchangé |
| Toute autre valeur (`foster`, `sealing`, `step`, hypothèse…) | **ni affiché dans les ascendances, ni requalifié**, conservé à l’export privé |

## Ce qui est écrit

L’extension `_ANCS_LINK HUSB|WIFE` sous `FAMC`, avec `_ANCS_PEDI` et `_ANCS_STAT`, précise un parent à la fois. `PEDI` et `STAT`, standard, sont écrits en plus seulement s’ils restent vrais pour les deux parents. Les autres lignes d’origine sont conservées.

**Pertes possibles** : un autre logiciel peut ignorer `_ANCS_LINK` et ne voir que `PEDI`/`STAT`, ou rien ; il peut aussi ne pas distinguer deux filiations. L’historique des précisions reste dans le fichier de travail, pas dans le GEDCOM. Aucun logiciel tiers n’a été essayé sur ce point.

## Sans les vivants

Si l’enfant ou l’un de ses parents (de l’une ou l’autre filiation) est vivant ou marqué `RESN privacy` / `confidential`, ou si l’adoption ou la filiation porte cette marque, l’export **retire en entier** les liens adoptifs et les liens écartés, avec leurs événements `ADOP`, preuves, notes et pièces, et ôte les mentions de nature des autres liens. Garder le lien sans sa nature le ferait passer pour biologique. La page masquée applique les mêmes règles : ni bascule, ni lien adoptif, ni nature ou certitude, et une fiche marquée `RESN` y est masquée comme un vivant. Les textes libres écrits ailleurs ne sont pas analysés : relisez avant de partager.
