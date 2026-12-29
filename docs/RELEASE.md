# Vérification et mise à jour

[English version](RELEASE.en.md)

## État des contrôles

Version française et anglaise en cours de revue, non diffusée. Vérifié sous Linux avec Python 3.13 et Chromium 159 sans interface, sur le GEDCOM fictif de 207 personnes et de petits arbres fictifs créés par les tests. Les notes Markdown sont simulées dans un dossier temporaire ; le service de modification est testé sur un coffre fictif, y compris refus, conflit et pannes d’écriture simulées.

Non testé pour cette évolution : macOS, Windows, Safari, Firefox, mobile, lanceurs par double-clic, application Obsidian, export réel Geneanet ou Heredis. La référence 1.1 avait été vérifiée sur macOS 27.3 avec Python 3.14.11 et Chromium 156.

## Reproduire les tests

Utiliser une copie propre. Les tests sans navigateur n’exigent que Python. La suite complète demande Playwright et Chromium, et régénère les deux captures de `docs/`.

```
python3 -m unittest discover -s tests
python3 tests/regression.py
```

`docs/v1.1.sha256` décrit les fichiers de la référence 1.1. Seul le GEDCOM fictif doit encore correspondre ; le code a évolué.

## Revue avant diffusion

1. Le responsable technique propose ses changements par demande de revue. La personne chargée de la publication vérifie la différence avec main, la migration des notes et les critères de langue. Rejouer les tests par langue et vérifier à la main les captures, les démos et l’aide. Si le gabarit, les langues ou les catalogues ont changé, régénérer les démos avec `python3 outils/demos.py`.
2. Préparer le ZIP depuis une liste explicite de fichiers approuvés. Vérifier l’empreinte du seul GEDCOM fictif. Exclure les réglages, sorties privées, coffres, liens personnels, secrets, historiques, chemins locaux et métadonnées inutiles. Examiner toutes les branches et références avant de rendre un dépôt public.
3. Décompresser dans un dossier vierge. Ouvrir les démos hors ligne. Essayer les lanceurs sur les systèmes disponibles. Documenter les limites et calculer le SHA-256 du ZIP. Conserver en brouillon.
4. Recueillir l’accord de Christophe sur le nom et le paquet précis. Toute modification du ZIP impose de recalculer son empreinte et de présenter le nouveau paquet. Après validation, publier le tag et la version correspondante. Vérifier le fichier téléchargé.

## Installer une mise à jour

Sauvegardez vos fichiers privés. Décompressez la nouvelle version séparément et essayez l’exemple. Dans une copie vierge, reprenez votre GEDCOM et vos réglages seulement si le centre et les identifiants sont inchangés. Conservez votre coffre à son emplacement. Vérifiez les Sosa et les fiches de chaque centre avant de ranger l’ancienne version.
