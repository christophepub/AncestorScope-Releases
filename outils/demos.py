#!/usr/bin/env python3
"""Régénère les démos fictives (une par langue) : python3 outils/demos.py"""
import pathlib, sys

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
import disque  # noqa: E402


def pages():
    """(code de langue, page HTML) pour chaque langue installée, à partir du seul GEDCOM fictif."""
    personnes = disque.lire_gedcom(RACINE / "exemple-fictif.ged")
    historique = disque.charger_historique()
    centre = next(i for i, p in personnes.items() if p["nom"] == "François Exemple")
    for code in disque.LANGUES:
        disque.LANGUE = code
        yield code, disque.construire(personnes, [centre], True, "", code, ["fr"], historique, demo=True)[0]


if __name__ == "__main__":
    for code, page in pages():
        (RACINE / "demo" / f"demo-{code}.html").write_text(page, encoding="utf-8", newline="\n")
        print("demo/demo-" + code + ".html")
