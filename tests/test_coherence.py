"""Cohérence et doublons potentiels (issue #36). Données fictives, dossiers temporaires."""
import json, pathlib, re, sys, unittest

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))
import arbre, carnet, coherence, disque  # noqa: E402
from test_preuves import Base  # noqa: E402
from test_unit import donnees, kit, lancer, reglages  # noqa: E402


def ged(personnes, familles=""):
    """personnes : (id, nom, sexe, lignes de niveau 1) ; familles : (père, mère, enfants, lignes)."""
    lignes = "0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n"
    familles = familles or []
    for x, nom, sexe, suite in personnes:
        lignes += f"0 @{x}@ INDI\n1 NAME {nom}\n1 SEX {sexe}\n{suite}"
        for n, (pere, mere, enfants, *_) in enumerate(familles, 1):
            lignes += f"1 FAMC @F{n}@\n" if x in enfants else ""
            lignes += f"1 FAMS @F{n}@\n" if x in (pere, mere) else ""
    for n, (pere, mere, enfants, *reste) in enumerate(familles, 1):
        lignes += f"0 @F{n}@ FAM\n" + (f"1 HUSB @{pere}@\n" if pere else "") + (f"1 WIFE @{mere}@\n" if mere else "")
        lignes += "".join(f"1 CHIL @{e}@\n" for e in enfants) + "".join(reste)
    return lignes + "0 TRLR\n"


def naissance(date, lieu=""):
    return f"1 BIRT\n2 DATE {date}\n" + (f"2 PLAC {lieu}\n" if lieu else "")


def deces(date=""):
    return f"1 DEAT\n2 DATE {date}\n" if date else "1 DEAT Y\n"


def analyser(contenu, **options):
    return coherence.constats(arbre.Gedcom(contenu.encode()), **options)


def resume(liste):
    return sorted((c["rule"], c["q"].split(":")[0], c["level"], tuple(c["persons"])) for c in liste)


def une_personne(vie):
    return resume(analyser(ged([("I1", "Ana /Essai/", "F", vie)])))


class Dates(unittest.TestCase):
    def test_naissance_apres_deces_certaine(self):
        for n, d in (("1900", "1890"), ("12 MAR 1870", "1 JAN 1870"), ("AFT 1900", "1890"), ("1900", "BEF 1900"),
                     ("BET 1900 AND 1910", "BET 1880 AND 1890")):
            self.assertEqual(une_personne(naissance(n) + deces(d)), [("event_order", "birth_death", "error", ("@I1@",))], (n, d))

    def test_dates_qualifiees_compatibles(self):
        for n, d in (("1870", "1870"), ("12 MAR 1870", "1870"), ("ABT 1870", "1870"), ("BEF 1880", "1875"),
                     ("AFT 1860", "BEF 1900"), ("BET 1860 AND 1870", "1900"), ("1850", "BET 1900 AND 1910")):
            self.assertEqual(une_personne(naissance(n) + deces(d)), [], (n, d))

    def test_vers_ne_prouve_rien_avec_certitude(self):
        self.assertEqual(une_personne(naissance("ABT 1900") + deces("1890")),
                         [("event_order", "birth_death", "improbable", ("@I1@",))])

    def test_intervalle_qui_chevauche_donnee_insuffisante(self):
        self.assertEqual(une_personne(naissance("BET 1870 AND 1880") + deces("1875")),
                         [("event_order", "birth_death", "unknown", ("@I1@",))])

    def test_date_illisible_et_ecritures_divergentes(self):
        self.assertEqual(une_personne(naissance("printemps")), [("unreadable_date", "birth", "unknown", ("@I1@",))])
        self.assertEqual(une_personne(naissance("1870") + naissance("1880")),
                         [("dates_differ", "birth", "improbable", ("@I1@",))])
        # Une des deux écritures autorise le décès : rien n'est certain.
        self.assertEqual(une_personne(naissance("1870") + naissance("1880") + deces("1875")),
                         [("dates_differ", "birth", "improbable", ("@I1@",))])

    def test_jour_impossible_au_calendrier(self):
        for date in ("31 FEB 1901", "29 FEB 1900", "31 APR 1901", "32 FEB 1901", "0 MAR 1901"):
            self.assertEqual(une_personne(naissance(date) + deces("1950")),
                             [("unreadable_date", "birth", "unknown", ("@I1@",))], date)
        for date in ("29 FEB 1904", "29 FEB 2000", "31 DEC 1901", "29 FEB 1903/04"):
            self.assertEqual(une_personne(naissance(date) + deces()), [], date)
        contenu = ged([("I1", "Ana /Essai/", "F", deces()), ("I2", "Bo /Modele/", "M", deces())],
                      [("I2", "I1", [], "1 MARR\n2 DATE 30 FEB 1920\n")])
        self.assertEqual(resume(analyser(contenu)), [("unreadable_date", "marriage", "unknown", ("@I2@", "@I1@"))])

    def test_mariage(self):
        contenu = ged([("I1", "Ana /Essai/", "F", naissance("1900") + deces("1950")), ("I2", "Bo /Modele/", "M", deces())],
                      [("I2", "I1", [], "1 MARR\n2 DATE 1960\n")])
        self.assertEqual(resume(analyser(contenu)), [("event_order", "marriage_death", "error", ("@I1@", "@I2@"))])


class Filiations(unittest.TestCase):
    def famille(self, enfant, pere=(), mere=(), lien=""):
        return ged([("I1", "Enfant /Essai/", "M", naissance(enfant) + lien),
                    ("I2", "Pere /Essai/", "M", "".join(pere)), ("I3", "Mere /Modele/", "F", "".join(mere))],
                   [("I2", "I3", ["I1"])])

    def test_parent_ne_apres_ou_mort_avant(self):
        liste = analyser(self.famille("1900", pere=(naissance("1910"),), mere=(naissance("1870"), deces("1899"))))
        self.assertEqual(resume(liste), [("parent_birth", "father", "error", ("@I1@", "@I2@")),
                                         ("parent_death", "mother", "error", ("@I1@", "@I3@"))])
        self.assertEqual(liste[0]["facts"], [("@I1@", "birth", "1900"), ("@I2@", "birth", "1910")])

    def test_pere_mort_l_annee_precedente(self):
        self.assertEqual(analyser(self.famille("1900", pere=(deces("1899"),), mere=(deces("1900"),))), [])
        self.assertEqual(resume(analyser(self.famille("1900", pere=(deces("1898"),)))),
                         [("parent_death", "father", "error", ("@I1@", "@I2@"))])

    def test_seuils_d_age_decides(self):
        """Décision de Christophe sur #36 : mère 15-50 ans, père 15-70, mariage 15, décès 105."""
        self.assertEqual(coherence.SEUILS, {"mother_min": 15, "mother_max": 50, "father_min": 15, "father_max": 70,
                                            "marriage_min": 15, "death_max": 105})
        contenu = self.famille("1900", pere=(naissance("1890"),), mere=(naissance("1840"),))
        self.assertEqual(resume(analyser(contenu)),
                         [("age_parent", "father_min", "improbable", ("@I1@", "@I2@")),
                          ("age_parent", "mother_max", "improbable", ("@I1@", "@I3@"))])

    def test_bornes_des_ages(self):
        """En années révolues : les âges limites restent admis, et rien n'est signalé sans certitude."""
        def regles(enfant, parent, role):
            return [c["q"] for c in analyser(self.famille(enfant, **{role: (naissance(parent),)})) if c["rule"] == "age_parent"]
        for role, maximum in (("mere", 50), ("pere", 70)):
            nom = "mother" if role == "mere" else "father"
            ne = 1900
            self.assertEqual(regles(f"1 JUN {ne}", f"1 JUN {ne - 15}", role), [], nom)
            self.assertEqual(regles(f"31 MAY {ne}", f"1 JUN {ne - 15}", role), [f"{nom}_min"])
            self.assertEqual(regles(f"31 MAY {ne}", f"1 JUN {ne - maximum - 1}", role), [], nom)
            self.assertEqual(regles(f"1 JUN {ne}", f"1 JUN {ne - maximum - 1}", role), [f"{nom}_max"])
            # Années seules : 14 ou 15 ans, 50 ou 51 ans, on ne tranche pas.
            self.assertEqual(regles(str(ne), str(ne - 15), role) + regles(str(ne), str(ne - maximum - 1), role), [], nom)

    def test_mois_sans_jour_borne_au_dernier_jour_reel(self):
        """Né au plus tard le dernier jour du mois : ce jour-là le seuil est franchi, la veille le doute reste."""
        def signale(contenu):
            return [c["rule"] for c in analyser(contenu) if c["rule"].startswith("age_")]
        for mois, an, dernier in (("SEP", 1800, 30), ("APR", 1800, 30), ("DEC", 1800, 31), ("FEB", 1801, 28),
                                  ("FEB", 1804, 29)):
            ne, nom = f"{mois} {an}", mois
            for role, maximum in (("mere", 50), ("pere", 70)):
                annee = an + maximum + 1
                if dernier == 29:  # pas de 29 février l'année du seuil : le 1er mars est certain
                    jour, veille = f"1 MAR {annee}", f"28 FEB {annee}"
                else:
                    jour, veille = f"{dernier} {mois} {annee}", f"{dernier - 1} {mois} {annee}"
                famille = lambda enfant: Filiations.famille(self, enfant, **{role: (naissance(ne),)})
                self.assertEqual(signale(famille(jour)), ["age_parent"], (ne, role))
                self.assertEqual(signale(famille(veille)), [], (ne, role))
            annee = an + 106
            jour, veille = ((f"1 MAR {annee}", f"28 FEB {annee}") if dernier == 29 else
                            (f"{dernier} {mois} {annee}", f"{dernier - 1} {mois} {annee}"))
            defunt = lambda fin: ged([("I1", "Ana /Essai/", "F", naissance(ne) + deces(fin))])
            self.assertEqual(signale(defunt(jour)), ["age_death"], nom)
            self.assertEqual(signale(defunt(veille)), [], nom)

    def test_mariage_et_deces_a_un_age_inhabituel(self):
        def regles(mariage, fin):
            contenu = ged([("I1", "Ana /Essai/", "F", naissance("1 JUN 1800") + deces(fin)), ("I2", "Bo /Modele/", "M", deces())],
                          [("I2", "I1", [], f"1 MARR\n2 DATE {mariage}\n")])
            return sorted(c["rule"] for c in analyser(contenu))
        self.assertEqual(regles("1 JUN 1815", "31 MAY 1906"), [])
        self.assertEqual(regles("31 MAY 1815", "31 MAY 1906"), ["age_marriage"])
        self.assertEqual(regles("1 JUN 1815", "1 JUN 1906"), ["age_death"])

    def test_adoption_sans_contrainte_biologique(self):
        contenu = self.famille("1900", pere=(naissance("1895"),)).replace("1 FAMC @F1@\n", "1 FAMC @F1@\n2 PEDI adopted\n")
        self.assertEqual(analyser(contenu), [])

    def test_deux_peres_biologiques_et_lien_refute(self):
        def contenu(mention):
            return ged([("I1", "Enfant /Essai/", "M", ""), ("I2", "Un /Essai/", "M", ""), ("I3", "Deux /Modele/", "M", "")],
                       [("I2", "", ["I1"]), ("I3", "", ["I1"])]).replace("1 FAMC @F1@\n", "1 FAMC @F1@\n2 PEDI birth\n").replace(
                       "1 FAMC @F2@\n", "1 FAMC @F2@\n2 PEDI birth\n" + mention)
        cible = ("two_parents", "father")
        self.assertEqual(resume(analyser(contenu(""))), [(*cible, "error", ("@I1@", "@I2@", "@I3@"))])
        self.assertEqual(resume(analyser(contenu("2 STAT challenged\n"))), [(*cible, "improbable", ("@I1@", "@I2@", "@I3@"))])
        self.assertEqual(analyser(contenu("2 STAT disproven\n")), [])

    def test_attestation_contredite_et_boucle(self):
        contenu = self.famille("1900").replace("1 FAMC @F1@\n", "1 FAMC @F1@\n2 _ANCS_UNKNOWN HUSB\n3 _ANCS_SOURCE Acte 3\n")
        self.assertEqual(resume(analyser(contenu)), [("unknown_named", "father", "improbable", ("@I1@", "@I2@"))])
        boucle = ged([("I1", "Ana /Essai/", "F", ""), ("I2", "Bo /Essai/", "M", "")], [("I2", "", ["I1"]), ("", "I1", ["I2"])])
        self.assertEqual(resume(analyser(boucle)), [("own_ancestor", "", "error", ("@I1@", "@I2@"))])


class Doublons(unittest.TestCase):
    def paire(self, a, b, nom_a="Jean /Essai/", nom_b="Jean /Essai/"):
        return [c for c in analyser(ged([("I1", nom_a, "M", a), ("I2", nom_b, "M", b)])) if c["rule"] == "duplicate"]

    def test_doublon_probable_avec_ses_indices(self):
        vie = naissance("12 MAR 1870", "Ville fictive")
        [c] = self.paire(vie, naissance("1870", "Ville fictive"))
        self.assertEqual((c["level"], c["persons"], c["clues"]),
                         ("duplicate", ["@I1@", "@I2@"], ["same_name", "birth_year", "birth_place"]))

    def test_homonymes_distincts(self):
        self.assertEqual(self.paire(naissance("1870"), naissance("1902")), [])
        self.assertEqual(self.paire("", ""), [])  # le nom seul ne désigne personne
        self.assertEqual(self.paire(naissance("1870", "Ville"), naissance("ABT 1902", "Ville")), [])
        # Prénoms en partie communs : deux indices au moins.
        self.assertEqual(self.paire(naissance("1870"), naissance("1870"), nom_b="Jean Paul /Essai/"), [])
        self.assertEqual(len(self.paire(naissance("1870") + deces("1930"), naissance("1870") + deces("1930"),
                                        nom_b="Jean Paul /Essai/")), 1)

    def test_parent_et_enfant_homonymes(self):
        contenu = ged([("I1", "Jean /Essai/", "M", ""), ("I2", "Jean /Essai/", "M", "")], [("I2", "", ["I1"])])
        self.assertEqual(analyser(contenu), [])

    def test_implexe_n_est_pas_un_doublon(self):
        """I6 est atteint par deux chemins : une seule fiche, aucun couple."""
        contenu = ged([(f"I{k}", f"P{k} /Essai/", s, naissance(a)) for k, s, a in
                       ((1, "F", 1930), (2, "M", 1900), (3, "F", 1902), (6, "M", 1870))],
                      [("I2", "I3", ["I1"]), ("I6", "", ["I2", "I3"])])
        self.assertEqual(analyser(contenu), [])


# Témoins : deux vivants (V1, V2) qui provoquent chaque sorte de constat, un défunt avec une incohérence propre.
def fichier_temoin(vivants=True):
    personnes = [("I1", "Ancien /Public/", "M", naissance("1800") + deces("1790"))]
    familles = []
    if vivants:
        personnes += [("I2", "TEMOIN /SECRET/", "F", naissance("2001") + naissance("2004")),
                      ("I3", "TEMOIN /SECRET/", "F", naissance("2001")),
                      ("I4", "TEMOINPERE /SECRET/", "M", naissance("2010"))]
        familles = [("I4", "", ["I2", "I1", "I3"])]
    return ged(personnes, familles)


class Confidentialite(Base):
    def test_rien_des_vivants_quand_ils_sont_masques(self):
        doc = arbre.Gedcom(fichier_temoin().encode())
        regles = {c["rule"] for c in coherence.du_gedcom(doc)}
        self.assertTrue({"duplicate", "dates_differ", "parent_birth"} <= regles, regles)
        masques = coherence.du_gedcom(doc, False)
        seul = coherence.du_gedcom(arbre.Gedcom(fichier_temoin(False).encode()), False)
        self.assertEqual(masques, seul)
        self.assertEqual(resume(masques), [("event_order", "birth_death", "error", ("@I1@",))])

    def test_page_masquee_sans_indice_ni_compteur(self):
        pages = []
        for contenu in (fichier_temoin(), fichier_temoin(False)):
            dossier = self.d / str(len(pages))
            dossier.mkdir()
            kit(dossier, contenu)
            reglages(dossier, centre="@I1@", afficher_vivants=False)
            r = lancer(dossier)
            self.assertEqual(r.returncode, 0, r.stderr)
            page = (dossier / "disque.html").read_text(encoding="utf-8")
            self.assertNotIn("TEMOIN", page)
            pages.append(json.loads(re.search(r"const CONSTATS=(.*);\n", page)[1]))
        self.assertEqual(len(pages[0]), 1)
        self.assertEqual(pages[0], pages[1])

    def test_restrictions_resn_respectees(self):
        """Fiche, événement, date, filiation ou mariage restreints : aucun constat ni indice sur la page masquée."""
        pere = ("I2", "Pere /Public/", "M", naissance("1910") + deces("1950"))
        enfant = lambda lignes="": ("I1", "Enfant /Public/", "M", naissance("1900") + deces("1950") + lignes)
        cas = [ged([enfant(), ("I2", "Pere /Public/", "M", "1 RESN privacy\n" + pere[3])], [("I2", "", ["I1"])]),
               ged([("I3", "Seul /Public/", "M", "1 BIRT\n2 RESN confidential\n2 DATE 1900\n" + deces("1890"))]),
               ged([("I3", "Seul /Public/", "M", "1 BIRT\n2 DATE 1900\n3 RESN privacy\n" + deces("1890"))]),
               ged([("I3", "Seul /Public/", "F", naissance("1900") + deces("1950")), ("I4", "Epoux /Public/", "M", deces())],
                   [("I4", "I3", [], "1 RESN privacy\n1 MARR\n2 DATE 1960\n")])]
        # Lieu seul restreint : le disque tait aussi la date, les contrôles font de même.
        cas.append(ged([("I3", "Seul /Public/", "M", "1 BIRT\n2 DATE 1900\n2 PLAC Ville\n3 RESN privacy\n" + deces("1890"))]))
        cas.append(ged([("I3", "Seul /Public/", "M", naissance("1900") + "1 DEAT\n2 DATE 1890\n2 PLAC Ville\n3 RESN privacy\n")]))
        cas.append(ged([("I3", "Seul /Public/", "M", "1 BIRT\n2 RESN privacy\n2 DATE 1950\n" + deces("1890"))]))
        cas.append(ged([("I3", "Seul /Public/", "M", naissance("1950") + deces("1890"))]).replace(
            "1 NAME Seul /Public/\n", "1 NAME Seul /Public/\n2 RESN privacy\n"))
        for k, contenu in enumerate(cas):
            doc = arbre.Gedcom(contenu.encode())
            self.assertTrue(coherence.du_gedcom(doc), k)
            self.assertEqual(coherence.du_gedcom(doc, False), [], k)

    def test_fait_restreint_et_justification_absents_de_la_sortie_masquee(self):
        contenu = ged([("I1", "Ancien /Public/", "M", naissance("1800") + deces("1790")),
                       ("I2", "Reserve /Public/", "M", "1 RESN privacy\n" + naissance("1800") + deces("1790"))])
        t = self.travail(contenu)
        cle = next(c["key"] for c in coherence.du_travail(t) if c["persons"] == ["@I1@"])
        plan = arbre.Plan(t).justifier(cle, "Selon TEMOIN, petite-fille")
        t.enregistrer(plan.t)
        [masque] = coherence.du_travail(t, False)
        self.assertEqual((masque["persons"], masque["notes"], masque["state"]), (["@I1@"], [], "open"))


def travail_avec_constats(cas):
    contenu = ged([("I1", "Ana /Essai/", "F", naissance("1900") + deces("1890") + "1 _UID U1\n"),
                   ("I2", "Jean /Modele/", "M", naissance("1870", "Ville") + "1 _UID U2\n"),
                   ("I3", "Jean /Modele/", "M", naissance("1870", "Ville") + "1 _UID U3\n")])
    return contenu, cas.travail(contenu)


class Justifications(Base):
    def justifier(self, t, regle, texte):
        cle = next(c["key"] for c in coherence.du_travail(t) if c["rule"] == regle)
        t.enregistrer(arbre.Plan(t).justifier(cle, texte).t)
        return cle

    def etat(self, t, regle):
        c = next(c for c in coherence.du_travail(t) if c["rule"] == regle)
        return c["state"], [n["text"] for n in c["notes"]]

    def test_conservee_apres_reouverture_sans_effacer_le_constat(self):
        contenu, t = travail_avec_constats(self)
        source = t.brut
        self.justifier(t, "event_order", "Registre postérieur")
        self.justifier(t, "duplicate", "Deux cousins")
        relu = arbre.Travail(t.chemin)
        self.assertEqual(self.etat(relu, "event_order"), ("justified", ["Registre postérieur"]))
        self.assertEqual(self.etat(relu, "duplicate"), ("justified", ["Deux cousins"]))
        self.assertEqual(relu.brut, source)
        self.justifier(relu, "event_order", "Vérifié deux fois")
        self.assertEqual(self.etat(relu, "event_order"), ("justified", ["Registre postérieur", "Vérifié deux fois"]))

    def test_conservee_apres_mise_a_jour_et_renumerotation(self):
        contenu, t = travail_avec_constats(self)
        self.justifier(t, "event_order", "Registre postérieur")
        self.justifier(t, "duplicate", "Deux cousins")
        nouveau = contenu.replace("@I", "@X").replace("2 PLAC Ville\n", "2 PLAC Ville\n1 OCCU tisserand\n")
        propose, bilan, suivies = arbre.mettre_a_jour(t, nouveau.encode())
        self.assertEqual(bilan["undecided"], [])
        arbre.appliquer_mise_a_jour({}, t, nouveau.encode(), propose, suivies)
        self.assertEqual(self.etat(t, "event_order"), ("justified", ["Registre postérieur"]))
        self.assertEqual(self.etat(t, "duplicate"), ("justified", ["Deux cousins"]))

    def test_homonymes_sans_identifiant_a_confirmer_puis_conserves(self):
        """Deux fiches indiscernables : la mise à jour demande qui est qui, sans perdre la justification."""
        contenu, _ = travail_avec_constats(self)
        contenu = re.sub(r"1 _UID U\d\n", "", contenu)
        t = self.travail(contenu, "sans-uid")
        self.justifier(t, "duplicate", "Deux cousins")
        nouveau = contenu.replace("@I", "@X")
        propose, bilan, _ = arbre.mettre_a_jour(t, nouveau.encode())
        self.assertEqual(len(bilan["undecided"]), 2)
        meme = {ident: candidats[k] for k, (ident, _, candidats) in enumerate(bilan["undecided"])}
        propose, bilan, suivies = arbre.mettre_a_jour(t, nouveau.encode(), meme)
        self.assertEqual(bilan["undecided"], [])
        arbre.appliquer_mise_a_jour({}, t, nouveau.encode(), propose, suivies)
        self.assertEqual(self.etat(t, "duplicate"), ("justified", ["Deux cousins"]))

    def test_a_revoir_quand_les_faits_changent(self):
        contenu, t = travail_avec_constats(self)
        self.justifier(t, "event_order", "Registre postérieur")
        t.enregistrer(arbre.Plan(t).modifier("@I1@", {"death_date": "1891"}).t)
        self.assertEqual(self.etat(t, "event_order"), ("review", ["Registre postérieur"]))

    def test_motif_exige_et_ancien_fichier(self):
        contenu, t = travail_avec_constats(self)
        cle = coherence.du_travail(t)[0]["key"]
        for mauvais in ("", "  ", None):
            self.assertRaises(carnet.Refus, arbre.Plan(t).justifier, cle, mauvais)
        self.assertRaises(carnet.Refus, arbre.Plan(t).justifier, "inconnu", "motif")
        ancien = json.loads(t.chemin.read_text(encoding="utf-8"))
        del ancien["justifications"]
        t.chemin.write_text(json.dumps(ancien), encoding="utf-8")
        self.assertEqual(arbre.Travail(t.chemin).t["justifications"], [])

    def test_export_sans_justification(self):
        contenu, t = travail_avec_constats(self)
        self.justifier(t, "duplicate", "TEMOIN motif")
        sortie = self.d / "export.ged"
        arbre.exporter(t, sortie)
        self.assertNotIn("TEMOIN", sortie.read_text(encoding="utf-8"))

    def test_ligne_de_commande(self):
        contenu, t = travail_avec_constats(self)
        dossier = self.d / "kit"
        dossier.mkdir()
        kit(dossier, contenu)
        import subprocess
        def commande(*a):
            return subprocess.run([sys.executable, "-X", "utf8", "arbre.py", *a], cwd=dossier, text=True, encoding="utf-8",
                                  capture_output=True, timeout=60)
        r = commande("coherence")
        self.assertIn("Constats : 2.", r.stdout, r.stderr)
        cle = re.search(r"^([0-9a-f]{10}) .*Décès avant la naissance", r.stdout, re.M)[1]
        r = commande("justifier", cle, "--motif", "Registre postérieur", "--appliquer")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Registre postérieur", commande("coherence").stdout)
        self.assertIn("Death before birth", commande("check", "--en").stdout)


if __name__ == "__main__":
    unittest.main()
