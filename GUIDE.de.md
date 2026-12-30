# AncestorScope · Erste Schritte

[Français](GUIDE.md) · [English](GUIDE.en.md) · **Deutsch** · [Español](GUIDE.es.md) · [Português](GUIDE.pt.md)

[README auf Deutsch](README.de.md)

## Erster Besuch

1. **Online** · Öffnen Sie [AncestorScope](https://ancestorscope.com/). Wählen Sie **Mit einem fiktiven Stammbaum ausprobieren** oder **Meine GEDCOM-Datei öffnen**. Die Datei bleibt auf Ihrem Gerät. Sie benötigen weder eine Installation noch ein Konto.
2. **Offline auf Mac oder Windows** · Laden Sie [AncestorScope-local.html](https://github.com/christophepub/AncestorScope-Releases/releases/download/pilote-hors-ligne-6/AncestorScope-local.html) herunter und doppelklicken Sie auf die Datei, um sie im Browser zu öffnen.

Außerdem steht ein [Fortgeschrittener Modus mit Python](#fortgeschrittener-modus-mit-python) zur Verfügung.

## Die Scheibe bedienen

Klicken Sie auf einen Namen, um die Personenkarte zu öffnen. Von dort gelangen Sie zum Vater, zur Mutter oder zu einem Kind. Mit dem Mausrad vergrößern Sie den Ausschnitt, durch Ziehen verschieben Sie ihn. **Ansicht neu zentrieren** stellt den ursprünglichen Ausschnitt wieder her. Unter **Hilfe** finden Sie die Bedienungshinweise.

Mit dem Feld **Scheibe zentrieren auf…** wechseln Sie die Ausgangsperson. Geben Sie einen Namen oder eine Sosa-Nummer der aktuellen Scheibe ein. Die Ausgangsperson ist S1, ihre Eltern sind S2 und S3. Für eine Position n lauten die Nummern der Eltern 2n und 2n+1. **Zurück zu mir** führt zur ursprünglichen Ausgangsperson. Der Regler oben stellt die Zahl der Generationen ein, je nach Stammbaum bis zu 15. Die Statistik unterscheidet Personen und besetzte Positionen.

Die Sprache wählen Sie in der Oberfläche. Namen, Orte und Ihre eigenen Notizen bleiben in der Originalsprache.

## Filter und Suche

- Wählen Sie unter **Filter** eine Geburts- oder Sterberegion. Mit Umschalt oder Strg/⌘ und einem Klick nehmen Sie weitere Einträge hinzu. Der Gebietsfilter verwendet die GEDCOM-Angabe `PLAC FORM` oder eine eindeutig erkannte französische, belgische, britische oder irische Verwaltungseinheit. Unsichere Orte bleiben in der Personenkarte erhalten.
- Kombinieren Sie Geburtsjahre, ein Lebensjahr und historische Ereignisse. Ist die Option für alle ausgewählten Ereignisse deaktiviert, genügt eines davon. Bei fehlenden Daten kann die Anwendung einen Zeitraum von 40 Jahren schätzen. Solche Ergebnisse dienen als Anhaltspunkte.
- Eine schwach gezeichnete leere Zelle markiert einen noch zu ermittelnden Elternteil. **Unbekannt** bedeutet, dass ein Elternteil in einer Urkunde ausdrücklich als unbekannt belegt ist. Dahinter endet der Zweig. Eine leere Angabe, ein Todeseintrag oder der Name „Unbekannt“ reichen für diesen Nachweis nicht aus. **Ohne Namen** bezeichnet eine vorhandene Person ohne Namenseintrag.
- **Filter zurücksetzen** stellt alle Zweige wieder her und behält Sprache und Länder bei.

Die Vorfahrensuche innerhalb der Scheibe behält die Ausgangsperson bei. Sie findet Namensbestandteile unabhängig von Großschreibung und Akzenten. Die Liste zeigt einen Treffer je Sosa-Position. Wählen Sie ihn mit der Maus oder mit Pfeiltasten und Eingabetaste, um genau diese Position hervorzuheben und ihre Karte zu öffnen. Für Treffer außerhalb des sichtbaren Bereichs bietet die Anwendung an, weitere Generationen einzublenden. Escape schließt die Liste. Das Löschen der Suche lässt andere Filter bestehen. Ausgeblendete lebende Personen erscheinen weder in der Suche noch in der Trefferzahl.

## Länder und historische Gebiete

Unter **Geschichte** stehen die Kataloge für Frankreich, Großbritannien und Irland, Belgien sowie internationale Ereignisse zur Verfügung. Länderauswahl und Sprache sind unabhängig voneinander. Gemeinsame Ereignisse erscheinen nur einmal.

**Am Leben während… (Geschichte)** prüft die Lebensdaten. Die zusätzliche Gebietsoption prüft, ob der Geburts- oder Sterbeort zur Zeit des Ereignisses im betreffenden Gebiet lag. Ein Geburtsort ist ein Anhaltspunkt für einen Aufenthalt. Unsichere Orte lassen sich bei Bedarf einbeziehen. Internationale Ereignisse sind an kein Gebiet gebunden.

## Ahnenschwund

Ahnenschwund liegt vor, wenn dieselbe Person über mehrere Zweige zu Ihren Vorfahren gehört. In der Ansicht **Ahnenschwund** hat sie eine gemeinsame Zelle. In **Sosa klassisch** erscheint jede nummerierte Position getrennt. Die Personenkarte listet die Sosa-Pfade. In der gruppierten Ansicht können Zweige anders angeordnet sein.

Haben mindestens zwei dargestellte Kinder dieselben beiden Eltern, verbindet eine gemeinsame Linie die Eltern und je ein Pfeil führt zum jeweiligen Kind. Andere Verbindungen können als einzelne Bänder erscheinen. Die Markierungen ★ und ! beziehen sich auf den jeweiligen Pfad. Aktivieren Sie im Bereich **Filter** den Eintrag **Ahnenschwund**, um die Linien von den gemeinsamen Vorfahren bis zu dem Kind hervorzuheben, bei dem sie wieder zusammenlaufen. Beim Abwählen verschwindet die violette Hervorhebung. Ansicht und Verbindungen bleiben erhalten. Die Gruppierung beruht auf GEDCOM-Personendatensätzen. Zwei getrennte Datensätze bleiben getrennt, auch bei gleichem Namen und gleichen Daten.

## Drucken und exportieren

Öffnen Sie die Druck- und Exportfunktion oben in der Scheibe. Sie können einen PDF- oder SVG-Export erzeugen. Prüfen Sie beim Teilen, ob lebende Personen wie beabsichtigt ausgeblendet sind. Eine gespeicherte HTML-Datei kann private Daten enthalten. Einzelheiten stehen in der [Druck- und Exportanleitung auf Englisch](docs/EXPORT.en.md).

## Fortgeschrittener Modus mit Python

Laden Sie über **Code** das ZIP des Zweigs `main` herunter und entpacken Sie es in einem privaten Arbeitsordner. Installieren Sie [Python 3](https://www.python.org/downloads/). Starten Sie **lancer.command** unter macOS oder **lancer.bat** unter Windows. Im Terminal können Sie im selben Ordner `python3 disque.py` unter macOS oder `py -3 disque.py` unter Windows verwenden.

Die Kommandozeilenfassung in diesem Repository bietet Französisch und Englisch. Wählen Sie 1 oder 2. Suchen Sie nach **François Exemple**, bestätigen Sie die Nummer und antworten Sie auf die Bestätigung der Beispieldatei mit „o“ auf Französisch oder „y“ auf Englisch. Mit der Eingabetaste überspringen Sie Obsidian. Der Browser öffnet **disque.html**. Die Sprache ändern Sie mit `--fr`, `--en` oder über `"langue"` in **reglages.json**.

### Eigener Stammbaum mit Python

Entpacken Sie für die eigenen Daten eine weitere Kopie außerhalb des Repositories und legen Sie dort eine Kopie Ihrer GEDCOM-Datei ab. Belassen Sie nur eine persönliche GEDCOM-Datei in diesem Ordner und prüfen Sie den vorgeschlagenen Dateinamen. Wählen Sie die Ausgangsperson und beantworten Sie die Fragen zum Ausblenden lebender Personen und zu Obsidian. Das Programm aktualisiert bei jedem Lauf **disque.html** und verwendet die gespeicherten Einstellungen. Zum Wiederholen der Fragen können Sie **reglages.json** umbenennen.

### Forschungsnotizen und Obsidian

Die Obsidian-Anbindung ist freiwillig. Beginnen Sie mit einem Test-Tresor. Die Sosa-Nummern in den Notizen beziehen sich auf die ursprüngliche Forschungsperson. Mit einem bereits eingerichteten Tresor öffnen **modifier.command**, **modifier.bat** oder `python3 compagnon.py` die lokale Bearbeitung. Prüfen Sie die Vorschau vor dem Speichern. Der Dienst läuft nur auf Ihrem Gerät. Beenden Sie ihn nach der Bearbeitung. **disque.html** bleibt im Browser lesbar.

Weitere Schritte finden Sie in der [englischen Anleitung zur Bearbeitung und Wiederherstellung](GUIDE.en.md#editing-research-from-the-disk), im [Forschungsnotizbuch](docs/CARNET.en.md) und in der [Anleitung zur Baumbearbeitung und zum GEDCOM-Export](docs/ARBRE.en.md). Diese Anleitungen sind auf Englisch.

## Problem melden oder Verbesserung vorschlagen

Öffnen Sie **Problem melden / Verbesserung vorschlagen**. Wählen Sie den Grund, ergänzen und prüfen Sie den Text und kopieren oder speichern Sie ihn. Sie entscheiden selbst, ob und an wen Sie ihn senden. Entfernen Sie private Namen, Daten und Dateipfade. Verwenden Sie für die Reproduktion möglichst den fiktiven Stammbaum. Im Python-Modus zeigt `python3 disque.py --report=problem` die Vorlage auch im Terminal an.
