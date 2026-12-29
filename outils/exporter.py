#!/usr/bin/env python3
"""Export PDF et SVG sans ouvrir la page à la main (mode avancé).

    python3 outils/exporter.py disque.html [--reglages export.json] [--sortie dossier] [--lang en]

La mise en page vient du même moteur que la page. Nécessite Playwright et son Chromium :
pip install playwright && playwright install chromium. Le navigateur travaille hors ligne.

Headless PDF/SVG export with the page's own engine. See docs/EXPORT.en.md.
"""
import argparse, base64, json, pathlib, sys


def main():
    p = argparse.ArgumentParser(description="Export PDF + SVG")
    p.add_argument("page", type=pathlib.Path)
    p.add_argument("--reglages", "--settings", type=pathlib.Path)
    p.add_argument("--sortie", "--output", type=pathlib.Path, default=pathlib.Path("."))
    p.add_argument("--lang")
    a = p.parse_args()
    options = json.loads(a.reglages.read_text(encoding="utf-8-sig")) if a.reglages else {}
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright manquant / missing: pip install playwright && playwright install chromium")
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        page = navigateur.new_page()
        page.context.set_offline(True)
        page.goto(a.page.resolve().as_uri())
        if a.lang:
            page.select_option("#lang", a.lang)
        inconnus = set(options) - set(page.evaluate("Object.keys(AncestorExport.defauts)"))
        if inconnus:
            sys.exit("Réglage inconnu / unknown setting: " + ", ".join(sorted(inconnus)))
        r = page.evaluate("""o=>{const r=AncestorExport.produire(o);if(r.erreur)return{erreur:r.erreur};
            let s="";for(const c of r.pdf())s+=String.fromCharCode(c);
            return{pdf:btoa(s),svg:r.svg(),alertes:r.infos.avertissements}}""", options)
        navigateur.close()
    if "erreur" in r:
        sys.exit(r["erreur"])
    a.sortie.mkdir(parents=True, exist_ok=True)
    for nom, contenu in (("disque.pdf", base64.b64decode(r["pdf"])), ("disque.svg", r["svg"].encode("utf-8"))):
        (a.sortie / nom).write_bytes(contenu)
        print(a.sortie / nom)
    for alerte in r["alertes"]:
        print("! " + alerte)


if __name__ == "__main__":
    main()
