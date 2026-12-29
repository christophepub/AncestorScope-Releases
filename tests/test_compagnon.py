"""Modification des notes et service local. Toutes les données sont fictives et temporaires."""
import http.client, json, pathlib, threading, unittest
from unittest import mock

from test_unit import Temporaire, gedcom, kit, donnees

import compagnon
import disque
import notes_obsidian as notes
from notes_obsidian import Refus

L = disque.LANGUES
ARBRE = gedcom(("I1", "Alix /Test/", {"naissance": ("1900", ""), "deces": ("1970", ""), "pere": "I2", "mere": "I3"}),
               ("I2", "Basile /Test/", {"naissance": ("1870", ""), "deces": ("1930", "")}),
               ("I3", "Claire /Essai/", {"sexe": "F", "naissance": ("1875", ""), "deces": ("1950", "")}))
STATUTS = ("\ufeff# Priorités et statuts\r\n\r\nTexte libre à conserver.\r\n\r\n```\r\n| 2 | impasse | exemple |\r\n```\r\n\r\n"
           "| Sosa | Statut | Motif |\r\n|---|---|---|\r\n| 2 | prioritaire | Parents à trouver |\r\n| 3 | inconnu | à garder |\r\n\r\nFin.\r\n")
FICHES = ("# Fiches de recherche\n\n## S2\n- Objectif: Trouver ses parents\n- Preuves: Acte de 1870\n\nRemarque manuelle.\n\n"
          "### Détail\nsuite\n\n## Autre section\n- Objectif: ne pas toucher\n")


def modifier_statuts(texte, sosa, voulus, langue="fr"):
    return notes.modifier_statuts(texte.encode(), sosa, voulus, L, langue).decode()


def modifier_fiche(texte, sosa, valeurs, langue="fr"):
    return notes.modifier_fiche(texte.encode(), sosa, valeurs, L, langue).decode()


class Edition(unittest.TestCase):
    def assertRefus(self, code, fonction, *args):
        with self.assertRaises(Refus) as contexte:
            fonction(*args)
        self.assertEqual(contexte.exception.code, code)

    def test_sans_changement_les_octets_sont_identiques(self):
        self.assertEqual(modifier_statuts(STATUTS, 2, ["priority"]), STATUTS)
        self.assertEqual(modifier_fiche(FICHES, 2, {"objective": "Trouver ses parents", "evidence": "Acte de 1870", "checked": ""}), FICHES)

    def test_remplacer_un_statut_ne_change_que_sa_cellule(self):
        self.assertEqual(modifier_statuts(STATUTS, 2, ["waiting"]),
                         STATUTS.replace("| 2 | prioritaire | Parents à trouver |", "| 2 | attente | Parents à trouver |"))

    def test_ajouter_et_retirer_des_statuts(self):
        ajout = modifier_statuts(STATUTS, 3, ["check"])
        self.assertEqual(ajout, STATUTS.replace("| 3 | inconnu | à garder |\r\n", "| 3 | inconnu | à garder |\r\n| 3 | à vérifier | |\r\n"))
        self.assertEqual(modifier_statuts(ajout, 3, []), STATUTS)
        sans_motif = STATUTS.replace("| 2 | prioritaire | Parents à trouver |", "| 2 | prioritaire | |")
        self.assertEqual(modifier_statuts(sans_motif, 2, []), STATUTS.replace("| 2 | prioritaire | Parents à trouver |\r\n", ""))

    def test_motif_manuel_jamais_perdu_ni_deplace(self):
        deux = "| Sosa | Statut | Motif |\n|---|---|---|\n| 4 | prioritaire | |\n| 4 | attente | MEMO-MANUEL |\n"
        seule = "| Sosa | Statut | Motif |\n|---|---|---|\n| 4 | attente | MEMO-MANUEL |\n"
        # Un statut remplacé par deux : on ne choisit pas auquel rattacher le motif, quel que soit l'ordre.
        for texte, voulus in ((STATUTS, []), (seule, []), (seule, ["priority", "check"]), (seule, ["check", "priority"]),
                              (deux, ["priority"]), (deux, ["priority", "check"]), (deux, [])):
            with self.assertRaises(Refus, msg=(texte, voulus)) as contexte:
                modifier_statuts(texte, 2 if texte is STATUTS else 4, voulus)
            self.assertEqual(contexte.exception.code, "motif")
        # Ajouter un statut, ou retirer la ligne sans motif, laisse le motif à sa place.
        self.assertIn("| 4 | attente | MEMO-MANUEL |", modifier_statuts(deux, 4, ["priority", "waiting", "check"]))
        self.assertEqual(modifier_statuts(deux, 4, ["waiting"]), deux.replace("| 4 | prioritaire | |\n", ""))
        self.assertEqual(modifier_statuts(seule, 4, ["check"]), seule.replace("attente", "à vérifier"))

    def test_le_fichier_garde_sa_langue(self):
        anglais = L["en"]["notes"]["status_template"]
        self.assertIn("| 4 | to check | |\n", modifier_statuts(anglais, 4, ["check"], "fr"))
        fiches = L["en"]["notes"]["cards_template"]
        self.assertTrue(modifier_fiche(fiches, 4, {"objective": "Find"}, "fr").endswith("\n\n## S4\n- Objective: Find\n"))

    def test_modifier_ajouter_retirer_des_champs(self):
        resultat = modifier_fiche(FICHES, 2, {"objective": "Nouvel objectif", "evidence": "", "next_action": "Écrire aux archives"})
        self.assertEqual(resultat, FICHES.replace("- Objectif: Trouver ses parents\n- Preuves: Acte de 1870\n",
                                                  "- Objectif: Nouvel objectif\n- Prochaine action: Écrire aux archives\n"))

    def test_fin_de_fichier_sans_saut_de_ligne(self):
        self.assertEqual(modifier_fiche("## S2\n- Objectif: a", 2, {"evidence": "b"}), "## S2\n- Objectif: a\n- Preuves: b\n")
        self.assertEqual(modifier_statuts("| Sosa | Statut |\n|---|---|", 2, ["resolved"]), "| Sosa | Statut |\n|---|---|\n| 2 | résolu | |\n")

    def test_champs_ambigus_jamais_modifies(self):
        double = "## S2\n- Objectif: a\n- Objectif: b\n"
        suite = "## S2\n- Preuves: première ligne\n  seconde ligne\n"
        deux_fiches = "## S2\n- Objectif: a\n\n## S2\n- Preuves: b\n"
        self.assertRefus("ambigu", modifier_fiche, double, 2, {"objective": "c"})
        self.assertRefus("ambigu", modifier_fiche, suite, 2, {"evidence": "c"})
        self.assertRefus("ambigu", modifier_fiche, deux_fiches, 2, {"evidence": "c"})
        etat = notes.lire(b"", suite.encode(), 2, L)
        self.assertEqual(etat["bloques"], ["evidence"])
        # Un autre champ de la même fiche reste modifiable, sans toucher au texte ambigu.
        self.assertEqual(modifier_fiche(suite, 2, {"objective": "x"}), suite + "- Objectif: x\n")

    def test_structure_inconnue_ou_bloc_non_ferme(self):
        self.assertRefus("structure", modifier_statuts, "# Notes libres\n", 2, ["priority"])
        self.assertRefus("structure", modifier_fiche, "```\nexemple non fermé\n", 2, {"objective": "x"})
        self.assertRefus("encodage", notes.modifier_fiche, "é".encode("latin-1"), 2, {}, L, "fr")

    def test_saisies_refusees(self):
        for champs in ({"objective": "a\n## S9"}, {"objective": "a\u2028b"}, {"objective": "a\x00"}, {"objective": "x" * 2001}, {"autre": "x"}, {"objective": 3}):
            self.assertRefus("valeur", notes.valider, champs, {})
        for date in ("31/12/2026", "2026-02-30", "hier"):
            self.assertRefus("date", notes.valider, {"checked": date}, {})
        # Une date ancienne écrite librement reste telle quelle tant qu'on ne la change pas.
        self.assertEqual(notes.valider({"checked": "été 2025"}, {"checked": "été 2025"}), {"checked": "été 2025"})


class Base(Temporaire):
    def setUp(self):
        super().setUp()
        kit(self.dossier, ARBRE, "famille.ged")
        self.coffre = self.dossier / "coffre"
        self.notes = self.coffre / "Disque généalogique"
        self.notes.mkdir(parents=True)
        self.statuts = self.notes / "Priorités et statuts.md"
        self.fiches = self.notes / "Fiches.md"
        self.statuts.write_bytes(STATUTS.encode())
        self.fiches.write_bytes(FICHES.encode())
        patch = mock.patch.object(disque, "ICI", self.dossier)
        patch.start()
        self.addCleanup(patch.stop)
        self.reglages = {"centre": "@I1@" if "@I1@" in disque.lire_gedcom(self.dossier / "famille.ged") else "I1",
                         "coffre_obsidian": str(self.coffre), "afficher_vivants": True, "pays": ["fr"]}


class Service(Base):
    def setUp(self):
        super().setUp()
        self.enregistrer_reglages()
        self.serveur, self.service = compagnon.demarrer(self.reglages)
        fil = threading.Thread(target=self.serveur.serve_forever, daemon=True)
        fil.start()
        self.addCleanup(self.serveur.server_close)
        self.addCleanup(self.serveur.shutdown)
        self.hote = f"127.0.0.1:{self.serveur.server_address[1]}"
        self.cookie = ""

    def enregistrer_reglages(self, **changements):
        self.reglages.update(changements)
        (self.dossier / "reglages.json").write_text(json.dumps(self.reglages), encoding="utf-8")

    def requete(self, methode, chemin, corps=None, **entetes):
        connexion = http.client.HTTPConnection(self.hote, timeout=10)
        self.addCleanup(connexion.close)
        base = {"Host": self.hote, "Cookie": self.cookie}
        if methode == "POST":
            base |= {"Origin": "http://" + self.hote, "Content-Type": "application/json", "X-AncestorScope": self.service.csrf}
        base |= {k.replace("_", "-"): v for k, v in entetes.items()}
        connexion.request(methode, chemin, corps if isinstance(corps, (bytes, type(None))) else json.dumps(corps), base)
        reponse = connexion.getresponse()
        return reponse.status, dict(reponse.getheaders()), reponse.read()

    def ouvrir(self):
        code, entetes, _ = self.requete("GET", "/ouvrir?jeton=" + self.service.jeton_ouverture)
        self.assertEqual(code, 303)
        self.assertIn("HttpOnly; SameSite=Strict", entetes["Set-Cookie"])
        self.cookie = entetes["Set-Cookie"].split(";")[0]

    def post(self, action, corps=None):
        code, _, contenu = self.requete("POST", "/api/" + action, corps or {})
        return code, json.loads(contenu)

    def demande(self, **changes):
        cible = {"arbre": self.service.signature(), "centre": "0", "personne": 1, "sosa": 2}
        code, etat = self.post("lire", cible)
        self.assertEqual(code, 200, etat)
        return {**cible, "statuts": etat["statuts"], "champs": dict(etat["champs"]), "empreinte": etat["empreinte"], **changes}

    def fichiers(self):
        return self.statuts.read_bytes(), self.fiches.read_bytes()

    def test_acces_refuse_sans_session_ni_bon_hote(self):
        jeton = self.service.jeton_ouverture
        self.assertEqual(self.requete("GET", "/")[0], 403)
        self.assertEqual(self.requete("GET", "/ouvrir?jeton=faux")[0], 403)
        self.assertEqual(self.requete("GET", "/ouvrir?jeton=" + jeton, Host="ancetres.example:80")[0], 403)
        self.ouvrir()
        self.cookie = ""
        self.assertEqual(self.requete("GET", "/ouvrir?jeton=" + jeton)[0], 403, "le lien d'ouverture ne sert qu'une fois")

    def test_requetes_d_une_autre_origine_refusees(self):
        self.ouvrir()
        avant = self.fichiers()
        demande = self.demande(statuts=["resolved"])
        for entetes in ({"Origin": "http://exemple.invalid"}, {"Origin": "null"}, {"Host": "localhost:1"}, {"X_AncestorScope": "faux"},
                        {"Content_Type": "text/plain"}, {"Cookie": "autre=1"}, {"Sec_Fetch_Site": "cross-site"}):
            self.assertEqual(self.requete("POST", "/api/enregistrer", demande, **entetes)[0], 403, entetes)
        self.assertEqual(self.fichiers(), avant)
        self.assertNotIn("Access-Control-Allow-Origin", self.requete("POST", "/api/lire", demande)[1])

    def test_page_protegee_et_disque_sans_secret(self):
        self.ouvrir()
        code, entetes, corps = self.requete("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(self.service.csrf.encode(), corps)
        self.assertNotIn(self.service.session.encode(), corps)
        self.assertEqual(entetes["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", entetes["Content-Security-Policy"])
        self.service.regenerer()
        disque_html = (self.dossier / "disque.html").read_text(encoding="utf-8")
        for secret in (self.service.csrf, self.service.session, "/api/"):
            self.assertNotIn(secret, disque_html)
        for chemin in ("/famille.ged", "/reglages.json", "/../compagnon.py"):
            self.assertEqual(self.requete("GET", chemin)[0], 404)

    def test_parcours_complet_apercu_enregistrement_annulation(self):
        self.ouvrir()
        avant = self.fichiers()
        ged = (self.dossier / "famille.ged").read_bytes()
        demande = self.demande(statuts=["check"])
        demande["champs"]["next_action"] = "Consulter les tables"
        code, apercu = self.post("apercu", demande)
        self.assertEqual(code, 200, apercu)
        self.assertEqual([d["fichier"] for d in apercu["diffs"]],
                         ["Disque généalogique/Priorités et statuts.md", "Disque généalogique/Fiches.md"])
        self.assertIn("+- Prochaine action: Consulter les tables", apercu["diffs"][1]["lignes"])
        self.assertEqual(self.fichiers(), avant, "l'aperçu n'écrit rien")
        code, resultat = self.post("enregistrer", demande)
        self.assertEqual(code, 200, resultat)
        self.assertEqual([(self.coffre / c).read_bytes() for c in resultat["sauvegardes"]], list(avant))
        self.assertIn("à vérifier", self.statuts.read_text(encoding="utf-8-sig"))
        self.assertIn("Remarque manuelle.", self.fiches.read_text(encoding="utf-8"))
        centres = donnees((self.dossier / "disque.html").read_text(encoding="utf-8"), "CENTRES")
        self.assertIn("Consulter les tables", json.dumps(centres, ensure_ascii=False))
        self.assertEqual((self.dossier / "famille.ged").read_bytes(), ged)
        self.assertEqual(self.post("annuler")[0], 200)
        self.assertEqual(self.fichiers(), avant)
        self.assertEqual(self.post("annuler"), (409, {"erreur": "rien", "detail": ""}))

    def test_modification_concurrente(self):
        self.ouvrir()
        demande = self.demande(statuts=["resolved"])
        self.fiches.write_bytes(FICHES.encode() + b"ajout dans Obsidian\n")
        avant = self.fichiers()
        for action in ("apercu", "enregistrer"):
            self.assertEqual(self.post(action, demande)[1]["erreur"], "conflit")
        self.assertEqual(self.fichiers(), avant)
        # Annulation refusée si la note a changé après l'enregistrement.
        self.assertEqual(self.post("enregistrer", self.demande(statuts=["resolved"]))[0], 200)
        self.statuts.write_bytes(self.statuts.read_bytes() + b"x\r\n")
        self.assertEqual(self.post("annuler")[1]["erreur"], "conflit")

    def test_personne_et_chemin_imposes_par_le_serveur(self):
        self.ouvrir()
        arbre = self.service.signature()
        for demande in ({"centre": "0", "personne": 2, "sosa": 2}, {"centre": "1", "personne": 1, "sosa": 2},
                        {"centre": "0", "personne": 1, "sosa": "2"}, {"centre": "../..", "personne": 1, "sosa": 2}):
            self.assertEqual(self.post("lire", {"arbre": arbre, **demande})[1]["erreur"], "personne")
        self.assertEqual(self.post("lire", ["liste"])[0], 400)
        self.assertEqual(self.requete("POST", "/api/lire", b"x" * (compagnon.TAILLE_MAX + 1))[0], 400)

    def test_gedcom_reexporte_pendant_la_saisie(self):
        self.ouvrir()
        demande = self.demande(statuts=["resolved"])
        ged = self.dossier / "famille.ged"
        ged.write_text(ged.read_text(encoding="utf-8").replace("Basile", "Barnabé"), encoding="utf-8")
        avant = self.fichiers()
        self.assertEqual(self.post("enregistrer", demande)[1]["erreur"], "personne")
        self.assertEqual(self.fichiers(), avant)

    def test_note_deplacee(self):
        self.ouvrir()
        demande = self.demande(statuts=["resolved"])
        self.fiches.rename(self.notes / "déplacée.md")
        self.assertEqual(self.post("enregistrer", demande)[1]["erreur"], "absent")
        self.assertFalse(self.fiches.exists())

    def test_lien_symbolique_refuse(self):
        self.ouvrir()
        demande = self.demande(statuts=["resolved"])
        ailleurs = self.dossier / "ailleurs.md"
        ailleurs.write_bytes(STATUTS.encode())
        self.statuts.unlink()
        self.statuts.symlink_to(ailleurs)
        self.assertEqual(self.post("enregistrer", demande)[1]["erreur"], "lien")
        self.assertEqual(ailleurs.read_bytes(), STATUTS.encode())
        self.statuts.unlink()
        self.statuts.write_bytes(STATUTS.encode())
        (self.notes / notes.DOSSIER_SAUVEGARDES).symlink_to(self.dossier)
        self.assertEqual(self.post("enregistrer", self.demande(statuts=["resolved"]))[1]["erreur"], "lien")
        self.assertEqual(self.statuts.read_bytes(), STATUTS.encode())

    def test_echecs_d_ecriture_original_intact(self):
        self.ouvrir()
        demande = self.demande(statuts=["resolved"])
        demande["champs"]["objective"] = "Autre"
        avant = self.fichiers()
        plein = OSError(28, "No space left on device")
        cas = [("ecriture", mock.patch("notes_obsidian.os.access", return_value=False)),
               ("sauvegarde", mock.patch("notes_obsidian.os.fsync", side_effect=plein)),
               ("ecriture", mock.patch("notes_obsidian.os.replace", side_effect=plein))]
        for attendu, panne in cas:
            with panne:
                self.assertEqual(self.post("enregistrer", demande)[1]["erreur"], attendu)
            self.assertEqual(self.fichiers(), avant)
        self.assertEqual(list(self.notes.glob("*.tmp")) + list(self.notes.glob(".*.tmp")), [])

    def test_echec_sur_le_second_fichier_retablit_le_premier(self):
        self.ouvrir()
        demande = self.demande(statuts=["resolved"])
        demande["champs"]["objective"] = "Autre"
        avant = self.fichiers()
        reel = notes.os.replace

        def panne(source, cible):
            if pathlib.Path(cible).name == self.fiches.name:
                raise OSError(13, "Permission denied")
            reel(source, cible)

        with mock.patch("notes_obsidian.os.replace", side_effect=panne):
            self.assertEqual(self.post("enregistrer", demande)[1]["erreur"], "ecriture")
        self.assertEqual(self.fichiers(), avant)

    def test_centre_supplementaire_a_ses_propres_notes(self):
        self.reglages["centres_recherche"] = [self.reglages["centre"].replace("1", "2")]
        self.ouvrir()
        self.service.page()
        avant = self.fichiers()
        cible = {"arbre": self.service.signature(), "centre": "1", "personne": 1, "sosa": 1}
        code, etat = self.post("lire", cible)
        self.assertEqual(code, 200, etat)
        self.assertTrue(etat["fichiers"][0].startswith("Disque généalogique/Basile Test - "), etat["fichiers"])
        demande = {**cible, "statuts": ["priority"], "champs": {}, "empreinte": etat["empreinte"]}
        self.assertEqual(self.post("enregistrer", demande)[0], 200)
        self.assertEqual(self.fichiers(), avant, "les notes du premier centre ne changent pas")

    def test_vivant_masque_ni_notes_ni_nom(self):
        ged = self.dossier / "famille.ged"
        vivant = ged.read_text(encoding="utf-8").replace("1 BIRT\n2 DATE 1870\n1 DEAT\n2 DATE 1930", "1 BIRT\n2 DATE 1990")
        self.assertNotEqual(vivant, ged.read_text(encoding="utf-8"))
        ged.write_text(vivant, encoding="utf-8")
        self.enregistrer_reglages(afficher_vivants=False)
        self.reglages["centres_recherche"] = [self.reglages["centre"].replace("1", "2")]
        self.ouvrir()
        self.service.page()
        arbre = self.service.signature()
        for cible in ({"centre": "0", "personne": 1, "sosa": 2}, {"centre": "1", "personne": 1, "sosa": 1}):
            code, reponse = self.post("lire", {"arbre": arbre, **cible})
            self.assertEqual((code, reponse["erreur"]), (409, "vivant"))
            self.assertNotIn("Trouver", json.dumps(reponse, ensure_ascii=False))
        dossier = next(self.notes.glob("Basile Test - *"))
        self.assertEqual(self.service.relatif(dossier / "Fiches.md"), "Disque généalogique/…/Fiches.md")

    def test_masquage_active_pendant_le_service(self):
        ged = self.dossier / "famille.ged"
        ged.write_text(ged.read_text(encoding="utf-8").replace("1 BIRT\n2 DATE 1870\n1 DEAT\n2 DATE 1930", "1 BIRT\n2 DATE 1990"), encoding="utf-8")
        self.statuts.write_bytes("| 2 | prioritaire | |\n| 3 | à vérifier | |\n".encode())
        self.fiches.write_bytes("## S2\n- Objectif: MARQUE-VIVANT\n\n## S3\n- Objectif: MARQUE-TEMOIN\n".encode())
        self.ouvrir()
        arbre = self.service.signature()
        vivant = {"arbre": arbre, "centre": "0", "personne": 1, "sosa": 2}
        temoin = {"arbre": arbre, "centre": "0", "personne": 2, "sosa": 3}
        code, ouverte = self.post("lire", vivant)  # panneau ouvert avant le changement
        self.assertEqual(code, 200, ouverte)
        disque_html = self.dossier / "disque.html"

        def pages():
            code, _, corps = self.requete("GET", "/")
            self.assertEqual(code, 200)
            return corps.decode("utf-8")

        def modifier_temoin(objectif):
            code, etat = self.post("lire", temoin)
            self.assertEqual(code, 200, etat)
            code, reponse = self.post("enregistrer", {**temoin, "statuts": etat["statuts"], "champs": {"objective": objectif}, "empreinte": etat["empreinte"]})
            self.assertEqual(code, 200, reponse)
            return json.dumps(reponse, ensure_ascii=False) + disque_html.read_text(encoding="utf-8")

        self.assertIn("MARQUE-VIVANT", pages())
        reglages = self.dossier / "reglages.json"
        masque = json.dumps({**self.reglages, "afficher_vivants": False})
        # Masquage explicite, puis réglages illisibles ou absents : rien n'est réexposé.
        for etat in (masque, "{", "[]", None):
            reglages.unlink(missing_ok=True)
            if etat is not None:
                reglages.write_text(etat, encoding="utf-8")
            for contenu in (pages(), modifier_temoin("MARQUE-TEMOIN " + str(len(str(etat))))):
                self.assertNotIn("Basile", contenu, etat)
                self.assertNotIn("MARQUE-VIVANT", contenu, etat)
                self.assertIn("MARQUE-TEMOIN", contenu)
            avant = self.fichiers()
            for action in ("lire", "apercu", "enregistrer"):
                code, reponse = self.post(action, {**vivant, "statuts": [], "champs": {}, "empreinte": ouverte["empreinte"]})
                self.assertEqual((code, reponse["erreur"]), (409, "vivant"), (etat, action))
                self.assertNotIn("MARQUE", json.dumps(reponse))
            self.assertEqual(self.fichiers(), avant)
        # Le choix d'afficher de nouveau est suivi lui aussi.
        self.enregistrer_reglages()
        self.assertIn("MARQUE-VIVANT", pages())

    def test_motif_refuse_des_l_apercu(self):
        self.ouvrir()
        avant = self.fichiers()
        demande = self.demande(statuts=[], champs={"objective": "Autre"})
        for action in ("apercu", "enregistrer"):
            code, reponse = self.post(action, demande)
            self.assertEqual((code, reponse["erreur"]), (409, "motif"), action)
        for statuts in (["waiting", "check"], ["check", "waiting"]):
            for action in ("apercu", "enregistrer"):
                code, reponse = self.post(action, self.demande(statuts=statuts))
                self.assertEqual((code, reponse["erreur"]), (409, "motif"), (statuts, action))
        self.assertEqual(self.fichiers(), avant)
        self.assertFalse((self.notes / "Sauvegardes AncestorScope").exists())

    def test_reglages_null_acceptes_par_le_service(self):
        self.ouvrir()
        for cle in ("pays", "centres_recherche"):
            self.service.reglages[cle] = None
        self.assertIn("<canvas", self.service.page()[0])

    def test_arret_depuis_la_page(self):
        self.ouvrir()
        self.assertEqual(self.post("arreter")[0], 200)


if __name__ == "__main__":
    unittest.main()
