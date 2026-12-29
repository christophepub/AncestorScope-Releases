"""Carnet d'enquêtes (issue #5). Données fictives, dossiers temporaires, sans navigateur."""
import copy, json, pathlib, re, shutil, subprocess, sys, unittest

from test_unit import RACINE, REF, AUTRES, Temporaire, donnees, gedcom, kit, lancer, reglages
import carnet, disque

# Deux homonymes identiques (I4 et I5) et un ancêtre commun aux deux centres (I2 -> I4).
ARBRE = [
    ("I1", "Alice /Test/", {"sexe": "F", "naissance": ("1950", ""), "deces": ("2000", ""), "pere": "I2", "mere": "I3"}),
    ("I2", "Bruno /Test/", {"naissance": ("1920", "Reims"), "deces": ("1990", ""), "pere": "I4"}),
    ("I3", "Chloé /Essai/", {"sexe": "F", "naissance": ("1922", ""), "deces": ("1995", ""), "pere": "I5"}),
    ("I4", "Jean /Modèle/", {"naissance": ("1890", "Lyon"), "deces": ("1950", "")}),
    ("I5", "Jean /Modèle/", {"naissance": ("1890", "Lyon"), "deces": ("1960", "")}),
]
FICHES = ("## S4\n- Objectif: Trouver « ses » parents, été 1890\n- Preuves: [acte](https://example.org/a?x=1&y=2) <b>\n"
          "- Question ouverte: Œuvre ou Oeuvre ?\n- Prochaine action: Archives\n- Vérifié le: 2027-01-15\n")
STATUTS = "| Sosa | Statut | Motif |\n|---|---|---|\n| 4 | prioritaire | Parents à trouver |\n| 4 | à vérifier | Deux | actes |\n| 6 | impasse | |\n| 99 | attente | hors disque |\n"


def commande(dossier, *arguments, code=0):
    r = subprocess.run([sys.executable, "-X", "utf8", "carnet.py", *arguments], cwd=dossier, text=True,
                       encoding="utf-8", capture_output=True, timeout=60)
    if (r.returncode != 0) != (code != 0):
        raise AssertionError(f"{arguments}: {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r.stdout + r.stderr


def page(dossier):
    sortie = lancer(dossier)
    assert sortie.returncode == 0, sortie.stderr
    return (dossier / "disque.html").read_text(encoding="utf-8")


def coffre(dossier, fiches=FICHES, statuts=STATUTS, sous=None):
    d = dossier / "coffre" / "Disque généalogique"
    d = d / sous if sous else d
    d.mkdir(parents=True, exist_ok=True)
    (d / "Fiches.md").write_text(fiches, encoding="utf-8")
    (d / "Priorités et statuts.md").write_text(statuts, encoding="utf-8")
    return dossier / "coffre"


def octets_des_notes(dossier):
    return {str(f.relative_to(dossier)): f.read_bytes() for f in (dossier / "coffre").rglob("*") if f.is_file()}


class Carnet(Temporaire):
    def poste(self, nom="a", arbre=ARBRE, **plus):
        d = self.dossier / nom
        d.mkdir()
        kit(d, gedcom(*arbre))
        v = coffre(d)
        reglages(d, **{"centre": "@I1@", "langue": "fr", "afficher_vivants": True, "coffre_obsidian": str(v), **plus})
        return d

    def vierge(self, nom, arbre=ARBRE):
        d = self.dossier / nom
        d.mkdir()
        return kit(d, gedcom(*arbre))

    def test_aller_retour_dans_un_profil_vierge(self):
        a = self.poste(centres_recherche=["@I2@"])
        coffre(a, "## S2\n- Objectif: Vu depuis le père\n", "| 2 | à vérifier | |\n", disque.sous_dossier(disque.lire_gedcom(a / "exemple-fictif.ged"), "@I2@", "@I1@"))
        avant = page(a)
        notes = octets_des_notes(a)
        sortie = commande(a, "exporter", "mes.ancestorscope.json")
        self.assertIn("S99", sortie)  # note hors du disque : signalée, pas perdue en silence
        self.assertEqual(octets_des_notes(a), notes)
        c = carnet.lire(a / "mes.ancestorscope.json")
        e = next(e for e in c["investigations"] if e["path"] == "00")
        self.assertEqual(e["statuses"], ["priority", "check"])
        self.assertEqual(e["reasons"], ["Parents à trouver", "Deux | actes"])
        self.assertEqual(e["fields"]["evidence"], "[acte](https://example.org/a?x=1&y=2) <b>")

        b = self.vierge("b")
        shutil.copyfile(a / "mes.ancestorscope.json", b / "copie renommée.json")
        apercu = commande(b, "importer", "copie renommée.json", "--dans", "carnet.json")
        self.assertIn("Aperçu seulement", apercu)
        self.assertFalse((b / "carnet.json").exists())
        commande(b, "importer", "copie renommée.json", "--dans", "carnet.json", "--appliquer")
        self.assertEqual((b / "carnet.json").read_bytes(), (a / "mes.ancestorscope.json").read_bytes())
        commande(b, "activer", "carnet.json")
        apres = page(b)
        for nom in ("CENTRES", "N"):
            self.assertEqual(donnees(apres, nom), donnees(avant, nom))
        # Réimporter ne crée aucun doublon et n'écrit rien.
        brut = (b / "carnet.json").read_bytes()
        sortie = commande(b, "importer", "copie renommée.json", "--appliquer")
        self.assertIn("Ajouts : 0. Doublons : 3. Conflits : 0.", sortie)
        self.assertEqual((b / "carnet.json").read_bytes(), brut)

    def exporte(self, **plus):
        a = self.poste(**plus)
        commande(a, "exporter", "mes.json")
        reglages(a, centre="@I1@", langue="fr", afficher_vivants=True, coffre_obsidian=str(a / "coffre"))
        return a, carnet.lire(a / "mes.json")

    def reexport(self, c, arbre):
        personnes = disque.lire_gedcom(self.vierge("r%d" % len(list(self.dossier.iterdir())), arbre) / "exemple-fictif.ged")
        a = carnet.choisir_arbre(c, personnes, c["trees"][0]["id"])
        return carnet.rattacher(c, a, personnes)

    def test_reexport_renumerote_et_homonymes(self):
        _, c = self.exporte()
        nouveau = {"I1": "I11", "I2": "I12", "I3": "I13", "I4": "I15", "I5": "I14"}  # I4 et I5 échangés
        arbre = [(nouveau[i], n, {k: nouveau.get(v, v) if k in ("pere", "mere") else v for k, v in ch.items()}) for i, n, ch in ARBRE]
        placees, attente = self.reexport(c, arbre)
        # Deux homonymes aux mêmes repères : les deux sont à confirmer, aucun n'est attribué d'office.
        self.assertEqual(sorted((e["path"], r) for e, r in attente), [("00", "person"), ("10", "person")])
        self.assertEqual(placees, [])
        # La référence GEDCOM seule ne suffit pas non plus quand elle désigne désormais quelqu'un d'autre.
        arbre = [("I1", "Alice /Test/", {"sexe": "F", "pere": "I4"}), ("I4", "Paul /Autre/", {})]
        self.assertEqual(self.reexport(c, arbre)[0], [])

    def test_identifiant_persistant_apres_changement_de_nom(self):
        d = self.vierge("u")
        texte = gedcom(*ARBRE).replace("0 @I4@ INDI\n", "0 @I4@ INDI\n1 _UID abc\n")
        (d / "exemple-fictif.ged").write_text(texte, encoding="utf-8")
        reglages(d, centre="@I1@", langue="fr", coffre_obsidian=str(coffre(d)))
        commande(d, "exporter", "mes.json")
        (d / "exemple-fictif.ged").write_text(texte.replace("@I4@", "@I40@").replace("1 NAME Jean /Modèle/", "1 NAME Jehan /Modele/", 1), encoding="utf-8")
        personnes = disque.lire_gedcom(d / "exemple-fictif.ged")
        c = carnet.lire(d / "mes.json")
        placees, _ = carnet.rattacher(c, c["trees"][0], personnes)
        self.assertIn("00", [e["path"] for e, _, _ in placees])

    def test_confirmation_personne_puis_filiation(self):
        a, c = self.exporte()
        # Réexport : les homonymes sont renumérotés et Bruno change de père.
        arbre = copy.deepcopy(ARBRE)
        arbre.append(("I6", "Marc /Autre/", {"naissance": ("1891", ""), "deces": ("1951", "")}))
        (a / "exemple-fictif.ged").write_text(gedcom(*arbre), encoding="utf-8")
        brut = (a / "mes.json").read_bytes()
        e = next(e for e in c["investigations"] if e["path"] == "00")
        sortie = commande(a, "importer", "--notes", "--dans", "mes.json", "--appliquer", code=1)
        self.assertIn("rattacher", sortie)
        self.assertEqual((a / "mes.json").read_bytes(), brut)
        commande(a, "rattacher", "--dans", "mes.json", "--personne", e["person"] + "=@I4@", "--appliquer")
        d = carnet.lire(a / "mes.json")
        self.assertEqual(d["revision"], 2)
        self.assertEqual((a / "mes.revision-1.json").read_bytes(), brut)
        personnes = disque.lire_gedcom(a / "exemple-fictif.ged")
        self.assertIn("00", [e["path"] for e, _, _ in carnet.rattacher(d, d["trees"][0], personnes)[0]])
        # Jean devient le grand-père paternel par la mère de Bruno : chemin à confirmer, rien de perdu.
        arbre[1] = ("I2", "Bruno /Test/", {"naissance": ("1920", "Reims"), "deces": ("1990", ""), "mere": "I7"})
        arbre.append(("I7", "Nina /Autre/", {"sexe": "F", "pere": "I4", "deces": ("1960", "")}))
        (a / "exemple-fictif.ged").write_text(gedcom(*arbre), encoding="utf-8")
        commande(a, "rattacher", "--dans", "mes.json", "--personne", e["person"] + "=@I4@", "--appliquer")
        sortie = commande(a, "verifier", "mes.json")
        self.assertIn(e["id"] + "=010", sortie)
        commande(a, "rattacher", "--dans", "mes.json", "--chemin", e["id"] + "=010", "--appliquer")
        d = carnet.lire(a / "mes.json")
        self.assertEqual(len(d["investigations"]), len(c["investigations"]))
        self.assertEqual(next(x for x in d["investigations"] if x["id"] == e["id"])["fields"], e["fields"])

    def test_conflit_apercu_resolution_et_restauration(self):
        a, c = self.exporte()
        (a / "coffre" / "Disque généalogique" / "Fiches.md").write_text(FICHES.replace("Archives", "Mairie"), encoding="utf-8")
        brut = (a / "mes.json").read_bytes()
        sortie = commande(a, "importer", "--notes", "--dans", "mes.json")
        self.assertIn('next_action : actuel "Archives" / source "Mairie"', sortie)
        self.assertIn("Ajouts : 0. Doublons : 1. Conflits : 1.", sortie)
        commande(a, "importer", "--notes", "--dans", "mes.json", "--appliquer", code=1)
        self.assertEqual((a / "mes.json").read_bytes(), brut)
        commande(a, "importer", "--notes", "--dans", "mes.json", "--appliquer", "--conflits", "remplacer")
        d = carnet.lire(a / "mes.json")
        self.assertEqual((d["revision"], d["notebook_id"]), (2, c["notebook_id"]))
        self.assertEqual({e["id"] for e in d["investigations"]}, {e["id"] for e in c["investigations"]})
        sortie = commande(a, "restaurer", "mes.revision-1.json", "--dans", "mes.json")
        self.assertIn("Aperçu seulement", sortie)
        self.assertEqual(carnet.lire(a / "mes.json"), d)
        commande(a, "restaurer", "mes.revision-1.json", "--dans", "mes.json", "--appliquer")
        r = carnet.lire(a / "mes.json")
        self.assertEqual(r["revision"], 3)
        self.assertEqual(r["investigations"], c["investigations"])
        self.assertEqual(carnet.lire(a / "mes.revision-2.json"), d)

    def test_note_enregistree_puis_carnet_mis_a_jour(self):
        """Carnet actif : une note modifiée n'apparaît qu'après un import explicite, conflit compris."""
        a, _ = self.exporte()
        commande(a, "activer", "mes.json")
        avant = page(a)
        coffre(a, FICHES.replace("Archives", "Mairie"))
        sortie = lancer(a)
        self.assertIn("les notes Obsidian ne sont pas relues", sortie.stdout)
        self.assertEqual(donnees((a / "disque.html").read_text(encoding="utf-8"), "CENTRES"), donnees(avant, "CENTRES"))
        brut = (a / "mes.json").read_bytes()
        for options in ((), ("--conflits", "remplacer")):  # aperçu, donc annulable
            sortie = commande(a, "importer", "--notes", *options)
            self.assertNotIn("Carnet enregistré", sortie)
            self.assertEqual((a / "mes.json").read_bytes(), brut)
        commande(a, "importer", "--notes", "--appliquer", code=1)  # conflit : rien n'est synchronisé d'office
        self.assertNotIn("Mairie", page(a))
        commande(a, "importer", "--notes", "--appliquer", "--conflits", "garder")
        self.assertNotIn("Mairie", page(a))
        sortie = commande(a, "importer", "--notes", "--appliquer", "--conflits", "remplacer")
        self.assertIn("Carnet enregistré", sortie)
        self.assertEqual(carnet.lire(a / "mes.json")["revision"], 2)
        self.assertEqual((a / "mes.revision-1.json").read_bytes(), brut)
        self.assertIn("Mairie", page(a))
        # Carnet illisible : avertissement et GEDCOM seul, jamais un retour silencieux aux notes.
        (a / "mes.json").write_text("{", encoding="utf-8")
        sortie = lancer(a)
        self.assertIn("illisible", sortie.stdout)
        seul = (a / "disque.html").read_text(encoding="utf-8")
        for texte in ("Mairie", "Archives", "Trouver « ses » parents"):
            self.assertNotIn(texte, seul)

    def test_fichiers_refuses_sans_rien_toucher(self):
        a, c = self.exporte()
        brut = (a / "mes.json").read_bytes()
        def variante(f):
            d = copy.deepcopy(c)
            f(d)
            return json.dumps(d).encode()
        mauvais = {
            "tronqué": brut[:len(brut) // 2],
            "version": variante(lambda d: d.update(schema_version=2)),
            "champ inconnu": variante(lambda d: d.update(futur=1)),
            "statut": variante(lambda d: d["investigations"][0].update(statuses=["prioritaire"])),
            "relation": variante(lambda d: d["investigations"][0].update(person="absent")),
            "clé double": brut.replace(b'"revision": 1', b'"revision": 1, "revision": 2'),
            "demi-caractère": brut.replace(b'"Archives"', b'"\\ud800"'),
            "types": variante(lambda d: d["investigations"][0].update(tree=[])),
        }
        for nom, contenu in mauvais.items():
            with self.subTest(nom):
                (a / "mauvais.json").write_bytes(contenu)
                sortie = commande(a, "importer", "mauvais.json", "--dans", "mes.json", "--appliquer", code=1)
                self.assertNotIn("Traceback", sortie)
                self.assertEqual((a / "mes.json").read_bytes(), brut)
        sortie = commande(a, "exporter", "mes.json", code=1)
        self.assertIn("existe déjà", sortie)
        self.assertEqual(list(a.glob("*.revision-*")), [])

    def test_ecriture_concurrente_et_echec(self):
        a, _ = self.exporte()
        f = a / "mes.json"
        ancien = f.read_bytes()
        f.write_bytes(ancien + b" ")
        with self.assertRaises(carnet.Refus) as e:
            carnet.remplacer(f, ancien, ancien)
        self.assertEqual(e.exception.cle, "nb_changed")
        self.assertEqual(f.read_bytes(), ancien + b" ")
        original = carnet.os.replace
        self.addCleanup(setattr, carnet.os, "replace", original)
        def panne(*_):
            raise OSError("disque plein")
        carnet.os.replace = panne
        with self.assertRaises(carnet.Refus):
            carnet.remplacer(f, ancien + b" ", ancien)
        self.assertEqual(f.read_bytes(), ancien + b" ")
        self.assertEqual(list(a.glob(".carnet-*")), [])

    def test_gedcom_seul_et_carnet_invalide(self):
        a = self.vierge("seul")
        reglages(a, centre="@I1@", langue="fr")
        self.assertEqual(donnees(page(a), "CENTRES").popitem()[1]["statuts"], {})
        (a / "casse.json").write_text("{", encoding="utf-8")
        reglages(a, centre="@I1@", langue="fr", carnet="casse.json")
        sortie = lancer(a)
        self.assertEqual(sortie.returncode, 0, sortie.stderr)
        self.assertIn("illisible", sortie.stdout)

    def test_vivant_masque_sans_note_dans_la_page(self):
        """Carnet actif, deux centres vivants, FR et EN ; l'ancêtre décédé (Sosa 4) sert de témoin."""
        arbre = [("I1", "Zelie /Secretcentre/", {"naissance": ("2000", ""), "pere": "I2"}),
                 ("I2", "Yvon /Secretpere/", {"naissance": ("1970", ""), "pere": "I3"}),
                 ("I3", "Paul /Secretaieul/", {"naissance": ("1945", ""), "pere": "I4"}),
                 ("I4", "Jean /Temoin/", {"naissance": ("1850", ""), "deces": ("1920", "")})]
        d = self.vierge("v", arbre)
        sous = disque.sous_dossier(disque.lire_gedcom(d / "exemple-fictif.ged"), "@I2@", "@I1@")
        fiche = lambda k, s: f"## S{s}\n- Objectif: MARQUE-{k}-{s}\n"
        ligne = lambda k, s: f"| {s} | à vérifier | MOTIF-{k}-{s} |\n"
        coffre(d, "".join(fiche(0, s) for s in (1, 2, 4, 8)), "".join(ligne(0, s) for s in (1, 2, 4, 8)))
        v = coffre(d, fiche(1, 1), ligne(1, 1), sous)
        reglages(d, centre="@I1@", langue="fr", centres_recherche=["@I2@"], coffre_obsidian=str(v))
        commande(d, "exporter", "mes.json")
        for langue in disque.LANGUES:
            reglages(d, centre="@I1@", langue=langue, centres_recherche=["@I2@"], afficher_vivants=False,
                     coffre_obsidian=str(v), carnet="mes.json")
            html = page(d)
            for secret in ("Secretcentre", "Secretpere", "Secretaieul", "MOTIF-",
                           "MARQUE-0-1", "MARQUE-0-2", "MARQUE-0-4", "MARQUE-1-1"):
                self.assertNotIn(secret, html, f"{langue} : {secret}")
            self.assertIn("MARQUE-0-8", html, langue)
        self.assertIn("MARQUE-1-1", (d / "mes.json").read_text(encoding="utf-8"))

    def test_markdown_aller_retour_en_ligne_de_commande(self):
        a, c = self.exporte()
        commande(a, "exporter", "fiches.md", "--dans", "mes.json")
        commande(a, "exporter", "etranger.md")  # depuis les notes : autres identités
        self.assertIn("autre carnet", commande(a, "importer", "etranger.md", "--dans", "mes.json", "--appliquer", code=1))
        md = (a / "fiches.md").read_text(encoding="utf-8")
        brut = (a / "mes.json").read_bytes()
        sortie = commande(a, "importer", "fiches.md", "--dans", "mes.json", "--appliquer")
        self.assertIn("Ajouts : 0. Doublons : 2. Conflits : 0.", sortie)
        self.assertEqual((a / "mes.json").read_bytes(), brut)
        # Texte libre ajouté hors des fiches : ignoré ; valeur modifiée : conflit visible.
        (a / "fiches.md").write_text(md.replace("# AncestorScope\n", "# AncestorScope\n\nMes remarques\n")
                                     .replace("Archives", "Mairie\n  puis diocèse"), encoding="utf-8")
        sortie = commande(a, "importer", "fiches.md", "--dans", "mes.json", "--appliquer", "--conflits", "remplacer")
        self.assertIn("Conflits : 1.", sortie)
        e = next(e for e in carnet.lire(a / "mes.json")["investigations"] if e["path"] == "00")
        self.assertEqual(e["fields"]["next_action"], "Mairie\npuis diocèse")
        for mauvais in ("# autre\n", md.replace("- objective:", "- futur:"), md.replace("<!-- /enquete -->", "")):
            (a / "mauvais.md").write_text(mauvais, encoding="utf-8")
            avant = (a / "mes.json").read_bytes()
            self.assertNotIn("Traceback", commande(a, "importer", "mauvais.md", "--dans", "mes.json", "--appliquer", code=1))
            self.assertEqual((a / "mes.json").read_bytes(), avant)

    def test_activation_et_visibilite_des_vivants(self):
        """Issue #8 : affichés par défaut, masqués sur demande, choix enregistré conservé."""
        a, _ = self.exporte()
        choix = lambda d: json.loads((d / "reglages.json").read_text(encoding="utf-8"))["afficher_vivants"]
        for langue, masquer in (("fr", "--masquer-vivants"), ("en", "--hide-living")):
            b = self.vierge("choix-" + langue)
            shutil.copyfile(a / "mes.json", b / "mes.json")
            commande(b, "activer", "mes.json", "--lang", langue)
            self.assertIs(choix(b), True)
            commande(b, "activer", "mes.json", masquer)
            self.assertIs(choix(b), False)
            commande(b, "activer", "mes.json")
            self.assertIs(choix(b), False)

    def test_reglages_invalides_sans_trace(self):
        a, _ = self.exporte()
        brut = (a / "mes.json").read_bytes()
        for contenu in ('{"langue":[]}', '{"langue":{}}', '{"langue":3}', '{"langue":null}', "[]", "3", "{",
                        '{"centre":[]}', '{"centre":"@I1@","centres_recherche":3}', '{"centre":"@I1@","carnet":[]}', '{"afficher_vivants":false}'):
            for arguments in (("--help",), ("verifier", "mes.json"), ("exporter", "autre.json"), ("activer", "mes.json"),
                              ("importer", "--notes", "--dans", "mes.json"), ("rattacher", "--dans", "mes.json")):
                with self.subTest(contenu=contenu, arguments=arguments):
                    (a / "reglages.json").write_text(contenu, encoding="utf-8")
                    r = subprocess.run([sys.executable, "-X", "utf8", "carnet.py", *arguments], cwd=a, text=True,
                                       encoding="utf-8", capture_output=True, timeout=60)
                    self.assertNotIn("Traceback", r.stdout + r.stderr)
                    (a / "autre.json").unlink(missing_ok=True)
                    self.assertEqual((a / "mes.json").read_bytes(), brut)

    def test_valeurs_vides_mal_typees_refusees_sans_reecriture(self):
        """Recette Mac de 9abde7c : {}, false, 0 ou "" étaient remplacés par [] sans rien dire."""
        a, _ = self.exporte()
        for cle in ("centres_recherche", "pays", "centre", "coffre_obsidian", "carnet", "arbre"):
            for valeur in ({}, False, 0, "", []):
                attendu_texte = cle not in ("centres_recherche", "pays")
                if (attendu_texte and valeur == "") or (not attendu_texte and valeur == []):
                    continue  # type attendu
                with self.subTest(cle=cle, valeur=valeur):
                    reglages(a, **{"centre": "@I1@", "afficher_vivants": False, cle: valeur})
                    avant = (a / "reglages.json").read_bytes()
                    self.assertNotIn("Traceback", commande(a, "activer", "mes.json", code=1))
                    self.assertEqual((a / "reglages.json").read_bytes(), avant)
        reglages(a, centre="@I1@", afficher_vivants=False, centres_recherche=None)
        commande(a, "activer", "mes.json")
        self.assertIs(json.loads((a / "reglages.json").read_text(encoding="utf-8"))["afficher_vivants"], False)

    def test_parite_des_langues(self):
        source = (RACINE / "carnet.py").read_text(encoding="utf-8") + (RACINE / "disque.py").read_text(encoding="utf-8")
        cles = set(re.findall(r'(?:dire|Refus|tr)\("(\w+)"[,)]', source)) | {"nb_pending_person", "nb_pending_path"}
        cles |= {"nb_help_" + a for a in ("export", "check", "import", "restore", "link", "use")}
        self.assertFalse(cles - set(REF["cli"]))
        for code, langue in AUTRES.items():
            self.assertFalse(cles - set(langue["cli"]), code)
        js = (RACINE / "mesenquetes.js").read_text(encoding="utf-8")
        ui = set(re.findall(r'(?:\bt|bouton\("[\w-]+",|Refus)\(?"(nb_\w+)"[,)}]', js))
        self.assertGreater(len(ui), 40)
        for code, langue in disque.LANGUES.items():
            self.assertFalse({k for k in ui if k not in langue["ui"] and k + "_other" not in langue["ui"]
                              and not k.endswith("_")}, code)
        dossier = (RACINE / "dossiernotes.js").read_text(encoding="utf-8")
        ui = {"dn_" + c for c in re.findall(r'new Refus\("(\w+)"', dossier)} | set(re.findall(r'"(dn_\w+)"', dossier))
        self.assertGreater(len(ui), 25)
        for code, langue in disque.LANGUES.items():
            self.assertFalse(ui - set(langue["ui"]) - {"dn_"}, code)
        a, _ = self.exporte()
        sortie = commande(a, "check", "mes.json", "--en")
        self.assertIn("Valid notebook", sortie)
        self.assertIn("linked to tree", sortie)

    def test_exemple_documente(self):
        c = carnet.lire(RACINE / "docs" / "exemple-fictif.ancestorscope.json")
        personnes = disque.lire_gedcom(RACINE / "exemple-fictif.ged")
        placees, attente = carnet.rattacher(c, carnet.choisir_arbre(c, personnes), personnes)
        self.assertEqual((len(placees), attente), (len(c["investigations"]), []))


if __name__ == "__main__":
    unittest.main()
