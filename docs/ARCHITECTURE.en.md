# Languages, countries and design

[Version française](ARCHITECTURE.md)

## One engine, separate resources

| File | Role |
|---|---|
| `disque.py` | Reads the GEDCOM and notes, computes Sosa numbers, hides the living, assembles the page |
| `gabarit.html` | Drawing, filters, cards and search |
| `dossiernotes.js` | Optional Obsidian notes folder, from the page |
| `carnet.py`, `mesenquetes.js` | Research notebook: command line and editing in the page |
| `coherence.py`, `coherence.js` | Consistency checks and possible duplicates, and their display |
| `export/` | [Printing, SVG and PDF](EXPORT.en.md): script and font embedded in the page |
| `i18n/<code>.json` | Texts of one language: console, interface, dates, note labels |
| `catalogues/<country>.json` | Events of one country, plus `int.json` for international ones |
| `catalogues/territoires.json` | Territories and the dates they belonged to each state |

The generated page embeds every language and catalogue: no network access. Its data is independent of the language (raw GEDCOM dates, statuses `priority`, `check`, `waiting`, `resolved`, `deadend`, fields `objective`, `evidence`, `question`, `next_action`, `checked`).

## Adding a language

Copy `i18n/fr.json` to `i18n/<code>.json`, translate it, run the tests. The language appears in the start-up question, as the `--<code>` option and in the page list. French is the reference: a missing key is shown in French, and the tests report any missing key or variable. Plurals follow the rules of `meta.locale` (`_one`, `_other` and, if the language needs them, `_two`, `_few`, `_many`). Event and territory names are translated in the catalogues; otherwise French is shown.

## Adding a country or an event

Create `catalogues/<country>.json` with `id`, `order`, `labels`, `events` and, to reuse an event defined elsewhere, `include`. Each event has a stable identifier, `from` and `to` years, labels, a `source` and a `scope`:

- `{"states": ["FR"]}`: places belonging to that state during the event;
- `{"territories": ["belgium"]}`: places within that geographic area, whatever the state;
- `{"all": true}`: international event.

Then rebuild the demos with `python3 outils/demos.py`.

## Limits of the territories

A place is located from its text, to the nearest year. Only the changes listed in `territoires.json` are known: they cover the main border changes relevant to the catalogues provided, not all of history. An unrecognised place, an uncovered year or “Town, France” without a department before 1945 is declared uncertain, and the user decides. An area only partly concerned stays uncertain (“Lorraine” without a department between 1871 and 1918, Alpes-Maritimes before 1860).

## Local editing service

`notes_obsidian.py` holds the rules for reading and writing notes, shared by `disque.py` and `compagnon.py`. The service listens on 127.0.0.1 only, opens the session through a single-use link, then requires an `HttpOnly` cookie, the exact host and origin, and a per-page token. Requests name a research centre, a Sosa number and a person; paths are derived by the server. `edition.html` is added to the served page only: **disque.html** holds neither the panel nor any secret.

Before writing: fingerprint of both notes and of the GEDCOM, read-back of the result, refusal of symbolic links, verified copy, then atomic replacement. Limits: cookies do not distinguish ports, so a malicious program running on the same computer is not ruled out; a short interval remains between the last check and the replacement; replacing a file can lose system-specific metadata (tags, creation date).

## Running without a terminal, and in the browser

The demos open with a double-click. For your own tree, `lancer.command` and `lancer.bat` avoid typing a command, but they open a console for the questions and require Python 3 (standard library only).

The GEDCOM is not yet processed in the browser. Drawing, filters, translations and territories already run there; GEDCOM reading, Sosa numbering, hiding the living and the notes are in Python. A web version needs either porting them to JavaScript with parity tests, or embedding a Python interpreter (Pyodide), which is much heavier. That study remains to be done.

Person identifiers inside the page follow the GEDCOM order and are valid for that page only. Follow-up kept from one export to the next uses the stable keys of the [research notebook](CARNET.en.md) (`carnet.py`).
