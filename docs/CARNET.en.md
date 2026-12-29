# Research notebook

[Version française](CARNET.md)

The notebook is a private JSON file, for example `My research.ancestorscope.json`. It keeps your research outside the browser and finds it again after a GEDCOM re-export or on another computer. The GEDCOM stays separate and is still all you need to view the disk.

## In the page: “My research”

The **My research** button of the disk creates or opens a notebook. Each card then lets you edit the status, reason, objective, evidence, open question, next action and check date. The list shows investigations with their centre and ancestor, and those still to confirm. An open notebook is the only source of the markers shown.

- **Chrome and Edge**: “Automatic saving” writes to the chosen file after each change. It first asks for a second file to hold a copy of the version on disk. “Saved”, with name and time, only appears after the file has been read back. A file changed elsewhere is not overwritten. For a new notebook, choose an unused name.
- **Safari, Firefox, or after a refusal**: “Save / Export” downloads the notebook. It stays “Export requested” until “Check the copy” has read a file holding the latest revision.
- **Import** (JSON or Markdown) shows additions, duplicates, conflicts and people to confirm before changing anything, and can be cancelled. “Previous version” downloads the state before the last change.
- The browser keeps nothing: neither the notebook nor file access. Reopen the notebook at each visit. The page warns before leaving with unsaved changes.
- When living people are hidden, the page holds no identity details and “My research” is disabled.

The page is still built by `disque.py`: the GEDCOM is not read in the browser. Rebuild the page after a new GEDCOM.

## Obsidian notes folder (optional)

In a browser that can pick a folder (Chrome, Edge), “My research” offers **Choose a notes folder**: the vault, or its `Genealogy wheel` folder. The JSON notebook remains the reference; nothing is synchronised on its own.

- The folder opens read-only, only after your click. Only the two research notes of each centre on the disk are requested, by name: the vault is not browsed. No research note or folder is created. Access is not remembered; “Disconnect” forgets it. To also revoke the permission, use the browser’s site settings.
- **Bring notes into the notebook** opens the same preview as an import: additions, duplicates, conflicts, then your choice or cancellation.
- **Compare with the notes**, in a card, shows the tree, centre, person, files and the lines that would change. Writing is allowed only after “Write to the notes”. Each modified file is first copied, and the copy read back, into `Sauvegardes AncestorScope` next to the notes. A note changed in the meantime is not overwritten.
- Only the targeted lines change; everything else is preserved byte for byte. The reason is not written, and a field or statuses missing from the notebook are not erased from the notes. If a status row to be removed or replaced carries a reason, nothing is written (a person’s only status may change: it keeps its reason). An ambiguous structure or a multi-line value is refused: use the Markdown export instead.
- To restore, rename the `….md.bak` copy back to the note.
- Hidden living people: the feature is disabled.

Tried with a simulated folder in Chromium, not with a real folder picker or the Obsidian application. The browser cannot lock a file: avoid editing the same note in Obsidian while writing.

## Markdown cards

“Export as Markdown”, or `python3 carnet.py export cards.md --from my.json`, writes one card per investigation:

```
<!-- ancestorscope-markdown 1 -->

## Person name

<!-- enquete {"id":"…","tree":"…","centre":"…","person":"…","path":"00"} -->
- statuses: priority, check
- reason: Parents to find
- objective: First line
  continuation, indented by two spaces
<!-- /enquete -->
```

Keys are `statuses`, `reason` (repeatable), `objective`, `evidence`, `question`, `next_action` and `checked`. Edit values, not the comments. Text outside the blocks is ignored on import, and your file is never rewritten. Cards only complete a notebook that already knows the same people: the JSON file remains the full backup.

## Commands

Run them from the program folder. Add `--en` for English messages.

| Need | Command |
|---|---|
| Create a notebook from the Obsidian notes (or copy the notebook in use) | `python3 carnet.py export my.ancestorscope.json` |
| Check a file and how it links to the GEDCOM | `python3 carnet.py check my.ancestorscope.json` |
| Preview an import | `python3 carnet.py import other.json --into my.ancestorscope.json` |
| Confirm the import | same command with `--apply` |
| Bring the Obsidian notes into the notebook | `python3 carnet.py import --notes --into my.ancestorscope.json` |
| Show the notebook on the disk | `python3 carnet.py use my.ancestorscope.json`, then run the disk again |
| Go back to a backup | `python3 carnet.py restore my.ancestorscope.revision-1.json --into my.ancestorscope.json --apply` |

**On a new computer**, copy the program, your GEDCOM and the notebook, then run `use` and `disque.py`. For private use, living people are shown; add `--hide-living` to hide them. A choice already saved in `reglages.json` is kept.

`export` and `use` never replace an existing file. `import`, `restore` and `link` write only with `--apply`; before replacing a notebook they keep a `….revision-N.json` copy. Writing is atomic and abandoned if the file changed in the meantime. No command writes to the Obsidian vault.

Once a notebook is in use, the disk reads **the notebook instead of the notes**: after editing in Obsidian, run `import --notes`. To go back to the notes, remove the `"carnet"` line from `reglages.json`.

## Conflicts and people to confirm

The preview lists additions, duplicates and conflicts, field by field. When a conflict remains, choose `--conflicts keep` (current notebook) or `--conflicts replace` (source). An import never removes an investigation: a line deleted from the notes stays in the notebook.

A person is linked automatically if the GEDCOM has not changed, if a unique persistent identifier (`_UID`, `UID`, `_FSFTID`, `_FID`) points to them, or if name, sex, birth date and place and parents' names point to exactly one person. A Sosa number, a name alone or the GEDCOM reference `@I12@` after a re-export are not enough. Otherwise the investigation is **kept but not displayed** until you confirm:

```
python3 carnet.py link --into my.json --person IDENTIFIER=@I12@ --apply
python3 carnet.py link --into my.json --path INVESTIGATION=010 --apply
```

`check` gives the identifiers, candidates and possible paths. Two namesakes with identical details need confirming after each change to the GEDCOM, as long as it has no persistent identifiers.

If the GEDCOM is another tree, `import --notes --tree new` adds it to the notebook without merging. A notebook with several trees needs `--tree`.

## Format, version 1

Entirely fictional example, linked to `exemple-fictif.ged`: [exemple-fictif.ancestorscope.json](exemple-fictif.ancestorscope.json).

UTF-8 JSON. Keys and codes do not depend on the language; typed text is kept as is.

| Field | Content |
|---|---|
| `format` | `ancestorscope.notebook` |
| `schema_version` | `1` |
| `notebook_id` | stable notebook identifier (UUID) |
| `revision` | integer that grows with each content change |
| `exported_at` | ISO 8601 (UTC) date of the revision |
| `trees[]` | `id`, `people[]`, `centres[]` (person identifiers, the main one first at creation) |
| `trees[].people[]` | `id`, `xref`, `gedcom_sha256` (fingerprint of the tree as read), `gedcom_ids[]`, `clues` |
| `clues` | `name`, `sex`, `birth_date`, `birth_place`, `death_date`, `father_name`, `mother_name` |
| `investigations[]` | `id`, `tree`, `centre`, `person`, `path`, `statuses[]`, `reasons[]`, `fields` |
| `path` | line of descent from the centre: `0` father, `1` mother (`""`: the centre; `010`: Sosa 10) |
| `statuses` | `priority`, `check`, `waiting`, `resolved`, `deadend` |
| `fields` | `objective`, `evidence`, `question`, `next_action`, `checked` (all optional) |

Only followed people and centres are stored. A file is refused as a whole if it is truncated, from another version, inconsistent or has an unknown field: nothing is silently dropped on rewrite. Any new field needs a new version and a tested migration.

## Privacy and limits

- The notebook may name people, including living ones, even when they are hidden on the disk. Keep it private. Nothing is sent over the network.
- From the Obsidian notes, only statuses, their reason and the five card fields go into the notebook. Other free text stays in the vault only.
- In the page, emptying every field removes the investigation, and “Delete this tree’s research” offers a backup first.
- Only one schema version exists: no migration is needed or written yet.
- Checked on Linux with Chromium only. File pickers and write failures are simulated. Safari, Firefox, Edge, real Chrome, macOS and Windows remain to be tried.
