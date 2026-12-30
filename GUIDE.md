# AncestorScope · Guide

**Français** · [English](GUIDE.en.md) · [Deutsch](GUIDE.de.md) · [Español](GUIDE.es.md) · [Português](GUIDE.pt.md)

## Première visite

1. **En ligne** · Ouvrez [AncestorScope](https://ancestorscope.com/). Choisissez **Essayer avec un arbre fictif** ou **Ouvrir mon GEDCOM**. Votre GEDCOM reste sur votre ordinateur. Le site s’utilise sans installation et sans compte.
2. **Hors ligne sur Mac ou Windows** · Téléchargez [AncestorScope-local.html](https://github.com/christophepub/AncestorScope-Releases/releases/download/pilote-hors-ligne-6/AncestorScope-local.html) et double-cliquez sur le fichier pour l’ouvrir dans votre navigateur.

Le dépôt propose aussi un [mode avancé avec Python](#mode-avancé-avec-python).

## Utiliser le disque

- Cliquez sur un nom puis sur Père, Mère ou Enfant. Cliquez hors du disque pour fermer la fiche. Faites tourner la molette pour agrandir, glissez pour déplacer le disque. « Recentrer la vue » rétablit le cadrage. Le bouton « Aide » résume ces gestes.
- Recherchez un nom ou un numéro Sosa et appuyez sur Entrée. La personne affichée au centre est S1. Son père est S2 et sa mère S3. Pour chaque numéro n, les parents sont 2n et 2n+1. La recherche par numéro porte sur le disque affiché. « Revenir à moi » revient au départ.
- Le curseur règle le nombre d’anneaux, jusqu’à 15 selon l’arbre. Une personne peut apparaître à plusieurs endroits. Les totaux distinguent personnes et cases.

## Langue

La liste « Langue » change toute l’interface sans toucher aux filtres, aux pays ni au cadrage. Les noms, les lieux et vos notes restent tels que vous les avez saisis.

## Filtres

- Sélectionnez un département (ou comté) de naissance ou de décès. Maj ou Ctrl/⌘ + clic ajoute un choix. Le filtre reprend le niveau déclaré par le GEDCOM (`PLAC FORM`) ou, à défaut, un département français, une province belge ou un comté britannique ou irlandais reconnu, lorsque la région et le pays qui suivent concordent. Une localité seule, une région, une valeur inconnue ou un lieu incertain reste sans département ; le texte du lieu est conservé dans la fiche.
- Combinez années de naissance, année de vie et événements historiques. Décochez « Tous les événements choisis » pour accepter au moins un événement. Quand une date manque, le calcul peut estimer une période de 40 ans. Ces résultats sont indicatifs.
- Une case vide estompée est un parent **encore à rechercher** ; elle est dessinée sur tous les anneaux affichés. Une case **« Inconnu »** correspond à un parent explicitement inconnu selon l’acte : rien n’est dessiné au-delà. Un parent absent du fichier, un nom « Inconnu » ou un décès ne suffisent pas à le prouver. La saisie de cette attestation n’est pas encore disponible (issue #29). Une personne présente mais sans nom s’affiche « Sans nom ».
- « Effacer les filtres » rétablit toutes les branches et conserve la langue et les pays.

## Rechercher un ancêtre dans le disque

Le champ « Rechercher un ancêtre dans ce disque » ne change jamais le centre. Il cherche tout ou partie du nom ou du prénom, sans tenir compte des majuscules ni des accents, parmi les ancêtres de la personne au centre, même au-delà des générations affichées. Toutes les correspondances visibles sont mises en évidence. La liste donne une ligne par numéro Sosa : en choisir une (clic, ou flèches puis Entrée) isole cette seule position et ouvre sa fiche. Si elle est au-delà du disque affiché, un bouton propose d’ajouter les générations nécessaires. Échap ferme la liste, « Effacer la recherche » retire la recherche sans toucher aux filtres. Les personnes vivantes masquées ne sont jamais trouvées ni comptées.

## Pays et territoires

Le menu « Histoire » choisit les catalogues : France, Royaume-Uni et Irlande, Belgique, International. Vous pouvez en cocher plusieurs ; un événement commun n’apparaît qu’une fois. Ce choix est indépendant de la langue. Si un événement choisi disparaît avec un pays, la page l’indique.

« Vivant pendant… » ne regarde que les dates. Cochez « Présent dans le territoire de l’événement » pour exiger aussi un lieu de naissance ou de décès situé dans ce territoire **à l’époque** : Strasbourg en 1848 est en France, en 1905 non. Un lieu impossible à situer (département absent, frontière mal documentée, lieu vide) est écarté et compté à part ; « Inclure les lieux incertains » le réintègre. Ce n’est qu’un indice : naître quelque part ne prouve pas qu’on y vivait lors de l’événement.

Les événements internationaux n’exigent aucun territoire.

## Implexes

Il y a un implexe quand on descend d’un même ancêtre par plusieurs branches. Dans la version publique, le menu **Vue**, au-dessus du disque, permet de passer d’**Implexes**, qui affiche une seule case par personne commune, à **Sosa classique**, qui affiche chaque position numérotée séparément. La fiche de la personne liste ses chemins Sosa. La vue Implexes peut réorganiser les branches, ce qui change leur position autour du disque.

Lorsque deux enfants ou plus dans le disque ont les mêmes deux parents, un trait commun relie les parents et une flèche distincte mène à chaque enfant. D’autres liaisons peuvent être dessinées par des rubans individuels. Un repère ★ ou ! sur une liaison signale le chemin concerné.

Ouvrez **Filtres** et cochez **Implexes** pour mettre en évidence les branches des ancêtres communs jusqu’à l’enfant où elles se rejoignent. Décochez cette case pour retirer le surlignage violet tout en conservant la vue choisie et ses liens.

Le regroupement se fait d’après les fiches du GEDCOM. Deux fiches distinctes restent séparées, même si leurs noms et dates coïncident.

## Mode avancé avec Python

Téléchargez le ZIP de la branche main depuis le menu Code de GitHub. Décompressez-le dans un dossier de travail privé. Installez [Python 3](https://www.python.org/downloads/). Lancez **lancer.command** sur Mac ou **lancer.bat** sous Windows. Si besoin, ouvrez un terminal dans le dossier et tapez `python3 disque.py` sur Mac ou `py -3 disque.py` sous Windows. Choisissez la langue (1 pour le français), cherchez **François Exemple**, confirmez le numéro, répondez « o » pour cet exemple fictif puis appuyez sur Entrée pour ignorer Obsidian. La page **disque.html** s’ouvre dans le navigateur.

La page s’ouvre dans la langue choisie au premier lancement. Pour en changer durablement, relancez avec `--fr` ou `--en`, ou modifiez `"langue"` dans **reglages.json**.

### Votre arbre avec Python

Utilisez un autre dossier décompressé, hors du dépôt. Placez-y une copie de votre fichier .ged et relancez le programme. Gardez un seul export personnel, vérifiez le nom du fichier proposé. Une fois les réglages enregistrés, évitez de changer de GEDCOM dans ce dossier.

Saisissez quelques lettres du nom, choisissez la personne puis répondez aux questions. Les noms et dates des vivants sont affichés, sauf si vous répondez oui à la question sur le masquage. Ils sont alors absents de la page, personne centrale comprise. Leurs champs de fiche ne sont pas recopiés non plus, mais les notes d’autres personnes peuvent les nommer. La détection des vivants repose sur des estimations. Masquez-les avant de partager la page. Un choix déjà enregistré dans **reglages.json** (`afficher_vivants`) reste appliqué. Appuyez sur Entrée pour ignorer Obsidian. Le programme crée **disque.html** dans ce dossier. Chaque relance actualise cette page et réutilise **reglages.json**. Renommez ce fichier pour refaire les choix.

## Notes facultatives

Indiquez le dossier d’un coffre si vous souhaitez suivre vos recherches. Le programme crée les fichiers manquants dans **Disque généalogique** (**Genealogy wheel** si vous avez choisi l’anglais). Un dossier ou un fichier déjà créé dans l’une des deux langues est réutilisé, sans déplacement ni réécriture. Chaque autre centre configuré possède son propre sous-dossier. Utilisez un coffre de test pour débuter. Réservez le dossier principal à la même personne de départ. Les Sosa des notes sont ceux du centre de recherche, même quand vous explorez un autre point de vue : la page le rappelle et donne le numéro à utiliser.

Dans **Priorités et statuts.md**, sous l’en-tête du tableau, ajoutez par exemple `| 128 | prioritaire | Parents à trouver |`. Les autres statuts sont « à vérifier », « attente », « résolu » et « impasse » ; leurs équivalents anglais (priority, to check, waiting, resolved, dead end) sont acceptés. Seules les priorités avec parent manquant passent en orange. Un point d’interrogation dans le nom ou le statut « à vérifier » signale un point à contrôler. Dans la version navigateur, le rose apparaît quand **À vérifier ou contradictoire** est coché. « résolu » neutralise la case, « impasse » bloque aussi la branche. Dans **Fiches.md**, recopiez le modèle sans retrait sous `## S128`. Relancez le programme puis ouvrez la fiche sur le disque. Les informations saisies restent dans leur langue d’origine.

## Carnet d’enquêtes

Pour conserver vos recherches dans un fichier privé à sauvegarder ou transférer, voir [le carnet d’enquêtes](docs/CARNET.md).

## Compléter et exporter votre arbre

Pour ajouter ou corriger des ancêtres depuis le disque, exporter un GEDCOM et mettre à jour votre arbre, voir [ce guide](docs/ARBRE.md).

## Modifier une enquête depuis le disque

Facultatif, et seulement avec un coffre Obsidian déjà indiqué dans **reglages.json**. Lancez **modifier.command** sur Mac ou **modifier.bat** sous Windows (ou `python3 compagnon.py`). Le disque s’ouvre avec, dans chaque fiche, le bouton **Modifier l’enquête** : statut, objectif, preuves, question ouverte, prochaine action et date de vérification. **Voir les modifications** montre les lignes qui vont changer ; rien n’est écrit avant **Confirmer l’enregistrement**. Un motif écrit à la main dans le tableau des statuts n’est jamais effacé ni déplacé : la modification qui le ferait est refusée. Essayez d’abord sur une copie du coffre. Le masquage des vivants est relu à chaque action : après l’avoir activé, rechargez les pages déjà ouvertes, qui gardent à l’écran ce qu’elles ont chargé.

Si les vivants sont masqués, leurs notes ne sont pas modifiables depuis le disque. Seules les lignes concernées changent ; le reste des notes est conservé. Comme sur le disque 1.1, les champs ne s’affichent dans la fiche que pour les personnes prioritaires (avec un parent manquant) ou à vérifier ; le panneau, lui, les montre toujours. Un champ écrit sur plusieurs lignes ou en double reste à modifier dans Obsidian. Si la note a changé entre-temps, l’enregistrement est refusé : relisez-la.

**Restaurer** · **Annuler la dernière modification** rétablit les fichiers à l’identique tant que le service tourne et que les notes n’ont pas changé. Ensuite, chaque original se trouve dans **Sauvegardes AncestorScope**, à côté des notes : copiez le fichier `.bak` voulu, retirez la date et l’extension `.bak`, puis remplacez la note. Ces copies s’accumulent et contiennent les mêmes informations que vos notes.

Laissez la fenêtre ouverte pendant la saisie ; **Arrêter le service** ou Ctrl+C l’arrête. Le service n’est joignable que depuis votre ordinateur, par un lien à usage unique. **disque.html** reste consultable sans lui, en lecture seule.

Avec un carnet activé, le disque affiche le carnet et non le coffre. Ce panneau modifie toujours les notes : il annonce « Note enregistrée — carnet inchangé ». Pour reporter vos saisies, lancez `python3 carnet.py importer --notes`, vérifiez l’aperçu, puis ajoutez `--appliquer` et rechargez la page.

## Signaler un problème ou proposer une amélioration

Aucun compte n’est nécessaire. Dans la page, « Signaler un problème / Suggérer une amélioration » (panneau latéral ou « Aide ») ouvre un texte à compléter. Choisissez le motif, complétez, relisez, puis « Copier le texte » ou « Enregistrer en .txt ». Si la copie automatique est refusée, le texte est sélectionné : copiez-le au clavier.

Rien n’est envoyé, et seuls la version, la langue et le mode sont préremplis. Retirez les noms, dates privées et chemins personnels, et essayez de reproduire le problème avec l’arbre fictif. Le texte saisi est perdu quand la page est fermée ou rechargée. Aucune adresse de réception n’est encore ouverte : transmettez le texte à la personne qui vous a fourni AncestorScope. Une fois l’adresse définie, « Préparer un e-mail » ouvrira un brouillon dans votre messagerie, que vous relirez et enverrez vous-même.

Sans navigateur et sans connexion : `python3 disque.py --report=problem` (ou `improvement`, `question`) affiche le même modèle ; `python3 disque.py --help` liste les options.
