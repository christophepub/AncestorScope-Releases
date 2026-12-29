"""Sans navigateur : python3 -m unittest discover -s tests

Toutes les données sont fictives et créées dans des dossiers temporaires.
"""
import json, pathlib, re, shutil, subprocess, sys, tempfile, unittest

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "outils"))
import demos   # noqa: E402
import disque  # noqa: E402

REF = disque.LANGUES["fr"]
AUTRES = {c: l for c, l in disque.LANGUES.items() if c != "fr"}
KIT = ("disque.py", "carnet.py", "arbre.py", "preuves.py", "coherence.py", "coherence.js", "atelier.py", "atelier.html", "mesenquetes.js", "dossiernotes.js", "notes_obsidian.py", "compagnon.py", "gabarit.html", "edition.html", "i18n", "catalogues", "export")


def aplatir(objet, prefixe=""):
    if not isinstance(objet, dict):
        return {prefixe: objet}
    return {k: v for cle, val in objet.items() for k, v in aplatir(val, f"{prefixe}.{cle}" if prefixe else cle).items()}


def gedcom(*personnes):
    """personnes : (id, nom, {champs}) ; champs naissance/deces = (date, lieu), pere/mere = id."""
    lignes, familles = ["0 HEAD", "1 CHAR UTF-8"], []
    for ident, nom, champs in personnes:
        lignes += [f"0 @{ident}@ INDI", f"1 NAME {nom}", "1 SEX " + champs.get("sexe", "M")]
        for cle, tag in (("naissance", "BIRT"), ("deces", "DEAT")):
            if cle in champs:
                date, lieu = champs[cle]
                lignes += [f"1 {tag}", f"2 DATE {date}"] + ([f"2 PLAC {lieu}"] if lieu else [])
        if "pere" in champs or "mere" in champs:
            lignes.append(f"1 FAMC @F{ident}@")
            familles += [f"0 @F{ident}@ FAM"] + [f"1 {t} @{champs[c]}@" for c, t in (("pere", "HUSB"), ("mere", "WIFE")) if c in champs]
    return "\n".join(lignes + familles + ["0 TRLR"]) + "\n"


def kit(dossier, contenu=None, nom="exemple-fictif.ged"):
    for f in KIT:
        source = RACINE / f
        (shutil.copytree if source.is_dir() else shutil.copyfile)(source, dossier / f)
    if contenu is None:
        shutil.copyfile(RACINE / "exemple-fictif.ged", dossier / nom)
    else:
        (dossier / nom).write_text(contenu, encoding="utf-8")
    return dossier


def lancer(dossier, reponses="", *options):
    return subprocess.run([sys.executable, "-X", "utf8", "disque.py", "--sans-ouvrir", *options], cwd=dossier,
                          input=reponses, text=True, encoding="utf-8", capture_output=True, timeout=60)


def reglages(dossier, **valeurs):
    (dossier / "reglages.json").write_text(json.dumps(valeurs), encoding="utf-8")


def donnees(page, nom):
    """Relit une constante embarquée dans la page."""
    debut = re.search(rf"\b{nom}=", page).end()
    return json.JSONDecoder().raw_decode(page, debut)[0]


class Temporaire(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dossier = pathlib.Path(d.name)


class Traductions(unittest.TestCase):
    def test_memes_cles_dans_toutes_les_langues(self):
        reference = aplatir(REF)
        for code, langue in AUTRES.items():
            autre = aplatir(langue)
            self.assertEqual(set(reference), set(autre), code)
            for cle, valeur in reference.items():
                self.assertEqual(type(valeur), type(autre[cle]), f"{code}:{cle}")
                if isinstance(valeur, str):
                    self.assertTrue(autre[cle].strip(), f"{code}:{cle}")
                    if not cle.startswith("notes."):
                        self.assertEqual(sorted(re.findall(r"\{\w+\}", valeur)), sorted(re.findall(r"\{\w+\}", autre[cle])), f"{code}:{cle}")
            self.assertEqual(len(REF["ui"]["help_items"]), len(langue["ui"]["help_items"]), code)

    def test_toutes_les_cles_utilisees_existent(self):
        page = "".join((RACINE / f).read_text(encoding="utf-8") for f in ("gabarit.html", "edition.html"))
        cles = set(re.findall(r'\bt\("(\w+)"[,)]', page)) | set(re.findall(r'data-i18n(?:-ph|-aria)?="(\w+)"', page))
        cles |= set(re.findall(r'"((?:legend|filter)_\w+)"', page)) | set(re.findall(r'(?:champAn|coche)\([^)]*?"((?:born|all|in|include)_\w+)"', page))
        cles |= {"field_" + c for c in re.findall(r'"(objective|evidence|question|status|next_action|checked)"', page)}
        cles |= set(re.findall(r'dire\("(\w+)"', page)) | {"edit_saved", "edit_saved_stale"}
        cles |= {"edit_error_" + c for f in ("compagnon.py", "notes_obsidian.py") for c in re.findall(r'Refus\("(\w+)"', (RACINE / f).read_text(encoding="utf-8"))}
        ui = REF["ui"]
        manquantes = {k for k in cles if k not in ui and k + "_other" not in ui}
        self.assertFalse(manquantes)
        self.assertGreater(len(cles), 50)
        export = (RACINE / "export" / "export.js").read_text(encoding="utf-8")
        cles = set(re.findall(r'\bt\([^()]*?"(\w+)"[,):]', export)) | set(re.findall(r'"(x_\w+|legend_\w+)"', export)) | set(re.findall(r'data-i18n="(\w+)"', export))
        cles -= {"x_page", "x_pdf_"}
        self.assertFalse({k for k in cles if k not in ui and k + "_other" not in ui and not k.startswith("x-")})
        self.assertGreater(len(cles), 60)
        source = "".join((RACINE / f).read_text(encoding="utf-8") for f in ("disque.py", "compagnon.py"))
        self.assertFalse(set(re.findall(r'\btr\("(\w+)"', source)) - set(REF["cli"]))


class Catalogues(unittest.TestCase):
    histoire = disque.charger_historique()

    def test_chaque_evenement_est_documente(self):
        territoires = {t["id"] for t in self.histoire["territories"]}
        for ident, e in self.histoire["events"].items():
            self.assertEqual(ident, e["id"])
            self.assertLessEqual(e["from"], e["to"], ident)
            self.assertLessEqual({"fr", "en"}, set(e["labels"]), ident)
            self.assertTrue(e["source"].startswith("https://"), ident)
            portee = e["scope"]
            self.assertEqual(len(portee), 1, ident)
            self.assertFalse(set(portee.get("territories", [])) - territoires, ident)
            self.assertFalse(set(portee.get("states", [])) - set(self.histoire["states"]), ident)

    def test_territoires_dates(self):
        for t in self.histoire["territories"]:
            self.assertTrue(t["source"].startswith("https://"), t["id"])
            if "parent" in t:
                self.assertIn(t["parent"], {x["id"] for x in self.histoire["territories"]})
            for p in t["periods"]:
                self.assertTrue(p["to"] is None or p["from"] <= p["to"], t["id"])
                self.assertFalse(set(p["states"]) - set(self.histoire["states"]), t["id"])

    def test_rattachements_corriges(self):
        periodes = {t["id"]: [(p["from"], p["to"], p["states"]) for p in t["periods"]] for t in self.histoire["territories"]}
        for ident in ("england", "wales"):
            self.assertEqual(periodes[ident], [(1536, 1706, ["ENG"]), (1707, None, ["GB"])], ident)
        self.assertEqual(periodes["lorraine"], [(1766, 1871, ["FR"]), (1918, 1940, ["FR"]), (1944, None, ["FR"])])
        self.assertEqual(periodes["liege"][0], (1795, 1814, ["FR"]))

    def test_evenements_francais_de_la_1_1_conserves(self):
        france = next(c for c in self.histoire["catalogs"] if c["id"] == "fr")
        periodes = {(self.histoire["events"][i]["from"], self.histoire["events"][i]["to"]) for i in france["events"]}
        self.assertLessEqual({(1562, 1598), (1643, 1715), (1709, 1709), (1789, 1799), (1804, 1815),
                              (1848, 1848), (1870, 1871), (1914, 1918), (1939, 1945)}, periodes)

    def test_evenements_partages_definis_une_seule_fois(self):
        listes = {c["id"]: c["events"] for c in self.histoire["catalogs"]}
        for pays in ("fr", "gb", "be", "int"):
            self.assertIn("int.ww1", listes[pays])
        self.assertEqual(len([i for i in self.histoire["events"] if i.endswith("ww1")]), 1)


class Regles(unittest.TestCase):
    def test_parent_declare_inconnu(self):
        for nom in ("Inconnu", "inconnue", "Père inconnu", "Unknown", "Unknown father", "de père inconnu"):
            self.assertTrue(disque.declare_inconnu(nom), nom)
        for nom in ("", "?", "Jean Inconnu", "Inconnue Martin", "Marie Linconnu", "Unknownson", "Père Martin"):
            self.assertFalse(disque.declare_inconnu(nom), nom)

    def test_oui_dans_chaque_langue(self):
        self.assertTrue(disque.oui("o") and disque.oui("Oui") and disque.oui("y") and disque.oui("YES"))
        self.assertFalse(disque.oui("n") or disque.oui("no") or disque.oui(""))


class LigneDeCommande(Temporaire):
    def test_langue_demandee_au_premier_lancement(self):
        kit(self.dossier)
        r = lancer(self.dossier, "2\nFrançois Exemple\n1\nn\n\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Hide names and dates of living people? (y/N)", r.stdout)
        self.assertEqual(json.loads((self.dossier / "reglages.json").read_text(encoding="utf-8"))["langue"], "en")
        self.assertIn('<html lang="en">', (self.dossier / "disque.html").read_text(encoding="utf-8"))

    def test_vivants_affiches_sauf_masquage_demande(self):
        kit(self.dossier, gedcom(("I1", "Zelie /Fictive/", {"naissance": ("1991", "")})))
        fichier, page = self.dossier / "reglages.json", self.dossier / "disque.html"
        # Entrée ou non à la question : affichés ; oui : masqués.
        for reponse, affiches in (("", True), ("n", True), ("o", False), ("y", False)):
            fichier.unlink(missing_ok=True)
            r = lancer(self.dossier, f"1\nZelie\n1\n{reponse}\n\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIs(json.loads(fichier.read_text(encoding="utf-8"))["afficher_vivants"], affiches, reponse)
            self.assertEqual("Zelie" in page.read_text(encoding="utf-8"), affiches, reponse)
        # Sans préférence enregistrée : affichés. Un choix enregistré est conservé.
        for plus, affiches in (({}, True), ({"afficher_vivants": None}, True), ({"afficher_vivants": False}, False)):
            reglages(self.dossier, centre="@I1@", **plus)
            avant = fichier.read_bytes()
            self.assertEqual(lancer(self.dossier).returncode, 0)
            self.assertEqual("Zelie" in page.read_text(encoding="utf-8"), affiches, plus)
            self.assertEqual(avant, fichier.read_bytes())

    def test_lieu_de_naissance_des_vivants_suit_le_masquage(self):
        kit(self.dossier, gedcom(("I1", "Zelie /Fictive/", {"naissance": ("1991", "Montfictif, Marne, Grand Est, France")}),))
        for affiches in (True, False):
            reglages(self.dossier, centre="@I1@", afficher_vivants=affiches)
            self.assertEqual(lancer(self.dossier).returncode, 0)
            page = (self.dossier / "disque.html").read_text(encoding="utf-8")
            self.assertEqual("Montfictif" in page, affiches)

    def test_reglages_mal_formes_sans_trace_d_erreur(self):
        kit(self.dossier)
        fichier = self.dossier / "reglages.json"
        for contenu in ("[]", "3", "{"):
            fichier.write_text(contenu, encoding="utf-8")
            r = lancer(self.dossier)
            self.assertIn("reglages.json", r.stderr, contenu)
            self.assertNotIn("Traceback", r.stderr, contenu)
        for langue in ([], {}, 3, None):
            reglages(self.dossier, centre="@I1@", langue=langue)
            r = lancer(self.dossier)
            self.assertEqual(r.returncode, 0, (langue, r.stderr))
            self.assertIn("Terminé", r.stdout)

    def test_departement_jamais_devine(self):
        connus = disque.subdivisions()
        attendu = {
            "Fictiville, Marne, Grand Est, France": "Marne", "Reims, 51454, Marne, Grand Est, France": "Marne",
            "Fictiville, Marne (51), France": "Marne", ", Marne, , France": "Marne", "Marne, France": "Marne",
            "Zorberg, France": "", "Montfictif (localité précise à confirmer), France": "",
            "Montfictif (localité précise à confirmer), Marne, France": "Marne", "Fictiville, Marne ?, France": "",
            "Grand Est, France": "", "Villefictive": "", "Marne": "", ",,": "", "": "",
            "Bourgfictif, Hainaut, Belgique": "Hainaut", "Namur, Belgique": "", "Bourgfictif, Namur, Belgique": "Namur",
            "Villefictive, Luxembourg": "", "Paris, France": "", "Vienne, Isère, France": "Isère",
            "Poitiers, Vienne, France": "Vienne", "Bourgfictif, Co. Cork, Ireland": "Cork", "Townfictive, Kent, England": "Kent",
            # Le pays ou la région qui suit doit concorder avec la subdivision reconnue.
            "Kent, Washington, United States": "", "Fictiville, Vienne, Autriche": "", "Fictiville, Marne, Allemagne": "",
            "Townfictive, Kent, France": "", "Fictiville, Marne, Belgique": "", "Fictiville, Vienne, Luxembourg": "",
            "Fictiville, Marne, Lieu inconnu": "", "Fictiville, Marne, Champagne-Ardenne, FRANCE": "Marne",
            "Fictiville, Marne, Grand Est": "Marne", "Fictiville, Marne": "Marne", "Bourgfictif, Antrim, Northern Ireland": "Antrim",
            "Townfictive, Kent, South East, England, United Kingdom": "Kent", "Bourgfictif, Hainaut, Wallonie, Belgique": "Hainaut",
            # La région doit être l'une de celles de la subdivision, actuelle ou ancienne.
            "Village, Marne, Bretagne, France": "", "Village, Kent, Scotland, United Kingdom": "", "Village, Hainaut, Flandre, Belgique": "",
            "Village, Marne, Grand Est, France": "Marne", "Village, Marne, Champagne-Ardenne, France": "Marne",
            "Village, Marne, Champagne, Grand Est, France": "Marne", "Nantes, Loire-Atlantique, Bretagne, France": "Loire-Atlantique",
            "Village, Fife, Scotland": "Fife", "Village, Antrim, Ireland": "Antrim",
        }
        for lieu, zone in attendu.items():
            self.assertEqual(disque.departement(lieu, None, connus), zone, lieu)

    def test_niveaux_declares_par_le_gedcom(self):
        contenu = gedcom(
            ("I1", "Centre /Fictif/", {"naissance": ("1900", "Bourgfictif, Kreisfictif, Landfictif"), "deces": ("1970", "Nord, , Landfictif")}),
            ("I2", "Autre /Fictif/", {"naissance": ("1870", "Marne, Kreisfictif, Landfictif"), "deces": ("1930", "Lieu, Marne")}))
        contenu = contenu.replace("0 HEAD", "0 HEAD\n1 PLAC\n2 FORM Commune, Département, Pays", 1)
        contenu = contenu.replace("2 PLAC Marne, Kreisfictif, Landfictif", "2 PLAC Marne, Kreisfictif, Landfictif\n3 FORM Commune, Région, Pays")
        fichier = self.dossier / "f.ged"
        fichier.write_text(contenu, encoding="utf-8")
        a, b = disque.lire_gedcom(fichier).values()
        connus = disque.subdivisions()
        zone = lambda p, c: disque.departement(p.get(c + "PLAC"), p.get(c + "FORM"), connus)
        self.assertEqual(zone(a, "n"), "Kreisfictif")  # nom inconnu, mais déclaré département
        self.assertEqual(zone(a, "d"), "")             # niveau déclaré vide
        self.assertEqual(zone(b, "n"), "")             # le lieu déclare ses propres niveaux, sans département
        self.assertEqual(zone(b, "d"), "Marne")        # nombre de niveaux différent : seul un nom reconnu compte

    def test_niveau_declare_indetermine_ou_incertain(self):
        connus, forme = disque.subdivisions(), "City, County, Country"
        for valeur in ("Inconnu", "Unknown", "inconnue", "Non précisé", "Not known", "N/A", "-", "...", "Marne (à vérifier)",
                       "Marne (à confirmer)", "Kent (to be checked)", "Marne ?", "Marne ou Aube",
                       "Non déterminé", "Unknown county", "Comté inconnu", "Marne (douteux)", "Kent (doubtful)", "Undetermined", "Marne (supposée)"):
            self.assertEqual(disque.departement(f"Village, {valeur}, France", forme, connus), "", valeur)
        for valeur, attendu in (("Marne (51)", "Marne"), ("Ourthe", "Ourthe"), ("Orange", "Orange"), ("Nonant", "Nonant")):
            self.assertEqual(disque.departement(f"Village, {valeur}, France", forme, connus), attendu)

    def test_rattachements_coherents(self):
        for noms, regions, _ in disque.subdivisions()[0]:
            for region, membres in regions.items():
                self.assertLessEqual(membres, noms, region)
            sans_region = noms - set().union(*regions.values())
            self.assertLessEqual(sans_region, {"guadeloupe", "martinique", "guyane", "la reunion", "mayotte"})

    def test_reglages_aux_valeurs_mal_typees(self):
        kit(self.dossier)
        fichier = self.dossier / "reglages.json"
        for mauvais in ({"centres_recherche": {}}, {"centres_recherche": 3}, {"centres_recherche": [["@I2@"]]}, {"centres_recherche": "@I2@"},
                        {"centre": []}, {"centre": {}}, {"pays": 3}, {"pays": [1]}, {"coffre_obsidian": 3}):
            reglages(self.dossier, **{"centre": "@I1@", **mauvais})
            avant = fichier.read_bytes()
            r = lancer(self.dossier)
            self.assertIn("reglages.json", r.stderr, mauvais)
            self.assertNotIn("Traceback", r.stderr, mauvais)
            self.assertEqual(fichier.read_bytes(), avant, mauvais)
        for bon in ({}, {"centres_recherche": None}, {"centres_recherche": []}, {"centres_recherche": ["@I2@"]}, {"pays": None},
                    {"pays": []}, {"coffre_obsidian": None}):
            reglages(self.dossier, centre="@I1@", **bon)
            r = lancer(self.dossier)
            self.assertEqual(r.returncode, 0, (bon, r.stderr))
        reglages(self.dossier)
        r = lancer(self.dossier)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotEqual(r.returncode, 0)

    def test_reglages_1_1_sans_question(self):
        kit(self.dossier)
        reglages(self.dossier, centre="@I1@", afficher_vivants=True, coffre_obsidian="")
        avant = (self.dossier / "reglages.json").read_bytes()
        r = lancer(self.dossier)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Terminé", r.stdout)
        self.assertEqual(avant, (self.dossier / "reglages.json").read_bytes())
        r = lancer(self.dossier, "", "--lang=en")
        self.assertIn("Done: 206 ancestors", r.stdout)

    def test_messages_d_erreur(self):
        kit(self.dossier, "0 HEAD\n0 TRLR\n")
        for option, attendu in (("--fr", "Aucune personne trouvée"), ("--en", "No person found")):
            r = lancer(self.dossier, "", option)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(attendu, r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        r = lancer(self.dossier, "", "--lang", "xx")
        self.assertIn("xx", r.stderr)
        self.assertIn("fr, en", r.stderr)
        reglages(self.dossier, centre="@I1@", langue="en")
        (self.dossier / "exemple-fictif.ged").write_text(gedcom(("Z9", "Autre /Fictif/", {})), encoding="utf-8")
        self.assertIn("no longer in this GEDCOM", lancer(self.dossier).stderr)
        (self.dossier / "exemple-fictif.ged").unlink()
        self.assertIn("No .ged file", lancer(self.dossier).stderr)
        (self.dossier / "reglages.json").write_text("{", encoding="utf-8")
        r = lancer(self.dossier)
        self.assertIn("reglages.json", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class Confidentialite(Temporaire):
    ARBRE = gedcom(
        ("I1", "Zelie /Secretcentre/", {"naissance": ("4 APR 1991", "Ville-secrete, Eure, France"), "pere": "I2"}),
        ("I2", "Yvon /Secretpere/", {"naissance": ("1962", "Bourg-secret, Eure, France")}))

    def test_vivants_masques_dans_le_html_brut(self):
        kit(self.dossier, self.ARBRE)
        for langue in disque.LANGUES:
            reglages(self.dossier, centre="@I1@", langue=langue, afficher_vivants=False, centres_recherche=["@I2@"])
            self.assertEqual(lancer(self.dossier).returncode, 0)
            page = (self.dossier / "disque.html").read_text(encoding="utf-8")
            for secret in ("Zelie", "Secretcentre", "Yvon", "Secretpere", "1991", "4 APR", "secrete", "@I1@"):
                self.assertNotIn(secret, page, f"{langue} : {secret}")
            self.assertEqual([p["m"] for p in donnees(page, "N")], [1, 1])

    def test_notes_des_vivants_masques_absentes_du_html_brut(self):
        """Issue #8 : centre, parent et second centre vivants ; la grand-mère décédée sert de témoin."""
        kit(self.dossier, gedcom(
            ("I1", "Zelie /Secretcentre/", {"naissance": ("1991", ""), "pere": "I2"}),
            ("I2", "Yvon /Secretpere/", {"naissance": ("1962", ""), "mere": "I3"}),
            ("I3", "Ariane /Temoin/", {"sexe": "F", "naissance": ("1850", ""), "deces": ("1920", "")})))
        champs = ("objective", "evidence", "question", "next_action", "checked")
        for langue in disque.LANGUES:
            textes = disque.LANGUES[langue]["notes"]
            coffre = self.dossier / f"coffre-{langue}"
            coffre.mkdir()
            options = dict(centre="@I1@", langue=langue, centres_recherche=["@I2@"], coffre_obsidian=str(coffre))

            def generer(montrer):
                reglages(self.dossier, afficher_vivants=montrer, **options)
                r = lancer(self.dossier)
                self.assertEqual(r.returncode, 0, r.stderr)
                return (self.dossier / "disque.html").read_text(encoding="utf-8")

            generer(False)  # crée les notes des deux centres
            principal = coffre / textes["folder"]
            second = next(p for p in principal.iterdir() if p.is_dir())
            # (dossier, Sosa) : vivants = centre, son père, second centre ; témoin = Sosa 5.
            for k, (dossier, sosas) in enumerate(((principal, (1, 2, 5)), (second, (1,)))):
                (dossier / textes["status_file"]).write_text(
                    "".join(f"| {s} | {textes['statuses']['check'][0]} | MOTIF-{k}-{s} |\n" for s in sosas), encoding="utf-8")
                (dossier / textes["cards_file"]).write_text(
                    "".join(f"## S{s}\n" + "".join(f"- {textes['fields'][c][0]}: MARQUE-{k}-{s}-{c}\n" for c in champs)
                            for s in sosas), encoding="utf-8")
            masquee, affichee = generer(False), generer(True)
            for secret in ("Zelie", "Secretcentre", "Yvon", "Secretpere", "1991", "1962", "MOTIF-",
                           *(f"MARQUE-{p}-{c}" for p in ("0-1", "0-2", "1-1") for c in champs)):
                self.assertNotIn(secret, masquee, f"{langue} : {secret}")
            for marque in (f"MARQUE-{p}-{c}" for p in ("0-1", "0-2", "1-1", "0-5") for c in champs):
                self.assertIn(marque, affichee, f"{langue} : {marque}")
            for c in champs:
                self.assertIn(f"MARQUE-0-5-{c}", masquee, langue)
            # Les repères « à vérifier » des vivants restent, sans leurs champs.
            principal_page = next(t for t in donnees(masquee, "CENTRES").values() if "5" in t["statuts"])
            self.assertEqual(principal_page["statuts"]["1"], {"pr": 0, "dk": 1, "f": {}})


class Notes(Temporaire):
    def preparer(self, langue, coffre):
        kit(self.dossier)
        reglages(self.dossier, centre="@I1@", langue=langue, afficher_vivants=True, coffre_obsidian=str(coffre))
        r = lancer(self.dossier)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r, (self.dossier / "disque.html").read_text(encoding="utf-8")

    def test_nouveau_coffre_dans_la_langue_choisie(self):
        coffre = self.dossier / "coffre"
        coffre.mkdir()
        r, _ = self.preparer("en", coffre)
        self.assertIn("Notes are copied into the page", r.stdout)
        self.assertEqual(sorted(p.name for p in (coffre / "Genealogy wheel").iterdir()),
                         ["Priorities and statuses.md", "Research cards.md"])
        self.preparer_a_nouveau("fr", coffre)
        self.assertFalse((coffre / "Disque généalogique").exists())

    def preparer_a_nouveau(self, langue, coffre):
        reglages(self.dossier, centre="@I1@", langue=langue, coffre_obsidian=str(coffre))
        self.assertEqual(lancer(self.dossier).returncode, 0)

    def test_notes_1_1_lues_en_anglais_sans_reecriture(self):
        notes = self.dossier / "coffre" / "Disque généalogique"
        notes.mkdir(parents=True)
        statuts = "| Sosa | Statut | Motif |\n|---|---|---|\n| 2 | à vérifier | texte libre |\n| 4 | résolu | |\n"
        fiches = "Intro libre\n\n## S2\n- Objectif: Retrouver l'acte\n- Preuves: aucune\n- Vérifié le : 2027-01-15\n"
        (notes / "Priorités et statuts.md").write_text(statuts, encoding="utf-8-sig", newline="\r\n")
        (notes / "Fiches.md").write_text(fiches, encoding="utf-8")
        avant = {p.name: p.read_bytes() for p in notes.iterdir()}
        _, page = self.preparer("en", self.dossier / "coffre")
        self.assertEqual(avant, {p.name: p.read_bytes() for p in notes.iterdir()})
        self.assertFalse((self.dossier / "coffre" / "Genealogy wheel").exists())
        table = next(iter(donnees(page, "CENTRES").values()))["statuts"]
        self.assertEqual(table, {"2": {"pr": 0, "dk": 1, "f": {"objective": "Retrouver l'acte", "evidence": "aucune", "checked": "2027-01-15"}}})

    def test_libelles_anglais(self):
        notes = self.dossier / "coffre" / "Genealogy wheel"
        notes.mkdir(parents=True)
        (notes / "Priorities and statuses.md").write_text("| 2 | To check | |\n| 3 | dead end | |\n| 6 | to check | |\n| 5 | nonsense | |\n", encoding="utf-8")
        (notes / "Research cards.md").write_text("## S2\n- Objective: Find the deed\n- Next action: Write\n- Open question: Which one?\n", encoding="utf-8")
        r, page = self.preparer("fr", self.dossier / "coffre")
        self.assertIn("Statut non reconnu", r.stdout)
        table = next(iter(donnees(page, "CENTRES").values()))["statuts"]
        # S6 descend de S3, déclaré impasse : la branche est bloquée.
        self.assertEqual(set(table), {"2"})
        self.assertEqual(table["2"]["f"], {"objective": "Find the deed", "next_action": "Write", "question": "Which one?"})


class Signalement(Temporaire):
    MARQUEURS = ("Zelie", "Secretcentre", "Ville-secrete", "@I1@", "coffre-secret")

    def test_modele_en_ligne_de_commande_sans_donnee_ni_ecriture(self):
        kit(self.dossier, gedcom(("I1", "Zelie /Secretcentre/", {"naissance": ("1991", "Ville-secrete")})))
        reglages(self.dossier, centre="@I1@", langue="en", coffre_obsidian="coffre-secret")
        avant = sorted(p.name for p in self.dossier.iterdir())
        for langue, mode in (("fr", "Python, ligne de commande"), ("en", "Python command line")):
            for motif in disque.MOTIFS:
                r = lancer(self.dossier, "", f"--report={motif}", f"--lang={langue}")
                self.assertEqual(r.returncode, 0, r.stderr)
                ui = disque.LANGUES[langue]["ui"]
                for attendu in (ui["report_body_" + motif][0], disque.VERSION, mode):
                    self.assertIn(attendu, r.stdout)
                self.assertIn(ui["report_warning"], r.stderr)
                self.assertNotIn(ui["report_warning"], r.stdout)
                self.assertNotIn("{", r.stdout)
                self.assertFalse([m for m in self.MARQUEURS if m in r.stdout + r.stderr])
        # Langue enregistrée reprise, sans rien créer (ni disque.html, ni réglages).
        self.assertIn("Report a problem", lancer(self.dossier, "", "--signaler=problem").stdout)
        self.assertEqual(avant, sorted(p.name for p in self.dossier.iterdir() if p.name != "__pycache__"))

    def test_langue_enregistree_invalide(self):
        kit(self.dossier)
        (self.dossier / "exemple-fictif.ged").unlink()
        fichier = self.dossier / "reglages.json"
        for contenu in ('{"langue":[]}', '{"langue":{}}', '{"langue":3}', '[]', '{'):
            fichier.write_text(contenu, encoding="utf-8")
            for option, attendu in (("--help", "Usage :"), ("--report=question", "Poser une question")):
                r = lancer(self.dossier, "", option)
                self.assertEqual(r.returncode, 0, f"{contenu} {option} : {r.stderr}")
                self.assertIn(attendu, r.stdout)
            self.assertEqual(fichier.read_text(encoding="utf-8"), contenu)

    def test_aide_sans_gedcom_ni_reglages(self):
        kit(self.dossier)
        (self.dossier / "exemple-fictif.ged").unlink()
        for options, attendu in ((("--help",), "--report=problem"), (("--report", "--en"), "Usage:"), (("--report=inconnu",), "Usage :")):
            r = lancer(self.dossier, "", *options)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(attendu, r.stdout)
        self.assertFalse((self.dossier / "reglages.json").exists())

    def test_listes_paralleles_et_modeles_github(self):
        for cle, valeur in REF["ui"].items():
            if cle.startswith("report_body_"):
                for code, langue in AUTRES.items():
                    self.assertEqual([bool(v) for v in valeur], [bool(v) for v in langue["ui"][cle]], f"{code}:{cle}")
        for nom in ("bug", "feature", "question"):
            texte = (RACINE / ".github" / "ISSUE_TEMPLATE" / f"{nom}.md").read_text(encoding="utf-8")
            self.assertTrue(texte.startswith("---\nname: "), nom)
            self.assertIn("needs-triage", texte)


class Demos(unittest.TestCase):
    def test_demos_a_jour(self):
        langue = disque.LANGUE
        self.addCleanup(setattr, disque, "LANGUE", langue)
        for code, page in demos.pages():
            fichier = RACINE / "demo" / f"demo-{code}.html"
            self.assertEqual(fichier.read_text(encoding="utf-8"), page, "Relancer : python3 outils/demos.py")
            self.assertIn(f'<html lang="{code}">', page)


class ThemeNuit(unittest.TestCase):
    def test_blancs_adoucis(self):
        """#31 : textes et sélection, centre, cœur des traits ; halo inchangé."""
        page = (RACINE / "gabarit.html").read_text(encoding="utf-8")
        for attendu in ('body{background:#02040c;color:#a9bdce', 'choisi?"#a9bdce"', 'x.fillStyle="#b7cad7"'):
            self.assertIn(attendu, page)
        for attendu in ('TRAIT="#5ec1d9",TRAIT_V="#9d77d9"', 'trait(coul,2.6,.12)', 'trait(CYAN,5,.2);trait(TRAIT,1.5,1)'):
            self.assertIn(attendu, page)
        for ancien in ('#eafcff', 'fillStyle="#fff"', '#efe6ff', '#dcc8ff'):
            self.assertNotIn(ancien, page)


class Documentation(unittest.TestCase):
    def test_pages_francaises_et_anglaises_paralleles(self):
        for page in ("README", "GUIDE", "docs/I18N", "docs/RELEASE", "docs/ARCHITECTURE"):
            fr, en = ((RACINE / f"{page}{s}.md").read_text(encoding="utf-8") for s in ("", ".en"))
            niveaux = lambda t: re.findall(r"^(#+) ", re.sub(r"```.*?```", "", t, flags=re.S), re.M)
            self.assertEqual(niveaux(fr), niveaux(en), page)
            for texte in (fr, en):
                for lien in re.findall(r"\]\((?!https?:|#)([^)#]+)", texte):
                    self.assertTrue((RACINE / page).parent.joinpath(lien).exists(), f"{page} : {lien}")

    def test_fichiers_suivis_autorises_par_gitignore(self):
        attendus = [p.relative_to(RACINE).as_posix() for d in ("i18n", "catalogues", "demo", "outils", "tests", "docs")
                    for p in (RACINE / d).iterdir() if p.is_file()]
        r = subprocess.run(["git", "check-ignore", "--no-index", *attendus], cwd=RACINE, capture_output=True, text=True)
        if r.returncode == 128:
            self.skipTest("hors dépôt Git")
        self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
