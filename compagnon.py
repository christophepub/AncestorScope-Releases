#!/usr/bin/env python3
"""Service local facultatif : modifier les enquêtes Obsidian depuis le disque.

Lancer : double-cliquer sur modifier.command (Mac) ou modifier.bat (Windows). Arrêter : Ctrl+C.
N'écoute que sur 127.0.0.1. Sans ce service, disque.html reste autonome et en lecture seule.

Optional local service to edit Obsidian research notes from the disk. See GUIDE.en.md.
"""
import contextlib, hashlib, hmac, json, pathlib, secrets, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import disque
import notes_obsidian as notes
from notes_obsidian import Refus

TAILLE_MAX = 64 * 1024
ENTETES = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                               "img-src data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


class Service:
    """État d'une session. Les requêtes ne fournissent jamais de chemin : le serveur les déduit."""

    def __init__(self, reglages):
        self.reglages = reglages
        self.coffre = pathlib.Path(reglages["coffre_obsidian"]).expanduser()
        self.langue = disque.LANGUE
        # Trois secrets à usage distinct, jamais écrits sur le disque.
        self.jeton_ouverture = secrets.token_urlsafe(32)
        self.session = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        self.verrou = threading.Lock()
        self.derniere = None
        self.etat_carnet = None  # None, "actif" ou "illisible" au dernier rendu
        self.masques = set()  # dossiers dont le nom désigne un centre vivant masqué

    def arbre(self, brut=False):
        """Les personnes de la source active, telles que la page les montre : mêmes numéros qu'à l'écran."""
        try:
            personnes = disque.personnes_actives(self.source())
        except SystemExit:
            raise Refus("gedcom") from None
        if self.reglages["centre"] not in personnes:
            raise Refus("gedcom")
        if not self.coffre.is_dir():
            raise Refus("coffre")
        centres = disque.centres_configures(self.reglages, personnes)
        return personnes if brut else disque.exposes(personnes, self.montrer_vivants())[0], centres

    def source(self):
        """Relit le choix du carnet et de l'arbre à chaque demande : « carnet.py activer » ou « arbre.py ouvrir »
        peuvent avoir eu lieu depuis le lancement."""
        with contextlib.suppress(OSError, ValueError, AttributeError):
            fichier = disque.ICI / "reglages.json"
            actuels = json.loads(fichier.read_text(encoding="utf-8"))
            self.reglages = {**self.reglages, **{c: actuels.get(c) for c in ("carnet", "arbre", "arbre_travail")}}
        return self.reglages

    def montrer_vivants(self):
        """Le masquage peut être activé pendant le service : le choix est relu à chaque rendu
        et à chaque accès à une note. S'il ne peut pas être relu, les vivants sont masqués."""
        try:
            return disque.montrer_vivants(json.loads((disque.ICI / "reglages.json").read_text(encoding="utf-8")))
        except (OSError, ValueError, AttributeError):
            return False

    def page(self, enregistree=False):
        """La page du disque et les tableaux à jour. `enregistree` : version destinée à disque.html,
        complète comme celle de disque.py ; sinon la page servie, qui reçoit le panneau de modification."""
        personnes, centres = self.arbre(brut=True)
        # Refuser les liens symboliques avant que la lecture ne crée des notes manquantes.
        for racine in centres:
            self.dossier(personnes, centres, racine)
        coffre, suivi = disque.source_suivi(self.reglages, personnes)
        self.etat_carnet = None if suivi is None else "illisible" if isinstance(suivi, disque.CarnetIllisible) else "actif"
        if self.etat_carnet:
            # L'éditeur reste lié au coffre : créer les notes manquantes, sans les afficher sur le disque.
            for racine in centres:
                disque.notes(str(self.coffre), disque.sous_dossier(personnes, racine, centres[0]))
        else:
            coffre = str(self.coffre)  # coffre résolu par le service
        montrer = self.montrer_vivants()
        N, tables, _ = disque.calculer(personnes, centres, montrer, coffre, suivi,
                                       disque.preuves_actives(self.reglages | {"afficher_vivants": montrer}))
        historique = disque.charger_historique()
        connus = [c["id"] for c in historique["catalogs"]]
        choisis = self.reglages.get("pays")
        pays = [c for c in (["fr"] if choisis is None else choisis) if c in connus]
        page = disque.habiller(N, tables, bool(coffre) or bool(suivi), self.langue, pays, historique,
                               disque.modele_masque(personnes, centres, montrer, coffre, suivi, N))
        constats = disque.coherence_active(self.reglages | {"afficher_vivants": montrer})
        if constats is not None:
            page = disque.ajouter_constats(page, personnes, montrer, constats)
        if enregistree:
            page = disque.ajouter_mes_enquetes(page, personnes, centres, montrer, self.reglages.get("arbre"))
        return page, tables

    def regenerer(self):
        """Actualise aussi disque.html (sans panneau ni secret)."""
        page, tables = self.page(enregistree=True)
        with contextlib.suppress(OSError):
            (disque.ICI / "disque.html").write_text(page, encoding="utf-8")
        return tables

    def signature(self):
        """Version de la source active : une page générée avant un réexport ou un enregistrement ne peut plus écrire."""
        try:
            return hashlib.sha256(self.fichier_source().read_bytes()).hexdigest()
        except (SystemExit, OSError):
            raise Refus("gedcom") from None

    def fichier_source(self):
        if self.source().get("arbre_travail"):
            return disque.ICI / pathlib.Path(self.reglages["arbre_travail"]).expanduser()
        return disque.chercher_gedcom()

    def panneau(self):
        script = (disque.ICI / "edition.html").read_text(encoding="utf-8")
        return script.replace("__CSRF__", self.csrf).replace("__ARBRE__", self.signature()).replace("__CARNET__", self.etat_carnet or "")

    def dossier(self, personnes, centres, racine):
        """(dossier, statuts, fiches) d'un centre, après refus de tout lien symbolique."""
        sous = disque.sous_dossier(personnes, racine, centres[0])
        chemins = disque.fichiers_notes(self.coffre, sous)
        base = self.coffre.resolve()
        for chemin in chemins:
            notes.chemin_sur(base, *chemin.relative_to(self.coffre).parts)
        return chemins

    def enquete(self, demande):
        """Identifie le centre de recherche, le numéro Sosa et la personne avant toute lecture ou écriture."""
        personnes, centres = self.arbre()
        rang = {i: k for k, i in enumerate(personnes)}
        racine = next((i for i in centres if str(rang[i]) == demande.get("centre")), None)
        sosa = demande.get("sosa")
        if racine is None or type(sosa) is not int or demande.get("arbre") != self.signature():
            raise Refus("personne")
        personne = disque.positions(personnes, racine).get(sosa)
        if personne is None or rang[personne] != demande.get("personne"):
            raise Refus("personne")
        # Vivants masqués : ni leurs notes ni leur nom ne doivent apparaître à l'écran.
        en_vie = set() if self.montrer_vivants() else disque.proteges(self.arbre(brut=True)[0])
        self.masques |= {disque.sous_dossier(personnes, r, centres[0]) for r in centres if r in en_vie}
        if personne in en_vie:
            raise Refus("vivant")
        dossier, statuts, fiches = self.dossier(personnes, centres, racine)
        if not (statuts.is_file() and fiches.is_file()):
            raise Refus("absent")
        return statuts, fiches

    def relatif(self, chemin):
        return "/".join("…" if p in self.masques else p for p in chemin.relative_to(self.coffre).parts)

    def lire(self, demande):
        statuts, fiches = self.enquete(demande)
        a, b = statuts.read_bytes(), fiches.read_bytes()
        etat = notes.lire(a, b, demande["sosa"], disque.LANGUES)
        return {**etat, "carnet": self.carnet_actif(), "arbre": self.fichier_source().name, "fichiers": [self.relatif(statuts), self.relatif(fiches)], "empreinte": notes.empreinte(a, b)}

    def preparer(self, demande):
        """Changements demandés par rapport au contenu actuel, sans rien écrire."""
        statuts, fiches = self.enquete(demande)
        a, b = statuts.read_bytes(), fiches.read_bytes()
        if demande.get("empreinte") != notes.empreinte(a, b):
            raise Refus("conflit")
        sosa = demande["sosa"]
        etat = notes.lire(a, b, sosa, disque.LANGUES)
        voulus, champs = demande.get("statuts"), demande.get("champs")
        if not isinstance(voulus, list) or not set(voulus) <= set(notes.STATUTS) or not isinstance(champs, dict):
            raise Refus("valeur")
        champs = notes.valider(champs, etat["champs"])
        # Un champ non modifié ne doit jamais provoquer d'écriture.
        champs = {c: v for c, v in champs.items() if v != etat["champs"].get(c, "")}
        nouveaux = [(statuts, a, notes.modifier_statuts(a, sosa, voulus, disque.LANGUES, self.langue)),
                    (fiches, b, notes.modifier_fiche(b, sosa, champs, disque.LANGUES, self.langue))]
        return [(c, avant, apres) for c, avant, apres in nouveaux if avant != apres]

    def apercu(self, demande):
        changements = self.preparer(demande)
        return {"diffs": [{"fichier": self.relatif(c), "lignes": notes.differences(a, b, c.name)} for c, a, b in changements]}

    def enregistrer(self, demande):
        changements = self.preparer(demande)
        if not changements:
            raise Refus("rien")
        self.derniere = notes.enregistrer(changements)
        centres = self.actualiser()
        return {"sauvegardes": [self.relatif(copie) for *_, copie in self.derniere], "centres": centres, "carnet": self.carnet_actif()}

    def annuler(self, _demande):
        """Rétablit, octet pour octet, les fichiers de la dernière modification de cette session."""
        if not self.derniere:
            raise Refus("rien")
        for chemin, _, apres, _ in self.derniere:
            notes.chemin_sur(self.coffre.resolve(), *chemin.relative_to(self.coffre).parts)
            if not chemin.is_file() or chemin.read_bytes() != apres:
                raise Refus("conflit")
        notes.enregistrer([(chemin, apres, avant) for chemin, avant, apres, _ in self.derniere])
        self.derniere = None
        centres = self.actualiser()
        return {"centres": centres, "carnet": self.carnet_actif()}

    def carnet_actif(self):
        """"actif", "illisible" ou "" : ce que le disque affiche à la place des notes."""
        if not self.source().get("carnet"):
            return ""
        return self.etat_carnet or "actif"

    def actualiser(self):
        """L'écriture est faite : un échec de régénération ne doit pas la faire passer pour un échec."""
        try:
            return self.regenerer()
        except (Refus, OSError):
            return None


def gestionnaire(service):
    actions = {"/api/lire": service.lire, "/api/apercu": service.apercu,
               "/api/enregistrer": service.enregistrer, "/api/annuler": service.annuler}

    class Gestionnaire(BaseHTTPRequestHandler):
        server_version, sys_version = "AncestorScope", ""
        timeout = 30

        def log_message(self, *args):
            pass  # les adresses contiennent le jeton d'ouverture : rien n'est journalisé

        def repondre(self, code, contenu=b"", type_="text/plain; charset=utf-8", entetes=()):
            self.send_response(code)
            for nom, valeur in [*ENTETES.items(), ("Content-Type", type_), ("Content-Length", str(len(contenu))), *entetes]:
                self.send_header(nom, valeur)
            self.end_headers()
            self.wfile.write(contenu)

        def json(self, code, objet):
            self.repondre(code, json.dumps(objet, ensure_ascii=False).encode("utf-8"), "application/json")

        @property
        def adresse(self):
            return f"127.0.0.1:{self.server.server_address[1]}"

        def hote_attendu(self):
            # Bloque la redirection DNS : un autre nom d'hôte pointant sur 127.0.0.1 est refusé.
            return self.headers.get("Host") == self.adresse

        def authentifie(self):
            nom = f"ancestorscope_{self.server.server_address[1]}="
            for morceau in self.headers.get("Cookie", "").split(";"):
                if morceau.strip().startswith(nom):
                    return hmac.compare_digest(morceau.strip()[len(nom):].encode(), service.session.encode())
            return False

        def do_GET(self):
            url = urlsplit(self.path)
            if not self.hote_attendu():
                return self.repondre(403)
            if url.path == "/ouvrir":
                jeton = parse_qs(url.query).get("jeton", [""])[0]
                with service.verrou:
                    attendu = service.jeton_ouverture
                    if not attendu or not hmac.compare_digest(jeton.encode(), attendu.encode()):
                        return self.repondre(403, (disque.tr("service_link_used")).encode("utf-8"))
                    service.jeton_ouverture = None
                cookie = f"ancestorscope_{self.server.server_address[1]}={service.session}; HttpOnly; SameSite=Strict; Path=/"
                return self.repondre(303, entetes=[("Location", "/"), ("Set-Cookie", cookie)])
            if url.path != "/":
                return self.repondre(404)
            if not self.authentifie():
                return self.repondre(403, disque.tr("service_link_used").encode("utf-8"))
            try:
                with service.verrou:
                    page = service.page()[0] + service.panneau()
            except (Refus, OSError):
                return self.repondre(500, disque.tr("service_page_failed").encode("utf-8"))
            self.repondre(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            # Session, origine exacte, jeton propre à la page et JSON : une autre page web ne peut pas réunir les quatre.
            if not (self.hote_attendu() and self.authentifie()
                    and self.headers.get("Origin") == "http://" + self.adresse
                    and self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"
                    and hmac.compare_digest(self.headers.get("X-AncestorScope", "").encode("latin-1"), service.csrf.encode())
                    and self.headers.get("Content-Type") == "application/json"):
                return self.json(403, {"erreur": "interdit"})
            if self.path == "/api/arreter":
                self.json(200, {})
                return threading.Thread(target=self.server.shutdown).start()
            if self.path not in actions:
                return self.repondre(404)
            try:
                taille = int(self.headers.get("Content-Length", ""))
                if not 0 <= taille <= TAILLE_MAX:
                    raise ValueError
                demande = json.loads(self.rfile.read(taille).decode("utf-8"))
                if not isinstance(demande, dict):
                    raise ValueError
            except ValueError:
                return self.json(400, {"erreur": "valeur"})
            try:
                with service.verrou:
                    reponse = actions[self.path](demande)
            except Refus as refus:
                return self.json(409, {"erreur": refus.code, "detail": refus.detail})
            except OSError as e:
                return self.json(500, {"erreur": "ecriture", "detail": e.strerror or ""})
            self.json(200, reponse)

    return Gestionnaire


def demarrer(reglages, port=0):
    """Prépare le service sans le lancer : (serveur, service)."""
    service = Service(reglages)
    serveur = ThreadingHTTPServer(("127.0.0.1", port), gestionnaire(service))
    serveur.daemon_threads = True
    return serveur, service


def main():
    reglages = disque.reglages()
    coffre = reglages.get("coffre_obsidian")
    if not coffre or not pathlib.Path(coffre).expanduser().is_dir():
        sys.exit(disque.tr("service_needs_vault"))
    serveur, service = demarrer(reglages)
    try:
        service.page()  # échoue tôt et clairement si le GEDCOM ou les notes posent problème
    except Refus as refus:
        sys.exit(disque.tr("service_refused", code=refus.code, detail=refus.detail))
    adresse = f"http://127.0.0.1:{serveur.server_address[1]}/ouvrir?jeton={service.jeton_ouverture}"
    print(disque.tr("service_started", url=adresse), flush=True)
    if "--sans-ouvrir" not in sys.argv:
        webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.server_close()
        print(disque.tr("service_stopped"))


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\n" + disque.tr("interrupted"))
    except Refus as refus:
        sys.exit(disque.tr("service_refused", code=refus.code, detail=refus.detail))
