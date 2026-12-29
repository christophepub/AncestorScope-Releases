#!/usr/bin/env python3
"""Atelier local : ajouter, corriger, exporter et mettre à jour son arbre depuis le disque.

Lancer : double-cliquer sur modifier-arbre.command (Mac) ou modifier-arbre.bat (Windows). Arrêter : Ctrl+C.
N'écoute que sur 127.0.0.1, sans Obsidian ni carnet. Sans ce service, disque.html reste en lecture seule.

Local workshop to add, correct, export and update the tree from the disk. See GUIDE.en.md.
"""
import base64, copy, hashlib, hmac, json, pathlib, re, secrets, sys, tempfile, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import arbre, carnet, disque, preuves
from carnet import Refus

TAILLE_MAX = 30_000_000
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

    def __init__(self):
        self.jeton_ouverture, self.session, self.csrf = (secrets.token_urlsafe(32) for _ in range(3))
        self.verrou = threading.Lock()
        self.langue = disque.LANGUE
        self.derniere = None  # (copie de la révision précédente, révision écrite)
        self.pieces = None  # dossier des pièces jointes de l'arbre affiché

    def reglages(self):
        # Relus à chaque accès : le masquage peut être activé pendant le service.
        return arbre.lire_reglages()

    def contexte(self):
        r = self.reglages()
        travail = arbre.ouvrir(r)
        doc = arbre.appliquer(travail.base, travail.t)[0]
        return r, travail, arbre.personnes_de(doc)

    def caches(self, r, personnes):
        return set() if disque.montrer_vivants(r) else disque.proteges(personnes)

    def page(self):
        r, travail, personnes = self.contexte()
        if r.get("centre") not in personnes:
            raise Refus("center_missing")
        centres = [i for i in dict.fromkeys([r["centre"], *(r.get("centres_recherche") or [])]) if i in personnes]
        historique = disque.charger_historique()
        connus = [c["id"] for c in historique["catalogs"]]
        coffre, suivi = disque.source_suivi(r, personnes)
        self.pieces = arbre.dossier_pieces(travail.chemin)
        faits = disque.preuves_actives(r)
        # L'atelier ne sert que les pièces copiées à côté de l'arbre : pas de lien mort vers les autres.
        for f in (f for liste in faits.values() for f in liste):
            for m in f["media"] + [m for c in f["citations"] for m in c.get("media", [])]:
                if m["e"] == "available" and ".pieces/" not in m["h"]:
                    m["h"] = ""
        page = disque.construire(personnes, centres, disque.montrer_vivants(r), coffre, self.langue,
                                 [c for c in (r.get("pays") if r.get("pays") is not None else ["fr"]) if c in connus], historique, suivi, r.get("arbre"),
                                 # « Mes enquêtes » reste dans disque.html : l'atelier recharge la page à chaque
                                 # enregistrement et ferait perdre un carnet ouvert dans le navigateur.
                                 carnet_page=False, preuves=faits,
                                 constats=disque.coherence_active(r))[0]
        textes = {c: l["atelier"] for c, l in disque.LANGUES.items()}
        panneau = (disque.ICI / "atelier.html").read_text(encoding="utf-8")
        panneau = panneau.replace("__TEXTES__", json.dumps(textes, ensure_ascii=False).replace("<", "\\u003c"))
        return page + panneau.replace("__CSRF__", self.csrf).replace("__REVISION__", self.revision(travail))

    def revision(self, travail):
        return hashlib.sha256(travail.avant).hexdigest()

    def verifier(self, demande):
        """Une page préparée avant une autre modification ne peut plus écrire."""
        r, travail, personnes = self.contexte()
        if demande.get("revision") != self.revision(travail):
            raise Refus("ar_stale")
        return r, travail, personnes

    def reference(self, personnes, caches, rang):
        ids = list(personnes)
        if type(rang) is not int or not 0 <= rang < len(ids):
            raise Refus("ar_unknown_person", value=rang)
        if ids[rang] in caches:
            raise Refus("ar_living_hidden")
        return ids[rang]

    def personne(self, demande):
        r, travail, personnes = self.verifier(demande)
        i = self.reference(personnes, self.caches(r, personnes), demande.get("personne"))
        doc = arbre.appliquer(travail.base, travail.t)[0]
        bloc = doc.index("INDI")[i]
        return {"champs": {c: doc.champ(bloc, c) for c in arbre.CHAMPS},
                "parents": [personnes[q]["sexe"] for q in personnes[i]["parents"]],
                "attestations": sorted(personnes[i].get("attest", {})), **self.liens(r, travail, personnes, i),
                **self.faits_citables(r, doc, personnes, i)}

    def liens(self, r, travail, personnes, i):
        """Les liens aux parents visibles, avec leur nature, leur certitude et leur historique."""
        caches, ids = self.caches(r, personnes), list(personnes)
        p, liens, historique = personnes[i], [], []
        if caches and disque.filiation_protegee(personnes, i, caches):
            return {"liens": [], "historique": []}
        t, base = travail.t, arbre.personnes_de(travail.base)
        refs = arbre.appliquer(travail.base, t)[1]
        identite = next((a["id"] for a in t["added"] if refs.get(a["id"]) == i), None) or next(
            (k for k, v in arbre.references(t, base).items() if v == i), None)
        fiches = {**arbre.references(t, base), **{a["id"]: refs.get(a["id"]) for a in t["added"]}}
        for q in arbre.historique(t, identite):
            parent = fiches.get(q["parent"])
            if parent in personnes and parent not in caches:
                historique.append({"role": q["role"], "parent": ids.index(parent), "nature": q["nature"],
                                   "status": q["status"], "date": q["date"]})
        for adoptive in (False, True):
            parents = disque.parents_de(p, adoptive)
            if adoptive:
                connus = p.get("liens", {}) if p.get("vue") == "adopted" else p.get("adoptive", {}).get("liens", {})
            else:
                connus = {} if p.get("vue") == "adopted" else p.get("liens", {})
            for q in parents:
                if q not in caches:
                    role = "mother" if personnes[q]["sexe"] == "F" else "father"
                    lu = connus.get(arbre.NUMEROS[role], {})
                    liens.append({"role": role, "adoptive": adoptive, "autre": ids.index(q),
                                  "nature": lu.get("nature", ""), "certitude": lu.get("certitude", "")})
        return {"liens": liens, "historique": historique}

    def faits_citables(self, r, doc, personnes, i):
        """Les faits auxquels une source peut être attachée, et les sources déjà saisies."""
        caches, ids = self.caches(r, personnes), list(personnes)
        individus, familles = doc.index("INDI"), doc.index("FAM")
        cibles = [{"kind": k} for k in ("birth", "baptism", "death", "burial")
                  if k in preuves.CREABLES or preuves.structures(doc, individus[i], k)]
        for f in doc.pointeurs(individus[i], "FAMS"):
            if f in familles:
                q = next((q for q in doc.pointeurs(familles[f], "HUSB") + doc.pointeurs(familles[f], "WIFE") if q != i), "")
                if q in personnes and q not in caches:
                    cibles.append({"kind": "marriage", "autre": ids.index(q)})
        for q in personnes[i]["parents"]:
            if q not in caches:
                cibles.append({"kind": "mother" if personnes[q]["sexe"] == "F" else "father", "autre": ids.index(q),
                               "adoptive": personnes[i].get("vue") == "adopted"})
        for q in personnes[i].get("adoptive", {}).get("parents", []):
            if q not in caches and not (caches and disque.filiation_protegee(personnes, i, caches)):
                cibles.append({"kind": "mother" if personnes[q]["sexe"] == "F" else "father", "autre": ids.index(q),
                               "adoptive": True})
        # Un titre de source peut nommer un vivant : la liste n'est pas proposée quand ils sont masqués.
        return {"cibles": cibles, "sources": [] if caches else preuves.sources(doc)}

    def preparer(self, demande):
        r, travail, personnes = self.verifier(demande)
        caches = self.caches(r, personnes)
        nom = lambda i: disque.LANGUES[self.langue]["ui"]["living"] if i in caches else personnes[i]["nom"]
        i = self.reference(personnes, caches, demande.get("personne"))
        plan, lignes, action = arbre.Plan(travail), [], demande.get("action")
        champs = demande.get("champs") or {}
        if not isinstance(champs, dict):
            raise Refus("ar_bad_value", field="champs")
        role, nature = demande.get("role"), demande.get("nature") or ""
        adoptive = demande.get("adoptive") is True
        try:
            if action == "ajouter":
                plan.ajouter(i, role, champs, demande.get("vivant") is not True, demande.get("distinct") is True, nature)
                nouveau = " ".join(v for v in (champs.get("given"), champs.get("surname")) if v)
            elif action == "relier":
                cible = self.reference(personnes, caches, demande.get("parent"))
                plan.relier(i, role, cible, nature)
                nouveau = nom(cible)
            elif action == "attester":
                plan.attester(i, role, demande.get("acte"))
            elif action == "retirer":
                plan.retirer_attestation(i, role)
            elif action == "qualifier":
                parent, p = plan.parent_affiche(i, role, adoptive)
                # Préciser un lien qui touche un vivant masqué en dirait quelque chose.
                if parent in caches or caches and disque.filiation_protegee(plan.personnes, i, caches):
                    raise Refus("ar_living_hidden")
                certitude = demande.get("certitude") or ""
                plan.qualifier(i, role, nature, certitude, adoptive)
            elif action == "citer":
                kind, saisie = demande.get("cible"), demande.get("citation")
                if not isinstance(saisie, dict):
                    raise Refus("ar_bad_value", field="citation")
                conjoint = ""
                if kind == "marriage":
                    conjoint = self.reference(personnes, caches, demande.get("autre"))
                elif kind in preuves.FILIATIONS:
                    parent = plan.parent_affiche(i, kind, adoptive)[0]
                    if parent in caches:
                        raise Refus("ar_living_hidden")
                medias = []
                if demande.get("lien"):
                    medias.append({"file": preuves.lien(str(demande["lien"])), "title": ""})
                if demande.get("piece"):
                    nom_piece, contenu = self.lire_piece(demande["piece"])
                    reference, copie = arbre.preparer_piece(travail.chemin, nom_piece, contenu)
                    medias.append({"file": reference, "title": nom_piece[:200]})
                    plan.piece = copie, contenu
                plan.citer(i, kind, {**saisie, "media": medias}, conjoint,
                           adoptive if kind in preuves.FILIATIONS else None)
                ajoutee = plan.t["citations"][-1]["citation"]
            elif action == "justifier":
                # Le motif est un texte libre : ni lecture ni ajout quand les vivants sont masqués.
                if not disque.montrer_vivants(r):
                    raise Refus("ar_living_hidden")
                plan.justifier(demande.get("constat"), demande.get("motif"))
            elif action == "retirer_citation":
                entree = next((e for e in plan.t["citations"] if e["id"] == demande.get("citation")), None)
                if not entree or plan.refs.get(entree["person"]) != i:
                    raise Refus("nb_nothing")
                plan.retirer_citation(entree["id"])
                ajoutee = entree["citation"]
            elif action == "modifier":
                plan.modifier(i, champs)
                lignes = [{"champ": c, "avant": a, "apres": b} for c, a, b in plan.changes]
            else:
                raise Refus("ar_bad_value", field="action")
        except Refus as e:
            if e.cle == "ar_namesake" and caches:
                raise Refus("ar_namesake", list=disque.LANGUES[self.langue]["ui"]["living"]) from None
            raise
        lien = None
        if action in ("ajouter", "relier"):
            lien = {"nouveau": nouveau, "role": role, "enfant": nom(i), "fratrie": [nom(x) for x in plan.fratrie(i)],
                    "nature": nature, "conflit": nature != "adopted" and arbre.NUMEROS[role] in plan.personnes[i].get("attest", {})}
        elif action in ("attester", "retirer"):
            lien = {"attestation": action, "role": role, "enfant": nom(i)}
        elif action == "qualifier":
            lien = {"qualification": nature, "certitude": certitude, "role": role, "enfant": nom(i)}
        elif action == "justifier":
            lien = {"justification": plan.t["justifications"][-1]["text"]}
        elif action in ("citer", "retirer_citation"):
            lien = {"citation": action, "titre": ajoutee["title"], "enfant": nom(i)}
        return r, travail, plan, {"lignes": lignes, "lien": lien}

    def lire_piece(self, piece):
        try:
            nom = pathlib.PurePosixPath(str(piece["nom"]).replace("\\", "/")).name
            return nom, base64.b64decode(piece["donnees"], validate=True)
        except (KeyError, TypeError, ValueError):
            raise Refus("ar_bad_file") from None

    def apercu(self, demande):
        return self.preparer(demande)[3]

    def enregistrer(self, demande):
        r, travail, plan, _ = self.preparer(demande)
        if plan.piece:
            arbre.garder_piece(*plan.piece)
        copie = arbre.enregistrer_plan(r, travail, plan.t)
        self.derniere = (copie, travail.t["revision"])
        return {"sauvegarde": copie.name}

    def annuler(self, demande):
        r, travail, _ = self.verifier(demande)
        if not self.derniere or travail.t["revision"] != self.derniere[1]:
            raise Refus("nb_nothing")
        ancien = arbre.valider(json.loads(carnet.octets(self.derniere[0]).decode("utf-8")))
        if ancien["source"] == travail.t["source"]:
            arbre.enregistrer_plan(r, travail, ancien)
        else:
            brut = carnet.octets(arbre.copie_source(travail.chemin, ancien["source"]["sha256"]))
            arbre.appliquer_mise_a_jour(r, travail, brut, ancien, {})
        self.derniere = None
        return {}

    def mise_a_jour(self, demande):
        r, travail, _ = self.verifier(demande)
        if not disque.montrer_vivants(r):
            # Le bilan nomme des personnes : il n'est pas montré quand les vivants sont masqués.
            raise Refus("ar_update_hidden")
        try:
            brut = base64.b64decode(demande.get("fichier", ""), validate=True)
        except (ValueError, TypeError):
            raise Refus("ar_bad_file") from None
        meme, distinct, choix = demande.get("meme", {}), demande.get("distinct", []), demande.get("choisir", {})
        if not (isinstance(meme, dict) and isinstance(distinct, list) and isinstance(choix, dict)):
            raise Refus("ar_bad_value", field="choix")
        t, bilan, suivies = arbre.mettre_a_jour(travail, brut, meme, distinct, choix)
        apres = arbre.personnes_de(arbre.Gedcom(brut))
        nom = lambda i: f"{apres[i]['nom']} {apres[i].get('nDATE', '')}".strip() if i in apres else i
        bilan["new"] = [nom(i) for i in bilan["new"]]
        bilan["undecided"] = [{"cle": k, "nom": n, "candidats": [{"ref": c, "nom": nom(c)} for c in l]}
                              for k, n, l in bilan["undecided"]]
        return r, travail, brut, t, bilan, suivies

    def maj_apercu(self, demande):
        return self.mise_a_jour(demande)[4]

    def maj_appliquer(self, demande):
        r, travail, brut, t, bilan, suivies = self.mise_a_jour(demande)
        if bilan["undecided"]:
            raise Refus("ar_decide_first")
        if t == travail.t:
            raise Refus("nb_nothing")
        copie = arbre.appliquer_mise_a_jour(r, travail, brut, t, suivies)
        self.derniere = (copie, travail.t["revision"])
        return {"sauvegarde": copie.name}

    def export(self, masquer):
        r, travail, _ = self.contexte()
        with tempfile.TemporaryDirectory() as d:
            sortie = pathlib.Path(d) / "export.ged"
            arbre.exporter(travail, sortie, disque.montrer_vivants(r) and not masquer,
                           disque.LANGUES[self.langue]["ui"]["living"])
            return sortie.read_bytes()

    def etat(self, demande):
        r, travail, personnes = self.verifier(demande)
        attente = arbre.appliquer(travail.base, travail.t)[2]
        return {"fichier": travail.chemin.name, "ajouts": len(travail.t["added"]), "corrections": len(travail.t["corrections"]),
                "conflits": len(travail.t["conflicts"]), "attente": len(attente), "annulable": bool(self.derniere),
                "masque": not disque.montrer_vivants(r), "vivants": len(disque.vivants(personnes))}


def gestionnaire(service):
    actions = {"/api/" + n: getattr(service, n) for n in
               ("etat", "personne", "apercu", "enregistrer", "annuler", "maj_apercu", "maj_appliquer")}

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

        def authentifie(self):
            nom = f"ancestorscope_arbre_{self.server.server_address[1]}="
            return any(m.strip().startswith(nom) and hmac.compare_digest(m.strip()[len(nom):].encode(), service.session.encode())
                       for m in self.headers.get("Cookie", "").split(";"))

        def do_GET(self):
            url = urlsplit(self.path)
            # Bloque la redirection DNS : un autre nom d'hôte pointant sur 127.0.0.1 est refusé.
            if self.headers.get("Host") != self.adresse:
                return self.repondre(403)
            if url.path == "/ouvrir":
                jeton = parse_qs(url.query).get("jeton", [""])[0]
                with service.verrou:
                    attendu = service.jeton_ouverture
                    if not attendu or not hmac.compare_digest(jeton.encode(), attendu.encode()):
                        return self.repondre(403, disque.tr("link_used").encode("utf-8"))
                    service.jeton_ouverture = None
                cookie = f"ancestorscope_arbre_{self.server.server_address[1]}={service.session}; HttpOnly; SameSite=Strict; Path=/"
                return self.repondre(303, entetes=[("Location", "/"), ("Set-Cookie", cookie)])
            piece = re.fullmatch(r"/[^/]+\.pieces/([0-9a-f]{16}(\.[a-z]+))", unquote(url.path))
            if url.path not in ("/", "/export.ged") and not piece:
                return self.repondre(404)
            if not self.authentifie():
                return self.repondre(403, disque.tr("link_used").encode("utf-8"))
            if piece:
                return self.piece(piece[1], piece[2])
            try:
                with service.verrou:
                    if url.path == "/":
                        return self.repondre(200, service.page().encode("utf-8"), "text/html; charset=utf-8")
                    contenu = service.export(parse_qs(url.query).get("masquer") == ["1"])
                self.repondre(200, contenu, "application/octet-stream",
                              [("Content-Disposition", 'attachment; filename="ancestorscope-export.ged"')])
            except Refus as e:
                self.repondre(500, disque.tr(e.cle, **e.valeurs).encode("utf-8"))
            except OSError:
                self.repondre(500, disque.tr("page_failed").encode("utf-8"))

        def piece(self, nom, extension):
            """Une pièce du dossier de travail, désignée par son empreinte : aucun autre chemin n'est servi."""
            chemin = service.pieces / nom if service.pieces else None
            if extension not in preuves.FORMATS or not chemin or not chemin.is_file():
                return self.repondre(404)
            try:
                if not disque.montrer_vivants(service.reglages()):
                    return self.repondre(403)
                self.repondre(200, chemin.read_bytes(), preuves.FORMATS[extension])
            except (Refus, OSError):
                self.repondre(500)

        def do_POST(self):
            # Session, origine exacte, jeton propre à la page et JSON : une autre page web ne peut pas réunir les quatre.
            if not (self.headers.get("Host") == self.adresse and self.authentifie()
                    and self.headers.get("Origin") == "http://" + self.adresse
                    and self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"
                    and hmac.compare_digest(self.headers.get("X-AncestorScope", "").encode("latin-1"), service.csrf.encode())
                    and self.headers.get("Content-Type") == "application/json"):
                return self.json(403, {"message": "403"})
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
                return self.json(400, {"message": "400"})
            try:
                with service.verrou:
                    reponse = actions[self.path](demande)
            except Refus as e:
                return self.json(409, {"erreur": e.cle, "message": disque.tr(e.cle, **e.valeurs)})
            except OSError as e:
                return self.json(500, {"erreur": "ecriture", "message": e.strerror or "I/O"})
            self.json(200, reponse)

    return Gestionnaire


def demarrer(port=0):
    """Prépare le service sans le lancer : (serveur, service)."""
    service = Service()
    serveur = ThreadingHTTPServer(("127.0.0.1", port), gestionnaire(service))
    serveur.daemon_threads = True
    return serveur, service


def main():
    disque.reglages()
    serveur, service = demarrer()
    try:
        service.page()  # échoue tôt et clairement si le GEDCOM pose problème
    except Refus as e:
        sys.exit(disque.tr(e.cle, **e.valeurs))
    adresse = f"http://127.0.0.1:{serveur.server_address[1]}/ouvrir?jeton={service.jeton_ouverture}"
    print(disque.tr("ar_service", url=adresse), flush=True)
    if "--sans-ouvrir" not in sys.argv:
        webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.server_close()


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\n" + disque.tr("interrupted"))
