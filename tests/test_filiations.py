"""Filiations biologique et adoptive (issue #37). Données fictives, dossiers temporaires."""
import json, pathlib, sys, unittest

RACINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "tests"))
import arbre, carnet, disque, preuves  # noqa: E402
from test_preuves import Base, saisie  # noqa: E402

BIO = "1 FAMC @F1@\n2 PEDI birth\n2 _ANCS_UNKNOWN HUSB\n3 _ANCS_SOURCE Acte fictif 12\n"
ADOPTIF = "1 FAMC @F2@\n2 PEDI adopted\n"


def fichier(liens, extra="", enfant="", vivant=()):
    """I1 enfant ; I2 mère biologique (F1) ; I3 père adoptif et I4 son père (F2)."""
    def indi(x, nom, sexe, an, suite=""):
        deces = "" if x in vivant else "1 DEAT Y\n"
        an = 2000 if x in vivant else an
        return f"0 @{x}@ INDI\n1 NAME {nom} /Fictif/\n1 SEX {sexe}\n1 BIRT\n2 DATE {an}\n{deces}{suite}"
    return ("0 HEAD\n1 GEDC\n2 VERS 5.5.1\n1 CHAR UTF-8\n" + indi("I1", "Enfant", "M", 1880, liens + enfant)
            + indi("I2", "Mere", "F", 1855, "1 FAMS @F1@\n") + indi("I3", "Adoptant", "M", 1850, "1 FAMC @F3@\n1 FAMS @F2@\n")
            + indi("I4", "Aieul", "M", 1820, "1 FAMS @F3@\n")
            + "0 @F1@ FAM\n1 WIFE @I2@\n1 CHIL @I1@\n0 @F2@ FAM\n1 HUSB @I3@\n1 CHIL @I1@\n"
            + "0 @F3@ FAM\n1 HUSB @I4@\n1 CHIL @I3@\n" + extra + "0 TRLR\n")


class Lecture(Base):
    def personnes(self, contenu):
        return arbre.personnes_de(arbre.Gedcom(contenu.encode()))

    def test_biologique_par_defaut_quel_que_soit_l_ordre(self):
        for liens in (BIO + ADOPTIF, ADOPTIF + BIO):
            p = self.personnes(fichier(liens))["@I1@"]
            self.assertEqual((p["parents"], p["adoptive"]["parents"]), (["@I2@"], ["@I3@"]))
            self.assertEqual(p["attest"], {"1": ["Acte fictif 12"]})
            self.assertEqual(p["adoptive"]["att"], {})

    def test_nature_jamais_deduite_de_l_ordre(self):
        for liens in ("1 FAMC @F1@\n" + ADOPTIF, ADOPTIF + "1 FAMC @F1@\n"):
            p = self.personnes(fichier(liens))["@I1@"]
            self.assertEqual((p["parents"], p["adoptive"]["parents"]), (["@I2@"], ["@I3@"]))

    def test_accueil_et_hypothese_ni_navigues_ni_requalifies(self):
        for mention in ("2 PEDI foster\n", "2 PEDI hypothetical\n", "2 PEDI sealing\n"):
            p = self.personnes(fichier("1 FAMC @F2@\n" + mention))["@I1@"]
            self.assertEqual((p["parents"], p.get("adoptive"), p.get("vue")), ([], None, None), mention)
        relation = fichier("1 FAMC @F2@\n").replace("1 HUSB @I3@\n1 CHIL @I1@\n", "1 HUSB @I3@\n1 CHIL @I1@\n2 _FREL Foster\n")
        self.assertEqual(self.personnes(relation)["@I1@"]["parents"], [])
        t = self.travail(fichier("1 FAMC @F2@\n2 PEDI foster\n"))
        sortie = self.d / "prive.ged"
        arbre.exporter(t, sortie)
        self.assertIn("2 PEDI foster\n", sortie.read_text(encoding="utf-8"))

    def test_adoption_seule_affichee_comme_telle(self):
        p = self.personnes(fichier("1 FAMC @F2@\n1 ADOP\n2 FAMC @F2@\n3 ADOP HUSB\n"))["@I1@"]
        self.assertEqual((p["parents"], p["vue"]), (["@I3@"], "adopted"))

    def test_adoption_par_un_seul_parent(self):
        """La mère reste dans les deux filiations ; seul le père est adoptif."""
        contenu = fichier("1 FAMC @F2@\n1 ADOP\n2 FAMC @F2@\n3 ADOP HUSB\n").replace(
            "1 HUSB @I3@\n", "1 HUSB @I3@\n1 WIFE @I2@\n")
        p = self.personnes(contenu)["@I1@"]
        self.assertEqual((p["parents"], p["adoptive"]["parents"]), (["@I2@"], ["@I3@", "@I2@"]))

    def test_sans_mention_rien_ne_change(self):
        p = self.personnes(fichier("1 FAMC @F1@\n"))
        self.assertNotIn("famille", p["@I1@"])
        self.assertNotIn("liens", p["@I1@"])


class Outils(Base):
    def plan(self, t, action, *args, **kw):
        plan = arbre.Plan(t)
        getattr(plan, action)(*args, **kw)
        t.enregistrer(plan.t)
        return t

    def personne(self, t, xref="@I1@"):
        return arbre.personnes_de(arbre.appliquer(t.base, t.t)[0])[xref]

    def exporte(self, t, montrer=True, nom="sortie"):
        sortie = self.d / f"{nom}.ged"
        arbre.exporter(t, sortie, montrer)
        return sortie.read_text(encoding="utf-8")


class Travail(Outils):
    def test_certitude_historique_et_retour_apres_export(self):
        t = self.travail(fichier(BIO + ADOPTIF))
        self.plan(t, "qualifier", "@I1@", "mother", certitude="challenged")
        self.plan(t, "qualifier", "@I1@", "father", certitude="proven", adoptive=True)
        self.plan(t, "qualifier", "@I1@", "mother", certitude="disproven")
        p = self.personne(t)
        self.assertEqual(p["liens"]["2"]["certitude"], "disproven")
        self.assertEqual(p["adoptive"]["liens"]["1"]["certitude"], "proven")
        self.assertEqual(p["parents"], ["@I2@"])  # contesté ou réfuté, le lien reste
        self.assertEqual([q["status"] for q in t.t["qualifications"]], ["challenged", "proven", "disproven"])
        relu = arbre.personnes_de(arbre.Gedcom(self.exporte(t).encode()))["@I1@"]
        self.assertEqual((relu["liens"], relu["adoptive"]), (p["liens"], p["adoptive"]))

    def test_certitude_d_un_role_sans_toucher_l_autre(self):
        contenu = fichier("1 FAMC @F2@\n2 PEDI adopted\n").replace("1 HUSB @I3@\n", "1 HUSB @I3@\n1 WIFE @I2@\n")
        t = self.plan(self.travail(contenu), "qualifier", "@I1@", "mother", "birth")
        p = arbre.personnes_de(arbre.Gedcom(self.exporte(t).encode()))["@I1@"]
        self.assertEqual(p["parents"], ["@I2@"])
        self.assertEqual(p["adoptive"]["liens"]["1"]["nature"], "adopted")
        self.assertIn("2 PEDI adopted\n", self.exporte(t, nom="bis"))  # la ligne d'origine reste

    def test_preuve_propre_au_lien_adoptif(self):
        t = self.travail(fichier(BIO + ADOPTIF))
        self.plan(t, "citer", "@I1@", "father", saisie("Jugement fictif"), adoptive=True)
        fait = next(f for f in preuves.faits(arbre.appliquer(t.base, t.t)[0])["@I1@"] if f["kind"] == "father")
        self.assertEqual((fait["other"], fait["family"]), ("@I3@", "@F2@"))

    def test_ajouter_un_pere_adoptif_puis_biologique(self):
        t = self.travail(fichier("1 FAMC @F1@\n").replace("0 @F2@ FAM\n1 HUSB @I3@\n1 CHIL @I1@\n", "0 @F2@ FAM\n1 HUSB @I3@\n"))
        self.plan(t, "relier", "@I1@", "father", "@I3@", "adopted")
        p = self.personne(t)
        self.assertEqual((p["parents"], p["adoptive"]["parents"]), (["@I2@"], ["@I3@"]))
        self.plan(t, "ajouter", "@I1@", "father", {"given": "Geniteur", "surname": "Fictif"}, nature="birth")
        p = self.personne(t)
        self.assertEqual((len(p["parents"]), p["adoptive"]["parents"]), (2, ["@I3@"]))
        relu = arbre.personnes_de(arbre.Gedcom(self.exporte(t).encode()))["@I1@"]
        self.assertEqual((len(relu["parents"]), relu["adoptive"]["parents"]), (2, ["@I3@"]))

    def test_attester_sur_la_filiation_biologique_d_un_adopte(self):
        t = self.travail(fichier("1 FAMC @F2@\n2 PEDI adopted\n"))
        self.plan(t, "attester", "@I1@", "father", "Acte fictif 3")
        p = self.personne(t)
        self.assertEqual((p["parents"], p["attest"], p["adoptive"]["parents"]), ([], {"1": ["Acte fictif 3"]}, ["@I3@"]))
        self.assertNotIn("2 _ANCS_UNKNOWN HUSB", self.exporte(t).split("1 FAMC @F2@")[1].split("1 FAMC")[0])

    def test_mise_a_jour_renumerotee_et_ordre_inverse(self):
        t = self.travail(fichier(BIO + ADOPTIF))
        self.plan(t, "qualifier", "@I1@", "father", certitude="challenged", adoptive=True)
        neuf = fichier(ADOPTIF + BIO)
        for a, b in (("@I1@", "@P1@"), ("@I2@", "@P2@"), ("@I3@", "@P3@"), ("@F1@", "@G1@"), ("@F2@", "@G2@")):
            neuf = neuf.replace(a, b)
        propose, bilan, suivies = arbre.mettre_a_jour(t, neuf.encode())
        self.assertEqual(bilan["undecided"], [])
        doc, _, attente = arbre.appliquer(arbre.Gedcom(neuf.encode()), propose)
        self.assertEqual(attente, [])
        p = arbre.personnes_de(doc)["@P1@"]
        self.assertEqual((p["parents"], p["adoptive"]["parents"]), (["@P2@"], ["@P3@"]))
        self.assertEqual(p["adoptive"]["liens"]["1"]["certitude"], "challenged")


class Confidentialite(Outils):
    """Une adoption ou sa preuve ne dit rien d'un vivant : textes repères sur chaque emplacement."""
    REPERES = ("1 ADOP\n2 DATE 1 JAN 1881\n2 PLAC REPERE-LIEU\n2 SOUR @S1@\n3 PAGE REPERE-PAGE\n2 NOTE REPERE-NOTE\n"
               "2 FAMC @F2@\n3 ADOP HUSB\n")
    SOURCE = "0 @S1@ SOUR\n1 TITL REPERE-TITRE\n1 TEXT REPERE-TEXTE\n"

    def contenu(self, vivant):
        liens = (BIO + "1 FAMC @F2@\n2 PEDI adopted\n2 STAT challenged\n2 _ANCS_CITE HUSB\n3 SOUR REPERE-CITATION\n"
                 "4 PAGE REPERE-VUE\n")
        return fichier(liens, extra=self.SOURCE, enfant=self.REPERES, vivant=vivant)

    def test_export_sans_les_vivants(self):
        for vivant in (("I1",), ("I3",), ("I2",)):
            t = self.travail(self.contenu(vivant), "v" + vivant[0])
            prive = self.exporte(t, nom="prive-" + vivant[0])
            self.assertIn("REPERE-CITATION", prive)
            public = self.exporte(t, False, "public-" + vivant[0])
            for repere in ("REPERE", "ADOP", "PEDI", "_ANCS_LINK", "_ANCS_CITE", "STAT", "1881"):
                self.assertNotIn(repere, public, (vivant, repere))
            # Le lien adoptif est retiré entier : rien ne le fait passer pour biologique.
            relu = arbre.personnes_de(arbre.Gedcom(public.encode()))["@I1@"]
            self.assertNotIn("@I3@", relu["parents"], vivant)
            self.assertNotIn("adoptive", relu)

    def test_adoption_designee_par_le_seul_evenement(self):
        """Sans ligne FAMC : la date et le lieu de l'adoption ne sortent pas pour autant."""
        public = self.exporte(self.travail(fichier("1 FAMC @F1@\n", extra=self.SOURCE, enfant=self.REPERES,
                                                   vivant=("I3",))), False)
        for repere in ("REPERE", "ADOP", "1881"):
            self.assertNotIn(repere, public)

    def test_page_masquee_suit_les_restrictions(self):
        """RESN sur la filiation, l'adoptant, sa famille, l'enfant ou l'adoption : rien dans la page écrite."""
        base = fichier(ADOPTIF + BIO)
        marque = lambda avant, apres: (self.assertEqual(base.count(avant), 1), base.replace(avant, apres))[1]
        cas = {
            "famc": marque("1 FAMC @F2@\n", "1 FAMC @F2@\n2 RESN privacy\n"),
            "adoptant": marque("0 @I3@ INDI\n", "0 @I3@ INDI\n1 RESN confidential\n"),
            "famille": marque("0 @F2@ FAM\n", "0 @F2@ FAM\n1 RESN privacy\n"),
            "enfant": marque("0 @I1@ INDI\n", "0 @I1@ INDI\n1 RESN privacy\n"),
            "adoption": marque("0 @I1@ INDI\n", "0 @I1@ INDI\n1 ADOP\n2 RESN privacy\n2 FAMC @F2@\n"),
        }
        for nom, contenu in cas.items():
            doc = arbre.Gedcom(contenu.encode())
            personnes = arbre.personnes_de(doc)
            construire = lambda montrer: disque.construire(personnes, ["@I1@"], montrer, "", "fr", [],
                                                           disque.charger_historique())[0]
            page = construire(False)
            donnees = json.loads(page.split("const N=", 1)[1].split(";\n", 1)[0])
            rang = list(personnes).index
            self.assertFalse([d for d in donnees if set(d) & {"ad", "lk", "fa"}], nom)
            self.assertNotIn(rang("@I3@"), donnees[rang("@I1@")]["par"], nom)
            self.assertEqual(donnees[rang("@I1@")]["par"], [rang("@I2@")], nom)  # la branche biologique reste
            if nom in ("adoptant", "enfant"):
                self.assertNotIn("Adoptant Fictif" if nom == "adoptant" else "Enfant Fictif", page, nom)
            # La page privée et la source gardent tout.
            self.assertIn('"ad"', construire(True), nom)
            self.assertEqual(doc.octets(), contenu.encode(), nom)

    def test_marque_sans_effet_sur_l_identite(self):
        """Ajouter une restriction ne fait pas perdre le rattachement d'un carnet."""
        sans = arbre.personnes_de(arbre.Gedcom(fichier("1 FAMC @F1@\n").encode()))
        avec = arbre.personnes_de(arbre.Gedcom(fichier("1 FAMC @F1@\n", enfant="1 RESN privacy\n").encode()))
        self.assertEqual(carnet.signature(sans), carnet.signature(avec))

    def test_adoption_restreinte_retiree_et_non_requalifiee(self):
        """Personne vivante nulle part : la marque RESN suffit."""
        for liens, suite in (("1 FAMC @F2@\n2 RESN privacy\n2 PEDI adopted\n", ""),
                             ("1 FAMC @F2@\n", "1 ADOP\n2 RESN confidential\n2 DATE 1881\n2 FAMC @F2@\n3 ADOP HUSB\n")):
            public = self.exporte(self.travail(fichier(liens, enfant=suite), "r" + str(len(suite))), False, "public-r" + str(len(suite)))
            self.assertEqual(arbre.personnes_de(arbre.Gedcom(public.encode()))["@I1@"]["parents"], [])
            for repere in ("ADOP", "PEDI", "1881"):
                self.assertNotIn(repere, public)

    def test_export_entre_defunts_conserve_l_adoption(self):
        public = self.exporte(self.travail(self.contenu(())), False)
        for repere in ("REPERE-CITATION", "REPERE-LIEU", "2 PEDI adopted"):
            self.assertIn(repere, public)

    def test_accueil_touchant_un_vivant_non_requalifie(self):
        t = self.travail(fichier("1 FAMC @F2@\n2 PEDI foster\n", vivant=("I3",)))
        public = self.exporte(t, False)
        self.assertEqual(arbre.personnes_de(arbre.Gedcom(public.encode()))["@I1@"]["parents"], [])

    def test_page_sans_les_vivants(self):
        for vivant in (("I1",), ("I3",), ("I2",)):
            personnes = arbre.personnes_de(arbre.Gedcom(self.contenu(vivant).encode()))
            page = disque.construire(personnes, ["@I1@"], False, "", "fr", [], disque.charger_historique(),
                                     carnet_page=False)[0]
            donnees = json.loads(page.split("const N=", 1)[1].split(";\n", 1)[0])
            self.assertFalse([d for d in donnees if set(d) & {"ad", "lk", "fa"}], vivant)
            self.assertNotIn("REPERE", page)


if __name__ == "__main__":
    unittest.main()
