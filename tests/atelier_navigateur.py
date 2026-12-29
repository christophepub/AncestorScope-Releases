"""Parcours navigateur de l'atelier (FR et EN), données fictives. Lancé par tests/regression.py."""
import base64, json, pathlib, sys, tempfile, threading

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))
import arbre, atelier, disque  # noqa: E402
from test_arbre import A, renumerote  # noqa: E402
from test_unit import kit  # noqa: E402


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M/wHwAFAAH/e+m+7wAAAABJRU5ErkJggg==")


def parcours(browser, dossier, langue):
    kit(dossier, A, "a.ged")
    (dossier / "reglages.json").write_text(json.dumps({"centre": "@I1@", "langue": langue, "coffre_obsidian": ""}), encoding="utf-8")
    disque.ICI, disque.LANGUE = dossier, langue
    serveur, service = atelier.demarrer()
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        racine = f"http://127.0.0.1:{serveur.server_address[1]}"
        context = browser.new_context(viewport={"width": 1440, "height": 960}, accept_downloads=True)
        page, erreurs = context.new_page(), []
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.on("request", lambda r: r.url.startswith(racine) or erreurs.append(r.url))
        page.set_default_timeout(8000)
        page.goto(f"{racine}/ouvrir?jeton={service.jeton_ouverture}")
        ok = "#a-dialogue [data-ok]"

        def confirmer():
            page.click("#a-dialogue [data-voir]")
            page.wait_for_selector(ok, state="visible")
            message = page.inner_text("#a-message")
            with page.expect_navigation():
                page.click(ok)
            return message

        jules = page.evaluate("[...CASE].find(([s,i])=>N[i].n==='Jules Essai')[0]")
        page.evaluate(f"fiche({jules})")
        page.click("#card button >> nth=1")  # ajouter le père
        page.fill('#a-dialogue [data-c="given"]', "Ancel")
        page.fill('#a-dialogue [data-c="surname"]', "Essai")
        page.fill('#a-dialogue [data-c="birth_date"]', "vers 1840" if langue == "fr" else "about 1840")
        assert "Ancel Essai" in confirmer()
        assert page.evaluate("N.some(n=>n.n==='Ancel Essai')")
        page.evaluate(f"fiche({jules})")
        page.click("#card button >> nth=0")  # modifier
        assert page.input_value('#a-dialogue [data-c="birth_date"]') == "1870"
        page.fill('#a-dialogue [data-c="birth_date"]', "1872")
        assert "1870 → 1872" in confirmer()
        assert "1872" in page.inner_text("#card")
        # Sources (#35) : deux citations divergentes, un scan joint, réouverture et retrait.
        def citer(titre, date, piece=False):
            page.evaluate(f"fiche({jules})")
            page.click("#card button:has-text('%s')" % ("Ajouter une source" if langue == "fr" else "Add a source"))
            page.select_option("#a-dialogue [data-cible]", "0")
            page.fill('#a-dialogue [data-s="title"]', titre)
            page.fill('#a-dialogue [data-s="call"]', "3 E 7")
            page.fill('#a-dialogue [data-s="page"]', "vue 12")
            page.fill('#a-dialogue [data-s="says_date"]', date)
            if piece:
                page.set_input_files("#a-dialogue [data-piece]", {"name": "scan.png", "mimeType": "image/png", "buffer": PNG})
                page.wait_for_timeout(100)
            assert titre in confirmer()

        citer("Acte fictif", "1872", piece=True)
        citer("Recensement <b>fictif</b>", "1874")
        page.evaluate(f"fiche({jules})")
        carte = page.inner_text("#card")
        assert ("Sources contradictoires" if langue == "fr" else "Conflicting sources") in carte, carte
        assert "Recensement <b>fictif</b>" in carte and "3 E 7" in carte and "vue 12" in carte
        href = page.get_attribute("#card .pv a", "href")
        reponse = context.request.get(f"{racine}/{href}")
        assert reponse.ok and reponse.body() == PNG, href
        assert context.request.get(f"{racine}/x.pieces/0000000000000000.png").status == 404
        anonyme = browser.new_context()
        assert anonyme.request.get(f"{racine}/{href}").status == 403
        anonyme.close()
        page.evaluate(f"fiche({jules})")
        page.click("#card button:has-text('Recensement')")
        confirmer()
        page.evaluate(f"fiche({jules})")
        assert "Recensement" not in page.inner_text("#card")
        # Attestation « inconnu d'après l'acte » : aucune personne créée, provenance sur la fiche.
        gens = page.evaluate("N.length")
        page.evaluate(f"fiche({jules})")
        page.click("#card button >> nth=1")  # ajouter la mère (le père existe)
        page.check("#a-dialogue [data-inconnu]")
        page.fill("#a-dialogue [data-acte]", "acte fictif 3E 9")
        confirmer()
        assert page.evaluate("N.length") == gens
        assert page.evaluate("N.find(n=>n.n==='Jules Essai').pi") == 2
        page.evaluate(f"fiche({jules})")
        assert "acte fictif 3E 9" in page.inner_text("#card")
        # Dates qualifiées : libellé non ambigu, bornes respectées, jamais certaine quand elle est approximative.
        assert page.evaluate("N.find(n=>n.n==='Ancel Essai').y.startsWith('~1840')")
        assert page.evaluate("N.find(n=>n.n==='Jules Essai').y==='1872–~1940'")
        for de, a, attendu in (("1840", "1840", True), ("1841", "1850", False), ("1830", "1839", False)):
            page.fill('[data-l="de"]', de)
            page.fill('[data-l="a"]', a)
            texte = page.inner_text("#nb")
            assert int(texte.split()[0]) == int(attendu), (de, a, texte)
            assert (("approximati" in texte) or ("approximate" in texte)) == attendu, texte
        page.click("#vider")
        # Annuler sans effet.
        avant = (dossier / "mon-arbre.ancestorscope-tree.json").read_bytes()
        page.click("#card button >> nth=0")
        page.fill('#a-dialogue [data-c="surname"]', "Jamais")
        page.click("#a-dialogue [data-fermer]")
        assert (dossier / "mon-arbre.ancestorscope-tree.json").read_bytes() == avant
        with page.expect_download() as d:
            page.click("#a-export")
        export = pathlib.Path(d.value.path()).read_text(encoding="utf-8")
        assert "2 DATE 1872" in export and "Ancel /Essai/" in export and "2 DATE ABT 1840" in export
        page.click("#a-export-masque")
        assert page.locator("#a-dialogue [data-oui]").count() == 1
        with page.expect_download() as d:
            page.click("#a-dialogue [data-oui]")
        public = pathlib.Path(d.value.path()).read_text(encoding="utf-8")
        assert "Zoé" not in public and "Paul" not in public and "Ancel" in public
        # Mise à jour depuis une version renumérotée et divergente.
        (dossier / "c.ged").write_text(renumerote(export).replace("2 DATE 1872", "2 DATE 1873"), encoding="utf-8")
        page.set_input_files("#a-fichier", str(dossier / "c.ged"))
        page.wait_for_selector("#a-dialogue select")
        # La date a changé à la source : l'identité est retrouvée par la filiation ou confirmée à la main.
        while page.locator("#a-dialogue select[data-u]").count():
            liste = page.locator("#a-dialogue select[data-u]").first
            liste.select_option(index=1)
            page.wait_for_timeout(300)
        conflit = page.locator("#a-dialogue select[data-k]")
        assert conflit.count() == 1, page.inner_text("#a-dialogue")
        conflit.select_option("imported")
        with page.expect_navigation():
            page.click(ok)
        assert page.evaluate("N.filter(n=>n.n==='Ancel Essai').length===1 && N.find(n=>n.n==='Jules Essai').bd==='1873'")
        page.click("#a-annuler")
        # La politique de la page interdit eval : on interroge sans wait_for_function.
        for _ in range(50):
            page.wait_for_timeout(100)
            try:
                if page.evaluate("N.find(n=>n.n==='Jules Essai').bd") == "1872":
                    break
            except Exception:
                pass  # rechargement en cours
        assert page.evaluate("N.find(n=>n.n==='Jules Essai').bd") == "1872"
        # Masquage activé pendant le service : ni fiche ni mise à jour sur les vivants.
        r = json.loads((dossier / "reglages.json").read_text(encoding="utf-8"))
        (dossier / "reglages.json").write_text(json.dumps({**r, "afficher_vivants": False}), encoding="utf-8")
        page.reload()
        assert "Paul" not in page.content() and "Zoé" not in page.content()
        assert not erreurs, erreurs
        context.close()
    finally:
        serveur.shutdown()
        serveur.server_close()


def verifier(browser):
    ici, langue = disque.ICI, disque.LANGUE
    try:
        for code in ("fr", "en"):
            with tempfile.TemporaryDirectory() as d:
                parcours(browser, pathlib.Path(d), code)
    finally:
        disque.ICI, disque.LANGUE = ici, langue


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        verifier(b)
        b.close()
    print("atelier : ok")
