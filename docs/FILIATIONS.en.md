# Biological and adoptive lineages

[Version française](FILIATIONS.md)

AncestorScope navigates **two lineages only**: biological and adoptive. A person can have both, each link keeping its own certainty, evidence and history.

## On the disk

- The **biological** lineage is shown by default. When both are recorded, the child's record offers **Show the adoptive lineage**, and the way back. The person at the centre does not change; the record and the side panel say which lineage is shown.
- The nature comes from what is written, never from the order of the links in the file. Without a mention, the record says "nature not stated" or nothing.
- An adoption alone is shown, flagged as adoptive.
- A disputed or disproven link stays visible with that mention: nothing is deleted and no family is invented.
- "Parent unknown according to the record" applies to the biological lineage only.
- Research notes and statuses of a biological path do not apply to the adoptive branch shown in its place.

## Entering

In the workshop: **Add the father / mother** asks for the nature; **Add an adoptive father / mother**; **Qualify the link** (nature, certainty); a source can target the biological or the adoptive link. Each statement is appended to the history of the working file.

```
python3 arbre.py add @I4@ father --given Ancel --surname Essai --nature adoptive --apply
python3 arbre.py qualify @I4@ father --certainty challenged --apply
python3 arbre.py qualify @I4@ father --adoptive --certainty proven --apply
python3 arbre.py cite @I4@ father --adoptive --title "Fictitious ruling" --apply
```

## What is read from GEDCOM

| Mention | Reading |
|---|---|
| `FAMC` / `PEDI birth` | biological |
| `FAMC` / `PEDI adopted` | adoptive (both parents of the family) |
| `ADOP` / `FAMC` / `ADOP HUSB\|WIFE\|BOTH` | adoptive, for that parent or those parents |
| `CHIL` / `_FREL`, `_MREL` | `Natural`, `Birth`: biological; `Adopted`: adoptive; other: set aside |
| `FAMC` / `STAT proven\|challenged\|disproven` | certainty |
| None | nature not stated, behaviour unchanged |
| Any other value (`foster`, `sealing`, `step`, hypothesis…) | **neither shown in ancestries nor requalified**, kept in the private export |

## What is written

The `_ANCS_LINK HUSB|WIFE` extension under `FAMC`, with `_ANCS_PEDI` and `_ANCS_STAT`, qualifies one parent at a time. The standard `PEDI` and `STAT` are also written only when they stay true for both parents. The other original lines are kept.

**Possible losses**: other software may ignore `_ANCS_LINK` and see only `PEDI`/`STAT`, or nothing; it may also not tell two lineages apart. The history of statements stays in the working file, not in the GEDCOM. No third-party software has been tried on this.

## Without the living

If the child or one of its parents (in either lineage) is living or marked `RESN privacy` / `confidential`, or if the adoption or parent link carries that mark, the export **removes entirely** the adoptive links and the set-aside links, with their `ADOP` events, evidence, notes and media, and drops the nature mentions of the other links. Keeping the link without its nature would make it pass as biological. The masked page applies the same rules: no toggle, no adoptive link, no nature or certainty, and a record marked `RESN` is masked there like a living person. Free text written elsewhere is not analysed: read before sharing.
