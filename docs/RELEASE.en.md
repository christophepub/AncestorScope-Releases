# Checks and updates

[Version française](RELEASE.md)

## Status of the checks

French and English version under review, not released. Checked on Linux with Python 3.13 and headless Chromium 159, on the fictional 207-person GEDCOM and small fictional trees created by the tests. Markdown notes are simulated in a temporary folder; the editing service is tested on a fictional vault, including refusals, conflict and simulated write failures.

Not tested for this change: macOS, Windows, Safari, Firefox, mobile, double-click launchers, the Obsidian application, real Geneanet or Heredis exports. The 1.1 reference had been checked on macOS 27.3 with Python 3.14.11 and Chromium 156.

## Reproducing the tests

Use a clean copy. The tests without a browser only need Python. The full suite needs Playwright and Chromium, and regenerates both screenshots in `docs/`.

```
python3 -m unittest discover -s tests
python3 tests/regression.py
```

`docs/v1.1.sha256` describes the files of the 1.1 reference. Only the fictional GEDCOM still has to match; the code has evolved.

## Review before release

1. The technical lead proposes changes through a review request. The person in charge of publication checks the difference with main, note migration and the language criteria. Replay the tests per language and check screenshots, demos and help by hand. If the template, languages or catalogues changed, rebuild the demos with `python3 outils/demos.py`.
2. Prepare the ZIP from an explicit list of approved files. Check the fingerprint of the only fictional GEDCOM. Exclude settings, private outputs, vaults, personal links, secrets, histories, local paths and unnecessary metadata. Examine all branches and references before making a repository public.
3. Unzip into an empty folder. Open the demos offline. Try the launchers on the available systems. Document the limits and compute the SHA-256 of the ZIP. Keep as a draft.
4. Get Christophe’s agreement on the name and the exact package. Any change to the ZIP requires recomputing its fingerprint and presenting the new package. After approval, publish the tag and the matching version. Check the downloaded file.

## Installing an update

Back up your private files. Unzip the new version separately and try the example. In a clean copy, reuse your GEDCOM and settings only if the central person and identifiers are unchanged. Keep your vault where it is. Check the Sosa numbers and cards of each centre before putting the old version away.
