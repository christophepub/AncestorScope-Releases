# Print and export

[Version française](EXPORT.md)

In `disque.html`, the **Print / Export** button opens a preview. Everything is computed in the page, with no connection and no conversion service. Preview, printing, SVG and PDF all come from one layout (`export/export.js`).

- **Area**: full view, framed as on screen, or the branch of the selected cell. Active filters dim the other cells and are written under the title.
- **Pedigree collapse**: if the page offers the grouped view (#21), the files reproduce it (one cell per person, ribbons, alerts per path), or classic Sosa if you prefer (`implexes`: `ecran` = as on screen, `classique`). A selected branch is always drawn in classic Sosa.
- **Theme**: light for printing, or night blue with the on-screen colours (without the glow or the starry background).
- **Format**: A4 to A0 or custom (in mm), portrait or landscape, four margins. Fit to page, or a set disk diameter.
- **PDF**: vector, embedded DejaVu Sans font, selectable text. Tiled: one page per A4 or A3 sheet, with overlap, crop marks, assembly plan and a 100 mm ruler.
- **SVG**: always the whole drawing at its final size, for a print shop. Letters are outlines: no font to install, but the text is not selectable.
- **Printing at home**: prefer the PDF, at 100% without "fit to page", then measure the test ruler.

## Living people

The "Names" setting (abbreviated or hidden) also applies to the centre and the subtitle. It does not remove years: for living people, use "Hide living people".

"Hide living people" replaces their names with "Living" and removes their years and research marks, including at the centre and in the subtitle. Cards, notes and sources are never exported. **The title and free text are reproduced as typed.** Hiding at export time does not clean `disque.html`: to share the page itself, hide living people when generating it.

The tests place a marker text in every slot of a fictitious tree (names, dates, places, notes, other GEDCOM fields, file names) and check that none comes out, then that two trees differing only in their living people give identical masked files. Still visible: that "Living" cells exist and where, the filter values you picked (years, events, departments of deceased people) and, when printing, any header the browser adds (file path): turn headers off.

## Command line

```bash
python3 outils/exporter.py disque.html --settings export.json --output exports --lang en
```

`export.json` holds only the settings to change. Setting names and values are the same in every language:

```json
{"format": "A2", "orientation": "paysage", "generations": 7, "masquer": true, "mosaique": true, "feuille": "A4"}
```

| Setting | Values (default first) |
|---|---|
| `vue` (area) | `complete`, `cadree` (framed), `selection` |
| `generations` | 0 (as on screen), or 3 and more |
| `noms` (names) | `complets` (full), `abreges` (short), `masques` (hidden) |
| `theme` | `clair` (light), `nuit` (night) |
| `masquer` (hide living), `marques` (marks), `legende` (legend) | `false`, `true`, `true` |
| `titre` (title), `texte` (free text) | text |
| `format` | `A4`, `A3`, `A2`, `A1`, `A0`, `perso` (custom, with `largeur` width, `hauteur` height) |
| `orientation` | `portrait`, `paysage` (landscape); A formats only |
| `haut`, `bas`, `gauche`, `droite` (margins) | 10 (mm) |
| `echelle` (scale) | `page` (fit), `diametre` (with `diametre` in mm) |
| `mosaique` (tiles), `feuille` (sheet), `sens` (sheet orientation), `recouvrement` (overlap) | `false`, `A4`, `portrait`, 10 |

This tool needs Playwright and its Chromium. It has no filters or selection (nothing is clicked), so `selection` gives the full view.

## Limits

- Latin, Greek and Cyrillic font. A missing character is reported and replaced by "?".
- The Print button depends on the browser (scaling, printer margins). Only Chromium on Linux is tested. Not Safari, not Firefox, no paper print.
- The Mac and Windows apps (#4) do not exist yet.
