# Consistency and possible duplicates

[Version française](COHERENCE.md)

AncestorScope rereads the dates and links of the tree and reports what does not add up. **Nothing is corrected or merged.**

## Where to see them

The **Checks** button on the disk opens a table: severity, finding, written facts, people (with their number of sources). A name opens the record, with its sources and documents; a person who is not on the disk is moved to the centre. The record lists that person’s findings and a dot marks their cell. On the command line: `python3 arbre.py check`.

## Severities

| Severity | Meaning |
|---|---|
| Certain error | impossible whatever the precision of the written dates |
| Unlikely | impossible if an “about, estimated, calculated” date is exact, or a contradiction to check |
| Insufficient data | a “between … and …” range prevents a verdict, or the date is unreadable |
| Possible duplicate | two records with shared clues |

`before`, `after` and `between` are read as bounds; no margin is added to `about`. A day that does not exist (31 April, 29 February 1900) is reported, not corrected; the calendar is Gregorian, and a date in another calendar is “unreadable”.

## What is checked

- Birth, baptism, death, burial and marriage in a possible order.
- Biological links, or links of unstated nature: child born before a parent, born after the mother’s death, or more than a year after the father’s (by year).
- Two biological fathers or mothers; a parent recorded as unknown yet identified; a person who is their own ancestor.
- Two incompatible versions of one event, unreadable dates.

An adoptive link has no age constraint. A disproven link is ignored.

**Unusual ages**, always reported as unlikely (thresholds decided in ticket #36, gathered in `SEUILS` in `coherence.py`): mother under 15 or over 50 at the birth, father under 15 or over 70, marriage before 15, death beyond 105. Ages are completed years and the gap must be certain from the written dates: bare years that leave a doubt report nothing.

## Possible duplicates

Two records are paired when their names are identical (accents and order ignored) and at least one clue supports it: birth or death year, a shared or same-named parent or spouse, source identifier. A place alone is not enough. Overlapping given names need two clues. Excluded: different sexes, incompatible exact dates, ancestor and descendant, “unknown” names. An ancestor reached by two paths (pedigree collapse) is **one record**: it never forms a duplicate.

These are clues, not an identification: same-named cousins may show up, and a duplicate spelled differently goes unnoticed.

## Explaining a finding

In the workshop, **Explain** asks for a reason. On the command line:

```
python3 arbre.py check
python3 arbre.py justify KEY --reason "Later register entry" --apply
```

The finding stays listed, marked “explained”, with every successive explanation and its date. If the dates or clues change later, it is marked for review.

## Storage and compatibility

Findings are recomputed at each display and stored nowhere. Explanations are in the **work file** (`justifications` key), attached to stable person identifiers: they survive an update from a new GEDCOM. **They are not exported to GEDCOM**: other software will not see them, and a tree rebuilt from the export alone loses them. An older AncestorScope refuses a work file that has this key.

## Without living people

Checks then run on what the public export would contain, without living people or records marked `RESN privacy` or `confidential`: no finding, counter or mark concerns them. Explanations, being free text, are neither shown nor editable. A finding between a deceased and a living person disappears too.
