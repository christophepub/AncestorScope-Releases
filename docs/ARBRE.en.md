# Complete, correct, export and update your tree

[Version française](ARBRE.md)

The original GEDCOM is **never modified**. Your additions and corrections are saved separately in a private work file; export produces a new `.ged` file.

Sources and documents attached to events and parent links: [SOURCES.en.md](SOURCES.en.md).

Biological and adoptive lineages, certainty of links: [FILIATIONS.en.md](FILIATIONS.en.md).

Inconsistencies and possible duplicates: [COHERENCE.en.md](COHERENCE.en.md).

## From the disk

Double-click `modifier-arbre.command` (Mac) or `modifier-arbre.bat` (Windows), or run `python3 atelier.py --en`. The page opens on `127.0.0.1`: nothing is sent over the network. Python 3 is enough, without Obsidian or a notebook. Stop with Ctrl+C.

- **Add a father or mother**: open the child's card. Create a person or link one already in the tree. Details may stay partial.
- **Parent unknown according to a record**: tick “recorded as unknown” and give the record reference. No person is created. The child's card keeps the source; it can be removed.
- **Edit details**: from the card. An emptied value is cleared.
- **Review** then **Save**: nothing is written before. Each save is on disk at once and keeps a copy of the previous state.
- The “My research” panel is not shown in this workshop: use it in `disque.html`.
- **Export GEDCOM**: the complete file, for your genealogy software.
- **Update this tree**: choose the new export. The summary is shown before any change.

Dates accept `1870`, `12/03/1870`, `12 MAR 1870`, `about 1870`, `before 1870`, `after 1870`, `between 1868 and 1872`. On the disk: `~1870`, `<1870`, `>1870`, `1868/1872`. Filters never treat an “about” date as certain and report possible matches.

## Command line

`disque.py` shows the enriched tree once the work file exists. Commands that change something show a preview first; add `--apply`.

| Need | Command |
|---|---|
| Find a person's reference | `python3 arbre.py find smith` |
| Add a parent | `python3 arbre.py add @I4@ father --given Ancel --surname Essai --birth-date "about 1840"` |
| Link an existing person | `python3 arbre.py link @I3@ father @A1@` |
| Correct or clear | `python3 arbre.py edit @I4@ --birth-date 1872 --death-place ""` |
| Export | `python3 arbre.py export new.ged` (`--hide-living` if needed) |
| Update | `python3 arbre.py update new-export.ged` |
| Go back to a revision | `python3 arbre.py restore mon-arbre.ancestorscope-tree.revision-1.json` |

Add `--en` for English messages.

## Parent unknown according to a record

`python3 arbre.py attest @I4@ father --record "Reims, 1870, entry 12"`, and `retract` to remove it. A name such as “Unknown”, a death, a dead end or a missing parent prove nothing. The attestation is tied to the child, the family and the role, and written to the GEDCOM with an AncestorScope extension, under the filiation:

```
1 FAMC @F1@
2 _ANCS_UNKNOWN HUSB
3 _ANCS_SOURCE Reims, 1870, entry 12
```

`WIFE` means the mother. A family without parents is created if needed. **Other software may ignore or drop this extension**: keep the work file. Tried with Gramps 5.1.6: the two lines are not understood, and Gramps copies them into a note on the person, record reference included. After that, the branch is no longer closed and the reference sits in an ordinary note. The export without living people removes notes containing `_ANCS_`. If a parent is identified later, the attestation stays and the card flags the conflict. After an update where the family concerned can no longer be identified with certainty, the attestation stays pending in the work file (flagged ⚠): record it again on the right family. In the export without living people, the source is removed (free text); the attestation of a deceased person stays.

## Updating from a new GEDCOM

For each corrected field, the original, your entry and the incoming value are compared. A re-imported old value does not undo your correction; a value equal to yours settles it; a third value opens a conflict, and yours stays until you choose. Your additions missing from the new file are kept. If they reappear, they are matched by identifier or after your confirmation, without duplicates. A truncated or unrelated file is refused. An active research notebook follows corrected or renumbered people.

## Files

- `mon-arbre.ancestorscope-tree.json`: additions, corrections, conflicts; identity clues (name, dates, parents) for the people concerned.
- `mon-arbre.ancestorscope-tree.sources/`: copies of the GEDCOM files used.
- `…revision-N.json`: previous states.

They hold family data: keep them private and back them up **together**. To return to the GEDCOM alone, remove the `"arbre_travail"` line from `reglages.json`.

## Formats, privacy and limits

- GEDCOM 5.5 and 5.5.1 in UTF-8, UTF-16 with BOM, or ANSI (Windows-1252). ANSEL with accents is refused. GEDCOM 7 is untested. Unchanged lines are copied exactly, including sources, media, notes and extensions.
- Media stay references: no file is copied or downloaded.
- Private export: complete, living people included. If living people are hidden, or on request, they are reduced to “Living” with their links; their details, notes, sources and media are removed, including indirectly attached pieces. A note or media shared with another person is removed too; a shared source stays cited (title, author, repository, page) without its notes, text or media. Pieces no person cites, records without a reference, the submitter and header notes are removed, as are relationships, witnesses and notes written under a link to a living person. Free text on other people is not scanned: **read the file before sharing it**.
- Independent reader checked: Gramps 5.1.6 on Linux (fictional GEDCOM 5.5.1: citation, page and media stay attached to the right marriage). No other software is verified. macOS, Windows, Safari and Firefox remain to be tested.
- Not yet: removing a person or an imported link, adding a spouse or child, editing without the local service.
