# AncestorScope · Guide

[Version française](GUIDE.md)

## First visit

1. Download the ZIP of the main branch from GitHub’s Code menu. Unzip it into a private working folder. Install [Python 3](https://www.python.org/downloads/). Run **lancer.command** on Mac or **lancer.bat** on Windows. If needed, open a terminal in the folder and type `python3 disque.py` on Mac or `py -3 disque.py` on Windows. Choose the language (2 for English), search for **François Exemple**, confirm the number, answer “y” for this fictional example, then press Enter to skip Obsidian. The page **disque.html** opens in the browser.
2. Click a name, then Father, Mother or Child. Click outside the disk to close the card. Use the mouse wheel to zoom and drag to move the disk. “Recentre the view” restores the framing. The “Help” button sums up these gestures.
3. Search for a name or a Sosa number and press Enter. The person shown at the centre is S1. Their father is S2 and their mother S3. For any number n, the parents are 2n and 2n+1. Number search refers to the disk on screen. “Back to me” returns to the start.
4. The slider sets the number of rings, up to 15 depending on the tree. A person can appear in several places. The totals distinguish people from cells.

## Language

The “Language” list changes the whole interface without touching filters, countries or framing. Names, places and your notes stay exactly as you typed them. The page opens in the language chosen at first launch; to change it for good, run again with `--fr` or `--en`, or edit `"langue"` in **reglages.json**.

## Your tree

Use another unzipped folder, outside the repository. Put a copy of your .ged file in it and run the program again. Keep a single personal export and check the file name shown. Once the settings are saved, avoid switching GEDCOM in that folder.

Type a few letters of the name, choose the person, then answer the questions. Names and dates of living people are shown unless you answer yes to the question about hiding them. They are then left out of the page, central person included. Their research card fields are not copied either, but notes about other people may still name them. Detecting the living relies on estimates. Hide them before sharing the page. A choice already saved in **reglages.json** (`afficher_vivants`) still applies. Press Enter to skip Obsidian. The program creates **disque.html** in this folder. Each new run refreshes the page and reuses **reglages.json**. Rename that file to answer the questions again.

## Filters

- Select a department (or county) of birth or death. Shift or Ctrl/⌘ + click adds a choice. The filter uses the level declared by the GEDCOM (`PLAC FORM`) or, failing that, a recognised French department, Belgian province, or British or Irish county, when the region and country that follow agree. A locality alone, a region, an unknown value or an uncertain place gets no department; the place text is kept on the card.
- Combine birth years, a year of life and historical events. Untick “All selected events” to accept at least one event. When a date is missing, the calculation may assume a 40-year span. These results are indicative.
- A faded empty cell is a parent **still to find**; it is drawn on every ring shown. An **“Unknown”** cell is a parent explicitly unknown according to the record: nothing is drawn beyond it. A parent missing from the file, a name such as “Unknown” or a death do not prove this. Entering such a record is not available yet (issue #29). A person who exists but has no name is shown as “Unnamed”.
- “Clear the filters” restores all branches and keeps the language and countries.

## Search for an ancestor in the chart

The “Search for an ancestor in this chart” field never changes the centre. It matches all or part of a first name or surname, ignoring case and accents, among the ancestors of the centre person, including those beyond the generations shown. Every visible match is highlighted. The list has one line per Sosa number: picking one (click, or arrows then Enter) isolates that single position and opens its card. If it is beyond the chart, a button offers to show the generations needed. Escape closes the list, “Clear search” removes the search and leaves the filters alone. Masked living people are never found or counted.

## Search for an ancestor in the chart

The “Search for an ancestor in this chart” field never changes the centre. It matches all or part of a first name or surname, ignoring case and accents, among the ancestors of the centre person, including those beyond the generations shown. Every visible match is highlighted. The list has one line per Sosa number: picking one (click, or arrows then Enter) isolates that single position and opens its card. If it is beyond the chart, a button offers to show the generations needed. Escape closes the list, “Clear search” removes the search and leaves the filters alone. Masked living people are never found or counted.

## Countries and territories

The “History” menu chooses the catalogues: France, United Kingdom and Ireland, Belgium, International. You can tick several; a shared event appears only once. This choice is independent of the language. If a selected event disappears with a country, the page says so.

“Alive during…” looks at dates only. Tick “Present in the event’s territory” to also require a birth or death place lying within that territory **at the time**: Strasbourg is in France in 1848, not in 1905. A place that cannot be located (missing department, poorly documented border, empty place) is left out and counted separately; “Include uncertain places” brings it back. This is only a hint: being born somewhere does not prove one lived there during the event.

International events require no territory.

## Pedigree collapse

When the same ancestor is reached through several paths from the person in the middle, the disk opens in **grouped view**: one cell per person, carrying all their Sosa numbers (S16·20), with their ancestry drawn once. Branches are reordered to bring the paths together, so the father is no longer always on the left. When two paths stay apart, an **IMPLEX** ribbon links them to the cell. An alert stays on its own path (“S30 !”). The card lists every path. The **View** menu switches back to “Classic Sosa”.

People are grouped by their GEDCOM record, never by name or dates: two duplicate records stay two cells. On a large tree with many collapses the order found may not be the best possible, and the first display can take a few seconds.

## Optional notes

Give the folder of a vault if you want to follow your research. The program creates the missing files in **Genealogy wheel** (**Disque généalogique** if you chose French). A folder or file already created in either language is reused, without moving or rewriting it. Each additional central person has its own subfolder. Start with a test vault. Keep the main folder for the same starting person. Sosa numbers in the notes are those of the research centre, even when you explore another viewpoint: the page reminds you and gives the number to use.

In **Priorities and statuses.md**, under the table header, add for example `| 128 | priority | Parents to find |`. The other statuses are “to check”, “waiting”, “resolved” and “dead end”; the French equivalents (prioritaire, à vérifier, attente, résolu, impasse) are accepted. Only priorities with a missing parent turn orange. A question mark in the name or “to check” gives pink. “resolved” clears the cell, “dead end” also blocks the branch. In **Research cards.md**, copy the model without indentation under `## S128`. Run the program again, then open the card on the disk. What you type stays in its original language.

## Research notebook

To keep your research in a private file you can back up or move, see [the research notebook](docs/CARNET.en.md).

## Complete and export your tree

To add or correct ancestors from the disk, export a GEDCOM and update your tree, see [this guide](docs/ARBRE.en.md).

## Editing research from the disk

Optional, and only with an Obsidian vault already set in **reglages.json**. Run **modifier.command** on Mac or **modifier.bat** on Windows (or `python3 compagnon.py`). The disk opens with an **Edit research** button in each card: status, objective, evidence, open question, next action and check date. **Preview changes** shows the lines that will change; nothing is written before **Confirm and save**. A reason written by hand in the status table is never erased or moved: a change that would do so is refused. Try it on a copy of the vault first. The setting for hiding living people is read again at each action: after turning it on, reload pages already open, which keep what they loaded on screen.

If the living are hidden, their notes cannot be edited from the disk. Only the affected lines change; the rest of your notes is kept. As on the 1.1 disk, fields appear on the card only for priority people (with a missing parent) or people to check; the panel always shows them. A field written on several lines or twice must still be edited in Obsidian. If the note changed in the meantime, saving is refused: read it again.

**Restoring** · **Undo last change** restores the files exactly while the service is running and the notes have not changed. Afterwards, each original is in **Sauvegardes AncestorScope** (backups), next to the notes: copy the `.bak` file you want, remove the date and the `.bak` extension, then replace the note. These copies accumulate and hold the same information as your notes.

Keep the window open while typing; **Stop the service** or Ctrl+C stops it. The service is reachable only from your computer, through a single-use link. **disque.html** can still be read without it.

With an active notebook, the disk shows the notebook, not the vault. This panel still edits the notes and says “Note saved — notebook unchanged”. To bring your input over, run `python3 carnet.py import --notes`, check the preview, then add `--apply` and reload the page.

## Report a problem or suggest an improvement

No account is needed. In the page, “Report a problem / Suggest an improvement” (side panel or “Help”) opens a text to fill in. Choose the reason, fill it in, check it, then “Copy the text” or “Save as .txt”. If automatic copy is refused, the text is selected: copy it with the keyboard.

Nothing is sent, and only the version, language and mode are prefilled. Remove names, private dates and personal file paths, and try to reproduce the problem with the sample tree. What you typed is lost when the page is closed or reloaded. No reception address is open yet: pass the text to the person who gave you AncestorScope. Once the address is set, “Prepare an email” will open a draft in your mail app, for you to check and send yourself.

Without a browser or connection: `python3 disque.py --report=problem` (or `improvement`, `question`) prints the same template; `python3 disque.py --help` lists the options.
