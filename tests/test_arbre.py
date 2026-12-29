"""Arbre de travail (issues #17 à #20). Données fictives, dossiers temporaires."""
import json, pathlib, re, shutil, subprocess, sys, tempfile, unittest

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))
import arbre, carnet, disque  # noqa: E402
from test_unit import KIT, lancer  # noqa: E402

# Version A : mariage sourcé avec pièce jointe, note, extension inconnue, homonymes.
A = """0 HEAD
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Zoé /Essai/
1 SEX F
1 BIRT
2 DATE 2001
1 FAMC @F1@
0 @I2@ INDI
1 NAME Paul /Essai/
1 SEX M
1 BIRT
2 DATE 1970
1 FAMC @F2@
1 FAMS @F1@
1 NOTE @N1@
0 @I3@ INDI
1 NAME Léa /Modèle/
1 SEX F
1 BIRT
2 DATE 1972
1 FAMS @F1@
0 @I4@ INDI
1 NAME Jules /Essai/
2 GIVN Jules
2 SURN Essai
2 SOUR @S1@
1 SEX M
1 BIRT
2 DATE 1870
2 PLAC Reims
2 SOUR @S1@
3 PAGE cote fictive 3E 12, vue 45
1 DEAT
2 DATE ABT 1940
2 PLAC Lieuerroné
1 _PERSO valeur d'une extension
1 FAMS @F2@
1 FAMS @F3@
0 @F1@ FAM
1 HUSB @I2@
1 WIFE @I3@
1 CHIL @I1@
0 @F2@ FAM
1 HUSB @I4@
1 CHIL @I2@
0 @F3@ FAM
1 HUSB @I4@
1 MARR
2 DATE 1895
2 SOUR @S1@
3 PAGE acte de mariage, vue 7
2 OBJE @M1@
0 @S1@ SOUR
1 TITL Registre fictif
0 @M1@ OBJE
1 FILE scans/mariage-fictif.jpg
0 @N1@ NOTE Note privée fictive sur Paul
0 TRLR
"""


def renumerote(texte):
    for n in range(9, 0, -1):
        texte = texte.replace(f"@I{n}@", f"@I{n + 40}@")
    return texte


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = pathlib.Path(d.name)
        self.ged = self.d / "a.ged"
        self.ged.write_bytes(A.encode("utf-8"))
        self.travail = arbre.Travail.creer(self.d / "t.json", self.ged)

    def noter(self, plan):
        self.travail.enregistrer(plan.t)
        return self.travail

    def enrichi(self):
        return arbre.appliquer(self.travail.base, self.travail.t)

    def personnes(self):
        return arbre.personnes_de(self.enrichi()[0])

    def plan(self):
        return arbre.Plan(self.travail)

    def refus(self, cle, fonction, *a, **k):
        with self.assertRaises(carnet.Refus) as c:
            fonction(*a, **k)
        self.assertEqual(c.exception.cle, cle)

    def maj(self, texte, **options):
        return arbre.mettre_a_jour(self.travail, texte.encode("utf-8"), **options)

    def appliquer_maj(self, texte, **options):
        t, bilan, suivies = self.maj(texte, **options)
        self.assertEqual(bilan["undecided"], [])
        arbre.garder_source(self.travail.chemin, texte.encode("utf-8"))
        self.travail.enregistrer(t)
        return bilan


class Format(Base):
    def test_sans_changement_identique_a_l_octet(self):
        for codage, fin, bom in (("utf-8", "\n", b""), ("utf-8", "\r\n", b"\xef\xbb\xbf"), ("cp1252", "\r\n", b""),
                                 ("utf-16-le", "\r\n", b"\xff\xfe")):
            brut = bom + A.replace("\n", fin).encode(codage)
            self.assertEqual(arbre.Gedcom(brut).octets(), brut, codage)

    def test_fichiers_refuses(self):
        self.refus("ar_truncated", arbre.Gedcom, A.replace("0 TRLR\n", "").encode())
        self.refus("ar_ansel", arbre.Gedcom, A.replace("CHAR UTF-8", "CHAR ANSEL").encode())

    def test_texte_hors_encodage_refuse(self):
        self.ged.write_bytes(A.encode("cp1252"))
        t = arbre.Travail.creer(self.d / "u.json", self.ged)
        plan = arbre.Plan(t).modifier("@I4@", {"surname": "Ωméga"})
        self.refus("ar_encoding", arbre.appliquer(t.base, plan.t)[0].octets)

    def test_dates(self):
        for saisie, attendu in (("vers 1870", "ABT 1870"), ("avant 1870", "BEF 1870"), ("after 1870", "AFT 1870"),
                                ("entre 1868 et 1872", "BET 1868 AND 1872"), ("12/03/1870", "12 MAR 1870"),
                                ("3 mars 1870", "3 MAR 1870"), ("BET 1868 AND 1872", "BET 1868 AND 1872"), ("", "")):
            self.assertEqual(arbre.date_gedcom(saisie), attendu)
        for mauvaise in ("bientôt", "32/01/1870", "1870 ?"):
            self.refus("ar_bad_date", arbre.date_gedcom, mauvaise)


class DatesAffichees(unittest.TestCase):
    def test_bornes(self):
        for date, attendu in (("1870", ("1870", None)), ("12 MAR 1870", ("1870", None)), ("ABT 1870", ("~1870", [1870, 1870, 1])),
                              ("BEF 1870", ("<1870", [None, 1869, 0])), ("AFT 1870", (">1870", [1871, None, 0])),
                              ("BET 1868 AND 1872", ("1868/1872", [1868, 1872, 0])), ("", ("", None))):
            self.assertEqual(disque.bornes(date), attendu, date)


class Saisie(Base):
    def test_ajouts_liens_et_reouverture(self):
        source = self.ged.read_bytes()
        self.noter(self.plan().ajouter("@I4@", "father", {"given": "Ancel", "surname": "Essai"}))
        ancel = self.travail.t["added"][0]["xref"]
        self.noter(self.plan().ajouter(ancel, "mother", {"surname": "Aïeule", "birth_date": "vers 1820"}))
        self.noter(self.plan().relier("@I3@", "father", ancel))  # même ancêtre sur une autre branche
        p = self.personnes()
        self.assertEqual(len(p), 6)
        self.assertEqual(p["@I3@"]["parents"], [ancel])
        self.assertNotIn("nDATE", p[ancel])
        # Export rouvert seul, sans fichier de travail.
        sortie = self.d / "b.ged"
        bilan = arbre.exporter(self.travail, sortie)
        self.assertEqual((bilan["people"], bilan["version"], bilan["pending"]), (6, "5.5.1", 0))
        self.assertEqual(disque.lire_gedcom(sortie), p)
        self.assertEqual(arbre.Gedcom(sortie.read_bytes()).anomalies(), set())
        self.assertEqual(self.ged.read_bytes(), source)
        self.refus("nb_exists", arbre.exporter, self.travail, self.ged)

    def test_refus(self):
        self.refus("ar_occupied", self.plan().ajouter, "@I2@", "father", {"given": "Autre"})
        self.refus("ar_namesake", self.plan().ajouter, "@I4@", "father", {"given": "Paul", "surname": "Essai"})
        self.plan().ajouter("@I4@", "father", {"given": "Paul", "surname": "Essai"}, homonyme_distinct=True)
        self.refus("ar_cycle", self.plan().relier, "@I4@", "father", "@I2@")
        self.refus("ar_sex", self.plan().relier, "@I4@", "father", "@I3@")
        self.refus("ar_name_needed", self.plan().ajouter, "@I4@", "father", {"birth_date": "1840"})
        self.assertEqual(self.travail.t["revision"], 0)

    def test_attestation_aller_retour(self):
        """Issue #29, décision B : deux familles sans père, une seule attestée."""
        deux = A.replace("1 HUSB @I2@\n", "").replace("1 FAMS @F1@\n1 NOTE", "1 NOTE").replace("1 HUSB @I4@\n1 CHIL @I2@", "1 CHIL @I2@")
        deux = deux.replace("1 FAMS @F2@\n", "")
        self.ged.write_bytes(deux.encode())
        self.travail = arbre.Travail.creer(self.d / "u.json", self.ged)
        nombre = len(self.personnes())
        self.refus("ar_proof_needed", self.plan().attester, "@I1@", "father", "  ")
        self.noter(self.plan().attester("@I1@", "father", "acte fictif 3E 9, vue 2"))
        self.assertEqual(len(self.personnes()), nombre)
        sortie = self.d / "b.ged"
        arbre.exporter(self.travail, sortie)
        relu = disque.lire_gedcom(sortie)  # le GEDCOM seul suffit
        self.assertEqual(relu["@I1@"]["attest"], {"1": ["acte fictif 3E 9, vue 2"]})
        self.assertNotIn("attest", relu["@I2@"])
        self.assertIn("2 _ANCS_UNKNOWN HUSB\n3 _ANCS_SOURCE acte fictif 3E 9, vue 2", sortie.read_text("utf-8"))
        # Réimport renuméroté : attestation intégrée, sans doublon.
        self.appliquer_maj(renumerote(sortie.read_text("utf-8")))
        self.assertEqual(self.travail.t["attestations"], [])
        self.assertEqual(self.enrichi()[0].octets().decode().count("_ANCS_UNKNOWN"), 1)
        # Retrait d'une attestation venue du fichier.
        self.noter(self.plan().retirer_attestation("@I41@", "father"))
        self.assertNotIn("_ANCS", self.enrichi()[0].octets().decode())

    def test_attestation_conservee_a_la_mise_a_jour_et_conflit(self):
        self.noter(self.plan().attester("@I4@", "mother", "acte fictif"))
        famille = len(arbre.Gedcom(self.enrichi()[0].octets()).index("FAM"))
        self.appliquer_maj(renumerote(A))
        self.assertEqual(self.personnes()["@I44@"]["attest"], {"2": ["acte fictif"]})
        self.assertEqual(len(self.enrichi()[0].index("FAM")), famille)
        self.noter(self.plan().ajouter("@I44@", "mother", {"given": "Ida", "surname": "Essai"}))
        p = self.personnes()
        self.assertEqual(p["@I44@"]["attest"], {"2": ["acte fictif"]})  # provenance non écrasée
        page = disque.construire(p, ["@I41@"], True, "", "fr", [], disque.charger_historique(), carnet_page=False)[0]
        self.assertIn('"pc": 2', page)
        self.assertNotIn('"pi": ', page)

    def test_attestation_en_sortie_masquee(self):
        self.noter(self.plan().attester("@I4@", "mother", "acte fictif"))
        self.noter(self.plan().attester("@I2@", "mother", "autre acte"))
        p = self.personnes()
        for i in ("@I1@", "@I4@", "@I2@"):
            page = disque.construire(p, [i], False, "", "fr", [], disque.charger_historique(), carnet_page=False)[0]
            self.assertNotIn("acte fictif", page)
            self.assertNotIn("autre acte", page)

    def test_attestation_propre_a_sa_famille(self):
        """Un enfant dans deux familles : l'attestation de l'une ne ferme rien dans l'autre."""
        for role, tag, parent, sexe in (("father", "HUSB", "WIFE", "F"), ("mother", "WIFE", "HUSB", "M")):
            chiffre = "1" if role == "father" else "2"
            for attestee, ordre in ((a, o) for a in ("@F1@", "@F2@") for o in (("@F1@", "@F2@"), ("@F2@", "@F1@"))):
                lignes = ["0 HEAD", "1 CHAR UTF-8", "0 @I1@ INDI", "1 NAME Zoé /Essai/", "1 BIRT", "2 DATE 1850"]
                for f in ordre:
                    lignes.append("1 FAMC " + f)
                    if f == attestee:
                        lignes += [f"2 _ANCS_UNKNOWN {tag}", "3 _ANCS_SOURCE acte " + f]
                for n, f in ((2, "@F1@"), (3, "@F2@")):
                    lignes += [f"0 @I{n}@ INDI", f"1 NAME Parent{n} /Essai/", "1 SEX " + sexe, "1 BIRT", f"2 DATE 18{n}0",
                               "1 FAMS " + f, f"0 {f} FAM", f"1 {parent} @I{n}@", "1 CHIL @I1@"]
                self.ged.write_bytes(("\n".join(lignes + ["0 TRLR"]) + "\n").encode())
                attendu = {chiffre: ["acte " + attestee]} if attestee == ordre[0] else None
                self.assertEqual(disque.lire_gedcom(self.ged)["@I1@"].get("attest"), attendu, (role, attestee, ordre))
            # Saisie sur la famille affichée, puis mise à jour qui inverse l'ordre : elle ne change pas de famille.
            self.ged.write_bytes("\n".join(l for l in lignes + ["0 TRLR", ""] if "_ANCS" not in l).encode())
            self.travail = arbre.Travail.creer(self.d / f"{role}.json", self.ged)
            self.noter(self.plan().attester("@I1@", role, "acte local"))  # famille affichée : F2
            sortie = self.d / f"{role}.ged"
            arbre.exporter(self.travail, sortie)
            self.assertEqual(disque.lire_gedcom(sortie)["@I1@"]["attest"], {chiffre: ["acte local"]})
            inverse = self.ged.read_text("utf-8").replace("1 FAMC @F2@\n1 FAMC @F1@", "1 FAMC @F1@\n1 FAMC @F2@")
            self.appliquer_maj(inverse, meme={self.travail.t["attestations"][0]["child"]: "@I1@"})
            self.assertNotIn("attest", self.personnes()["@I1@"])
            self.assertIn(f"1 FAMC @F2@\n2 _ANCS_UNKNOWN {tag}", self.enrichi()[0].octets().decode())
            self.assertNotIn(f"1 FAMC @F1@\n2 _ANCS", self.enrichi()[0].octets().decode())

    def test_attestation_suit_sa_famille_a_la_mise_a_jour(self):
        """FAMC inversés : l'attestation reste sur F1, ou attend ; jamais de transfert ni de perte."""
        def gedcom(role, ordre, meme_parent, importee=False):
            tag, parent, sexe = ("HUSB", "WIFE", "F") if role == "father" else ("WIFE", "HUSB", "M")
            lignes = ["0 HEAD", "1 CHAR UTF-8", "0 @I1@ INDI", "1 NAME Zoé /Essai/", "1 BIRT", "2 DATE 1850"]
            for f in ordre:
                lignes.append("1 FAMC " + f)
                if importee and f == "@F2@":
                    lignes += [f"2 _ANCS_UNKNOWN {tag}", "3 _ANCS_SOURCE acte local"]
            parents = {"@F1@": "@I2@", "@F2@": "@I2@" if meme_parent else "@I3@"}
            for i in sorted(set(parents.values())):
                lignes += [f"0 {i} INDI", f"1 NAME Parent{i[2]} /Essai/", "1 SEX " + sexe, "1 BIRT", f"2 DATE 18{i[2]}0",
                           *["1 FAMS " + f for f, p in parents.items() if p == i]]
            for f, i in parents.items():
                lignes += [f"0 {f} FAM", f"1 {parent} {i}", "1 CHIL @I1@"]
            return "\n".join(lignes + ["0 TRLR"]) + "\n"

        f1, f2 = ("@F1@", "@F2@"), ("@F2@", "@F1@")
        for n, (role, meme, importee) in enumerate((r, m, i) for r in ("father", "mother")
                                                   for m, i in ((False, False), (True, False), (False, True))):
            with self.subTest(role=role, meme_parent=meme, importee=importee):
                self.ged.write_bytes(gedcom(role, f1, meme).encode())
                self.travail = arbre.Travail.creer(self.d / f"{n}.json", self.ged)
                self.noter(self.plan().attester("@I1@", role, "acte local"))
                enfant = self.travail.t["attestations"][0]["child"]
                self.appliquer_maj(gedcom(role, f2, meme, importee), meme={enfant: "@I1@"})
                self.assertEqual(len(self.travail.t["attestations"]), 1)  # conservée, et relue du disque
                sortie = self.d / f"{n}.ged"
                arbre.exporter(self.travail, sortie)
                relu = arbre.Gedcom(sortie.read_bytes())
                bloc = relu.index("INDI")["@I1@"]
                tag = arbre.ROLES[role]
                self.assertEqual(relu.porte(bloc, "@F1@", tag, "acte local"), not meme)
                self.assertEqual(relu.porte(bloc, "@F2@", tag, "acte local"), importee)
                if meme:
                    self.assertEqual(self.travail.t["attestations"][0]["family"], "?")

    def test_nom_inconnu_ne_prouve_rien(self):
        self.noter(self.plan().ajouter("@I4@", "mother", {"surname": "Inconnu"}))
        self.assertNotIn("attest", self.personnes()["@I4@"])

    def test_corrections_et_preservation(self):
        self.noter(self.plan().modifier("@I4@", {"birth_date": "1872", "birth_place": "Reims, Marne", "death_place": "",
                                                 "surname": "Essay", "given": "Jules"}))
        texte = self.enrichi()[0].octets().decode()
        for attendu in ("2 DATE 1872", "2 PLAC Reims, Marne", "2 DATE ABT 1940", "1 NAME Jules /Essay/", "2 SURN Essay",
                        "2 SOUR @S1@\n3 PAGE cote fictive 3E 12, vue 45", "1 _PERSO valeur", "2 OBJE @M1@",
                        "3 PAGE acte de mariage, vue 7", "1 FILE scans/mariage-fictif.jpg"):
            self.assertIn(attendu, texte)
        for retire in ("Lieuerroné", "2 DATE 1870", "original", "ancestorscope"):
            self.assertNotIn(retire, texte)
        # Effacer la seule date de décès ne ressuscite pas la personne.
        self.noter(self.plan().modifier("@I4@", {"death_date": ""}))
        self.assertTrue(self.personnes()["@I4@"].get("mort"))
        self.refus("nb_nothing", self.plan().modifier, "@I4@", {"birth_date": "1872"})

    def test_export_masque(self):
        sortie = self.d / "masque.ged"
        bilan = arbre.exporter(self.travail, sortie, montrer=False, libelle="Vivant")
        texte = sortie.read_text(encoding="utf-8")
        self.assertEqual(bilan["masked"]["living"], 3)
        for prive in ("Zoé", "Paul", "Léa", "Note privée", "2001"):
            self.assertNotIn(prive, texte)
        self.assertIn("Jules /Essai/", texte)
        self.assertEqual(arbre.Gedcom(sortie.read_bytes()).anomalies(), set())


    def test_export_masque_pieces_indirectes(self):
        """Revue Mac de la PR 25 : rien de ce qu'un vivant atteint ne reste, même par un détour."""
        texte = A.replace("1 CHAR UTF-8\n", "1 CHAR UTF-8\n1 SUBM @U1@\n1 NOTE TEMOIN-ENTETE\n1 FILE TEMOIN-CHEMIN.ged\n")
        # Source propre à un vivant avec média et note ; source S1 partagée avec un mort, avec pièces.
        texte = texte.replace("1 NOTE @N1@", "1 NOTE @N1@\n1 SOUR @S2@\n1 SOUR @S1@\n2 PAGE TEMOIN-PAGE-VIVANT")
        texte = texte.replace("1 TITL Registre fictif", "1 TITL Registre fictif\n1 TEXT TEMOIN-TEXTE\n1 OBJE @M3@")
        texte = texte.replace("0 TRLR", "0 @S2@ SOUR\n1 TITL TEMOIN-SOURCE\n1 OBJE @M2@\n0 @M2@ OBJE\n1 FILE scans/TEMOIN-VIVANT.jpg\n"
                              "1 NOTE @N2@\n0 @N2@ NOTE TEMOIN-NOTE-INDIRECTE\n0 @M3@ OBJE\n1 FILE TEMOIN-PARTAGE.jpg\n"
                              "0 @N9@ NOTE TEMOIN-ORPHELIN\n0 @U1@ SUBM\n1 NAME TEMOIN-DEPOSANT\n1 ADDR TEMOIN-ADRESSE\n0 TRLR")
        self.ged.write_text(texte, encoding="utf-8")
        travail = arbre.Travail.creer(self.d / "p.json", self.ged)
        sortie = self.d / "public.ged"
        arbre.exporter(travail, sortie, montrer=False)
        public = sortie.read_text(encoding="utf-8")
        self.assertNotIn("TEMOIN", public)
        for absent in ("@M2@", "@M3@", "@S2@", "@N2@", "@N9@"):
            self.assertNotIn(absent, public)
        # La citation légitime du mort et le média propre au mariage restent.
        for present in ("0 @S1@ SOUR", "1 TITL Registre fictif", "3 PAGE cote fictive 3E 12, vue 45",
                        "3 PAGE acte de mariage, vue 7", "1 FILE scans/mariage-fictif.jpg", "1 SUBM @U1@"):
            self.assertIn(present, public)
        cites = set(re.findall(r"^\d+ \w+ (@\w+@)$", public, re.M))
        self.assertLessEqual(cites, set(re.findall(r"^0 (@\w+@)", public, re.M)))


    def test_export_masque_sous_niveaux_d_une_source_partagee(self):
        """Seconde revue Mac de la PR 25 : une note sous le dépôt d'une source partagée."""
        texte = A.replace("1 NOTE @N1@", "1 NOTE @N1@\n1 SOUR @S1@\n1 SOUR @S3@")
        texte = texte.replace("1 TITL Registre fictif", "1 TITL Registre fictif\n2 CONT suite publique\n2 NOTE TEMOIN-TITRE\n"
                              "1 REPO @R1@\n2 NOTE TEMOIN-DEPOT\n2 NOTE @N5@\n2 CALN 3E 12\n3 MEDI book\n3 NOTE TEMOIN-COTE")
        # S3 n'est citée que par un défunt en plus du vivant ; S4, témoin exclusivement public.
        texte = texte.replace("2 PLAC Reims\n", "2 PLAC Reims\n2 SOUR @S4@\n")
        texte = texte.replace("0 TRLR", "0 @S3@ SOUR\n1 TITL Autre registre\n0 @S4@ SOUR\n1 TITL Public\n1 REPO @R1@\n"
                              "2 NOTE note publique conservee\n0 @R1@ REPO\n1 NAME Depot\n1 NOTE TEMOIN-FICHE-DEPOT\n"
                              "0 @N5@ NOTE TEMOIN-NOTE-REFERENCEE\n0 TRLR")
        self.ged.write_text(texte, encoding="utf-8")
        travail = arbre.Travail.creer(self.d / "p.json", self.ged)
        sortie = self.d / "public.ged"
        arbre.exporter(travail, sortie, montrer=False)
        public = sortie.read_text(encoding="utf-8")
        self.assertNotIn("TEMOIN", public)
        self.assertNotIn("@N5@", public)
        for present in ("2 CONT suite publique", "1 REPO @R1@", "2 CALN 3E 12", "3 MEDI book", "1 NAME Depot",
                        "2 NOTE note publique conservee"):
            self.assertIn(present, public)


class MiseAJour(Base):
    def test_trois_versions_de_la_date(self):
        self.noter(self.plan().modifier("@I4@", {"birth_date": "1872", "death_place": ""}))
        identite = self.travail.t["corrections"][0]["person"]
        _, bilan, _ = self.maj(renumerote(A))  # réimport de l'ancienne valeur
        self.assertEqual(bilan["conflicts"], [])
        self.appliquer_maj(renumerote(A))
        self.assertEqual(self.personnes()["@I44@"]["nDATE"], "1872")
        self.assertNotIn("dPLAC", self.personnes()["@I44@"])
        # Divergence : la valeur locale reste, le choix est demandé.
        v73 = renumerote(A).replace("2 DATE 1870", "2 DATE 1873")
        bilan = self.appliquer_maj(v73)
        self.assertEqual([c[2:] for c in bilan["conflicts"]], [("birth_date", "1870", "1872", "1873")])
        self.assertEqual(self.personnes()["@I44@"]["nDATE"], "1872")
        self.assertEqual(len(self.travail.t["conflicts"]), 1)
        self.appliquer_maj(v73, choix={identite + ".birth_date": "local"})
        self.assertEqual(self.travail.t["conflicts"], [])
        # La source intègre la correction : plus rien à garder.
        self.appliquer_maj(renumerote(A).replace("2 DATE 1870", "2 DATE 1872"))
        self.assertEqual([c["field"] for c in self.travail.t["corrections"]], ["death_place"])

    def test_choix_importe_et_champ_independant(self):
        self.noter(self.plan().modifier("@I4@", {"birth_date": "1872"}))
        identite = self.travail.t["corrections"][0]["person"]
        nouveau = A.replace("2 DATE 1870", "2 DATE 1873").replace("2 PLAC Reims", "2 PLAC Épernay")
        self.appliquer_maj(nouveau, choix={identite + ".birth_date": "imported"})
        self.assertEqual(self.personnes()["@I4@"]["nDATE"], "1873")
        self.assertEqual(self.personnes()["@I4@"]["nPLAC"], "Épernay")

    def test_qualificatif_different_est_un_conflit(self):
        self.noter(self.plan().modifier("@I4@", {"birth_date": "vers 1872"}))
        _, bilan, _ = self.maj(A.replace("2 DATE 1870", "2 DATE 1872"))
        self.assertEqual(len(bilan["conflicts"]), 1)

    def test_ajout_reapparu_sans_doublon(self):
        self.noter(self.plan().ajouter("@I4@", "father", {"given": "Ancel", "surname": "Essai", "birth_date": "1840"}))
        # Export B relu par le logiciel d'origine, qui renumérote.
        b = self.d / "b.ged"
        arbre.exporter(self.travail, b)
        c = renumerote(b.read_text(encoding="utf-8"))
        _, bilan, _ = self.maj(c)
        self.assertEqual(len(bilan["merged"]), 1)  # reconnu par son identifiant persistant
        self.appliquer_maj(c)
        self.assertEqual(len(self.personnes()), 5)
        self.assertEqual((self.travail.t["added"], self.travail.t["links"]), ([], []))

    def test_ajout_reapparu_sans_identifiant(self):
        self.noter(self.plan().ajouter("@I4@", "father", {"given": "Ancel", "surname": "Essai", "birth_date": "1840"}))
        identite = self.travail.t["added"][0]["id"]
        c = A.replace("1 _PERSO", "1 FAMC @F9@\n1 _PERSO").replace(
            "0 TRLR", "0 @I9@ INDI\n1 NAME Ancel /Essai/\n1 SEX M\n1 BIRT\n2 DATE 1841\n1 FAMS @F9@\n"
                      "0 @F9@ FAM\n1 HUSB @I9@\n1 CHIL @I4@\n0 TRLR")
        t, bilan, _ = self.maj(c)
        self.assertEqual([u[0] for u in bilan["undecided"]], [identite])
        self.assertEqual(self.travail.t["revision"], 1)
        bilan = self.appliquer_maj(c, meme={identite: "@I9@"})
        self.assertEqual(len(self.personnes()), 5)
        self.assertEqual(self.personnes()["@I9@"]["nDATE"], "1840")  # la saisie locale reste, l'écart est signalé
        self.assertEqual(self.travail.t["conflicts"][0]["incoming"], "1841")

    def test_ajout_absent_preserve_et_homonyme(self):
        self.noter(self.plan().ajouter("@I4@", "father", {"given": "Ancel", "surname": "Essai"}))
        nouveau = A.replace("0 TRLR", "0 @I8@ INDI\n1 NAME Jules /Essai/\n1 SEX M\n1 BIRT\n2 DATE 1899\n0 TRLR")
        bilan = self.appliquer_maj(nouveau)
        self.assertEqual(bilan["new"], ["@I8@"])
        p = self.personnes()
        self.assertEqual(p[p["@I4@"]["parents"][0]]["nom"], "Ancel Essai")
        self.assertNotIn("nom", p["@I8@"].get("parents", []))
        # Deuxième import identique : aucun changement.
        t, bilan, _ = self.maj(nouveau)
        self.assertEqual(t, self.travail.t)

    def test_reference_d_ajout_reprise_par_la_source(self):
        self.noter(self.plan().ajouter("@I4@", "father", {"given": "Ancel", "surname": "Essai"}))
        pris = self.travail.t["added"][0]["xref"]
        self.appliquer_maj(A.replace("0 TRLR", f"0 {pris} INDI\n1 NAME Autre /Personne/\n0 TRLR"))
        ancel = next(x for x, p in self.personnes().items() if p["nom"] == "Ancel Essai")
        self.assertNotEqual(ancel, pris)
        self.noter(self.plan().modifier(ancel, {"birth_date": "1840"}))
        self.noter(self.plan().ajouter(ancel, "mother", {"surname": "Aïeule"}))
        self.assertEqual(self.personnes()[ancel]["nDATE"], "1840")
        self.assertNotIn("nDATE", self.personnes()[pris])

    def test_parent_importe_different(self):
        self.noter(self.plan().ajouter("@I4@", "father", {"given": "Ancel", "surname": "Essai"}))
        nouveau = A.replace("1 _PERSO", "1 FAMC @F9@\n1 _PERSO").replace(
            "0 TRLR", "0 @I9@ INDI\n1 NAME Bruno /Autre/\n1 SEX M\n1 FAMS @F9@\n0 @F9@ FAM\n1 HUSB @I9@\n1 CHIL @I4@\n0 TRLR")
        _, bilan, _ = self.maj(nouveau)
        cle = bilan["undecided"][0][0]
        self.assertTrue(cle.endswith(".father"))
        self.appliquer_maj(nouveau, choix={cle: "local"})
        p = self.personnes()
        self.assertEqual([p[q]["nom"] for q in p["@I4@"]["parents"]], ["Ancel Essai"])
        self.assertEqual(arbre.Gedcom(self.enrichi()[0].octets()).anomalies(), set())

    def test_autre_arbre_tronque_et_restauration(self):
        self.noter(self.plan().modifier("@I4@", {"birth_date": "1872"}))
        autre = "0 HEAD\n0 @I1@ INDI\n1 NAME Autre /Arbre/\n0 TRLR\n"
        self.refus("ar_other_tree", self.maj, autre)
        self.refus("ar_truncated", self.maj, A[:200])
        avant = self.travail.avant
        t, _, _ = self.maj(renumerote(A))
        arbre.garder_source(self.travail.chemin, renumerote(A).encode())
        copie = self.travail.enregistrer(t)
        self.assertEqual(copie.read_bytes(), avant)
        ancien = json.loads(copie.read_text(encoding="utf-8"))
        self.assertTrue(arbre.copie_source(self.travail.chemin, ancien["source"]["sha256"]).exists())


class Ligne(unittest.TestCase):
    """Parcours complet en ligne de commande, avec le disque et un carnet actif."""

    def test_parcours(self):
        with tempfile.TemporaryDirectory() as nom:
            d = pathlib.Path(nom)
            for f in KIT:
                source = RACINE / f
                (shutil.copytree if source.is_dir() else shutil.copyfile)(source, d / f)
            (d / "a.ged").write_text(A, encoding="utf-8")
            (d / "reglages.json").write_text(json.dumps({"centre": "@I1@", "coffre_obsidian": ""}), encoding="utf-8")

            def cli(script, *args):
                r = subprocess.run([sys.executable, "-X", "utf8", script, *args], cwd=d, text=True, encoding="utf-8",
                                   capture_output=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                return r.stdout

            ajout = ("ajouter", "@I4@", "pere", "--prenoms", "Ancel", "--nom", "Essai")
            cli("arbre.py", *ajout)
            self.assertNotIn("Ancel", json.dumps(json.loads((d / "mon-arbre.ancestorscope-tree.json").read_text("utf-8"))))
            cli("arbre.py", *ajout, "--appliquer")
            # Carnet actif : une enquête sur Jules suit sa correction puis la renumérotation.
            t = arbre.Travail(d / "mon-arbre.ancestorscope-tree.json")
            personnes = arbre.personnes_de(arbre.appliquer(t.base, t.t)[0])
            c = carnet.vide()
            uniques = carnet.identifiants_uniques(personnes)
            gens = [carnet.fiche_personne(personnes, x, n, uniques) for x, n in (("@I1@", "c"), ("@I4@", "j"))]
            c["trees"] = [{"id": "arbre", "people": gens, "centres": ["c"]}]
            c["investigations"] = [{"id": "e", "tree": "arbre", "centre": "c", "person": "j", "path": "00",
                                    "statuses": ["check"], "reasons": [], "fields": {"objective": "BUT FICTIF"}}]
            (d / "s.json").write_bytes(carnet.encoder(carnet.horodate(c, 1)))
            cli("carnet.py", "activer", "s.json")
            cli("arbre.py", "modifier", "@I4@", "--naissance", "1872", "--appliquer")
            self.assertIn("BUT FICTIF", self.disque(d))
            cli("arbre.py", "exporter", "b.ged")
            (d / "c.ged").write_text(renumerote((d / "b.ged").read_text("utf-8")), encoding="utf-8")
            cli("arbre.py", "mettre-a-jour", "c.ged", "--appliquer")
            self.assertEqual(json.loads((d / "reglages.json").read_text("utf-8"))["centre"], "@I41@")
            page = self.disque(d)
            self.assertIn("BUT FICTIF", page)
            self.assertIn("Ancel Essai", page)
            self.assertIn("Essai", cli("arbre.py", "status", "--en") + cli("arbre.py", "find", "essai"))

    def test_reglages_mal_types_sans_trace(self):
        with tempfile.TemporaryDirectory() as nom:
            d = pathlib.Path(nom)
            for f in KIT:
                source = RACINE / f
                (shutil.copytree if source.is_dir() else shutil.copyfile)(source, d / f)
            (d / "a.ged").write_text(A, encoding="utf-8")
            for contenu in ('{"langue":[]}', '{"langue":{}}', "[]", "{", '{"centre":[]}', '{"arbre_travail":3}',
                            '{"centre":"@I1@","centres_recherche":3}'):
                for arguments in (("--help",), ("etat",)):
                    with self.subTest(contenu=contenu, arguments=arguments):
                        (d / "reglages.json").write_text(contenu, encoding="utf-8")
                        r = subprocess.run([sys.executable, "-X", "utf8", "arbre.py", *arguments], cwd=d, text=True,
                                           encoding="utf-8", capture_output=True, timeout=60)
                        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def disque(self, d):
        r = lancer(d)
        self.assertEqual(r.returncode, 0, r.stderr)
        return (d / "disque.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
