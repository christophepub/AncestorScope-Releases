"""Sources et pièces (issue #35). Données fictives, dossiers temporaires."""
import json, pathlib, sys, tempfile, unittest

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))
import arbre, carnet, disque, preuves  # noqa: E402
from test_arbre import A, renumerote  # noqa: E402
from test_unit import kit, lancer  # noqa: E402


def saisie(titre, **champs):
    return {"title": titre, **champs}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = pathlib.Path(self.tmp.name)

    def travail(self, contenu=A, nom="t"):
        (self.d / f"{nom}.ged").write_text(contenu, encoding="utf-8")
        return arbre.Travail.creer(self.d / f"{nom}.json", self.d / f"{nom}.ged")

    def citer(self, travail, xref, kind, citation, conjoint="", piece=None):
        plan = arbre.Plan(travail)
        if piece:
            reference, copie = arbre.preparer_piece(travail.chemin, *piece)
            arbre.garder_piece(copie, piece[1])
            citation = {**citation, "media": [{"file": reference, "title": piece[0]}]}
        plan.citer(xref, kind, citation, conjoint)
        travail.enregistrer(plan.t)
        return travail

    def faits(self, doc_ou_travail):
        doc = doc_ou_travail
        if isinstance(doc, arbre.Travail):
            doc = arbre.appliquer(doc.base, doc.t)[0]
        return preuves.faits(doc)

    def fait(self, doc_ou_travail, xref, kind):
        return next(f for f in self.faits(doc_ou_travail).get(xref, []) if f["kind"] == kind)

    def recette(self):
        """Deux citations divergentes sur une date, un scan sur un mariage, une pièce indisponible."""
        t = self.travail()
        self.citer(t, "@I4@", "birth", saisie("Acte de naissance fictif", repository="Archives fictives", call="3 E 7",
                                             page="vue 12", says_date="1870", transcription="né ce jour\nà midi",
                                             analysis="original", quality="3"))
        self.citer(t, "@I4@", "birth", saisie("Recensement fictif", says_date="1872", quality="1",
                                             media=[{"file": "scans/absent.jpg", "title": ""}]))
        self.citer(t, "@I2@", "marriage", saisie("Registre des mariages fictif", call="5 M 2", page="vue 44"),
                   piece=("scan.jpg", b"scan fictif"))
        return t


class Citations(Base):
    def test_gedcom_seul_relit_source_vue_et_piece(self):
        doc = arbre.Gedcom(A.encode())
        mariage = self.fait(doc, "@I4@", "marriage")
        (c, _), = mariage["citations"]
        self.assertEqual((c["title"], c["page"], mariage["media"][0]["file"]),
                         ("Registre fictif", "acte de mariage, vue 7", "scans/mariage-fictif.jpg"))

    def test_divergences_cote_a_cote_et_etat_des_pieces(self):
        t = self.recette()
        t = arbre.Travail(t.chemin)  # réouverture hors ligne
        doc, refs, attente = arbre.appliquer(t.base, t.t)
        self.assertEqual(attente, [])
        page = preuves.pour_page(doc, (self.d,), self.d, arbre.locales(doc, refs, t.t))
        naissance = next(f for f in page["@I4@"] if f["kind"] == "birth")
        self.assertTrue(naissance["conflict"])
        self.assertEqual([c["says_date"] for c in naissance["citations"] if "says_date" in c], ["1870", "1872"])
        ajoutee = next(c for c in naissance["citations"] if c["title"] == "Acte de naissance fictif")
        self.assertEqual((ajoutee["call"], ajoutee["page"], ajoutee["transcription"]), ("3 E 7", "vue 12", "né ce jour\nà midi"))
        self.assertIn("id", ajoutee)
        self.assertNotIn("id", naissance["citations"][0])  # celle du GEDCOM d'origine ne se retire pas ici
        self.assertEqual(naissance["citations"][-1]["media"][0]["e"], "missing")
        mariage = next(f for f in page["@I2@"] if f["kind"] == "marriage")
        (scan,) = mariage["citations"][0]["media"]
        self.assertEqual(scan["e"], "available")
        self.assertTrue((self.d / scan["h"]).is_file())
        # La date enregistrée ne change jamais toute seule.
        self.assertEqual(arbre.personnes_de(doc)["@I4@"]["nDATE"], "1870")

    def test_une_source_et_une_piece_reutilisees_sans_doublon(self):
        t = self.travail()
        source = saisie("Registre commun", repository="Dépôt fictif", call="1 E 1")
        for xref, kind in (("@I4@", "birth"), ("@I4@", "death")):
            self.citer(t, xref, kind, source, piece=("acte.pdf", b"meme contenu"))
        doc = arbre.appliquer(t.base, t.t)[0]
        texte = doc.octets().decode()
        self.assertEqual(texte.count("TITL Registre commun"), 1)
        self.assertEqual(texte.count("NAME Dépôt fictif"), 1)
        self.assertEqual(texte.count(".pieces/"), 1)
        self.assertEqual(len(list(arbre.dossier_pieces(t.chemin).iterdir())), 1)
        self.assertEqual(doc.anomalies(), set())

    def test_filiation_par_enfant_famille_et_role(self):
        t = self.travail()
        self.citer(t, "@I2@", "father", saisie("Acte de naissance de Paul"))
        fait = self.fait(t, "@I2@", "father")
        self.assertEqual((fait["family"], fait["other"]), ("@F2@", "@I4@"))
        self.assertIn("2 _ANCS_CITE HUSB", arbre.appliquer(t.base, t.t)[0].octets().decode())
        with self.assertRaises(carnet.Refus):  # pas de mère : rien à sourcer
            arbre.Plan(t).citer("@I2@", "mother", saisie("x"))

    def test_saisies_refusees(self):
        t = self.travail()
        for kind, champs, cle in (("birth", {}, "ar_source_needed"), ("death", saisie("x"), None),
                                  ("birth", saisie("x", quality="9"), "ar_bad_value"),
                                  ("birth", saisie("x", says_date="bientôt"), "ar_bad_date"),
                                  ("birth", saisie("x", page="a\n0 @I9@ INDI"), "ar_bad_value")):
            xref = "@I4@" if kind != "death" else "@I2@"  # I2 n'a pas de décès
            with self.subTest(kind=kind, champs=champs), self.assertRaises(carnet.Refus) as e:
                arbre.Plan(t).citer(xref, kind, champs)
            self.assertEqual(e.exception.cle, cle or "ar_no_event")
        for adresse in ("javascript:alert(1)", "file:///etc/passwd", "http://", "https://a b"):
            with self.subTest(adresse), self.assertRaises(carnet.Refus):
                preuves.lien(adresse)
        for nom, contenu in (("page.html", b"x"), ("image.svg", b"x"), ("vide.jpg", b"")):
            with self.subTest(nom), self.assertRaises(carnet.Refus):
                arbre.preparer_piece(t.chemin, nom, contenu)
        self.assertEqual(t.t["citations"], [])

    def test_texte_long_arobases_et_lignes(self):
        t = self.travail()
        texte = ("mot " * 120 + "a" * 450 + " courriel@exemple.invalid @S1@\n\nfin").strip()
        self.citer(t, "@I4@", "birth", saisie("@ titre", transcription=texte, analysis="@S1@"))
        doc = arbre.appliquer(t.base, t.t)[0]
        relu = arbre.Gedcom(doc.octets())
        c = next(c for c, _ in self.fait(relu, "@I4@", "birth")["citations"] if c["title"] == "@ titre")
        self.assertEqual((c["transcription"], c["analysis"]), (texte, "@S1@"))
        self.assertTrue(all(len(l) <= 255 for l in doc.octets().decode().splitlines()))

    def test_retirer_un_ajout(self):
        t = self.travail()
        self.citer(t, "@I4@", "birth", saisie("À retirer"))
        plan = arbre.Plan(t).retirer_citation(t.t["citations"][0]["id"])
        t.enregistrer(plan.t)
        self.assertNotIn("À retirer", arbre.appliquer(t.base, t.t)[0].octets().decode())

    def test_fichier_de_travail_anterieur_accepte(self):
        t = self.travail()
        ancien = {k: v for k, v in t.t.items() if k != "citations"}
        t.chemin.write_text(json.dumps(ancien), encoding="utf-8")
        self.assertEqual(arbre.Travail(t.chemin).t["citations"], [])


class MiseAJourEtExport(Base):
    def verifier_recette(self, doc, refs=lambda x: x):
        self.assertEqual(len(self.fait(doc, refs("@I4@"), "birth")["citations"]), 3)
        (c, _), = self.fait(doc, refs("@I2@"), "marriage")["citations"]
        self.assertEqual((c["call"], c["page"]), ("5 M 2", "vue 44"))

    def test_reimport_dans_un_arbre_vierge(self):
        t = self.recette()
        arbre.exporter(t, self.d / "export.ged")
        vierge = arbre.Gedcom((self.d / "export.ged").read_bytes())
        self.verifier_recette(vierge)
        self.assertEqual(vierge.anomalies(), set())
        # La pièce est une référence : elle n'est pas dans le GEDCOM, et « indisponible » sans le dossier.
        ailleurs = self.d / "ailleurs"
        ailleurs.mkdir()
        page = preuves.pour_page(vierge, (ailleurs,), ailleurs)
        mariage = next(f for f in page["@I2@"] if f["kind"] == "marriage")
        self.assertEqual(mariage["citations"][0]["media"][0]["e"], "missing")

    def maj(self, t, contenu, **options):
        nouveau, bilan, suivies = arbre.mettre_a_jour(t, contenu.encode("utf-8"), **options)
        arbre.garder_source(t.chemin, contenu.encode("utf-8"))
        t.enregistrer(nouveau)
        return bilan

    def test_mise_a_jour_renumerotee_et_reimport_de_son_propre_export(self):
        t = self.recette()
        self.citer(t, "@I2@", "father", saisie("Preuve de filiation fictive"))
        self.maj(t, renumerote(A))
        doc, _, attente = arbre.appliquer(t.base, t.t)
        self.assertEqual(attente, [])
        self.verifier_recette(doc, lambda x: x.replace("@I", "@I4"))
        self.assertEqual(self.fait(doc, "@I42@", "father")["other"], "@I44@")
        arbre.exporter(t, self.d / "export.ged")
        self.maj(t, (self.d / "export.ged").read_text(encoding="utf-8"))
        self.assertEqual(t.t["citations"], [])  # reprises par la source : pas de doublon
        self.verifier_recette(arbre.appliquer(t.base, t.t)[0], lambda x: x.replace("@I", "@I4"))

    def test_filiation_jamais_transferee_a_un_autre_parent(self):
        t = self.travail()
        self.citer(t, "@I2@", "father", saisie("Preuve pour Jules"))
        autre = A.replace("1 HUSB @I4@\n1 CHIL @I2@", "1 HUSB @I9@\n1 CHIL @I2@").replace(
            "0 @F1@ FAM", "0 @I9@ INDI\n1 NAME Autre /Père/\n1 SEX M\n1 FAMS @F2@\n0 @F1@ FAM").replace("1 FAMS @F2@\n1 FAMS @F3@", "1 FAMS @F3@")
        self.maj(t, autre)
        doc, _, attente = arbre.appliquer(t.base, t.t)
        self.assertEqual([g for g, _ in attente], ["citation"])
        self.assertNotIn("Preuve pour Jules", doc.octets().decode())
        self.assertEqual(len(t.t["citations"]), 1)  # gardée en attente, pas perdue


# Chaque repère TEMOIN concerne un vivant : I1, I2 (couple F1). PUBLIC : des défunts I3, I4.
CONFIDENTIEL = """0 HEAD
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Vivante /Fictive/
1 SEX F
1 BIRT
2 DATE 2001
1 FAMC @F2@
1 FAMS @F1@
0 @I2@ INDI
1 NAME Vivant /Fictif/
1 SEX M
1 BIRT
2 DATE 1999
1 FAMS @F1@
0 @I3@ INDI
1 NAME PUBLIC-Jules /Essai/
1 SEX M
1 BIRT
2 DATE 1870
1 DEAT Y
1 FAMS @F2@
0 @I4@ INDI
1 NAME PUBLIC-Rose /Essai/
1 SEX F
1 BIRT
2 DATE 1875
1 DEAT Y
1 FAMS @F2@
0 @F1@ FAM
1 HUSB @I2@
1 WIFE @I1@
0 @F2@ FAM
1 HUSB @I3@
1 WIFE @I4@
1 CHIL @I1@
0 TRLR
"""


class Confidentialite(Base):
    def arbre_confidentiel(self):
        t = self.travail(CONFIDENTIEL)
        tous = lambda m: saisie(f"{m}-TITRE", author=f"{m}-AUTEUR", repository=f"{m}-DEPOT", call=f"{m}-COTE",
                                page=f"{m}-VUE", transcription=f"{m}-TEXTE", analysis=f"{m}-ANALYSE", says_place=f"{m}-LIEU",
                                media=[{"file": f"https://exemple.invalid/{m}-LIEN", "title": f"{m}-PIECE"}])
        self.citer(t, "@I3@", "birth", tous("PUBLIC"))
        self.citer(t, "@I1@", "birth", tous("TEMOIN"), piece=("TEMOIN-acte.jpg", b"acte"))
        self.citer(t, "@I1@", "baptism", tous("TEMOIN2"))
        self.citer(t, "@I1@", "marriage", tous("TEMOIN3"))
        self.citer(t, "@I1@", "father", tous("TEMOIN4"))
        return t

    def test_export_sans_les_vivants(self):
        t = self.arbre_confidentiel()
        arbre.exporter(t, self.d / "public.ged", montrer=False)
        public = (self.d / "public.ged").read_text(encoding="utf-8")
        self.assertEqual([l for l in public.splitlines() if "TEMOIN" in l or ".pieces/" in l], [])
        for repere in ("TITRE", "COTE", "VUE", "TEXTE", "ANALYSE", "LIEU", "LIEN", "PIECE", "DEPOT"):
            self.assertIn("PUBLIC-" + repere, public)

    def test_preuve_sur_le_parent_vivant_d_un_defunt(self):
        contenu = CONFIDENTIEL.replace("2 DATE 2001\n", "2 DATE 1900\n1 DEAT Y\n").replace(
            "1 NAME PUBLIC-Jules /Essai/\n1 SEX M\n1 BIRT\n2 DATE 1870\n1 DEAT Y", "1 NAME Père /Vivant/\n1 SEX M\n1 BIRT\n2 DATE 1980")
        t = self.travail(contenu)
        self.citer(t, "@I1@", "father", saisie("TEMOIN-FILIATION", transcription="TEMOIN-TEXTE"))
        arbre.exporter(t, self.d / "public.ged", montrer=False)
        self.assertNotIn("TEMOIN", (self.d / "public.ged").read_text(encoding="utf-8"))

    def test_faits_restreints_et_chemins_locaux_hors_de_la_sortie_publique(self):
        defunt = """0 @I3@ INDI
1 NAME PUBLIC-Jules /Essai/
1 BIRT
2 DATE 1870
2 RESN privacy
2 SOUR TEMOIN-CITATION-DIRECTE
2 SOUR @S1@
3 PAGE TEMOIN-VUE
2 SOUR @S2@
2 OBJE
3 FILE /fiction/TEMOIN-LOCALPATH.jpg
2 OBJE @M1@
1 BAPM
2 DATE 1871
2 SOUR @S1@
3 PAGE PUBLIC-VUE
3 OBJE @M1@
3 OBJE @M2@
3 OBJE @M3@
3 OBJE
4 FILE C:\\Users\\TEMOIN\\acte.jpg
4 TITL TEMOIN-TITRE-DE-CHEMIN
3 OBJE
4 FILE scans/PUBLIC-relatif.jpg
3 OBJE
4 FILE https://exemple.invalid/PUBLIC-lien
1 OCCU TEMOIN-METIER
2 RESN confidential
1 RESI
2 RESN locked
2 PLAC PUBLIC-VERROUILLE
1 DEAT Y
1 FAMS @F1@
0 @I4@ INDI
1 NAME TEMOIN-NOM /TEMOIN/
1 RESN privacy
1 BIRT
2 DATE 1872
1 DEAT Y
1 FAMS @F1@
0 @F1@ FAM
1 HUSB @I3@
1 WIFE @I4@
0 @S1@ SOUR
1 TITL PUBLIC-SOURCE-PARTAGEE
1 NOTE TEMOIN-NOTE-DE-SOURCE-PARTAGEE
0 @S2@ SOUR
1 TITL TEMOIN-SOURCE-SEULE
0 @S3@ SOUR
1 RESN privacy
1 TITL TEMOIN-SOURCE-RESTREINTE
0 @M1@ OBJE
1 FILE TEMOIN-PIECE-PARTAGEE.jpg
0 @M2@ OBJE
1 FILE file:///home/TEMOIN/scan.jpg
2 TITL TEMOIN-TITRE-M2
0 @M3@ OBJE
1 FILE scans/PUBLIC-piece.jpg
"""
        contenu = "0 HEAD\n1 CHAR UTF-8\n" + defunt + "0 TRLR\n"
        contenu = contenu.replace("1 DEAT Y\n1 FAMS", "1 SOUR @S3@\n1 DEAT Y\n1 FAMS", 1)
        t = self.travail(contenu)
        arbre.exporter(t, self.d / "prive.ged")
        self.assertEqual((self.d / "prive.ged").read_bytes(), (self.d / "t.ged").read_bytes())
        arbre.exporter(t, self.d / "public.ged", montrer=False)
        public = (self.d / "public.ged").read_text(encoding="utf-8")
        self.assertEqual([l for l in public.splitlines() if "TEMOIN" in l or "RESN privacy" in l], [])
        for repere in ("PUBLIC-Jules", "PUBLIC-VUE", "PUBLIC-SOURCE-PARTAGEE", "PUBLIC-relatif", "PUBLIC-lien",
                       "PUBLIC-piece", "PUBLIC-VERROUILLE"):
            self.assertIn(repere, public)
        relu = arbre.Gedcom((self.d / "public.ged").read_bytes())
        self.assertEqual(relu.anomalies(), set())
        renvois = {v for b in relu.blocs for l in b[1:] if (v := relu.lire_ligne(l)[3]).startswith("@")}
        self.assertLessEqual(renvois, set(relu.index()))
        self.assertEqual(t.brut, (self.d / "t.ged").read_bytes())

    def test_page_masquee_sans_les_faits_restreints(self):
        def defunt(n, nom, *lignes):
            return f"0 @I{n}@ INDI\n1 NAME {nom} /Essai/\n1 SEX M\n" + "".join(l + "\n" for l in lignes) + "1 DEAT\n2 DATE 1940\n"
        contenu = "0 HEAD\n1 CHAR UTF-8\n" + "".join((
            defunt(1, "PUBLIC-Centre", "1 BIRT", "2 DATE 1871", "2 PLAC TEMOIN-LIEU-NAISSANCE", "2 RESN privacy", "1 FAMC @F1@"),
            defunt(2, "PUBLIC-Pere", "1 BIRT", "2 DATE 1840", "2 PLAC PUBLIC-LIEU",
                   "1 DEAT", "2 RESN confidential", "2 PLAC TEMOIN-LIEU-DECES", "1 FAMS @F1@"),
            defunt(3, "TEMOIN-Fiche", "1 RESN privacy", "1 BIRT", "2 PLAC TEMOIN-LIEU-FICHE", "1 FAMS @F1@"))).replace(
            "1 NAME TEMOIN-Fiche /Essai/\n1 SEX M", "1 NAME TEMOIN-Fiche /Essai/\n1 SEX F") \
            + "0 @F1@ FAM\n1 HUSB @I2@\n1 WIFE @I3@\n1 CHIL @I1@\n0 TRLR\n"
        kit(self.d, contenu, "a.ged")
        for montrer in (True, False):
            (self.d / "reglages.json").write_text(json.dumps(
                {"centre": "@I1@", "langue": "fr", "coffre_obsidian": "", "afficher_vivants": montrer}), encoding="utf-8")
            self.assertEqual(lancer(self.d).returncode, 0)
            page = (self.d / "disque.html").read_text(encoding="utf-8")
            for repere in ("TEMOIN-LIEU-NAISSANCE", "TEMOIN-LIEU-DECES", "TEMOIN-LIEU-FICHE", "TEMOIN-Fiche"):
                self.assertEqual(repere in page, montrer, repere)
            for repere in ("PUBLIC-Centre", "PUBLIC-Pere", "PUBLIC-LIEU"):
                self.assertIn(repere, page)

    def test_page_masquee_sans_aucune_source(self):
        kit(self.d, CONFIDENTIEL, "a.ged")
        reglages = {"centre": "@I1@", "langue": "fr", "coffre_obsidian": "", "arbre_travail": "t.json"}
        t = self.arbre_confidentiel()
        for montrer in (True, False):
            (self.d / "reglages.json").write_text(json.dumps({**reglages, "afficher_vivants": montrer}), encoding="utf-8")
            lancer(self.d)
            page = (self.d / "disque.html").read_text(encoding="utf-8")
            self.assertEqual("TEMOIN-TEXTE" in page, montrer)
            self.assertEqual("PUBLIC-TEXTE" in page, montrer)
            if not montrer:
                self.assertNotIn("TEMOIN", page)
                self.assertNotIn(".pieces/", page)


if __name__ == "__main__":
    unittest.main()
