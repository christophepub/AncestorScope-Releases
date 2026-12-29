"""Carnet activé et service de modification ensemble. Carnet et coffre fictifs, volontairement divergents."""
import http.client, json, subprocess, sys, threading, unittest
from unittest import mock

from test_unit import Temporaire, donnees, gedcom, kit, lancer

import compagnon
import disque

ARBRE = gedcom(("I1", "Centrenom /Vivantun/", {"naissance": ("1990", ""), "pere": "I2", "mere": "I3"}),
               ("I2", "Parentnom /Vivantdeux/", {"naissance": ("1961", ""), "pere": "I4"}),
               ("I3", "Mere /Defunte/", {"sexe": "F", "naissance": ("1965", ""), "deces": ("2001", ""), "pere": "I5", "mere": "I6"}),
               ("I4", "Grand /Pere/", {"naissance": ("1900", ""), "deces": ("1970", "")}),
               ("I5", "Aieul /Temoin/", {"naissance": ("1905", ""), "deces": ("1980", "")}),
               ("I6", "Aieule /Essai/", {"sexe": "F", "naissance": ("1910", ""), "deces": ("1990", "")}))
LANGUES = ("fr", "en")
# Par centre : sosa -> personne ("V" vivante, "D" décédée).
CASES = ({1: "V", 2: "V", 3: "D", 4: "D"}, {1: "V", 2: "D"}, {1: "D", 2: "D", 3: "D"})


class Combinaison(Temporaire):
    def preparer(self, langue):
        d = self.dossier / langue
        d.mkdir()
        kit(d, ARBRE, "famille.ged")
        self.d, self.langue, self.n = d, langue, disque.LANGUES[langue]["notes"]
        self.coffre = d / "coffre"
        self.coffre.mkdir()
        self.reglages = {"centre": "@I1@", "centres_recherche": ["@I2@", "@I3@"], "coffre_obsidian": str(self.coffre),
                         "afficher_vivants": False, "langue": langue, "pays": ["fr"]}
        (d / "reglages.json").write_text(json.dumps(self.reglages), encoding="utf-8")
        self.lancer_disque()
        top = self.coffre / self.n["folder"]
        sous = sorted(p for p in top.iterdir() if p.is_dir())
        self.assertEqual(len(sous), 2)
        self.dossiers = [top, next(p for p in sous if p.name.startswith("Parentnom")), next(p for p in sous if p.name.startswith("Mere"))]
        self.ecrire_notes("CARNET", "check")
        self.carnet("exporter", "carnet.json")
        self.carnet("activer", "carnet.json")
        self.ecrire_notes("COFFRE", "priority")  # le coffre diverge : priorités et textes différents

    def ecrire_notes(self, source, statut):
        for k, (dossier, cases) in enumerate(zip(self.dossiers, CASES)):
            (dossier / self.n["status_file"]).write_text("| Sosa | X | Y |\n|---|---|---|\n" + "".join(
                f"| {s} | {self.n['statuses'][statut][0]} | MOTIF-{source}-{v}-{k}-{s} |\n" for s, v in cases.items()), encoding="utf-8")
            (dossier / self.n["cards_file"]).write_text("".join(
                f"## S{s}\n- {self.n['fields']['objective'][0]}: {source}-{v}-{k}-{s}-fin\n" for s, v in cases.items()), encoding="utf-8")

    def lancer_disque(self):
        r = lancer(self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def carnet(self, *arguments, code=0):
        r = subprocess.run([sys.executable, "-X", "utf8", "carnet.py", *arguments, "--" + self.langue], cwd=self.d,
                           text=True, encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(r.returncode == 0, code == 0, (arguments, r.stdout, r.stderr))
        return r.stdout + r.stderr

    def servir(self):
        for cible, valeur in (("ICI", self.d), ("LANGUE", self.langue)):
            patch = mock.patch.object(disque, cible, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        r = json.loads((self.d / "reglages.json").read_text(encoding="utf-8"))
        self.serveur, self.service = compagnon.demarrer(r)
        threading.Thread(target=self.serveur.serve_forever, daemon=True).start()
        self.addCleanup(self.serveur.server_close)
        self.addCleanup(self.serveur.shutdown)
        self.hote = f"127.0.0.1:{self.serveur.server_address[1]}"
        self.cookie = ""
        code, entetes, _ = self.requete("GET", "/ouvrir?jeton=" + self.service.jeton_ouverture)
        self.assertEqual(code, 303)
        self.cookie = entetes["Set-Cookie"].split(";")[0]

    def requete(self, methode, chemin, corps=None):
        c = http.client.HTTPConnection(self.hote, timeout=10)
        self.addCleanup(c.close)
        entetes = {"Cookie": self.cookie}
        if methode == "POST":
            entetes |= {"Origin": "http://" + self.hote, "Content-Type": "application/json", "X-AncestorScope": self.service.csrf}
        c.request(methode, chemin, None if corps is None else json.dumps(corps), entetes)
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read().decode()

    def post(self, action, corps=None):
        code, _, contenu = self.requete("POST", "/api/" + action, corps or {})
        return code, json.loads(contenu)

    def trois_rendus(self):
        """disque.py, page servie et disque.html régénéré par le service."""
        self.lancer_disque()
        pages = [(self.d / "disque.html").read_text(encoding="utf-8")]
        code, _, page = self.requete("GET", "/")
        self.assertEqual(code, 200)
        self.service.regenerer()
        pages += [page, (self.d / "disque.html").read_text(encoding="utf-8")]
        return pages

    def verifier_rendus(self, source=None, statut=None):
        """source : "CARNET", "COFFRE" ou None (GEDCOM seul)."""
        tables = []
        rendus = self.trois_rendus()
        # disque.html garde « Mes enquêtes » après une régénération ; la page servie a son panneau.
        self.assertEqual(["const CARNET=" in p for p in rendus], [True, False, True])
        for page in rendus:
            for interdit in ("Centrenom", "Vivantun", "Parentnom", "Vivantdeux", "MOTIF-", "CARNET-V", "COFFRE-V"):
                self.assertNotIn(interdit, page)
            for autre in {"CARNET", "COFFRE"} - {source}:
                self.assertNotIn(autre + "-D-", page)
            if source:
                for k, cases in enumerate(CASES):
                    for s, v in cases.items():
                        # « prioritaire » exige un parent manquant : I3, qui en a deux, est S3 puis S1.
                        if v == "D" and (statut == "check" or (k, s) not in ((0, 3), (2, 1))):
                            self.assertIn(f"{source}-D-{k}-{s}-fin", page)
            tables.append(donnees(page, "CENTRES"))
        self.assertEqual(tables[0], tables[1])
        self.assertEqual(tables[0], tables[2])
        self.assertEqual(len(tables[0]), 3)
        drapeaux = {(c["cases"]["1"], s): (e["pr"], e["dk"]) for c in tables[0].values() for s, e in c["statuts"].items()}
        if statut is None:
            self.assertEqual(drapeaux, {})
        else:
            self.assertTrue(drapeaux)
            self.assertEqual(set(drapeaux.values()), {(1, 0) if statut == "priority" else (0, 1)})

    def demande(self, centre=2, personne=4, sosa=2, objectif="EDITION"):
        cible = {"arbre": self.service.signature(), "centre": str(centre), "personne": personne, "sosa": sosa}
        code, etat = self.post("lire", cible)
        self.assertEqual(code, 200, etat)
        self.assertTrue(etat["champs"]["objective"].startswith("COFFRE-"), "l'éditeur reste lié au coffre")
        return etat, {**cible, "statuts": etat["statuts"], "champs": {**etat["champs"], "objective": objectif}, "empreinte": etat["empreinte"]}

    def test_arbre_de_travail_source_active_sans_toucher_revisions_ni_notes(self):
        """Arbre de travail (#25) activé : le compagnon l'affiche, et une saisie ne change que la note visée."""
        for langue in LANGUES:
            with self.subTest(langue=langue):
                self.preparer(langue)
                (self.d / "reglages.json").write_text(json.dumps({**self.reglages, "afficher_vivants": True}), encoding="utf-8")
                self.servir()
                ancienne = self.service.signature()
                self.arbre("ajouter", "@I5@", "pere", "--prenoms", "Ajoute", "--nom", "Travailfictif", "--appliquer")
                self.assertNotEqual(self.service.signature(), ancienne)
                travail = next(self.d.glob("*.ancestorscope-tree.json"))
                avant = travail.read_bytes(), (self.d / "famille.ged").read_bytes()
                for page in self.trois_rendus():
                    self.assertIn("Travailfictif", page)
                code, reponse = self.post("lire", {"arbre": ancienne, "centre": "2", "personne": 4, "sosa": 2})
                self.assertEqual(code, 409, reponse)
                notes = {p: p.read_bytes() for p in self.coffre.rglob("*.md")}
                demande = self.demande()[1]
                self.assertEqual(self.post("apercu", demande)[0], 200)
                code, reponse = self.post("enregistrer", demande)
                self.assertEqual(code, 200, reponse)
                self.assertEqual((travail.read_bytes(), (self.d / "famille.ged").read_bytes()), avant)
                changees = [p for p, brut in notes.items() if p.read_bytes() != brut]
                self.assertEqual(changees, [self.dossiers[2] / self.n["cards_file"]])
                self.assertEqual(self.post("annuler")[0], 200)
                self.assertEqual({p: p.read_bytes() for p in notes}, notes)
                self.doCleanups()
                self.setUp()

    def arbre(self, *arguments):
        r = subprocess.run([sys.executable, "-X", "utf8", "arbre.py", *arguments, "--" + self.langue], cwd=self.d,
                           text=True, encoding="utf-8", capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, (arguments, r.stdout, r.stderr))

    def test_carnet_seule_source_avant_apres_edition_et_import(self):
        for langue in LANGUES:
            with self.subTest(langue):
                self.preparer(langue)
                self.servir()
                carnet = self.d / "carnet.json"
                avant, ged = carnet.read_bytes(), (self.d / "famille.ged").read_bytes()
                self.verifier_rendus("CARNET", "check")
                # Vivants masqués : accès refusé, carnet actif ou non.
                for centre, personne, sosa in ((0, 0, 1), (0, 1, 2), (1, 1, 1)):
                    code, r = self.post("lire", {"arbre": self.service.signature(), "centre": str(centre), "personne": personne, "sosa": sosa})
                    self.assertEqual((code, r["erreur"]), (409, "vivant"))
                # Édition : la note change, le carnet et l'affichage non.
                etat, demande = self.demande()
                self.assertEqual(etat["carnet"], "actif")
                note = self.dossiers[2] / self.n["cards_file"]
                original = note.read_bytes()
                code, r = self.post("enregistrer", demande)
                self.assertEqual((code, r["carnet"]), (200, "actif"), r)
                self.assertIn(b"EDITION", note.read_bytes())
                self.assertEqual((self.coffre / r["sauvegardes"][0]).read_bytes(), original)
                self.verifier_rendus("CARNET", "check")
                self.assertEqual(carnet.read_bytes(), avant)
                # Annulation : octets rétablis.
                self.assertEqual(self.post("annuler")[1]["carnet"], "actif")
                self.assertEqual(note.read_bytes(), original)
                # Modification concurrente : rien n'est écrit.
                _, demande = self.demande()
                note.write_bytes(original + b"libre\n")
                self.assertEqual(self.post("enregistrer", demande)[1]["erreur"], "conflit")
                self.assertEqual(carnet.read_bytes(), avant)
                # Import : aperçu, conflit non résolu et fichier refusé ne touchent rien et n'annoncent rien.
                mot = {"fr": "Carnet mis à jour", "en": "Notebook updated"}[langue]
                (self.d / "faux.json").write_text('{"format": "ancestorscope.notebook", "schema_version": 99}', encoding="utf-8")
                for arguments, code in ((("importer", "--notes"), 0), (("importer", "--notes", "--appliquer"), 1),
                                        (("importer", "faux.json", "--appliquer"), 1)):
                    self.assertNotIn(mot, self.carnet(*arguments, code=code))
                    self.assertEqual(carnet.read_bytes(), avant)
                # Import confirmé : révision suivante, copie restaurable, rendu à jour au rechargement.
                revision = json.loads(avant)["revision"]
                self.assertIn(mot, self.carnet("importer", "--notes", "--appliquer", "--conflits", "remplacer"))
                self.assertEqual(json.loads(carnet.read_bytes())["revision"], revision + 1)
                self.assertIn(avant, [p.read_bytes() for p in self.d.rglob("*") if p.is_file() and p != carnet])
                self.verifier_rendus("COFFRE", "priority")
                self.assertEqual((self.d / "famille.ged").read_bytes(), ged)

    def test_carnet_illisible_gedcom_seul_sans_retour_au_coffre(self):
        for langue in LANGUES:
            with self.subTest(langue):
                self.preparer(langue)
                self.servir()
                (self.d / "carnet.json").write_text("{", encoding="utf-8")
                self.verifier_rendus(None)
                code, _, page = self.requete("GET", "/")
                self.assertIn('let carnet="illisible"', page)
                etat, demande = self.demande()
                self.assertEqual(etat["carnet"], "illisible")
                self.assertEqual(self.post("enregistrer", demande)[1]["carnet"], "illisible")
                self.verifier_rendus(None)

    def test_activation_et_retrait_pendant_le_service(self):
        self.preparer("fr")
        reglages = self.d / "reglages.json"
        actif = json.loads(reglages.read_text(encoding="utf-8"))
        sans = {k: v for k, v in actif.items() if k not in ("carnet", "arbre")}
        reglages.write_text(json.dumps(sans), encoding="utf-8")
        self.servir()
        self.verifier_rendus("COFFRE", "priority")
        reglages.write_text(json.dumps(actif), encoding="utf-8")
        self.verifier_rendus("CARNET", "check")
        reglages.write_text(json.dumps(sans), encoding="utf-8")
        self.verifier_rendus("COFFRE", "priority")

    def test_coffre_neuf_avec_carnet(self):
        self.preparer("fr")
        import shutil
        shutil.rmtree(self.coffre / self.n["folder"])
        self.lancer_disque()
        self.assertFalse((self.coffre / self.n["folder"]).exists(), "disque.py ne touche pas au coffre quand un carnet est actif")
        self.servir()
        self.requete("GET", "/")
        self.assertTrue((self.dossiers[2] / self.n["cards_file"]).is_file(), "le service crée les notes vides qu'il peut modifier")

    def test_masquage_active_par_le_carnet_pendant_le_service(self):
        interdits = ("Centrenom", "Vivantun", "Parentnom", "Vivantdeux", "CARNET-V", "COFFRE-V")
        for langue in LANGUES:
            with self.subTest(langue):
                self.preparer(langue)
                reglages = self.d / "reglages.json"
                visibles = {**json.loads(reglages.read_text(encoding="utf-8")), "afficher_vivants": True}
                reglages.write_text(json.dumps(visibles), encoding="utf-8")
                self.servir()
                vivant = {"arbre": self.service.signature(), "centre": "0", "personne": 1, "sosa": 2}
                self.assertIn("Parentnom", self.requete("GET", "/")[2])
                code, ouverte = self.post("lire", vivant)
                self.assertEqual(code, 200, ouverte)
                self.carnet("activer", "carnet.json", "--masquer-vivants")
                code, _, page = self.requete("GET", "/")
                self.assertEqual(code, 200)
                _, demande = self.demande()  # témoin décédé
                code, reponse = self.post("enregistrer", demande)
                self.assertEqual(code, 200, reponse)
                for contenu in (page, (self.d / "disque.html").read_text(encoding="utf-8"), json.dumps(reponse)):
                    for interdit in interdits:
                        self.assertNotIn(interdit, contenu)
                self.assertIn("CARNET-D-", page)
                for action in ("lire", "apercu", "enregistrer"):
                    code, reponse = self.post(action, {**vivant, "statuts": [], "champs": {}, "empreinte": ouverte["empreinte"]})
                    self.assertEqual((code, reponse["erreur"]), (409, "vivant"), action)


if __name__ == "__main__":
    unittest.main()
