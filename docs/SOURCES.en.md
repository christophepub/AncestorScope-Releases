# Sources and supporting documents

[Version française](SOURCES.md)

From a person's record you can attach a record, photo or document to **an event** (birth, baptism, death, burial, marriage) or to **a parent link** (father or mother). The GEDCOM alone is enough to read them; adding one goes through the working tree ([ARBRE.en.md](ARBRE.en.md)). The original GEDCOM is never modified.

## From the disk

Start the workshop (`modifier-arbre.command` or `.bat`), open a record, then **Add a source or document**.

- Choose what the source supports, then enter its title (the only required field), author, repository, call number, image or page, the date and place **it states**, transcription, analysis and reliability.
- A source already entered can be reused for another citation: it is written once, and so is the attached file.
- The recorded date of the event does not change. When two citations give different dates or places, the record shows them side by side under “Conflicting sources”.
- **Remove** detaches an attachment added here. Citations that came with the GEDCOM cannot be deleted from AncestorScope.

## References and files

- An attached file (JPG, PNG, GIF, WebP, TIFF, PDF, TXT, 20 MB at most) is copied to `mon-arbre.ancestorscope-tree.pieces/`. **Back up that folder with the tree.**
- An `http(s)` link is kept as written. **Nothing is ever downloaded.**
- The record states for each document: file available, file unavailable, or remote link.

## Command line

```
python3 arbre.py cite @I4@ birth --title "Made-up record" --repository "Archive" --call-number "3 E 7" --page "image 12" --date 1870 --file scan.jpg --apply --en
python3 arbre.py list-sources @I4@ --en
python3 arbre.py uncite IDENTIFIER --apply --en
```

`--spouse @I3@` picks the marriage when there are several.

## In the GEDCOM

Citations are ordinary GEDCOM 5.5.1 structures (`SOUR`, `PAGE`, `DATA/TEXT`, `QUAY`, `NOTE`, `OBJE`, `REPO/CALN`). Three extensions are specific to AncestorScope:

| Extension | Where | Role |
|---|---|---|
| `_ANCS_CITE HUSB\|WIFE` | under `FAMC` | evidence for a parent link (father or mother): GEDCOM 5.5.1 has no standard place |
| `_ANCS_DATE` | under a citation | date this source states |
| `_ANCS_PLAC` | under a citation | place this source states |

**Other software may ignore or delete these extensions.** Parent-link evidence and per-source dates or places can then be lost, or copied into a note. Keep the working file. Event citations are standard and remain readable elsewhere. Attached files are not inside the `.ged`: copy the `.pieces` folder next to it, or they show as unavailable. 

Trial with Gramps 5.1.6 on Linux (made-up GEDCOM, import then re-export):

- kept on events: source, title, repository, call number, page, reliability, transcription and analysis;
- **lost**: parent-link evidence, and the date and place stated by each source. Gramps copies them into a note on the person (the export without the living removes that note);
- **altered**: a remote link is treated as a local file path;
- attached files are only picked up when the `.pieces` folder sits next to the imported `.ged`.

No other software has been checked.

## Updating from a new GEDCOM

Attachments follow the person, and the family for a marriage or a parent link. Parent-link evidence never moves to another parent. When the target can no longer be identified with certainty, the citation stays **pending** in the working file and is not exported. A citation already present in the new file is not duplicated.

## Privacy

- Living people hidden: the page contains **no** source or document, for anyone. Titles, transcriptions and files are free text that may name a living person.
- Export without the living: the rules of [ARBRE.en.md](ARBRE.en.md) apply. Citations and files about a living person, their union, or a parent link involving them are removed; a shared source keeps only title, author, repository and call number. Free text in citations about deceased people stays: **read it before sharing**.
- This export is also the public output. It further removes facts marked `RESN privacy` or `confidential` in the GEDCOM (a person marked so is hidden like a living one) and paths that describe your machine (absolute, `C:\…`, `file:`, `~`, `..`). Relative paths and `http(s)` links stay. The private export keeps everything.
- Disk with living people hidden: a birth or death marked `RESN privacy` or `confidential` shows no date or place, and a person or name marked so is hidden like a living one.
