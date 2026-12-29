"""Run from the repository with python3 tests/regression.py.

Parité FR/EN dans Chromium, sur des données fictives uniquement. Lance aussi les tests sans navigateur.
"""
import base64, hashlib, json, re, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "tests"))
from test_unit import gedcom, kit  # noqa: E402
from test_filiations import ADOPTIF, BIO, fichier as lineage_file  # noqa: E402
import navigateur_carnet  # noqa: E402
import atelier_navigateur  # noqa: E402
import navigateur_dossier  # noqa: E402

FIXTURE = "57b91f3d4571a2e0ece99556ed0cfaa7fb702be73c80a3939b93ed5aac3fd5d7"


def generate(folder, en, answers=""):
    subprocess.run([sys.executable, "-X", "utf8", "disque.py", "--sans-ouvrir", "--en" if en else "--fr"],
                   cwd=folder, input=answers, text=True, encoding="utf-8", check=True, stdout=subprocess.PIPE)
    return folder / "disque.html"


def open_page(browser, output, errors):
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("request", lambda r: errors.append(r.url) if not r.url.startswith(("file:", "blob:")) else None)
    page.set_default_timeout(5000)
    page.context.set_offline(True)
    page.goto(output.as_uri())
    assert not errors, errors
    return page


def count(page):
    return int(page.inner_text("#nb").split()[0])


def open_menu(page, name):
    if page.locator(f'[data-m="{name}"]').get_attribute("open") is None:
        page.click(f'[data-m="{name}"] summary')


def event(page, ident):
    open_menu(page, "ev")
    page.locator(f'[data-m="ev"] .opt[data-v="{ident}"]').click()


def countries(page, *codes):
    """Ouvre le menu des catalogues et coche exactement ceux-ci."""
    menu = page.locator("details:has(#pays)")
    if menu.get_attribute("open") is None:
        page.click("#pays-titre")
    for box in page.locator("#pays input").all():
        box.set_checked(box.get_attribute("data-pays") in codes)


def check(browser, folder, en):
    assert hashlib.sha256((root / "exemple-fictif.ged").read_bytes()).hexdigest() == FIXTURE
    lang = "en" if en else "fr"
    errors, results = [], {}
    kit(folder)
    output = generate(folder, en, "François Exemple\n1\nn\n\n")
    page = open_page(browser, output, errors)
    assert page.evaluate("N.length===207 && CASE.size===207")
    assert page.locator("html").get_attribute("lang") == lang
    assert page.input_value("#lang") == lang
    assert "{{ui" not in output.read_text(encoding="utf-8")
    page.screenshot(path=str(root / "docs" / (lang + ".png")))
    results["stats"] = [w for w in page.inner_text("#stats").split() if w.isdigit()]
    page.mouse.click(550, 480)
    assert "François Exemple" in page.inner_text("#card")
    page.click('[data-s="2"]')
    assert ("March" if en else "mars") in page.inner_text("#card")
    page.click("#reset")
    before = page.evaluate("z")
    page.mouse.move(550, 480)
    page.mouse.wheel(0, -200)
    page.wait_for_function("previous=>z>previous", arg=before)
    px = page.evaluate("px")
    page.mouse.move(550, 480)
    page.mouse.down()
    page.mouse.move(650, 480)
    page.mouse.up()
    assert page.evaluate("px") == px + 100
    page.locator("#gen").press("Home")
    assert page.evaluate("gmax") == 3
    page.locator("#gen").press("End")
    open_menu(page, "bp")
    page.locator('[data-m="bp"] .opt').first.click()
    results["departement"] = count(page)
    assert 0 < results["departement"]
    page.click("#vider")
    # Recherche accentuée, sans tenir compte des accents ni de la casse.
    page.fill("#q", "francois exemple")
    assert page.locator("#res a").count() >= 1
    page.fill("#q", "zzz")
    assert page.inner_text("#res") == ("No result" if en else "Aucun résultat")
    page.fill("#q", "")

    # Événements, années, combinaisons et remise à zéro.
    event(page, "fr.revolution")
    results["revolution"] = count(page)
    event_box = page.locator('[data-m="ev"] .opt[data-v="fr.first-empire"]')
    event_box.click(modifiers=["Shift"])
    results["tous"] = count(page)
    page.uncheck("#tous")
    results["un"] = count(page)
    assert results["tous"] < results["un"]
    page.fill('[data-l="an"]', "1810")
    page.fill('[data-l="de"]', "1770")
    page.fill('[data-l="a"]', "1790")
    results["combines"] = count(page)
    assert 0 < results["combines"] < results["un"]
    page.click("#vider")
    assert page.inner_text("#nb") == "" and page.locator("#tous").is_checked()

    # Changer de langue conserve filtres, pays, cadrage et fiche ouverte.
    countries(page, "fr", "gb")
    event(page, "fr.revolution")
    page.check("#territoire")
    page.check('[data-f="vide"]')
    page.evaluate("fiche(4)")
    snapshot = lambda: page.evaluate("""() => [z,px,py,sel,[...document.querySelectorAll('#leg input,#lieux input')].map(e=>e.checked+':'+e.value),
        [...document.querySelectorAll('.opt.on')].map(e=>e.dataset.v), document.querySelector('#nb').textContent.match(/\\d+/g)]""")
    text = lambda: page.inner_text("#side") + page.inner_text("#card")
    before, before_text = snapshot(), text()
    page.select_option("#lang", "fr" if en else "en")
    assert snapshot() == before, (before, snapshot())
    assert text() != before_text
    page.select_option("#lang", lang)
    assert snapshot() == before and text() == before_text
    page.click("#vider")
    page.evaluate("fiche(0)")

    # Les trois centres : le même ancêtre est S128, S64 puis S32.
    settings = folder / "reglages.json"
    cfg = json.loads(settings.read_text(encoding="utf-8"))
    vault = folder / "vault"
    vault.mkdir()
    cfg.update(centre="@I1@", centres_recherche=["@I2@", "@I3@"], coffre_obsidian=str(vault))
    settings.write_text(json.dumps(cfg), encoding="utf-8")
    generate(folder, en)
    top = vault / ("Genealogy wheel" if en else "Disque généalogique")
    names = ("Priorities and statuses.md", "Research cards.md") if en else ("Priorités et statuts.md", "Fiches.md")
    labels = (["priority", "to check", "resolved"], "Objective", "Evidence") if en else (["prioritaire", "à vérifier", "résolu"], "Objectif", "Preuves")
    for j in (1, 2, 3):
        notes = top
        if j > 1:
            digest = hashlib.sha256(f"@I{j}@".encode()).hexdigest()[:10]
            notes = next(top.glob("*" + digest))
        status = labels[0][j - 1]
        (notes / names[0]).write_text(f"| {128 >> (j - 1)} | {status} | |\n| 2 | {labels[0][1]} | |\n", encoding="utf-8")
        (notes / names[1]).write_text(f"## S2\n- {labels[1]}: Test-{j}\n- {labels[2]}: </script><img> /*CENTRES*/{{}}\n", encoding="utf-8")
    page.goto(generate(folder, en).as_uri())
    page.reload()
    ids = page.locator("#centre-recherche option").evaluate_all("els=>els.map(e=>Number(e.value)).sort((a,b)=>b-a)")
    assert len(ids) == 3
    ancestor = page.evaluate("CASE.get(128)")
    for j in (1, 2, 3, 1):
        page.select_option("#centre-recherche", str(ids[j - 1]))
        page.evaluate("fiche(2)")
        assert f"Test-{j}" in page.inner_text("#card")
        assert "/*CENTRES*/{}" in page.inner_text("#card")
        assert page.locator("#card img").count() == 0
        pos = 128 >> (j - 1)
        assert page.evaluate("s=>CASE.get(s)", pos) == ancestor
        assert page.evaluate("s=>!!enquete(s).pr", pos) == (j == 1)
        assert page.evaluate("s=>!!enquete(s).dk", pos) == (j == 2)
        page.check('[data-f="pr"]')
        assert count(page) == int(j == 1)
        page.click("#vider")
    # La fiche et l'infobulle suivent la langue ; le texte saisi ne change pas.
    page.evaluate("fiche(2)")
    page.select_option("#lang", "fr" if en else "en")
    assert "Test-1" in page.inner_text("#card")
    assert ("Objectif :" if en else "Objective:") in page.inner_text("#card")
    page.select_option("#lang", lang)
    page.evaluate("fiche(0)")

    parent = page.evaluate("CASE.get(2)")
    page.fill("#q", "S2")
    page.press("#q", "Enter")
    assert page.evaluate("CASE.get(1)") == parent
    hint = "Notes keep the numbering" if en else "Les notes gardent la numérotation"
    assert hint not in page.inner_text("#aide-q")  # ce parent est lui-même un centre de recherche
    # Après recentrage hors des centres, la recherche Sosa vise le disque affiché ; les notes gardent leur numérotation.
    # Les deux parents successifs sont aussi des centres : viser l'arrière-grand-parent (S4 du disque affiché).
    target = page.evaluate("CASE.get(4)")
    page.fill("#q", "s4")
    assert page.locator("#res a").first.get_attribute("data-r") == str(target)
    page.press("#q", "Enter")
    assert page.evaluate("CASE.get(1)") == target
    assert hint in page.inner_text("#aide-q")
    page.evaluate("fiche(2)")
    assert "S8" in page.inner_text("#card")
    page.click("#moi")
    assert page.evaluate("enquete(128).pr===1")
    assert not errors, errors
    page.close()
    print(lang, "OK", results)
    return results


def no_leftover_french(browser):
    """Aucun texte d'interface français ne doit subsister après passage en anglais."""
    fr = json.loads((root / "i18n" / "fr.json").read_text(encoding="utf-8"))["ui"]
    en = json.loads((root / "i18n" / "en.json").read_text(encoding="utf-8"))["ui"]
    errors = []
    page = open_page(browser, root / "demo" / "demo-fr.html", errors)
    page.select_option("#lang", "en")
    page.click("#aide")
    visible = page.evaluate("""() => [document.title, document.body.innerText,
        ...[...document.querySelectorAll('[placeholder],[aria-label],[title],option:not(#lang option)')]
          .flatMap(e => [e.placeholder, e.getAttribute('aria-label'), e.title, e.tagName === 'OPTION' ? e.text : ''])]
        .filter(Boolean).join('\\n')""").lower()
    checked = 0
    for key, value in fr.items():
        for french, english in zip(*(v if isinstance(v, list) else [v] for v in (value, en[key]))):
            fragment = max(french.split("{")[0], french.split("}")[-1], key=len).strip().lower()
            if len(fragment) >= 6 and fragment not in english.lower():
                checked += 1
                assert fragment not in visible, f"{key} : {fragment}"
    assert checked > 60
    assert page.locator('[data-l="de"]').get_attribute("placeholder") == "from"
    assert not errors, errors
    page.close()
    print("aucun texte français résiduel OK", checked)


def history(browser, folder):
    """Catalogues, territoires datés et indépendance vis-à-vis de la langue."""
    strasbourg = "Strasbourg, Bas-Rhin, Grand Est, France"
    paris = "Paris, Paris, Île-de-France, France"
    kit(folder, gedcom(
        ("I1", "Centre /Fictif/", {"naissance": ("1880", paris), "deces": ("1950", paris), "pere": "I2", "mere": "I3"}),
        ("I2", "Alsacien /Fictif/", {"naissance": ("1840", strasbourg), "deces": ("1920", strasbourg)}),
        ("I3", "Londonienne /Fictive/", {"sexe": "F", "naissance": ("1840", "London, England"), "deces": ("1920", "London, England"), "pere": "I4", "mere": "I5"}),
        ("I4", "Vague /Fictif/", {"naissance": ("1830", "Ville, France"), "deces": ("1910", "Ville, France")}),
        ("I5", "Parisienne /Fictive/", {"sexe": "F", "naissance": ("1830", paris), "deces": ("1910", paris)})))
    (folder / "reglages.json").write_text(json.dumps({"centre": "@I1@", "afficher_vivants": True}), encoding="utf-8")
    # Un catalogue ajouté, sans traduction anglaise, sert à vérifier le repli.
    (folder / "catalogues" / "zz.json").write_text(json.dumps({"id": "zz", "order": 50, "labels": {"fr": "Fictif"}, "events": [
        {"id": "zz.test", "from": 1905, "to": 1905, "labels": {"fr": "Fête sans traduction"}, "source": "https://example.org/", "scope": {"all": True}}]}), encoding="utf-8")
    errors, outcomes = [], []
    for en in (False, True):
        page = open_page(browser, generate(folder, en), errors)
        presence = lambda place, ident: page.evaluate("([l,i])=>presence({bp:l},HISTOIRE.events[i])", [place, ident])
        # Alsace avant et après 1871.
        assert presence(strasbourg, "fr.revolution-1848") == "oui"
        assert presence(strasbourg, "fr.separation-1905") == "non"
        assert presence(strasbourg, "fr.war-1870") == "oui"
        assert presence(strasbourg, "fr.wars-of-religion") == "incertain"
        assert presence(paris, "fr.separation-1905") == "oui"
        assert presence("Metz, Moselle, France", "fr.separation-1905") == "non"
        assert presence("Sarreguemines, Lorraine, France", "fr.separation-1905") == "incertain"
        assert presence("Nancy, Meurthe-et-Moselle, Lorraine, France", "fr.separation-1905") == "oui"
        assert presence("Nice, Alpes-Maritimes, France", "fr.revolution-1848") == "incertain"
        # Un lieu ancien n'est pas attribué d'office à l'État moderne.
        assert presence("Chambéry, Savoie, France", "fr.revolution-1848") == "non"
        assert presence("Ville, France", "fr.revolution-1848") == "incertain"
        assert presence("Delémont, Jura, Suisse", "fr.revolution-1848") == "incertain"
        assert presence("", "fr.revolution-1848") == "incertain"
        assert presence("Dublin, Ireland", "gb.victorian") == "oui"
        assert presence("Dublin, Ireland", "gb.civil-war") == "non"
        assert presence("Leeds, Yorkshire, England, United Kingdom", "gb.civil-war") == "oui"
        assert presence("Namur, Namur, Wallonie, Belgique", "be.revolution-1830") == "oui"
        assert presence("London, England", "int.ww1") == "oui"
        # Rattachements à un État : événements fictifs, évalués sans être publiés.
        state = lambda place, a, b, code: page.evaluate("([l,a,b,c])=>presence({bp:l},{from:a,to:b,scope:{states:[c]}})", [place, a, b, code])
        for place in ("York, Yorkshire, England", "Cardiff, Glamorgan, Wales"):
            assert state(place, 1600, 1650, "GB") == "non"
            assert state(place, 1600, 1650, "ENG") == "oui"
            assert state(place, 1750, 1760, "GB") == "oui"
        assert state("Huy, Liège, Belgique", 1750, 1760, "SNL") == "incertain"
        assert state("Huy, Liège, Belgique", 1850, 1860, "BE") == "oui"
        assert state("Namur, Namur, Belgique", 1750, 1760, "SNL") == "oui"
        # La ville de Liège reste dans la principauté quand une région la sépare du pays.
        for place in ("Liège, Belgique", "Liège, Wallonie, Belgique", "Liege, Wallonie, Belgium", "4000, Liège, Wallonie, Belgique"):
            assert state(place, 1750, 1760, "SNL") == "incertain", place
            assert state(place, 1850, 1860, "BE") == "oui", place
        assert state("Namur, Wallonie, Belgique", 1750, 1760, "SNL") == "oui"
        # Une subdivision écrite en toutes lettres vaut sa forme courte.
        for place in ("Huy, Province de Liège, Wallonie, Belgique", "Huy, Province of Liege, Wallonia, Belgium",
                      "Huy, Liège Province, Belgium", "Huy, Provincie Luik, België", "Huy, Arrondissement de Huy, Province de Liège, Belgique",
                      "Province de Liège, Belgique"):
            assert state(place, 1750, 1760, "SNL") == "incertain", place
        assert state("Huy, Province de Namur, Wallonie, Belgique", 1750, 1760, "SNL") == "oui"
        for place in ("Metz, Département de la Moselle, France", "Metz, Moselle Department, France"):
            assert state(place, 1905, 1905, "DE") == "oui" and state(place, 1905, 1905, "FR") == "non", place
        assert state("Sarreguemines, Lorraine, France", 1942, 1943, "FR") == "incertain"

        result = []
        countries(page, "fr", "gb", "be", "int", "zz")
        open_menu(page, "ev")
        ids = page.locator('[data-m="ev"] .opt').evaluate_all("e=>e.map(o=>o.dataset.v)")
        assert len(ids) == len(set(ids)) and ids.count("int.ww1") == 1
        assert ("Fête sans traduction" in page.inner_text('[data-m="ev"]'))
        event(page, "fr.separation-1905")
        result.append(count(page))
        page.check("#territoire")
        result.append(count(page))
        assert ("left out" if en else "écarté") in page.inner_text("#nb")
        page.check("#incertains")
        result.append(count(page))
        assert result == [5, 2, 3], result  # le centre compte (Parisien de l'époque)
        page.click("#vider")
        # Au moins un / tous : événements britannique et français.
        event(page, "fr.revolution-1848")
        page.locator('[data-m="ev"] .opt[data-v="gb.victorian"]').click(modifiers=["ControlOrMeta"])
        page.check("#territoire")
        result.append(count(page))
        page.uncheck("#tous")
        result.append(count(page))
        assert result[-2:] == [0, 3], result
        page.click("#vider")
        # Vivant en : bornes incluses, sans condition de territoire.
        event(page, "int.ww1")
        result.append(count(page))
        page.click("#vider")
        # Retirer un pays signale les filtres devenus indisponibles et garde les autres.
        event(page, "gb.victorian")
        page.locator('[data-m="ev"] .opt[data-v="int.ww1"]').click(modifiers=["ControlOrMeta"])
        countries(page, "fr")
        assert ("Victorian era" if en else "Époque victorienne") in page.inner_text("#avis")
        assert page.locator('[data-m="ev"] .opt.on').evaluate_all("e=>e.map(o=>o.dataset.v)") == ["int.ww1"]
        page.select_option("#lang", "fr" if en else "en")
        assert ("Époque victorienne" if en else "Victorian era") in page.inner_text("#avis")
        assert page.locator("#pays input:checked").evaluate_all("e=>e.map(b=>b.dataset.pays)") == ["fr"]
        countries(page)
        open_menu(page, "ev")
        assert page.locator('[data-m="ev"] .opt').count() == 0
        page.close()
        outcomes.append(result)
    assert outcomes[0] == outcomes[1], outcomes
    assert not errors, errors
    print("historique et territoires OK", outcomes[0])


def edge_cases(browser, folder):
    """Très petite ascendance, noms spéciaux, parent inconnu, personne sans nom, vivants masqués."""
    errors = []
    for name in ("solo", "special", "private"):
        (folder / name).mkdir()
    kit(folder / "solo", gedcom(("I1", "Seul /Fictif/", {"naissance": ("1800", "")})))
    page = open_page(browser, generate(folder / "solo", True, "Seul\n1\nn\n\n"), errors)
    assert page.evaluate("gmax===3 && CASE.size===1")
    page.evaluate("fiche(1)")
    assert "Seul Fictif" in page.inner_text("#card")
    page.close()

    kit(folder / "special", gedcom(
        ("I1", "Ève \"<b>\" /D'Été & Fils/", {"naissance": ("ABT 1900", ""), "deces": ("BET 1950 AND 1960", ""), "pere": "I2", "mere": "I3"}),
        ("I2", "Père /inconnu/", {"deces": ("1930", "")}),
        ("I3", "", {"sexe": "F", "deces": ("1930", "")})))
    page = open_page(browser, generate(folder / "special", False, "eve\n1\nn\n\n"), errors)
    page.evaluate("fiche(1)")
    card = page.inner_text("#card")
    assert "Ève \"<b>\" D'Été & Fils" in card and "vers 1900" in card and "entre 1950 et 1960" in card
    assert "Sans nom" in card and page.locator("#card b b").count() == 0
    assert page.evaluate("[!!N[CASE.get(2)].u, !!N[CASE.get(3)].u]") == [True, False]
    # Un nom « Inconnu » n'atteste rien : la branche reste à rechercher (issue 29).
    page.check('[data-f="clos"]')
    assert count(page) == 0
    page.select_option("#lang", "en")
    card = page.inner_text("#card")
    assert "about 1900" in card and "between 1950 and 1960" in card and "Unnamed" in card
    page.close()

    kit(folder / "private", gedcom(
        ("I1", "Zelie /Secretcentre/", {"naissance": ("1991", ""), "pere": "I2"}),
        ("I2", "Yvon /Secretpere/", {"naissance": ("1962", "")})))
    page = open_page(browser, generate(folder / "private", False, "zelie\n1\no\n\n"), errors)
    page.evaluate("fiche(1)")
    for lang, word in (("fr", "Vivant"), ("en", "Living")):
        page.select_option("#lang", lang)
        page.fill("#q", "secret")
        assert page.locator("#res a").count() == 0
        content = page.content()
        assert word in page.inner_text("#card") and "Secret" not in content and "Zelie" not in content
    page.close()
    assert not errors, errors
    print("cas limites OK")


def unknown_parents(browser, folder):
    """Case vide à rechercher ou branche attestée inconnue (issue 29), dans les deux vues."""
    connus = [1, 2, 3, 5, 7, 10, 11, 14, 15, 20, 21, 22, 23, 28, 29, 30, 31]
    pers = []
    for s in connus:
        if s == 28:
            continue  # implexe : S28 est la même personne que S20
        champs = {"sexe": "F" if s % 2 and s > 1 else "M", "deces": ("1900", "")}
        champs.update({cle: f"I{p}" for cle, p in (("pere", 2 * s), ("mere", 2 * s + 1)) if p in connus})
        if s == 14:
            champs["pere"] = "I20"
        pers.append((f"I{s}", f"Test{s} /Fictif/", champs))
    # Témoins sans attestation : fiche sans nom (père de S23) et substitut « Inconnu » décédé (père de S31).
    for s, nom in ((23, ""), (31, "Inconnu")):
        next(p for p in pers if p[0] == f"I{s}")[2]["pere"] = f"I{2 * s}"
        pers.append((f"I{2 * s}", nom, {"deces": ("Y", "")}))
    kit(folder, gedcom(*pers))
    errors = []
    for en in (False, True):
        page = open_page(browser, generate(folder, en, "Test1 Fictif\n1\nn\n\n" if not en else ""), errors)

        def encre(case):
            """Opacité maximale dessinée dans la position, en retrait des contours voisins."""
            return page.evaluate("""s=>{const g=Math.floor(Math.log2(s)),d=2*Math.PI/2**g;
                const k=disposition().cases.find(k=>k.g===g&&k.s===s);if(!k)return null;
                const r=devicePixelRatio,q=c.getContext("2d");let max=0;
                for(let i=2;i<=18;i++)for(let j=2;j<=18;j++){const a=k.a+(k.b-k.a)*i/20,h=R[g-1]+(R[g]-R[g-1])*j/20,
                  X=(h*Math.cos(a)*z+W/2+px)*r,Y=(h*Math.sin(a)*z+H/2+py)*r;
                  max=Math.max(max,q.getImageData(X-1,Y-1,3,3).data.reduce((m,v,n)=>n%4===3?Math.max(m,v):m,0))}
                return max}""", case)

        page.evaluate("setGen(4)")
        a_chercher = [4, 8, 9, 16, 17, 18, 19]
        autres = [6, 12, 13, 24, 25, 26, 27]
        for vue in ("classique", "regroupee"):
            page.select_option("#vue", vue)
            page.evaluate("fiche(0)")
            # Avant attestation : les deux côtés sont à rechercher, en contour estompé.
            for s in a_chercher + autres:
                assert 0 < encre(s) < 60, (s, encre(s))
            assert not page.evaluate("[...CASE.keys()].some(s=>atteste(2*s)||atteste(2*s+1))")
            page.evaluate("N[CASE.get(3)].pi=1;draw()")
            assert encre(6) > 100, encre(6)
            for s in a_chercher:
                assert 0 < encre(s) < 60, (s, encre(s))
            for s in autres[1:]:
                assert encre(s) == 0, (s, encre(s))
            # Ni case, ni rayon, ni arc de génération au-delà de S6, jusqu'au dernier anneau.
            assert page.evaluate("""()=>{const k=disposition().cases.find(k=>k.g===2&&k.s===6),r=devicePixelRatio,q=c.getContext("2d");let max=0;
                for(let a=k.a+.03;a<k.b-.03;a+=.01)for(let h=R[2]*z+4;h<=R[4]*z+4;h+=1){
                  max=Math.max(max,q.getImageData((h*Math.cos(a)+W/2+px)*r,(h*Math.sin(a)+H/2+py)*r,1,1).data[3])}
                return max}""") == 0
            for filtre in ("clos", "vide"):
                page.check(f'[data-f="{filtre}"]')
                assert all(encre(s) == 0 for s in autres[1:]), filtre
                page.click("#vider")
            assert all(0 < encre(s) < 60 for s in a_chercher)
            for s in (6, 12, 24):
                x, y = page.evaluate("""s=>{const g=Math.floor(Math.log2(s)),d=2*Math.PI/2**g,a=Math.PI/2+(s-2**g+.5)*d,
                    h=(R[g-1]+R[g])/2;return[h*Math.cos(a)*z+W/2+px,h*Math.sin(a)*z+H/2+py]}""", s)
                if vue == "classique":
                    page.mouse.click(x, y)
                    assert not page.locator("#card").is_visible(), s
            word = "Father unknown according to the record" if en else "Père inconnu d’après l’acte"
            page.evaluate("fiche(3)")
            assert word in page.inner_text("#card")
            page.evaluate("fiche(2)")
            assert word not in page.inner_text("#card")
            page.evaluate("delete N[CASE.get(3)].pi;fiche(0)")
        # La preuve suit la filiation quand on change de centre.
        page.evaluate("N[CASE.get(3)].pi=1")
        page.fill("#q", "test3 fictif")
        page.press("#q", "Enter")
        assert page.evaluate("atteste(2) && !atteste(3)")
        page.close()
    assert not errors, errors
    print("inconnus et ancêtres à rechercher OK")


def ribbons_avoid_void(browser, folder):
    """Recette Mac de la PR 34 : aucun ruban sur le fond nu, et une identité reste unique quel que soit son nom."""
    errors = []
    (folder / "ruban").mkdir()
    (folder / "nom").mkdir()
    contenu = implex_tree(5, {20: 16, 25: 17, 30: 18})
    for enfant, role in (("I5", "WIFE"), ("I6", "WIFE"), ("I7", "HUSB")):
        debut = contenu.index(f"0 @F{enfant}@ FAM")
        ligne = contenu.index(f"1 {role} ", debut)
        contenu = contenu[:ligne] + contenu[contenu.index("\n", ligne) + 1:]
    kit(folder / "ruban", contenu)
    nomme = implex_tree(6, {20: 16, 25: 17, 30: 18}).replace("1 NAME Personne16 /Fictive/", "1 NAME Inconnu")
    kit(folder / "nom", nomme)
    for en in (False, True):
        page = open_page(browser, generate(folder / "ruban", en, "Personne1 Fictive\n1\nn\n\n" if not en else ""), errors)
        page.evaluate("setGen(4);N[CASE.get(5)].pi=2;draw()")
        assert page.evaluate("disposition().liens.filter(l=>!l.commun).length") >= 1
        for filtre in (None, "vide"):
            if filtre:
                page.check(f'[data-f="{filtre}"]')
            sale = page.evaluate("""()=>{const r=devicePixelRatio,q=c.getContext("2d");let n=0;
                for(const k of disposition().cases){if(k.i!==undefined||!ferme(k.s))continue;const r0=R[k.g-1],r1=R[k.g];
                  for(let a=k.a+.04;a<k.b-.04;a+=1.5/(r1*z))for(let h=r0+4/z;h<r1-3/z;h+=1.5/z)
                    if(q.getImageData((h*Math.cos(a)*z+W/2+px)*r,(h*Math.sin(a)*z+H/2+py)*r,1,1).data[3])n++}
                return n}""")
            assert sale == 0, (en, filtre, sale)
        page.close()
        page = open_page(browser, generate(folder / "nom", en, "Personne1 Fictive\n1\nn\n\n" if not en else ""), errors)
        partagees = page.evaluate("disposition().cases.filter(c=>c.sosas.length>1).map(c=>c.sosas.join()).sort()")
        assert "16,20" in partagees, partagees
        page.evaluate("fiche(16)")
        assert "S20" in page.inner_text("#card")
        page.close()
    assert not errors, errors
    print("ruban hors du fond nu et identité unique OK")


def start(folder):
    return subprocess.Popen([sys.executable, "-X", "utf8", "compagnon.py", "--sans-ouvrir"], cwd=folder,
                            text=True, encoding="utf-8", stdout=subprocess.PIPE)


def address(service):
    while True:
        line = service.stdout.readline()
        assert line, "service arrêté avant d'afficher son adresse"
        found = re.search(r"http://127\.0\.0\.1:\d+/\S+", line)
        if found:
            return found[0]


def editing(browser, folder, en, shot=None):
    """Service local : ouvrir, prévisualiser, enregistrer, annuler, arrêter. Coffre fictif."""
    kit(folder)
    generate(folder, en, "François Exemple\n1\nn\n\n")
    vault = folder / "vault"
    vault.mkdir()
    settings = folder / "reglages.json"
    cfg = json.loads(settings.read_text(encoding="utf-8"))
    cfg["coffre_obsidian"] = str(vault)
    settings.write_text(json.dumps(cfg), encoding="utf-8")
    service = start(folder)
    try:
        url = address(service)
        errors, requests = [], []
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("request", lambda r: requests.append(r.url))
        page.goto(url)
        top = vault / ("Genealogy wheel" if en else "Disque généalogique")
        files = sorted(top.glob("*.md"))
        before = [f.read_bytes() for f in files]
        page.evaluate("fiche(16)")
        page.click("#modifier")
        page.wait_for_selector("#ed-form", state="visible")
        page.check('[data-statut="check"]')
        page.fill('[data-champ="objective"]', "Fictional <objective> & \"quotes\"")
        page.click("#ed-aujourdhui")
        page.click("#ed-apercu")
        page.wait_for_selector("#ed-confirmer", state="visible")
        assert "+- " + ("Objective" if en else "Objectif") + ": Fictional <objective>" in page.inner_text("#ed-diff")
        assert [f.read_bytes() for f in files] == before
        # Toute nouvelle saisie retire la confirmation ; changer de langue la conserve.
        page.fill('[data-champ="evidence"]', "Acte fictif")
        assert page.locator("#ed-confirmer").is_hidden()
        page.click("#ed-apercu")
        page.wait_for_selector("#ed-confirmer", state="visible")
        other = "fr" if en else "en"
        title = page.inner_text("#ed-titre")
        page.select_option("#lang", other)
        assert page.inner_text("#ed-titre") != title and page.input_value('[data-champ="evidence"]') == "Acte fictif"
        page.select_option("#lang", "en" if en else "fr")
        if shot:
            page.screenshot(path=str(shot))
        page.click("#ed-confirmer")
        page.wait_for_selector("#ed-defaire", state="visible")
        page.wait_for_function("document.querySelector('#card').textContent.includes('Fictional <objective>')")
        assert page.evaluate("enquete(16).dk===1")
        assert [f.read_bytes() for f in files] != before
        page.click("#ed-defaire")
        page.wait_for_selector("#ed-defaire", state="hidden")
        page.wait_for_function("!document.querySelector('#card').textContent.includes('Fictional')")
        assert [f.read_bytes() for f in files] == before and page.evaluate("!enquete(16).dk")
        # Modification dans Obsidian pendant la saisie : refus, rien n'est écrasé.
        page.check('[data-statut="check"]')
        files[0].write_bytes(files[0].read_bytes() + b"\nmanual\n")
        page.click("#ed-apercu")
        page.wait_for_selector("#ed-recharger", state="visible")
        assert b"manual" in files[0].read_bytes()
        page.click("#ed-recharger")
        page.wait_for_selector("#ed-form", state="visible")
        origin = url.split("/ouvrir")[0]
        assert all(r.startswith(origin) for r in requests), requests
        # Le 409 du conflit provoqué est la seule erreur de console attendue.
        assert all("409" in e for e in errors), errors
        page.click("#ed-arreter")
        page.wait_for_selector("#modifier", state="detached")
        service.wait(timeout=10)
        page.close()
    finally:
        if service.poll() is None:
            service.kill()
            service.wait()
    print("en" if en else "fr", "modification locale OK")


def editing_with_notebook(browser, folder, en, shot=None):
    """Carnet actif : l'éditeur écrit la note, annonce le carnet inchangé, et la fiche ne bouge pas."""
    kit(folder)
    generate(folder, en, "François Exemple\n1\nn\n\n")
    vault = folder / "vault"
    vault.mkdir()
    settings = folder / "reglages.json"
    cfg = json.loads(settings.read_text(encoding="utf-8"))
    cfg["coffre_obsidian"] = str(vault)
    settings.write_text(json.dumps(cfg), encoding="utf-8")
    generate(folder, en)
    for command in (("exporter", "carnet.json"), ("activer", "carnet.json")):
        subprocess.run([sys.executable, "-X", "utf8", "carnet.py", *command, "--en" if en else "--fr"], cwd=folder, check=True, stdout=subprocess.PIPE)

    def start():
        service = subprocess.Popen([sys.executable, "-X", "utf8", "compagnon.py", "--sans-ouvrir"], cwd=folder,
                                   text=True, encoding="utf-8", stdout=subprocess.PIPE)
        while True:
            line = service.stdout.readline()
            assert line, "service arrêté avant d'afficher son adresse"
            found = re.search(r"http://127\.0\.0\.1:\d+/\S+", line)
            if found:
                return service, found[0]

    def edit(broken):
        service, url = start()
        errors = []
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        try:
            page.goto(url)
            assert page.locator("#ed-avis").is_visible() == broken
            page.evaluate("fiche(16)")
            card = page.inner_text("#card")
            page.click("#modifier")
            page.wait_for_selector("#ed-form", state="visible")
            expected = ("Active notebook unreadable" if en else "Carnet actif illisible") if broken else ("not the notebook" if en else "pas le carnet")
            assert expected in page.inner_text("#ed-source")
            page.locator('[data-statut="check"]').set_checked(not page.locator('[data-statut="check"]').is_checked())
            page.click("#ed-apercu")
            page.click("#ed-confirmer")
            page.wait_for_selector("#ed-defaire", state="visible")
            saved = "Note saved — notebook unchanged" if en else "Note enregistrée — carnet inchangé"
            page.wait_for_function("t=>document.querySelector('#ed-message').textContent.includes(t)", arg=saved)
            message = page.inner_text("#ed-message")
            assert ("Notebook updated" if en else "Carnet mis à jour") not in message
            assert page.inner_text("#card") == card and page.evaluate("!enquete(16).dk")
            page.select_option("#lang", "fr" if en else "en")
            assert ("Note enregistrée — carnet inchangé" if en else "Note saved — notebook unchanged") in page.inner_text("#ed-message")
            page.select_option("#lang", "en" if en else "fr")
            if shot and not broken:
                page.screenshot(path=str(shot))
            page.click("#ed-defaire")
            page.wait_for_selector("#ed-defaire", state="hidden")
            undone = "Change undone — notebook unchanged" if en else "Modification annulée — carnet inchangé"
            page.wait_for_function("t=>document.querySelector('#ed-message').textContent.includes(t)", arg=undone)
            assert not errors, errors
            page.click("#ed-arreter")
            service.wait(timeout=10)
        finally:
            page.close()
            if service.poll() is None:
                service.kill()
                service.wait()

    carnet = folder / "carnet.json"
    before = carnet.read_bytes()
    edit(False)
    assert carnet.read_bytes() == before
    carnet.write_text("{", encoding="utf-8")
    edit(True)
    print("en" if en else "fr", "carnet actif et carnet illisible OK")


def repeated_ancestor(browser, folder):
    """Un ancêtre présent deux fois garde une enquête par chemin (issue 16)."""
    kit(folder, gedcom(
        ("I1", "Racine /Fictive/", {"pere": "I2", "mere": "I3"}),
        ("I2", "Pere /Fictif/", {"pere": "I4"}),
        ("I3", "Mere /Fictive/", {"sexe": "F", "pere": "I6"}),
        ("I4", "Commun /Fictif/", {"deces": ("1900", "")}),
        ("I6", "Ygrec /Fictif/", {"pere": "I4"}),
        ("I7", "Cadette /Fictive/", {"sexe": "F", "pere": "I2", "mere": "I3"})))
    notes = folder / "coffre" / "Disque généalogique"
    notes.mkdir(parents=True)
    (notes / "Priorités et statuts.md").write_text("| 4 | prioritaire | |\n| 12 | à vérifier | |\n", encoding="utf-8")
    (notes / "Fiches.md").write_text("## S4\n- Objectif: BRANCHE4\n\n## S12\n- Objectif: BRANCHE12\n", encoding="utf-8")
    (folder / "reglages.json").write_text(json.dumps({"centre": "@I1@", "coffre_obsidian": str(folder / "coffre")}), encoding="utf-8")
    errors = []
    for en in (False, True):
        page = open_page(browser, generate(folder, en), errors)

        def carte(case, attendu, autre):
            page.evaluate("s=>fiche(s)", case)
            texte = page.inner_text("#card")
            assert attendu in texte and autre not in texte, (case, texte)
            return texte

        def survole(case, attendu):
            page.evaluate("fiche(0)")
            x, y = page.evaluate("""s=>{const[a,b,g]=angles(s),r=(R[g-1]+R[g])/2,m=(a+b)/2;
                return[r*Math.cos(m)*z+W/2+px,r*Math.sin(m)*z+H/2+py]}""", case)
            page.mouse.move(x, y)
            assert attendu in page.inner_text("#tip"), (case, page.inner_text("#tip"))

        def colorees():
            """Cases 4 et 12 réellement remplies à l'écran (les cases écartées par un filtre sont presque transparentes)."""
            page.evaluate("fiche(0)")
            return page.evaluate("""()=>[4,12].map(s=>{const[a,b,g]=angles(s),r=R[g-1]+(R[g]-R[g-1])*.15,m=a+(b-a)*.15;
                return c.getContext("2d").getImageData((r*Math.cos(m)*z+W/2+px)*devicePixelRatio,
                  (r*Math.sin(m)*z+H/2+py)*devicePixelRatio,1,1).data[3]>50})""")

        def chercher(saisie):
            page.fill("#q", saisie)
            page.press("#q", "Enter")

        commun = page.evaluate("CASE.get(4)")
        assert page.evaluate("CASE.get(12)") == commun
        assert page.input_value("#vue") == "regroupee"
        carte(12, "BRANCHE12", "BRANCHE4")
        page.select_option("#vue", "classique")
        for _ in range(2):  # au départ, puis après les recentrages et le retour
            carte(4, "BRANCHE4", "BRANCHE12")
            carte(12, "BRANCHE12", "BRANCHE4")
            survole(4, "BRANCHE4")
            survole(12, "BRANCHE12")
            for filtre, attendu in (("pr", [True, False]), ("dk", [False, True])):
                page.check(f'[data-f="{filtre}"]')
                assert colorees() == attendu, (filtre, colorees())
                assert count(page) == 1
                page.click("#vider")
            # Recentrage sur l'ancêtre répété : la position demandée désigne son chemin.
            for saisie, attendu, autre in (("S12", "BRANCHE12", "BRANCHE4"), ("s4", "BRANCHE4", "BRANCHE12"),
                                           ("commun", "BRANCHE4", "BRANCHE12")):
                chercher(saisie)
                assert page.evaluate("CASE.get(1)") == commun
                assert "S" + ("12" if attendu == "BRANCHE12" else "4") + " " in carte(1, attendu, autre)
                page.click("#moi")
            # Recentrage sur un intermédiaire de la branche maternelle.
            chercher("ygrec")
            carte(2, "BRANCHE12", "BRANCHE4")
            page.click("#moi")
            # Une collatérale hors de l'ascendance garde les enquêtes de chaque branche.
            chercher("cadette")
            carte(4, "BRANCHE4", "BRANCHE12")
            carte(12, "BRANCHE12", "BRANCHE4")
            page.click("#moi")
        carte(12, "BRANCHE12", "BRANCHE4")
        page.select_option("#lang", "fr" if en else "en")
        assert "BRANCHE12" in page.inner_text("#card") and "BRANCHE4" not in page.inner_text("#card")
        page.close()
    assert not errors, errors
    # Le panneau de modification ouvre la note du chemin affiché, et n'écrit qu'elle.
    service = start(folder)
    try:
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(address(service))

        def ouvre(case, numero, objectif, choix):
            page.evaluate("s=>fiche(s)", case)
            page.click("#modifier")
            page.wait_for_selector("#ed-form", state="visible")
            assert f"S{numero} " in page.inner_text("#ed-identite")
            assert page.input_value('[data-champ="objective"]') == objectif
            assert page.locator("#ed-sosa option").all_inner_texts()[:len(choix)] == choix

        ouvre(12, 12, "BRANCHE12", ["S12"])
        page.fill('[data-champ="objective"]', "BRANCHE12 modifiée")
        page.click("#ed-apercu")
        page.click("#ed-confirmer")
        page.locator("#card", has_text="BRANCHE12 modifiée").wait_for()
        page.evaluate("fiche(4)")
        assert "BRANCHE4" in page.inner_text("#card") and "modifiée" not in page.inner_text("#card")
        page.click("#ed-fermer")
        # Recentré sur l'ancêtre : la note du chemin demandé est proposée en premier.
        page.fill("#q", "S12")
        page.press("#q", "Enter")
        ouvre(1, 12, "BRANCHE12 modifiée", ["S12", "S4"])
        page.click("#ed-arreter")
        service.wait(timeout=10)
        page.close()
    finally:
        if service.poll() is None:
            service.kill()
            service.wait()
    assert not errors, errors
    print("ancêtre répété OK")


def implex_tree(levels, same, flagged=None):
    """Arbre binaire complet fictif. same : {sosa: sosa de la même personne} ; ses ancêtres suivent."""
    def person(s):
        if s == 1:
            return 1
        s = 2 * person(s >> 1) + (s & 1)
        return same.get(s, s)
    ids = {s: person(s) for s in range(1, 2 ** levels)}
    people = []
    for i in sorted(set(ids.values())):
        fields = {"sexe": "F" if i % 2 and i > 1 else "M", "naissance": (str(2000 - 30 * i.bit_length()), ""), "deces": (str(2060 - 30 * i.bit_length()), "")}
        if 2 * i < 2 ** levels:
            fields.update(pere=f"I{ids[2 * i]}", mere=f"I{ids[2 * i + 1]}")
        people.append((f"I{i}", f"Personne{i} /Fictive/", fields))
    return gedcom(*people)


LAYOUT = """()=>{const d=disposition(),filled=d.cases.filter(c=>c.i!==undefined);return{
    cells:filled.length+1,positions:CASE.size,people:new Set(filled.map(c=>c.i)).size+1,
    ribbons:d.liens.filter(l=>!l.commun).map(l=>l.sosas.join()),
    width:Object.fromEntries(filled.filter(c=>c.sosas.length>1).map(c=>[c.sosas.join(),Math.round((c.b-c.a)*180/Math.PI*10)/10]))}}"""


def point(page, ring, position):
    """Point écran de la case partagée, juste au-dessus de l'enfant par lequel passe ce chemin."""
    return page.evaluate("""([g,s])=>{const[u,v]=disposition().liens.find(l=>l.sosas.includes(s)).commun,a=(u+v)/2,r=(R[g-1]+R[g])/2;
        return[r*Math.cos(a)*z+W/2+px,r*Math.sin(a)*z+H/2+py]}""", [ring, position])


def collapse(browser, folder):
    """Vue regroupée des implexes (issue 21)."""
    errors = []
    cases = {
        "witness": (5, {}), "simple": (6, {24: 22}), "three": (5, {20: 16, 25: 17, 30: 18}), "opposite": (5, {25: 17}),
        "nested": (6, {12: 8, 24: 16, 25: 17, 36: 32}), "depths": (5, {12: 4}),
    }
    expected = {"simple": (60, 63, 0), "three": (28, 31, 1), "opposite": (30, 31, 0), "nested": (55, 63, 0)}
    for name, (levels, same) in cases.items():
        d = folder / name
        d.mkdir()
        kit(d, implex_tree(levels, same))
        notes = d / "coffre" / "Disque généalogique"
        notes.mkdir(parents=True)
        flagged = {"three": 30, "simple": 24}.get(name)
        if flagged:
            (notes / "Priorités et statuts.md").write_text(f"| {flagged} | à vérifier | |\n", encoding="utf-8")
            (notes / "Fiches.md").write_text(f"## S{flagged}\n- Objectif: BRANCHE{flagged}\n", encoding="utf-8")
        (d / "reglages.json").write_text(json.dumps({"centre": "@I1@", "coffre_obsidian": str(d / "coffre")}), encoding="utf-8")
        page = open_page(browser, generate(d, False), errors)
        layout = page.evaluate(LAYOUT)
        assert layout["cells"] == layout["people"], (name, layout)  # une seule case par personne
        if name in expected:
            assert (layout["cells"], layout["positions"], len(layout["ribbons"])) == expected[name], (name, layout)
        if name == "witness":
            assert page.locator("#bloc-vue").is_hidden() and not page.evaluate("disposition().groupee")
        if name == "simple":
            assert layout["width"] == {"22,24": 45, "44,48": 22.5, "45,49": 22.5}, layout
        if name == "depths":
            assert "12" in layout["ribbons"] and layout["width"]["4,12"] == 90, layout
        if name == "depths":
            # G3 : S24 est au-delà du disque ; la fiche le dit, sans changer la profondeur.
            page.locator("#gen").press("Home")
            page.evaluate("fiche(8)")
            assert "hors des générations affichées" in page.locator('#card [data-s="24"]').inner_text()
            assert "hors des" not in page.locator('#card [data-s="8"]').inner_text()
            page.click('#card [data-s="24"]')
            assert page.evaluate("sel===24 && gmax===3")
            page.evaluate("fiche(0)")
        if name == "three":
            assert layout["ribbons"] == ["25"] and layout["width"] == {"18,30": 45, "17,25": 22.5, "16,20": 45}, layout
            # Clic dans la case commune, sous chacun des deux enfants : chacun ouvre son chemin.
            for position, mine in ((18, False), (30, True)):
                page.evaluate("fiche(0)")
                page.mouse.click(*point(page, 4, position))
                assert page.evaluate("sel") == position
                assert ("BRANCHE30" in page.inner_text("#card")) == mine
                assert "S1 › S3 › S7 › S15 › S30" in page.inner_text("#card")
            page.click('#card [data-s="18"]')
            assert page.evaluate("sel") == 18
            page.evaluate("fiche(0)")
            page.check('[data-f="dk"]')
            assert count(page) == 1
            page.click("#vider")
            for position in (16, 20, 17, 25, 18, 30):
                page.fill("#q", f"S{position}")
                assert f"S{position} " in page.inner_text("#res")
            page.press("#q", "Enter")  # recentrage sur la personne du chemin S30, puis retour
            assert page.locator("#bloc-vue").is_hidden()
            page.click("#moi")
            assert page.evaluate(LAYOUT) == layout
            assert "28 cases pour 31 positions" in page.inner_text("#stats")
            page.select_option("#lang", "en")
            assert "28 cells for 31 positions" in page.inner_text("#stats") and page.evaluate(LAYOUT) == layout
            page.select_option("#vue", "classique")
            assert page.evaluate("disposition().cases.length===30 && disposition().liens.length===0")
            assert "Grouped view:" not in page.inner_text("#stats")
            page.evaluate("fiche(30)")
            assert "BRANCHE30" in page.inner_text("#card")
        page.close()
    assert not errors, errors
    print("implexes OK")


def chart_search(browser, folder):
    """Recherche sans recentrage (#30) : homonymes en S4 et S7, la personne S4 revenant en S12."""
    def arbre(vivant):
        return gedcom(
            ("I1", "Centre /Fictif/", {"naissance": ("1900", ""), "deces": ("1970", ""), "pere": "I2", "mere": "I3"}),
            ("I2", "Paul /Exemple/", {"naissance": ("1870", ""), "deces": ("1940", ""), "pere": "I4", "mere": "I5"}),
            ("I3", "Jeanne /Exemple/", {"sexe": "F", "naissance": ("1872", ""), "deces": ("1945", ""), "pere": "I6", "mere": "I7"}),
            ("I4", "Camille /Martin/", {"naissance": ("ABT 1840", ""), "deces": ("1910", "")}),
            ("I5", "Éléonore /Exemple/", {"sexe": "F", "naissance": ("1845", ""), "deces": ("1915", ""), "pere": "I9"}),
            ("I6", "Louis /Exemple/", {"naissance": ("1841", ""), "deces": ("1900", ""), "pere": "I4"}),
            ("I7", "Camille /Martin/", {"sexe": "F", "naissance": ("1850", ""), "deces": ("1920", "")}),
            ("I8", "Hors /Martin/", {"naissance": ("1850", ""), "deces": ("1920", "")}),
            ("I9", vivant, {"naissance": ("1950", "")}))

    def pages(name, vivant, en, masque):
        d = folder / name
        d.mkdir(parents=True)
        kit(d, arbre(vivant))
        (d / "reglages.json").write_text(json.dumps({"centre": "@I1@", "afficher_vivants": not masque}), encoding="utf-8")
        errors = []
        page = open_page(browser, generate(d, en), errors)
        page.evaluate("setGen(2)")  # le curseur commence à 3 : G2 se règle ici directement
        return page, errors

    centre = "() => [CASE.get(1), N[CASE.get(1)].n]"
    lit = lambda p: p.evaluate("() => disposition().cases.flatMap(c => c.sosas.filter(s => RECHERCHE.mots.length && retenuFiltres(s,c.i) && parRecherche(s,c.i))).sort((a,b)=>a-b)")
    options = lambda p: p.locator("#qa-liste [data-p]").evaluate_all("els => els.map(e => +e.dataset.p)")
    for en in (False, True):
        for vue in ("regroupee", "classique"):
            page, errors = pages(f"{en}-{vue}", "Zoé /Vivante/", en, False)
            page.select_option("#vue", vue)
            depart = page.evaluate(centre)
            inchange = lambda: page.evaluate(centre) == depart
            assert page.inner_text('label[for="qa"]') == ("Search for an ancestor in this chart" if en else "Rechercher un ancêtre dans ce disque")
            assert page.locator("#q").is_visible() and page.locator("#qa").is_visible()

            page.fill("#qa", "Martin")
            assert options(page) == [4, 7, 12] and lit(page) == [4, 7] and inchange()
            etat = page.inner_text("#qa-etat")
            assert ("3 Sosa positions · 2 people · 1 beyond" if en else "3 positions Sosa · 2 personnes · 1 hors") in etat, etat
            textes = page.locator("#qa-liste [data-p]").all_inner_texts()
            date = "about 1840" if en else "vers 1840"
            assert date in textes[0] and date in textes[2] and "1850" in textes[1], textes
            page.press("#qa", "Enter")  # aucune option choisie : aucune sélection automatique
            assert page.evaluate("RECHERCHE.sosa===0 && sel===0") and inchange()

            # Clavier : parcourir sans sélectionner, Échap, puis Entrée sur S12 (hors profondeur).
            for key in ("ArrowDown", "ArrowDown", "ArrowDown", "ArrowUp", "ArrowDown"):
                page.press("#qa", key)
            assert page.get_attribute("#qa", "aria-activedescendant") == "qa-o12"
            assert page.evaluate("RECHERCHE.sosa===0 && sel===0 && gmax===2") and lit(page) == [4, 7]
            page.press("#qa", "Escape")
            assert page.locator("#qa-liste").is_hidden() and page.input_value("#qa") == "Martin"
            assert page.evaluate("RECHERCHE.sosa===0 && gmax===2") and lit(page) == [4, 7] and inchange()
            assert page.locator("#qa-montrer").is_hidden()
            for key in ("ArrowUp", "Enter"):
                page.press("#qa", key)
            assert page.evaluate("RECHERCHE.sosa===12 && sel===12 && gmax===2") and lit(page) == [] and inchange()
            assert "S12" in page.inner_text("#card") and page.locator("#qa-montrer").is_visible()
            page.click("#qa-montrer")
            assert page.evaluate("gmax===3") and lit(page) == [12] and inchange()

            for sosa in (4, 7):
                page.click("#qa")
                page.click(f'#qa-liste [data-p="{sosa}"]')
                assert lit(page) == [sosa] and page.evaluate("sel") == sosa and inchange()

            page.press("#qa", "End")
            page.press("#qa", "Backspace")
            assert page.input_value("#qa") == "Marti" and lit(page) == [4, 7, 12] and page.evaluate("RECHERCHE.sosa===0 && sel===0")
            page.fill("#qa", "")
            assert lit(page) == [] and page.inner_text("#qa-etat") == "" and inchange()
            page.fill("#qa", "Martin")
            assert lit(page) == [4, 7, 12]
            for saisie in ("eleo", "ÉLÉO"):
                page.fill("#qa", saisie)
                assert options(page) == [5]
            page.fill("#qa", "zzz")
            assert options(page) == [] and ("No ancestor" if en else "Aucun ancêtre") in page.inner_text("#qa-etat")

            # Filtres combinés : effacer la recherche les laisse en place.
            page.fill("#qa", "Martin")
            page.fill('[data-l="de"]', "1845")
            page.click("#qa")
            assert options(page) == [7] and lit(page) == [7] and page.inner_text("#nb").startswith("1 ")
            page.click("#qa-effacer")
            assert page.input_value("#qa") == "" and page.input_value('[data-l="de"]') == "1845" and page.evaluate("gmax===3") and inchange()
            page.click("#vider")

            # Liste ouverte : un seul vrai clic plus bas agit, sans que la cible se dérobe (revue Mac).
            def un_clic(selecteur):
                page.fill("#qa", "Martin")
                assert page.locator("#qa-liste").is_visible()
                b = page.locator(selecteur).bounding_box()
                page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, delay=60)
                page.wait_for_selector("#qa-liste", state="hidden")
                assert inchange() and page.evaluate("RECHERCHE.sosa===0 && sel===0 && gmax===3")
            un_clic('[data-f="dk"]')
            assert page.is_checked('[data-f="dk"]') and page.locator("#leg input:checked").count() == 1
            page.uncheck('[data-f="dk"]')
            un_clic('[data-m="bp"] summary')
            assert page.locator('[data-m="bp"]').get_attribute("open") is not None and page.locator("details[open]").count() == 1
            page.click('[data-m="bp"] summary')
            # Gestes rapprochés : le rappel différé d'un clic ne doit pas refermer pendant le suivant.
            page.fill("#qa", "Martin")
            assert page.evaluate("""() => new Promise(fini => {
                const qa = document.getElementById("qa"), geste = (e, nom) => e.dispatchEvent(new PointerEvent(nom, {bubbles: true}));
                geste(qa, "pointerdown"); geste(qa, "pointerup");                         // fin du clic dans le champ
                geste(document.querySelector('[data-f="dk"]'), "pointerdown"); qa.blur();  // appui suivant, sans pause
                setTimeout(() => { const ouverte = !document.getElementById("qa-liste").hidden;
                    geste(document.body, "pointerup"); setTimeout(() => fini(ouverte)) }, 20) })""")
            page.wait_for_selector("#qa-liste", state="hidden")
            for _ in range(15):
                page.fill("#qa", "Martin")
                page.click("#qa")
                b = page.locator('[data-f="dk"]').bounding_box()
                page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, delay=60)
                page.wait_for_selector("#qa-liste", state="hidden")
                assert page.is_checked('[data-f="dk"]') and inchange()
                page.press('[data-f="dk"]', "Space")
            page.fill("#qa", "Martin")  # quitter au clavier referme toujours la liste
            page.press("#qa", "Tab")
            page.wait_for_selector("#qa-liste", state="hidden")
            page.click("#qa")
            page.press("#qa", "ArrowDown")
            page.press("#qa", "Enter")
            assert page.evaluate("RECHERCHE.sosa===4") and inchange()

            # Changement de langue : la sélection reste ; changement de centre : numéros recalculés, sélection abandonnée.
            page.fill("#qa", "Martin")
            page.click('#qa-liste [data-p="12"]')
            page.select_option("#lang", "fr" if en else "en")
            assert lit(page) == [12] and inchange()
            page.fill("#q", "S3")
            page.press("#q", "Enter")
            assert page.evaluate("CASE.get(1)") != depart[0] and page.evaluate("RECHERCHE.sosa") == 0
            page.click("#qa")
            assert options(page) == [3, 4] and lit(page) == [3, 4], (options(page), lit(page))
            assert not errors, errors
            page.close()
        # Vivant masqué : seul son nom diffère, et rien à l'écran ne le montre.
        vues = []
        for k, vivant in enumerate(("Zorglub /Martin/", "Quidam /Tartempion/")):
            page, errors = pages(f"{en}-masque{k}", vivant, en, True)
            trace = []
            for saisie in ("Martin", "Zorglub", "Vivant", "Living"):
                for gen in (2, 3, 4):
                    page.evaluate(f"setGen({gen})")
                    page.fill("#qa", saisie)
                    for _ in range(4):
                        page.press("#qa", "ArrowDown")
                    # le disque (pixels du canevas) et tout le contenu des panneaux
                    trace.append((page.inner_html("#side") + page.inner_html("#card"), options(page), lit(page), page.evaluate("c.toDataURL()")))
            assert trace[0][1] == [4, 7, 12] and all(t[1] == [] for t in trace[3:])
            vues.append(trace)
            assert not errors, errors
            page.close()
        assert vues[0] == vues[1]
        page, errors = pages(f"{en}-visible", "Zorglub /Martin/", en, False)
        page.fill("#qa", "Zorglub")
        assert options(page) == [10]
        page.close()
    print("recherche dans le disque OK")


def report(browser, folder):
    """Signalement sans compte (issue 15) : texte local, aucune donnée de l'arbre, aucune requête."""
    markers = ("Marqueurnom", "Marqueurpere", "Marqueurlieu", "MARQUEURNOTE")
    kit(folder, gedcom(("I1", "Zelie /Marqueurnom/", {"naissance": ("1991", "Marqueurlieu"), "pere": "I2"}),
                       ("I2", "Yvon /Marqueurpere/", {})))
    notes = folder / "coffre" / "Disque généalogique"
    notes.mkdir(parents=True)
    (notes / "Fiches.md").write_text("## S2\n- Objectif: MARQUEURNOTE\n", encoding="utf-8")
    (folder / "reglages.json").write_text(json.dumps({"centre": "@I1@", "coffre_obsidian": str(folder / "coffre")}), encoding="utf-8")
    errors = []
    page = open_page(browser, generate(folder, False), errors)
    page.evaluate("fiche(2)")
    page.click("#top > .signaler")
    text = lambda: page.input_value("#sig-texte")
    clean = lambda value: not [m for m in markers if m in value]
    for lang, warning, mode in (("fr", "arbre fictif", "Page HTML locale"), ("en", "sample tree", "Local HTML page")):
        page.click("#sig-fermer")
        page.select_option("#lang", lang)
        page.click("#aide") if page.locator("#panneau-aide").is_hidden() else None
        page.click("#panneau-aide .signaler")
        assert warning in page.inner_text("#sig-avis")
        assert page.locator('a[href^="mailto"]').count() == 0
        for reason in ("problem", "improvement", "question"):
            page.select_option("#sig-motif", reason)
            expected = subprocess.run([sys.executable, "-X", "utf8", "disque.py", f"--report={reason}", f"--lang={lang}"], cwd=folder,
                                      capture_output=True, text=True, encoding="utf-8", check=True).stdout.rstrip("\n")
            # Même modèle qu'en ligne de commande, au mode près.
            assert text().split("\n") == [mode.join(l.rsplit(l.split(": ", 1)[1], 1)) if l.startswith(("Mode utilisé", "Mode used")) else l
                                          for l in expected.split("\n")], text()
            assert clean(text()) and clean(page.inner_text("#signalement"))
    # Brouillon conservé entre motifs et langues, puis remis au modèle.
    edited = "Ligne 1 & ? # %\néàç " + "x" * 20000
    page.fill("#sig-texte", edited)
    page.select_option("#sig-motif", "problem")
    page.select_option("#sig-motif", "question")
    assert text() == edited
    # Presse-papiers refusé : sélection manuelle, puis fichier complet.
    page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject()},configurable:true})")
    page.click("#sig-copier")
    assert "Ctrl+C" in page.inner_text("#sig-etat")
    assert page.evaluate("(t=>t.value.substring(t.selectionStart,t.selectionEnd))(document.querySelector('#sig-texte'))") == edited
    with page.expect_download() as info:
        page.click("#sig-fichier")
    assert info.value.suggested_filename == "ancestorscope-report.txt"
    assert Path(info.value.path()).read_bytes().decode("utf-8") == edited.replace("\n", "\r\n")
    # Presse-papiers disponible : le texte exact, sans annoncer un envoi.
    page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.copie=t}},configurable:true})")
    page.click("#sig-copier")
    assert page.evaluate("window.copie") == edited and "not been sent" in page.inner_text("#sig-etat")
    # Sans adresse : aucune action e-mail.
    assert page.locator("#sig-mail").is_hidden() and page.locator("#sig-dest").is_hidden()
    # Brouillon simulé, adresse fictive réservée (.invalid) posée en mémoire : ouverture interceptée.
    page.evaluate("""()=>{CONFIG.support="recette@example.invalid";window.mails=[];
      document.addEventListener("click",e=>{if(e.target.protocol==="mailto:"){e.preventDefault();window.mails.push(e.target.href)}},true)}""")
    page.select_option("#sig-motif", "problem")
    page.select_option("#sig-motif", "question")
    assert "recette@example.invalid" in page.inner_text("#sig-dest")
    assert page.evaluate("window.mails") == []
    special = "a&b=c?d#e%f\ncc=autre@example.invalid\néàç"
    page.fill("#sig-texte", special)
    page.click("#sig-mail")
    url = urlsplit(page.evaluate("window.mails[0]"))
    fields = parse_qs(url.query, strict_parsing=True)
    assert url.path == "recette@example.invalid" and not url.fragment and set(fields) == {"subject", "body"}
    assert fields["body"] == [special.replace("\n", "\r\n")] and "you are the one who sends it" in page.inner_text("#sig-etat")
    page.fill("#sig-texte", edited)
    page.click("#sig-mail")
    assert page.evaluate("window.mails.length") == 1 and "too long" in page.inner_text("#sig-etat") and text() == edited
    page.click("#sig-modele")
    assert text().startswith("AncestorScope · Ask a question")
    page.keyboard.press("Escape")
    assert page.locator("#signalement").is_hidden()
    # Écran étroit : la fenêtre reste dans la largeur.
    page.set_viewport_size({"width": 390, "height": 700})
    page.evaluate("document.querySelector('#top > .signaler').click()")
    box = page.locator("#signalement").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390, box
    page.close()
    # blob: du téléchargement local exclu ; toute requête réseau est une erreur.
    assert not [e for e in errors if not e.startswith("blob:")], errors
    print("signalement sans compte OK")


def living_places(browser, folder):
    """Un vivant affiché garde son lieu de naissance dans la fiche et les filtres ; masqué, rien ne sort."""
    kit(folder, gedcom(
        ("I1", "Centre /Fictif/", {"naissance": ("1991", "Montfictif, Marne, Grand Est, France"), "pere": "I2", "mere": "I3"}),
        ("I2", "Parent /Fictif/", {"naissance": ("1963", "Zorberg, Moselle, Grand Est, France")}),
        ("I3", "Aieule /Fictive/", {"sexe": "F", "naissance": ("1961", "Ville, Aube, Grand Est, France"), "deces": ("1995", "")})))
    errors = []
    for shown in (True, False):
        (folder / "reglages.json").write_text(json.dumps({"centre": "@I1@", "afficher_vivants": shown}), encoding="utf-8")
        for en in (False, True):
            page = open_page(browser, generate(folder, en), errors)
            page.evaluate("fiche(2)")
            card, content = page.inner_text("#card"), page.evaluate("JSON.stringify(N)")  # les catalogues citent des départements
            masked = ("details hidden" if en else "détails masqués") in card
            assert masked != shown and ("Zorberg" in card) == shown, card
            assert ("Zorberg" in content) == shown and ("Moselle" in content) == shown
            open_menu(page, "bp")
            options = page.locator('[data-m="bp"] .opt').evaluate_all("e=>e.map(o=>o.dataset.v)")
            assert sorted(options) == (["Aube", "Marne", "Moselle"] if shown else ["Aube"]), options
            # Export : aucun lieu écrit, et le filtre cité sous le titre ne compte pas les personnes.
            page.locator('[data-m="bp"] .opt[data-v="Aube"]').click()
            r = export(page, masquer=True)
            text, drawn = "".join(pdf_text(r["pdf"])), svg_text(r)
            assert "Aube" in text and "Aube" in drawn and "Aube (" not in text, text
            assert not any(n in text + drawn for n in ("Zorberg", "Moselle")), text
            if shown:
                # Un lieu désigné par les seuls vivants n'est pas cité en sortie masquée ; l'export privé ne change pas.
                page.locator('[data-m="bp"] .opt[data-v="Moselle"]').click()
                r = export(page, masquer=True)
                text, drawn = "".join(pdf_text(r["pdf"])), svg_text(r)
                assert "Moselle" not in text + drawn and ("hidden place" if en else "lieu masqué") in text, text
                r = export(page)
                assert "Moselle" in "".join(pdf_text(r["pdf"])) and "Moselle" in svg_text(r)
            page.close()
    assert not errors, errors
    print("lieux des vivants OK")


def lineages(browser, folder):
    """#37 : biologique par défaut dans les deux ordres FAMC, bascule et retour sans changer de centre."""
    errors = []
    for order, en in ((BIO + ADOPTIF, False), (ADOPTIF + BIO, True)):
        target = folder / str(int(en))
        target.mkdir()
        kit(target, lineage_file(order))
        (target / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
        page = open_page(browser, generate(target, en), errors)
        shown = lambda: page.evaluate("[...CASE].map(([s,i])=>s+' '+N[i].n.split(' ')[0]).sort()")
        unknown = "Father unknown" if en else "Père inconnu"
        biological = ["1 Enfant", "3 Mere"]
        assert shown() == biological, shown()
        page.evaluate("fiche(1)")
        assert unknown in page.inner_text("#card") and ("biological" if en else "biologique") in page.inner_text("#card")
        page.click("#card [data-bascule]")
        assert shown() == ["1 Enfant", "2 Adoptant", "4 Aieul"], shown()
        card = page.inner_text("#card")
        assert unknown not in card and ("adoptive" in card) and page.is_visible("#filiation"), card
        page.click("#card [data-bascule]")
        assert shown() == biological and unknown in page.inner_text("#card") and not page.is_visible("#filiation")
        page.close()
    assert not errors, errors
    print("filiations OK")


def findings(browser, folder):
    """#36 : bouton, tableau, fiche et repères ; rien sur les vivants quand ils sont masqués ; atelier."""
    sys.path.insert(0, str(root / "tests"))
    from test_coherence import fichier_temoin, ged, naissance, deces
    errors = []
    contenu = ged([("I1", "Enfant /Essai/", "M", naissance("1900") + deces("1890")),
                   ("I2", "Jean /Modele/", "M", naissance("1910") + deces()),
                   ("I3", "Jean /Modele/", "M", naissance("1910") + deces())], [("I2", "", ["I1"])])
    for en in (False, True):
        target = folder / str(int(en))
        target.mkdir()
        kit(target, contenu)
        (target / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
        page = open_page(browser, generate(target, en), errors)
        assert page.inner_text("#voir-constats") == ("Checks: 3" if en else "Cohérence : 3")
        page.click("#voir-constats")
        table = page.inner_text("#constats")
        for text in (("Death before birth", "Child born before the father", "Possible duplicate", "same birth year")
                     if en else ("Décès avant la naissance", "Enfant né avant son père", "Doublon potentiel", "même année de naissance")):
            assert text in table, (text, table)
        page.click("#constats tr:has-text('%s') a >> nth=0" % ("Death before birth" if en else "Décès avant la naissance"))
        assert not page.is_visible("#constats") and page.is_visible("#card .constats-fiche")
        # Accès à une personne absente du disque : la fiche s'ouvre après un changement de centre explicite.
        page.click("#voir-constats")
        page.click("#constats tr:has-text('%s') a >> nth=1" % ("Possible duplicate" if en else "Doublon potentiel"))
        assert page.evaluate("N[CASE.get(1)].n") == "Jean Modele" and page.is_visible("#card .constats-fiche")
        page.close()
    target = folder / "masque"
    target.mkdir()
    kit(target, fichier_temoin())
    (target / "reglages.json").write_text(json.dumps({"centre": "@I1@", "afficher_vivants": False}), encoding="utf-8")
    page = open_page(browser, generate(target, False), errors)
    assert page.inner_text("#voir-constats") == "Cohérence : 1"
    page.click("#voir-constats")
    assert "TEMOIN" not in page.content() and "ni comptés" in page.inner_text("#constats")
    page.close()
    assert not errors, errors
    # Atelier : justifier depuis le tableau, puis retrouver le constat et son motif après rechargement.
    import arbre, atelier, carnet, disque
    target = folder / "atelier"
    target.mkdir()
    kit(target, contenu)
    (target / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
    ancien, disque.ICI = disque.ICI, target
    serveur, service = atelier.demarrer()
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    try:
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(10000)
        page.goto(f"http://127.0.0.1:{serveur.server_address[1]}/ouvrir?jeton={service.jeton_ouverture}")
        page.click("#voir-constats")
        page.click("#constats tr:has-text('Décès avant la naissance') [data-justifier]")
        page.fill("#a-dialogue [data-motif]", "Registre postérieur fictif")
        page.click("#a-dialogue [data-voir]")
        with page.expect_navigation():
            page.click("#a-dialogue [data-ok]")
        assert page.inner_text("#voir-constats") == "Cohérence : 2"
        page.click("#voir-constats")
        table = page.inner_text("#constats")
        assert "Décès avant la naissance" in table and "Registre postérieur fictif" in table and "Justifié" in table, table
        page.close()
    finally:
        serveur.shutdown()
        serveur.server_close()
        disque.ICI = ancien
    assert not errors, errors
    print("cohérence OK")


PLACES_KIT = (
    ("I1", "Centre /Fictif/", {"naissance": ("1940", "Fictiville, Marne, Grand Est, France"), "deces": ("2010", ""), "pere": "I2", "mere": "I3"}),
    ("I2", "Parent /Fictif/", {"naissance": ("1910", "Zorberg, France"), "deces": ("2005", "Montfictif (localité précise à confirmer), France"), "pere": "I4", "mere": "I5"}),
    ("I3", "Parente /Fictive/", {"sexe": "F", "naissance": ("1912", "Ville, Aube, Grand Est, France"), "deces": ("1970", "Villefictive")}),
    ("I4", "Aieul /Fictif/", {"naissance": ("1880", "Grand Est, France"), "deces": ("1950", "Bourgfictif, Hainaut, Belgique")}),
    ("I5", "Aieule /Fictive/", {"sexe": "F", "naissance": ("1882", ", Marne, , France"), "deces": ("1960", "Namur, Belgique")}))


def choose(page, name, value):
    open_menu(page, name)
    page.locator(f'[data-m="{name}"] .opt[data-v="{value}"]').click()


def centre_pixel(page):
    """Sous le nom du centre : le haut de la case porte le repère de cohérence (#36)."""
    return page.evaluate("""()=>{const r=devicePixelRatio,d=x.getImageData((W/2+px)*r,(H/2+py+R[0]*z*.75)*r,1,1).data;return[d[0],d[1],d[2]]}""")


def recentre(page, query):
    page.fill("#q", query)
    page.locator("#res a").first.click()


def places_and_centre(browser, folder):
    """Aucun département deviné (issue 26) ; le centre compte et se surligne comme les autres positions."""
    kit(folder, gedcom(*PLACES_KIT))
    (folder / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
    errors = []
    for en in (False, True):
        output = generate(folder, en)
        page = open_page(browser, output, errors)
        for name, expected in (("bp", ["Aube", "Marne"]), ("dp", ["Hainaut"])):
            open_menu(page, name)
            options = page.locator(f'[data-m="{name}"] .opt').evaluate_all("e=>e.map(o=>o.dataset.v)")
            assert sorted(options) == expected, (name, options)
        page.evaluate("fiche(2)")
        assert "Montfictif (localité précise à confirmer), France" in page.inner_text("#card")
        plain = centre_pixel(page)
        choose(page, "bp", "Marne")
        assert count(page) == 2 and centre_pixel(page) != plain, (count(page), centre_pixel(page))
        page.select_option("#lang", "fr" if en else "en")
        assert count(page) == 2 and centre_pixel(page) != plain
        recentre(page, "S2")  # centre non retenu, un parent retenu
        assert count(page) == 1 and centre_pixel(page) == plain, (count(page), centre_pixel(page))
        recentre(page, "Parente")  # seul le centre
        open_menu(page, "bp")
        choose(page, "bp", "Aube")
        assert count(page) == 1 and centre_pixel(page) != plain, (count(page), centre_pixel(page))
        page.close()
        page = open_page(browser, output, errors)
        page.fill('#lieux [data-l="an"]', "2000")
        assert count(page) == 2 and centre_pixel(page) != plain, count(page)  # centre et parent
        page.close()
    # Centre vivant : retenu s'il est affiché, jamais s'il est masqué.
    living = list(PLACES_KIT)
    living[0] = ("I1", "Centre /Fictif/", {"naissance": ("1991", "Fictiville, Marne, Grand Est, France"), "pere": "I2", "mere": "I3"})
    folder = folder / "vivant"
    folder.mkdir()
    kit(folder, gedcom(*living))
    for shown in (True, False):
        (folder / "reglages.json").write_text(json.dumps({"centre": "@I1@", "afficher_vivants": shown}), encoding="utf-8")
        for en in (False, True):
            page = open_page(browser, generate(folder, en), errors)
            plain = centre_pixel(page)
            page.fill('#lieux [data-l="an"]', "2000")
            assert count(page) == (2 if shown else 1) and (centre_pixel(page) != plain) == shown, (shown, count(page))
            page.close()
    assert not errors, errors
    print("départements et centre OK")


def pdf_text(data):
    """Texte d'un PDF produit par la page (flux non compressés) : un élément par bloc affiché."""
    carte = {int(g, 16): bytes.fromhex(u).decode("utf-16-be") for g, u in re.findall(rb"<([0-9a-f]{4})> <([0-9a-f]{4,8})>", data)
             for g, u in [(g.decode(), u.decode())]}
    return ["".join(carte[int(h[i:i + 4], 16)] for i in range(0, len(h), 4))
            for h in (m.decode() for m in re.findall(rb"<([0-9a-f]+)> Tj", data))]


def svg_text(r):
    """Lettres tracées du SVG, relues grâce à la table du PDF jumeau (les espaces ne sont pas tracées)."""
    carte = {int(g, 16): chr(int(u, 16)) for g, u in re.findall(rb"<([0-9a-f]{4})> <([0-9a-f]{4})>", r["pdf"])}
    return "".join(carte.get(int(g), "?") for g in re.findall(r'xlink:href="#g(\d+)"', r["svg"]))


def export(page, **options):
    """Fichiers produits par le moteur d'export de la page."""
    r = page.evaluate("""o=>{const r=AncestorExport.produire(o);if(r.erreur)return{erreur:r.erreur};
        let s="";for(const c of r.pdf())s+=String.fromCharCode(c);
        return{pdf:btoa(s),svg:r.svg(),feuilles:r.feuilles(),alertes:r.infos.avertissements,minPt:r.infos.minPt}}""", options)
    if "pdf" in r:
        r["pdf"] = base64.b64decode(r["pdf"])
        # La table des références désigne bien chaque objet.
        debut = int(r["pdf"].rsplit(b"startxref\n", 1)[1].split()[0])
        positions = re.findall(rb"(\d{10}) 00000 n ", r["pdf"][debut:])
        assert all(r["pdf"][int(p):].startswith(b"%d 0 obj" % (k + 1)) for k, p in enumerate(positions))
    return r


def media_boxes(data):
    return [(round(float(w) * 25.4 / 72), round(float(h) * 25.4 / 72))
            for w, h in re.findall(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)]


def print_export(browser, folder):
    """Issue 6 : dimensions physiques, vectoriel, mosaïque, parité FR/EN et masquage des vivants."""
    errors, structures = [], []
    (folder / "arbre").mkdir()
    (folder / "prive").mkdir()
    kit(folder / "arbre")
    page = open_page(browser, generate(folder / "arbre", False, "François Exemple\n1\nn\n\n"), errors)
    for name, size in (("A4", (210, 297)), ("A3", (297, 420)), ("A2", (420, 594)), ("A1", (594, 841)), ("A0", (841, 1189))):
        for orientation in ("portrait", "paysage"):
            expected = size if orientation == "portrait" else size[::-1]
            r = export(page, format=name, orientation=orientation)
            assert media_boxes(r["pdf"]) == [expected], (name, orientation, media_boxes(r["pdf"]))
            assert f'width="{expected[0]}mm" height="{expected[1]}mm"' in r["svg"]
    r = export(page, format="perso", largeur=500, hauteur=700)
    assert media_boxes(r["pdf"]) == [(500, 700)]
    # Vectoriel et autonome.
    assert b"/Subtype /Image" not in r["pdf"] and b"/FontFile2" in r["pdf"]
    for interdit in ("<image", "<script", "<text", "@import", "href=\"http", "<metadata"):
        assert interdit not in r["svg"], interdit
    assert "François" in pdf_text(r["pdf"]) and "Exemple" in pdf_text(r["pdf"])
    # Mosaïque A2 sur A4 : 3 x 3 feuilles, dessin complet partagé, règle et repères sur chacune.
    r = export(page, format="A2", mosaique=True, recouvrement=10)
    assert media_boxes(r["pdf"]) == [(210, 297)] * 9 and len(r["feuilles"]) == 9
    text = pdf_text(r["pdf"])
    assert text.count("Règle témoin : 100 mm") == 9 and "Feuille L3 C3 · 9/9" in text
    assert 'width="420mm" height="594mm"' in r["svg"]
    assert export(page, mosaique=True, recouvrement=200)["erreur"]
    assert export(page, haut=200, bas=200)["erreur"]
    assert any("hors limites" in a for a in export(page, echelle="diametre", diametre=400)["alertes"])
    # La vue de travail n'est pas modifiée et la boîte de dialogue montre l'aperçu.
    before = page.evaluate("[z,px,py,gmax,sel]")
    page.click("#x-ouvrir")
    page.wait_for_selector("#x-apercu img")
    page.select_option('#x-reglages [name="theme"]', "nuit")
    with page.expect_download() as file:
        page.click("#x-pdf")
    assert file.value.suggested_filename == "ancestorscope-A4.pdf"
    page.click("#x-fermer")
    assert page.evaluate("[z,px,py,gmax,sel]") == before
    # Mêmes réglages en FR et en EN : même géométrie, seuls les textes changent.
    for lang in ("fr", "en"):
        page.select_option("#lang", lang)
        r = export(page, generations=4, legende=False)
        structures.append(re.findall(r'<path d="([^"]+)" fill', r["svg"]))
    assert structures[0] == structures[1]
    page.close()

    kit(folder / "prive", gedcom(
        ("I1", "Zelie /Secretcentre/", {"naissance": ("1991", ""), "pere": "I2", "mere": "I3"}),
        ("I2", "Yvon /Secretpere/", {"naissance": ("1962", "")}),
        ("I3", "Łucja /Ancienne/", {"sexe": "F", "naissance": ("1900", ""), "deces": ("1980", "")})))
    page = open_page(browser, generate(folder / "prive", False, "zelie\n1\nn\n\n"), errors)
    for lang, word in (("fr", "Vivant"), ("en", "Living")):
        page.select_option("#lang", lang)
        shown = "".join(pdf_text(export(page)["pdf"]))  # les noms courbes sont posés lettre à lettre
        assert "Secretpere" in shown and "1962" in shown and "Łucja Ancienne" in shown
        for options in ({}, {"mosaique": True, "format": "A3"}, {"vue": "cadree"}, {"noms": "masques"}):
            r = export(page, masquer=True, **options)
            hidden = "".join(pdf_text(r["pdf"]))
            assert word in hidden, hidden
            assert not any(secret in hidden for secret in ("Secret", "Zelie", "Yvon", "1962", "1991")), hidden
            assert b"Secret" not in r["pdf"] and "Secret" not in r["svg"]
        # Aucune métadonnée de document.
        assert b"/Info" not in r["pdf"]
    # « Noms » s'applique aussi au centre et au sous-titre, pour les vivants comme pour les défunts.
    page.evaluate("fiche(2)")
    for lang in ("fr", "en"):
        page.select_option("#lang", lang)
        for hide in (False, True):
            for view in ("complete", "selection"):
                text = "".join(pdf_text(export(page, noms="masques", vue=view, masquer=hide)["pdf"]))
                assert not any(n in text for n in ("Zelie", "Secret", "Yvon", "Łucja", "Ancienne")), (lang, hide, view, text)
                text = "".join(pdf_text(export(page, noms="abreges", vue=view, masquer=hide)["pdf"]))
                assert "Zelie" not in text and "Yvon" not in text, (lang, hide, view, text)
                assert ("Z. Secretcentre" in text) == (not hide), text
    assert "S2" in "".join(pdf_text(export(page, noms="masques", vue="selection")["pdf"]))
    # L'aperçu est le même SVG que celui du moteur.
    page.click("#x-ouvrir")
    page.select_option('#x-reglages [name="vue"]', "selection")
    page.select_option('#x-reglages [name="noms"]', "masques")
    page.wait_for_timeout(400)
    preview = page.evaluate("async()=>await(await fetch(document.querySelector('#x-apercu img').src)).text()")
    assert preview == export(page, noms="masques", vue="selection", generations=page.evaluate("gmax"))["svg"]
    page.close()
    grouped = implex_export(browser, folder, errors)
    assert not errors, errors
    print("impression et export OK" + ("" if grouped else " (page sans vue regroupée des implexes : non testée)"))


def implex_export(browser, folder, errors):
    """Quand la page propose la vue regroupée (issue 21), les fichiers la reprennent."""
    (folder / "implexe").mkdir()
    kit(folder / "implexe", gedcom(
        ("I1", "Racine /Fictive/", {"pere": "I2", "mere": "I3"}),
        ("I2", "Pere /Fictif/", {"pere": "I4"}),
        ("I3", "Mere /Fictive/", {"sexe": "F", "pere": "I6"}),
        ("I4", "Commun /Fictif/", {"deces": ("1900", "")}),
        ("I6", "Ygrec /Fictif/", {"pere": "I4"})))
    page = open_page(browser, generate(folder / "implexe", False, "racine\n1\nn\n\n"), errors)
    present = page.evaluate("typeof disposition==='function'")
    if present:
        for lang, label in (("fr", "IMPLEXE"), ("en", "COLLAPSE")):
            page.select_option("#lang", lang)
            before = page.evaluate("[gmax,JSON.stringify(disposition().cases.map(c=>c.sosas))]")
            grouped = "".join(pdf_text(export(page)["pdf"]))
            assert label in grouped and "S4·12" in grouped and grouped.count("Commun") == 1, grouped
            night = export(page, theme="nuit")["svg"]
            assert all(f'"{c}"' in night for c in ("#a9bdce", "#bbaad9", "#9d77d9", "#cbc4d9")), lang
            classic = "".join(pdf_text(export(page, implexes="classique")["pdf"]))
            assert label not in classic and classic.count("Commun") == 2, classic
            export(page, generations=3)
            assert page.evaluate("[gmax,JSON.stringify(disposition().cases.map(c=>c.sosas))]") == before
    page.close()
    return present




def attested_and_restricted_export(browser, folder):
    """Intégration #29 et #6 : attestation durable (travail puis GEDCOM), et restrictions hors d'un export masqué."""
    def cli(where, *args):
        r = subprocess.run([sys.executable, "-X", "utf8", "arbre.py", *args], cwd=where, text=True, encoding="utf-8", capture_output=True)
        assert r.returncode == 0, r.stdout + r.stderr

    errors = []
    home, reread = folder / "travail", folder / "relu"
    home.mkdir()
    reread.mkdir()
    kit(home, gedcom(("I1", "Enfant /Essai/", {"pere": "I2"}), ("I2", "Parent /Essai/", {"mere": "I3", "deces": ("1900", "")}),
                     ("I3", "Aieule /Essai/", {"sexe": "F", "deces": ("1880", "")})), "a.ged")
    (home / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
    source = (home / "a.ged").read_bytes()
    cli(home, "attester", "@I2@", "pere", "--acte", "Acte fictif 12", "--appliquer")
    cli(home, "exporter", "b.ged")
    assert (home / "a.ged").read_bytes() == source
    kit(reread, (home / "b.ged").read_text(encoding="utf-8"), "b.ged")
    (reread / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
    for where in (home, reread):
        page = open_page(browser, generate(where, False), errors)
        assert page.evaluate("atteste(4) && !atteste(6)"), where.name
        page.evaluate("fiche(2)")
        assert page.inner_text("#card").count("Père inconnu d’après l’acte : Acte fictif 12") == 1
        r = export(page, generations=3)
        text = "".join(pdf_text(r["pdf"]))
        assert "Inconnu" in text, text
        page.close()
    private = folder / "restreint"
    private.mkdir()
    contenu = gedcom(("I1", "Enfant /Essai/", {"pere": "I2", "mere": "I3"}),
                     ("I2", "Qzsecret /Reserve/", {"naissance": ("1801", ""), "deces": ("1870", "")}),
                     ("I3", "Mere /Publique/", {"sexe": "F", "naissance": ("1803", ""), "deces": ("1871", "")}))
    contenu = contenu.replace("0 @I2@ INDI\n", "0 @I2@ INDI\n1 RESN confidential\n")
    contenu = contenu.replace("2 DATE 1803\n", "2 DATE 1803\n2 RESN privacy\n")
    kit(private, contenu)
    (private / "reglages.json").write_text(json.dumps({"centre": "@I1@"}), encoding="utf-8")
    page = open_page(browser, generate(private, False), errors)
    shown = "".join(pdf_text(export(page)["pdf"]))
    assert all(v in shown for v in ("Qzsecret", "1801", "1803")), shown
    hidden = "".join(pdf_text(export(page, masquer=True)["pdf"]))
    assert not any(v in hidden for v in ("Qzsecret", "Reserve", "1801", "1803", "1870")), hidden
    # Seule la naissance est restreinte : le décès public reste écrit, comme sur le disque généré sans les vivants.
    assert "Publique" in hidden and "–1871" in hidden, hidden
    page.close()
    assert not errors, errors
    print("attestation durable et restrictions à l'export OK")


def masked_lineage_export(browser, folder):
    """Recette Mac de la PR 42 : « masquer » depuis une page privée donne, à l'octet près (texte, géométrie,
    repères), ce que donne le disque généré sans les vivants. Aperçu, PDF, SVG et impression."""
    def person(ident, name, sex, extra="", death="1900"):
        return f"0 @{ident}@ INDI\n1 NAME {name}\n1 SEX {sex}\n" + (f"1 DEAT\n2 DATE {death}\n" if death else "") + extra

    def family(ident, husband=None, wife=None, children=()):
        return f"0 @{ident}@ FAM\n" + (f"1 HUSB @{husband}@\n" if husband else "") + (f"1 WIFE @{wife}@\n" if wife else "") + "".join(
            f"1 CHIL @{c}@\n" for c in children)

    def tree(birth):
        # I1 : adoption protégée. I6 : adoption publique témoin. I2 et I5 ont les mêmes parents (implexe).
        links = ("1 FAMC @F1@\n2 PEDI birth\n" if birth else "") + "1 FAMC @F2@\n2 PEDI adopted\n2 RESN privacy\n"
        return "0 HEAD\n1 CHAR UTF-8\n" + "".join([
            person("I1", "Enfant /Essai/", "M", links, death=""),
            person("I2", "Pere /Temoin/", "M", "1 FAMC @F4@\n"), person("I5", "Mere /Temoin/", "F", "1 FAMC @F4@\n"),
            person("I3", "Qzadoptant /Secret/", "M", "1 FAMC @F3@\n", "1901"), person("I4", "Qzaieul /Secret/", "M", death="1870"),
            person("I6", "Commun /Public/", "M", "1 FAMC @F6@\n2 PEDI birth\n1 FAMC @F7@\n2 PEDI adopted\n"),
            person("I7", "Commune /Publique/", "F"), person("I8", "Naissance /Public/", "M"), person("I9", "Adoptant /Public/", "M"),
            family("F1", "I2", "I5", ["I1"] if birth else []), family("F2", "I3", "I5", ["I1"]), family("F3", "I4", None, ["I3"]),
            family("F4", "I6", "I7", ["I2", "I5"]), family("F6", "I8", None, ["I6"]), family("F7", "I9", None, ["I6"])]) + "0 TRLR\n"

    def files(page, **options):
        r = export(page, **options)
        return r["pdf"], r["svg"], r["feuilles"]

    def dialog(page):
        """Aperçu et impression, par la boîte de dialogue."""
        page.click("#x-ouvrir")
        page.check('#x-reglages [name="masquer"]')
        page.click("#x-imprimer")
        printed = page.inner_html("#impression")
        page.click("#x-ouvrir")
        page.check('#x-reglages [name="masquer"]')
        page.wait_for_timeout(400)
        shown = page.evaluate("Promise.all([...document.querySelectorAll('#x-apercu img')].map(i=>fetch(i.src).then(r=>r.text())))")
        page.click("#x-fermer")
        assert shown and printed
        return shown, printed

    state = "JSON.stringify([[...CASE],[...BASCULE],sel,gmax,[...window.ANCESTRE.CHEMIN],N,window.ANCESTRE.CENTRES])"
    errors = []
    for birth in (True, False):
        for en in (False, True):
            pages = []
            for shown in (True, False):
                d = folder / f"{birth}-{en}-{shown}"
                d.mkdir()
                kit(d, tree(birth))
                notes = d / "coffre" / "Disque généalogique"
                notes.mkdir(parents=True)
                (notes / "Priorités et statuts.md").write_text("| 2 | à vérifier | |\n| 3 | à vérifier | |\n", encoding="utf-8")
                (d / "reglages.json").write_text(json.dumps({"centre": "@I1@", "coffre_obsidian": str(d / "coffre"),
                                                            "afficher_vivants": shown}), encoding="utf-8")
                page = open_page(browser, generate(d, en), errors)
                page.evaluate("window.print=()=>{}")
                pages.append(page)
            private, masked = pages
            witness = private.evaluate("N.findIndex(n=>n.ad&&n.n.startsWith('Commun'))")
            # La vue (haricot ou Sosa) se choisit avant de basculer : l'adoption seule n'a pas d'implexe.
            for page in pages:
                page.evaluate("i=>basculer(i)", witness)
            # L'export privé explicite garde le comportement attendu : la branche adoptive affichée sort.
            if birth:
                private.evaluate("basculer(0)")
            clear = "".join(pdf_text(export(private)["pdf"]))
            assert "Qzadoptant" in clear and "Qzaieul" in clear, clear
            for view in ("regroupee", "classique"):
                if birth:
                    private.evaluate("basculer(0)")
                for page in pages:
                    page.evaluate("fiche(0)")
                    if page.locator("#bloc-vue").is_visible():
                        page.select_option("#vue", view)
                if birth:
                    private.evaluate("basculer(0)")
                before = private.evaluate(state)
                for options in (dict(theme="clair"), dict(theme="nuit", implexes="classique"), dict(mosaique=True, format="A1")):
                    got, expected = files(private, masquer=True, **options), files(masked, masquer=True, **options)
                    assert got == expected, (birth, en, view, options)
                    text = "".join(pdf_text(got[0]))
                    # Sans filiation de naissance, plus aucune branche : rien ne remplace l'adoption protégée.
                    assert ("Public" in text) is birth and "Qz" not in text and "Secret" not in text, text
                # Branche sélectionnée : protégée (abandonnée dans la sortie), puis publique.
                for position, same in ((2, False), (6, birth)):
                    private.evaluate("s=>fiche(s)", position)
                    masked.evaluate("s=>fiche(s)", position if same else 0)
                    chosen = private.evaluate(state)
                    assert files(private, masquer=True, vue="selection") == files(masked, masquer=True, vue="selection"), (birth, en, view, position)
                    assert private.evaluate(state) == chosen
                for page in pages:
                    page.evaluate("fiche(0)")
                assert dialog(private) == dialog(masked), (birth, en, view)
                assert private.evaluate(state) == before, "l'écran privé est rétabli"
            for page in pages:
                page.close()
    assert not errors, errors
    print("export masqué identique au disque généré sans les vivants")


def contrast(a, b):
    def light(color):
        c = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + .05) / (low + .05)


def night_palette(browser, folder):
    """Issue 31 : le thème nuit des fichiers reprend les teintes validées pour l'écran, le thème clair ne change pas."""
    errors = []
    kit(folder)
    page = open_page(browser, generate(folder, False, "François Exemple\n1\nn\n\n"), errors)

    def colors(r):
        drawn = set(re.findall(r'(?:fill|stroke)="(#[0-9a-f]{6})"', r["svg"]))
        ops = re.findall(rb"(?m)([\d.]+) ([\d.]+) ([\d.]+) (?:rg|RG)\b", r["pdf"])
        in_pdf = {"#" + "".join("%02x" % round(float(v) * 255) for v in op) for op in ops}
        assert in_pdf == drawn, in_pdf ^ drawn  # mêmes couleurs vectorielles dans les deux formats
        return drawn

    screen = (root / "gabarit.html").read_text(encoding="utf-8")
    for lang in ("fr", "en"):
        page.select_option("#lang", lang)
        night = colors(export(page, theme="nuit"))
        assert {"#a9bdce", "#b7cad7", "#5ec1d9", "#6fe3ff", "#02040c", "#0a2440"} <= night, night
        assert not {"#eafcff", "#4fb3d1"} & night, night
        light = colors(export(page, theme="clair"))
        assert {"#101820", "#4a5568", "#ffffff"} <= light and not {"#a9bdce", "#b7cad7", "#5ec1d9"} & light, light
        if "#b7cad7" in screen:  # écran adouci présent (issue 31) : les fichiers utilisent les mêmes teintes
            assert all(c in screen for c in ("#a9bdce", "#b7cad7", "#5ec1d9", "#9d77d9", "#cbc4d9", "#bbaad9"))
    for text, background in (("#a9bdce", "#02040c"), ("#a9bdce", "#0a2440"), ("#a9bdce", "#264e5d"),
                             ("#b7cad7", "#0a2440"), ("#bbaad9", "#3a2466"), ("#8fb4cc", "#0a2440")):
        assert contrast(text, background) >= 4.5, (text, background, contrast(text, background))
    page.close()
    assert not errors, errors
    print("palette nuit OK")


def export_leaks(browser, folder):
    """Issue 6 et 8 : rien de privé ne sort, à aucun emplacement, quels que soient les réglages.

    Deux contrôles complémentaires sur des arbres fictifs : un repère unique posé à chaque emplacement,
    qui ne doit apparaître nulle part ; puis deux arbres qui ne diffèrent que par les données des vivants,
    dont les fichiers masqués doivent être identiques à l'octet près (ni texte, ni couleur, ni géométrie).
    """
    def tree(variant):
        # Vivants : S1, S2, S5. Décédés : S3, S4. Tout ce qui est « vivant » change d'une variante à l'autre.
        a = variant == "A"
        live = {
            "n1": "Qzcentre /Qznomun/" if a else "Autreprenom Très Long /Différent/",
            "n2": "Qzpere /Qznomdeux/" if a else "Inconnu",
            "n5": "Qzaieule /Qznom?/" if a else "Ya /Bo/",
            "d1": "3 MAR 1991" if a else "1987", "d2": "1963" if a else "", "d5": "1938" if a else "1941",
            "p1": "Qzlieuun, Qzdepun, Grand Est, France" if a else "Ailleurs, Gers, Occitanie, France",
            "p2": "Qzlieudeux, Qzdepdeux, Grand Est, France" if a else "",
            "p5": "Qzlieucinq, Aube, Grand Est, France" if a else "Autre, Tarn, Occitanie, France"}
        extra = ["1 NICK Qzsurnom", "1 OCCU Qzmetier", "1 NOTE Qznote", "1 SOUR Qzsource", "1 TITL Qztitre",
                 "1 RESI", "2 PLAC Qzdomicile", "2 ADDR Qzadresse"]
        lines = ["0 HEAD", "1 CHAR UTF-8", "1 SOUR Qzlogiciel", "1 FILE Qzfichier.ged"]
        for ident, name, sex, events in (
                ("I1", live["n1"], "M", [("BIRT", live["d1"], live["p1"])]),
                ("I2", live["n2"], "M", [("BIRT", live["d2"], live["p2"])]),
                ("I3", "Claire /Publique/", "F", [("BIRT", "1940", "Qzvillenaissance, Marne, Grand Est, France"),
                                                  ("DEAT", "14 JUL 1999", "Qzvilledeces, Dordogne, France")]),
                ("I4", "Paul /Public/", "M", [("BIRT", "1900", ""), ("DEAT", "1970", "Qzautredeces")]),
                ("I5", live["n5"], "F", [("BIRT", live["d5"], live["p5"])])):
            lines += [f"0 @Qzid{ident}@ INDI", f"1 NAME {name}", f"1 SEX {sex}"] + extra
            for tag, date, place in events:
                lines += [f"1 {tag}", f"2 DATE {date}", f"2 PLAC {place}", "2 NOTE Qznoteevenement"]
            lines.append(f"1 FAMC @F{ident}@")
        for child, father, mother in (("I1", "I2", "I3"), ("I2", "I4", "I5")):
            lines += [f"0 @F{child}@ FAM", f"1 HUSB @Qzid{father}@", f"1 WIFE @Qzid{mother}@",
                      "1 MARR", "2 DATE 1 APR 1961", "2 PLAC Qzmariage"]
        return "\n".join(lines + ["0 TRLR"]) + "\n"

    errors, outputs = [], {}
    variants = [{}, {"noms": "abreges"}, {"noms": "masques"}, {"theme": "nuit"}, {"marques": False},
                {"legende": False}, {"vue": "cadree"}, {"vue": "selection"}, {"generations": 3},
                {"format": "A0", "orientation": "paysage"}, {"format": "perso", "largeur": 500, "hauteur": 700},
                {"mosaique": True, "format": "A3"}, {"echelle": "diametre", "diametre": 400}]
    filters = ['[data-f="pr"]', '[data-f="dk"]', '[data-f="vide"]', '[data-f="clos"]']
    for variant in "AB":
        home = folder / variant
        notes = home / "Qzcoffre" / "Disque généalogique"
        notes.mkdir(parents=True)
        kit(home, tree(variant), "Qzexport.ged")
        rows = "".join(f"| {n} | {s} | Qzmotif{n} |\n" for n, s in
                       ((2, "prioritaire"), (3, "à vérifier"), (4, "prioritaire"), (5, "à vérifier")))
        (notes / "Priorités et statuts.md").write_text(rows, encoding="utf-8")
        (notes / "Fiches.md").write_text("".join(
            f"## S{n}\n" + "".join(f"- {c}: Qzfiche{n}\n" for c in (
                "Objectif", "Preuves", "Question ouverte", "Prochaine action", "Vérifié le")) for n in (1, 2, 3, 4, 5)),
            encoding="utf-8")
        (home / "reglages.json").write_text(json.dumps(
            {"centre": "@QzidI1@", "coffre_obsidian": str(home / "Qzcoffre"), "afficher_vivants": True}), encoding="utf-8")
        page = open_page(browser, generate(home, False), errors)
        assert ("Qznomun" if variant == "A" else "Différent") in page.evaluate("JSON.stringify(N)")  # la vue privée, elle, montre les vivants
        found = []

        def capture(label, **options):
            r = export(page, masquer=True, **options)
            assert "erreur" not in r, (label, r)
            everything = [r["pdf"].decode("latin-1"), r["svg"], "".join(pdf_text(r["pdf"])), svg_text(r), *r["feuilles"]]
            for blob in everything:
                assert "qz" not in blob.lower(), (variant, label, blob[max(0, blob.lower().find("qz") - 60):][:120])
            found.append((label, r["pdf"], r["svg"], r["feuilles"]))

        for lang in ("fr", "en"):
            page.select_option("#lang", lang)
            page.evaluate("fiche(2)")
            for options in variants:
                capture((lang, str(options)), **options)
            # Chaque filtre seul, puis tous ensemble avec les années, les événements et le territoire.
            for f in filters:
                page.check(f)
                capture((lang, f))
                page.uncheck(f)
            open_menu(page, "bp")
            page.locator('[data-m="bp"] .opt[data-v="Marne"]').click()
            open_menu(page, "dp")
            page.locator('[data-m="dp"] .opt').first.click()
            for key, value in (("de", "1900"), ("a", "2000"), ("an", "1965")):
                page.fill(f'[data-l="{key}"]', value)
            event(page, "int.ww1")
            page.check("#territoire")
            page.check('[data-f="pr"]')
            capture((lang, "tous les filtres"))
            page.click("#vider")
        # Rien dans les métadonnées, le titre de la page (repris par l'impression) ni le nom des fichiers.
        for label, data, drawing, _ in found:
            assert not re.search(rb"/(Info|Metadata|Title|Author|Subject|Keywords|Annots|URI)\b", data.split(b"stream")[0]), label
            assert not re.search(r"<(title|desc|metadata|text|a|image|script)\b|<!--", drawing), label
        page.click("#x-ouvrir")
        page.check('#x-reglages [name="masquer"]')
        for button in ("#x-pdf", "#x-svg"):
            with page.expect_download() as file:
                page.click(button)
            assert file.value.suggested_filename in ("ancestorscope-A4.pdf", "ancestorscope-A4.svg")
        page.evaluate("window.print=()=>{}")
        page.click("#x-imprimer")
        printed = page.inner_html("#impression")
        assert printed.startswith("<svg") and "qz" not in (printed + page.title()).lower()
        outputs[variant] = found
        page.close()
    for (label, *first), (_, *second) in zip(outputs["A"], outputs["B"]):
        assert first == second, ("la sortie masquée dépend des données d'un vivant", label)
    assert not errors, errors
    print("aucune fuite dans l'export masqué", len(outputs["A"]), "réglages par arbre")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        print("Chromium", browser.version)
        results = []
        for en in (False, True):
            with tempfile.TemporaryDirectory() as d:
                results.append(check(browser, Path(d), en))
        assert results[0] == results[1], results
        print("parité FR/EN OK")
        no_leftover_french(browser)
        navigateur_carnet.verifier(browser)
        atelier_navigateur.verifier(browser)
        print("atelier FR/EN OK")
        navigateur_dossier.verifier(browser)
        for test in (history, edge_cases, unknown_parents, ribbons_avoid_void, repeated_ancestor, living_places, places_and_centre, lineages, findings, collapse, chart_search, print_export, night_palette, export_leaks, attested_and_restricted_export, masked_lineage_export, report):

            with tempfile.TemporaryDirectory() as d:
                test(browser, Path(d))
        for en in (False, True):
            with tempfile.TemporaryDirectory() as d:
                editing(browser, Path(d), en, Path(sys.argv[1]) / f"edition-{'en' if en else 'fr'}.png" if len(sys.argv) > 1 else None)
            with tempfile.TemporaryDirectory() as d:
                editing_with_notebook(browser, Path(d), en, Path(sys.argv[1]) / f"carnet-{'en' if en else 'fr'}.png" if len(sys.argv) > 1 else None)
        browser.close()
    # En dernier : les liens de la documentation visent aussi les captures produites ci-dessus.
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(root / "tests")], check=True, cwd=root)
