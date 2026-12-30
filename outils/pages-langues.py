#!/usr/bin/env python3
"""Génère une page indexable par langue depuis index.html et textes.json, puis le plan du site.
À relancer après toute modification de l'un des deux."""

import html
import json
from pathlib import Path
import re

SITE = Path(__file__).resolve().parent.parent
URL = "https://ancestorscope.com/"


def liens(langues):
    paires = [("x-default", URL)] + [(code, URL + code + "/") for code in langues]
    return "\n".join(f'<link rel="alternate" hreflang="{code}" href="{url}">' for code, url in paires)


def page(modele, code, textes):
    p = modele.replace('<html lang="fr">', f'<html lang="{code}" data-racine="../">')
    p = p.replace(f'<link rel="canonical" href="{URL}">', f'<link rel="canonical" href="{URL}{code}/">')
    p = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(textes['titre_page'])}</title>", p)
    p = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m[1] + html.escape(textes["description_page"]), p)
    for propriete, valeur in (
        ("url", f"{URL}{code}/"), ("title", textes["titre_page"]), ("description", textes["description_page"]),
    ):
        p = re.sub(
            rf'(<meta property="og:{propriete}" content=")[^"]*', lambda m: m[1] + html.escape(valeur), p,
        )
    p = re.sub(r'(<(\w+)[^>]* data-t="(\w+)"[^>]*>)[^<]*(</\2>)',
               lambda m: m[1] + html.escape(textes[m[3]], quote=False) + m[4], p)
    return re.sub(r'((?:href|src)=")(app\.css|app\.js|apercu\.jpg|logo\.png|vue\.html)', r"\1../\2", p)


def generer(site):
    textes = json.loads((site / "textes.json").read_text(encoding="utf-8"))
    modele = (site / "index.html").read_text(encoding="utf-8")
    bloc = liens(textes)
    if bloc not in modele:
        raise ValueError("Liens hreflang absents ou périmés dans index.html :\n" + bloc)
    for code in textes:
        (site / code).mkdir(exist_ok=True)
        (site / code / "index.html").write_text(page(modele, code, textes[code]), encoding="utf-8")
    urls = "".join(f"  <url><loc>{u}</loc></url>\n" for u in [URL] + [URL + c + "/" for c in textes])
    (site / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + urls + "</urlset>\n", encoding="utf-8")


if __name__ == "__main__":
    generer(SITE)
