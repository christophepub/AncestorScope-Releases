"""« Mes enquêtes » dans Chromium, données fictives, FR et EN. Appelé par tests/regression.py."""
import json, pathlib, sys, tempfile

from test_unit import gedcom, kit, lancer, reglages, donnees
from test_carnet import ARBRE, FICHES, STATUTS, coffre, commande
import carnet, disque

# Faux sélecteurs de fichiers : le navigateur sans interface ne peut pas en ouvrir.
FAUX = """
window.__f={},window.__choix=[],window.__refus=false,window.__panne=false,window.__ecritures=[],window.__tronque=false;
const poignee=name=>({name,
 async getFile(){const t=window.__f[name]??"";return new File([t],name)},
 async createWritable(){if(window.__panne)throw new Error("disque plein");let t="";return{async write(x){t+=x},async close(){window.__ecritures.push(name);window.__f[name]=t}}},
 async queryPermission(){return window.__refus?"denied":"granted"},async requestPermission(){return window.__refus?"denied":"granted"},
 async isSameEntry(o){return o.name===name}});
window.showOpenFilePicker=async()=>[poignee(window.__choix.shift())];
// __tronque : le sélecteur natif peut vider le fichier choisi avant de rendre la main.
window.showSaveFilePicker=async()=>{const n=window.__choix.shift();if(window.__tronque)window.__f[n]="";return poignee(n)};
"""


def ouvrir_page(navigateur, fichier, erreurs, faux):
    contexte = navigateur.new_context(viewport={"width": 1440, "height": 960}, accept_downloads=True)
    if faux:
        contexte.add_init_script(FAUX)
    else:
        contexte.add_init_script("delete window.showOpenFilePicker;delete window.showSaveFilePicker")
    page = contexte.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("console", lambda m: m.type == "error" and erreurs.append(m.text))
    page.on("request", lambda r: erreurs.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)
    page.on("dialog", lambda d: d.accept())
    contexte.set_offline(True)
    page.goto(fichier.as_uri())
    page.click("#nb-ouvrir")
    return page


def faites(page):
    return int(page.get_attribute("#nb-panneau", "data-fait") or 0)


def attendre(page, avant):
    page.wait_for_function("n=>+document.querySelector('#nb-panneau').dataset.fait>n", arg=avant)


def action(page, nom):
    avant = faites(page)
    page.click(f'#nb-panneau [data-nb="{nom}"]')
    # Les actions qui ouvrent le sélecteur natif se terminent après le choix du fichier.
    if not page.locator("#nb-fichier").count():
        attendre(page, avant)


def fichier(page, nom, chemin):
    avant = faites(page)
    with page.expect_file_chooser() as choix:
        action(page, nom)
    choix.value.set_files(chemin)
    attendre(page, avant)


def telecharger(page, nom, dossier, sortie):
    with page.expect_download() as d:
        action(page, nom)
    d.value.save_as(dossier / sortie)
    return dossier / sortie


def etat(page):
    return page.inner_text("#nb-etat")


def tables(page):
    return page.evaluate("Object.fromEntries(Object.entries(ANCESTRE.CENTRES).map(([k,c])=>[k,c.statuts]))")


def modifier(page, sosa, champ, valeur):
    page.evaluate("s=>fiche(s)", sosa)
    page.fill(f'#nb-form [name="{champ}"]', valeur)
    page.click('#nb-form button[type="submit"]')


def verifier_page(navigateur, langue):
    attendus = {"fr": ("Non enregistré", "Enregistré :", "Export demandé"), "en": ("Not saved", "Saved:", "Export requested")}[langue]
    with tempfile.TemporaryDirectory() as tmp:
        d = pathlib.Path(tmp)
        kit(d, gedcom(*ARBRE))
        v = coffre(d)
        base = {"centre": "@I1@", "langue": langue, "centres_recherche": ["@I2@"], "coffre_obsidian": str(v)}
        coffre(d, "## S2\n- Objectif: Vu du père\n", "| 2 | à vérifier | |\n",
               disque.sous_dossier(disque.lire_gedcom(d / "exemple-fictif.ged"), "@I2@", "@I1@"))
        reglages(d, **base)
        assert lancer(d).returncode == 0
        notes = (d / "disque.html").read_text(encoding="utf-8")
        commande(d, "exporter", "mes.json")
        depart = (d / "mes.json").read_text(encoding="utf-8")
        reglages(d, **{**base, "coffre_obsidian": ""})
        assert lancer(d).returncode == 0
        disque_html, erreurs = d / "disque.html", []

        # Sans écriture directe : ouvrir, modifier, exporter, vérifier.
        page = ouvrir_page(navigateur, disque_html, erreurs, False)
        fichier(page, "ouvrir", d / "mes.json")
        attendu = {k: c["statuts"] for k, c in donnees(notes, "CENTRES").items()}
        assert tables(page) == attendu, (tables(page), attendu)
        assert page.evaluate("CARNET_PAGE.encoder(CARNET_PAGE.etat().carnet)") == depart, "réécriture à l'octet près"
        texte = "Été « 1890 »\nligne 2 <img src=x onerror=alert(1)> \\ fin"
        modifier(page, 4, "next_action", texte)
        assert etat(page) == attendus[0]
        assert page.evaluate("()=>{const e=new Event('beforeunload',{cancelable:true});dispatchEvent(e);return e.defaultPrevented}")
        assert page.locator("#card img").count() == 0 and "onerror" in page.input_value('#nb-form [name="next_action"]')
        copie = telecharger(page, "exporter", d, "copie.json")
        assert etat(page).startswith(attendus[2])
        relu = carnet.lire(copie)
        assert relu["revision"] == 2 and next(e for e in relu["investigations"] if e["path"] == "00")["fields"]["next_action"] == texte
        precedent = telecharger(page, "precedent", d, "precedent.json")
        assert precedent.read_text(encoding="utf-8") == depart
        fichier(page, "verifier", d / "mes.json")
        page.wait_for_selector("#nb-message")
        assert page.inner_text("#nb-message") and etat(page).startswith(attendus[2])
        fichier(page, "verifier", copie)
        page.wait_for_function("CARNET_PAGE.etat().statut==='saved'")
        assert etat(page).startswith(attendus[1])

        # Markdown : aller-retour identique entre la page et la ligne de commande.
        md = telecharger(page, "markdown", d, "fiches.md")
        assert md.read_text(encoding="utf-8") == carnet.vers_markdown(relu)
        assert carnet.depuis_markdown(md.read_text(encoding="utf-8"), relu)["investigations"] == relu["investigations"]
        assert page.evaluate("s=>CARNET_PAGE.depuisMarkdown(s,CARNET_PAGE.etat().carnet).investigations", md.read_text(encoding="utf-8")) == relu["investigations"]

        # Import : aperçu, annulation, conflit, puis application.
        fichier(page, "importer", d / "mes.json")
        page.wait_for_selector('[data-nb="annuler"]')
        assert "Archives" in page.inner_text("#nb-panneau")
        action(page, "annuler")
        assert page.evaluate("CARNET_PAGE.etat().carnet.revision") == 2
        fichier(page, "importer", d / "mes.json")
        action(page, "garder")
        assert page.evaluate("CARNET_PAGE.etat().carnet.revision") == 2, "rien à changer"
        fichier(page, "importer", d / "mes.json")
        action(page, "remplacer")
        assert page.evaluate("CARNET_PAGE.etat().carnet.revision") == 3
        page.evaluate("fiche(4)")
        assert page.input_value('#nb-form [name="next_action"]') == "Archives"

        # Fichiers refusés : le carnet ouvert ne change pas.
        avant = page.evaluate("CARNET_PAGE.encoder(CARNET_PAGE.etat().carnet)")
        for k, mauvais in enumerate((depart[:200], depart.replace('"schema_version": 1', '"schema_version": 2'),
                                     depart.replace('"revision": 1', '"revision": 1, "revision": 2'),
                                     depart.replace('"Archives"', '"\\ud800"'), depart.replace('"priority"', '"prioritaire"'))):
            (d / f"mauvais{k}.json").write_text(mauvais, encoding="utf-8")
            fichier(page, "importer", d / f"mauvais{k}.json")
            page.wait_for_selector("#nb-message")
            assert page.evaluate("CARNET_PAGE.encoder(CARNET_PAGE.etat().carnet)") == avant, k
        stockage = page.evaluate("async()=>[localStorage.length,sessionStorage.length,(await indexedDB.databases?.()||[]).length]")
        assert stockage == [0, 0, 0], stockage
        page.context.close()

        # Écriture directe : sauvegarde préalable, automatique, concurrence, refus, panne.
        page = ouvrir_page(navigateur, disque_html, erreurs, True)
        page.evaluate("t=>{__f['mes.json']=t;__choix=['mes.json']}", depart)
        action(page, "ouvrir")
        page.evaluate("__choix=['sauvegarde.json']")
        action(page, "auto")
        assert page.evaluate("__f['sauvegarde.json']") == depart
        modifier(page, 4, "objective", "Automatique")
        page.wait_for_function("CARNET_PAGE.etat().statut==='saved'")
        assert etat(page).startswith(attendus[1]) and "Automatique" in page.evaluate("__f['mes.json']")
        page.evaluate("__f['mes.json']+=' '")
        modifier(page, 4, "objective", "Concurrent")
        page.wait_for_selector("#nb-message")
        assert etat(page) == attendus[0] and "Concurrent" not in page.evaluate("__f['mes.json']")
        for panne in ("__refus", "__panne"):
            page.evaluate("t=>{__f['mes.json']=t;__choix=['mes.json'];__refus=__panne=false}", depart)
            action(page, "ouvrir")
            page.evaluate("__choix=['sauvegarde.json']")
            action(page, "auto")
            page.evaluate(panne + "=true")
            modifier(page, 4, "objective", "Échec")
            page.wait_for_selector("#nb-message")
            assert etat(page) == attendus[0] and page.evaluate("__f['mes.json']") == depart, panne

        # Ni remplacement d'un fichier existant, ni sauvegarde sur le carnet lui-même.
        page.evaluate("t=>{__f['mes.json']=t;__choix=['mes.json'];__refus=__panne=false}", depart)
        action(page, "ouvrir")
        page.evaluate("__choix=['mes.json']")
        action(page, "auto")
        page.wait_for_selector("#nb-message")
        assert page.evaluate("__f['mes.json']") == depart
        # Carnet modifié ailleurs puis désigné comme sa propre sauvegarde (recette Mac de b0c31d2).
        autre = depart.replace('"revision": 1', '"revision": 2').replace('"Archives"', '"Ajout externe"')
        assert autre != depart
        for externe, tronque in ((True, False), (False, False), (False, True), (True, True)):
            page.evaluate("t=>{__f['mes.json']=t;__choix=['mes.json'];__tronque=false}", depart)
            action(page, "ouvrir")
            modifier(page, 4, "objective", "Local")
            attendu_disque = autre if externe else depart
            page.evaluate("([t,v])=>{__f['mes.json']=t;__choix=['mes.json'];__tronque=v;__ecritures=[]}", [attendu_disque, tronque])
            action(page, "auto")
            page.wait_for_selector("#nb-message")
            assert page.evaluate("__f['mes.json']") == attendu_disque, (externe, tronque)
            # Modifié ailleurs : refusé avant le sélecteur. Sinon, une écriture seulement s'il a vidé le fichier.
            assert page.evaluate("__ecritures") == (["mes.json"] if tronque and not externe else []), (externe, tronque)
            assert etat(page) == attendus[0]
            assert "Local" in page.evaluate("CARNET_PAGE.encoder(CARNET_PAGE.etat().carnet)")
        page.evaluate("t=>{__f['mes.json']=t;__tronque=false}", depart)
        action(page, "creer")
        page.evaluate("__choix=['mes.json']")
        action(page, "auto")
        page.wait_for_selector("#nb-message")
        assert page.evaluate("__f['mes.json']") == depart
        page.evaluate("__choix=['nouveau.json']")
        action(page, "auto")
        page.wait_for_function("'nouveau.json' in __f")
        assert carnet.decoder(page.evaluate("__f['nouveau.json']").encode(), "nouveau")

        # Créer un carnet, ajouter puis retirer une enquête, supprimer l'arbre.
        page.evaluate("__refus=__panne=false")
        action(page, "creer")
        modifier(page, 4, "objective", "Neuf")
        assert page.evaluate("CARNET_PAGE.etat().carnet.investigations.length") == 1
        modifier(page, 4, "objective", "")
        assert page.evaluate("CARNET_PAGE.etat().carnet.investigations.length") == 0
        modifier(page, 4, "objective", "Neuf")
        action(page, "supprimer")
        assert page.evaluate("CARNET_PAGE.etat().carnet.investigations.length") == 0
        page.context.close()

        # Après réexport : homonymes à confirmer dans la page, rien n'est attribué d'office.
        arbre = ARBRE + [("I9", "Zoé /Ajout/", {"sexe": "F"})]
        (d / "exemple-fictif.ged").write_text(gedcom(*arbre), encoding="utf-8")
        assert lancer(d).returncode == 0
        page = ouvrir_page(navigateur, disque_html, erreurs, False)
        fichier(page, "ouvrir", d / "mes.json")
        page.wait_for_selector('[data-nb="personne"]')
        assert page.locator('[data-nb="personne"]').count() >= 2
        assert tables(page)[page.evaluate("String(CASE.get(1))")].get("4") is None
        page.locator('[data-nb="personne"]').first.click()
        assert page.evaluate("CARNET_PAGE.etat().carnet.revision") == 2
        page.context.close()

        # Vivants masqués : aucune identité de rattachement dans la page, pas d'édition.
        reglages(d, **{**base, "coffre_obsidian": "", "afficher_vivants": False})
        assert lancer(d).returncode == 0
        assert '"persons": {}' in disque_html.read_text(encoding="utf-8")
        page = ouvrir_page(navigateur, disque_html, erreurs, False)
        assert page.locator("#nb-panneau [data-nb]").count() == 0
        page.context.close()
        assert not erreurs, erreurs


def verifier(navigateur):
    for langue in ("fr", "en"):
        verifier_page(navigateur, langue)
        print(langue, "mes enquêtes OK")
