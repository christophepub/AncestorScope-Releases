"""Compagnon de recette V3. Le serveur ne reçoit aucun chemin du navigateur."""
from dataclasses import replace
import argparse
import base64
import binascii
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from time import monotonic
import secrets
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from construire import arbre_fictif, construire, greffer, disque
from arbre import Gedcom
from dossier import Dossier, MAX_ECHANGE, creer, lire_fichier, restaurer
from medias import Medias, Reference, cle_reference, inventaire, origine, references_par_fiche
from pont import resoudre
import production


class Service:
    def __init__(self, carnet, travail, url_media=None, *, web=False):
        self.carnet = carnet
        self.travail = travail
        self.ouverture = secrets.token_urlsafe(32)
        self.jeton = secrets.token_urlsafe(32)
        self.recette = not carnet.prive
        self.web = web
        local = {"web": True, "nom": "Carnet Markdown"} if web else {
            "jeton": self.jeton, "nom": carnet.racine.name, "dossier": str(carnet.racine)}
        self.medias = Medias(carnet.racine)
        if carnet.prive:
            local["prive"] = True
            if url_media:
                raise ValueError("parametre_de_recette_incompatible")
            _, source, ged, personnes = production.ouvrir(carnet.racine)
            carte = source["id_pilote"]
            self.empreinte = source["empreinte"]
            self.echange = {"schema": "ancestorscope.v3.integration-locale", "version": 1,
                            "importId": source["import"], "empreinte": self.empreinte}
            exposees = disque.exposes(personnes, True)[0]
            identites = [carte[x] if not (p.get("reserve") or p.get("tus") or p.get("masque")) else None
                         for x, p in exposees.items()]
            self.fiches = {id_: {"naissance": p.get("nDATE", ""), "lieu": p.get("nPLAC", "")}
                           for id_, p in zip(identites, exposees.values(), strict=True) if id_}
            cfg = {"prive": True, "importId": source["import"], "empreinte": self.empreinte, "identites": identites,
                   "declarations": production.declarations_gedcom(ged, carte, self.fiches),
                   "referencesMedias": references_par_fiche(ged, personnes, carte, montrer=True)}
            self.personnes = personnes
            self.centres = source["centres"]
            self.configuration = cfg
            self.local = local
            if not web:
                self.page = greffer(personnes, self.centres, True, cfg, local)
        else:
            origine_media = origine(url_media, recette=True) if url_media else None
            if url_media and (not origine_media or origine_media[1] not in ("127.0.0.1", "::1")):
                raise ValueError("serveur_media_fictif_loopback_requis")
            ged, _, registre = arbre_fictif(url_media)
            carte, _ = resoudre(registre["uids"]["INDI"], registre, registre["sha_export"])
            self.empreinte = registre["sha_export"]
            self.page = construire(travail, local=local, url_media=url_media)
            self.echange = json.loads(lire_fichier(travail / "carnet-fictif.json"))
        self.ged = ged
        self.refs = inventaire(Gedcom(ged), carte)
        self.refs_par_cle = {cle_reference(ref): ref for ref in self.refs}
        self.consentements = {}
        self.proposition_gedcom = None
        self.notes_externes = {}
        self.suivant = None

    def lier(self):
        if self.carnet.prive:
            actuel, source, _, _ = production.ouvrir(self.carnet.racine)
            if source["empreinte"] != self.empreinte:
                raise ValueError("reouvrir_le_disque")
        else:
            actuel = Dossier(self.carnet.racine)
        projection = actuel.modele
        projection.pop("originaux")
        projection.pop("normalisation")
        return {**self.echange, "carnet": projection}

    def agir(self, demande):
        action = demande["action"]
        if self.web and action in ("apercu", "telecharger"):
            raise ValueError("reseau_desactive")
        if action == "lecture":
            return self.lier()
        if action == "export_dossier":
            return {"contenu": base64.b64encode(self.carnet.exporter_dossier()).decode()}
        if action == "export":
            return {"contenu": base64.b64encode(self.carnet.exporter()).decode()}
        if not self.recette and action == "apercu_reexport":
            brut = base64.b64decode(demande["contenu"], validate=True)
            proposition, *_ = production.preparer_reexport(self.carnet.racine, brut)
            jeton = secrets.token_urlsafe(24)
            self.proposition_gedcom = (jeton, brut, proposition)
            return {**proposition, "jeton": jeton}
        if not self.recette and action == "confirmer_reexport":
            en_attente = self.proposition_gedcom
            if not en_attente or demande.get("jeton") != en_attente[0]:
                raise ValueError("proposition_obsolete")
            _, brut, proposition = en_attente
            carnet, *_ = production.confirmer_reexport(self.carnet.racine, brut, proposition)
            suivant = Service(carnet, self.travail, web=self.web)
            self.proposition_gedcom = None
            self.suivant = suivant
            return {"reouvrir_web": True} if self.web else {"reouvrir": "?"+suivant.ouverture}
        if action == "note":
            return self.carnet.note(demande["id"])[2]
        if action == "modifier":
            return self.carnet.modifier_note(*(demande[k] for k in (
                "id", "revision", "empreinte", "texte", "priorite", "certitude")))
        personne = demande["personne"]
        if personne not in (self.carnet.personnes() if self.recette else self.fiches):
            raise ValueError("personne_non_rattachee")
        if not self.recette and action == "apercu_note_externe":
            brut = base64.b64decode(demande["contenu"], validate=True)
            apercu = self.carnet.apercu_note_externe(brut, personne)
            jeton = secrets.token_urlsafe(24)
            self.notes_externes[personne] = (jeton, brut, apercu)
            return {**apercu, "jeton": jeton}
        if not self.recette and action == "confirmer_note_externe":
            note = self.notes_externes.pop(personne, None)
            if not note or note[0] != demande.get("jeton"):
                raise ValueError("proposition_obsolete")
            return {"id": self.carnet.adopter_note_externe(note[1], personne, note[2])}
        if not self.recette and action == "recherche":
            projection = self.lier()["carnet"]
            positions = {}
            for c in projection["centres"]:
                for s, id_ in c["positions"].items():
                    positions.setdefault(id_, []).append(s)
            return {"objets": self.carnet.objets_recherche(personne),
                    "personnes": [{"id": p["id"], "nom": p["nom"], "sosas": positions.get(p["id"], []),
                                   **self.fiches[p["id"]]} for p in projection["personnes"] if p["id"] in self.fiches]}
        if not self.recette and action == "sauver_recherche":
            if not isinstance(demande["sujets"], list) or any(i not in self.fiches for i in demande["sujets"]):
                raise ValueError("personne_non_rattachee")
            id_ = self.carnet.recherche(demande.get("id"), personne, demande.get("revision"),
                                        type_=demande["type"], titre=demande["titre"],
                                        sujets=demande["sujets"], texte=demande["texte"])
            return {"id": id_}
        if action == "galerie":
            portrait, pieces = self.medias.galerie(personne)
            correspondances = {cle_reference(Reference(**origine)): id_
                                for id_, piece in pieces.items() for origine in piece["origines"]}
            return {"portrait": portrait, "pieces": pieces, "references": correspondances}
        if action == "piece":
            portrait, pieces = self.medias.galerie(personne)
            piece = pieces[demande["id"]]
            nom = piece["fichier"]
            brut = lire_fichier(self.medias.dossier / nom, 20_000_000)
            from dossier import hachage
            if hachage(brut) != demande["id"]:
                raise ValueError("piece_locale_non_conforme")
            type_media = {".jpg": "image/jpeg", ".png": "image/png", ".pdf": "application/pdf"}[Path(nom).suffix]
            return {"mime": type_media, "contenu": base64.b64encode(brut).decode()}
        if action in ("ajouter", "lier_media"):
            nom = demande["nom"]
            if not isinstance(nom, str) or not nom or len(nom) > 255 or "/" in nom or "\\" in nom:
                raise ValueError("nom_invalide")
            donnee = base64.b64decode(demande["contenu"], validate=True)
            if action == "lier_media":
                ref = self.refs_par_cle.get(demande.get("reference"))
                if ref is None or ref.personne != personne:
                    raise ValueError("personne_non_rattachee")
                ref = replace(ref, portee="association:" + ref.portee)
            else:
                ref = Reference(personne, nom, nom, "", "fichier_local", False)
            return {"id": self.medias.joindre(ref, donnee)}
        if action == "portrait":
            self.medias.definir_portrait(personne, demande["id"])
            return {}
        refs = [r for r in self.refs if r.personne == personne]
        if action == "apercu":
            liens = {}
            for ref in refs:
                if origine(ref.fichier, recette=self.recette):
                    liens.setdefault(ref.fichier, ref)
            jeton = secrets.token_urlsafe(24)
            self.consentements[personne] = (jeton, tuple(liens), monotonic() + 300)
            vue = self.medias.apercu(refs, recette=self.recette)
            copies = self.medias.copies_connues()
            return {**vue, "consentement": jeton, "fichiers": [
                {"index": i, "titre": ref.titre, "origine": f"{scheme}://{hote}:{port}",
                 "octets": copies.get(ref.fichier)}
                for i, ref in enumerate(liens.values())
                for scheme, hote, port in [origine(ref.fichier, recette=self.recette)]]}
        if action == "telecharger":
            jeton, liens, expiration = self.consentements.pop(personne, (None, (), 0))
            choix = demande.get("fichiers")
            if (jeton is None or demande.get("consentement") != jeton or monotonic() > expiration
                    or demande.get("confirme") is not True or not isinstance(choix, list)
                    or not 0 < len(choix) <= 100
                    or any(type(i) is not int or not 0 <= i < len(liens) for i in choix)
                    or len(choix) != len(set(choix))):
                raise ValueError("confirmation_requise")
            urls = {liens[i] for i in choix}
            autorisees = {origine(url, recette=self.recette) for url in urls}
            selection = [r for r in refs if r.fichier in urls]
            resultats = self.medias.copier_selection(selection, autorisees, confirme=True, recette=self.recette)
            return {"resultats": [resultats[liens[i]] for i in choix]}
        raise ValueError("action_inconnue")


def handler(service):
    class Requete(BaseHTTPRequestHandler):
        def service_actif(self):
            return service

        def avancer_service(self, attendu):
            nonlocal service
            if service is attendu and attendu.suivant is not None:
                service = attendu.suivant
                attendu.suivant = None

        def log_message(self, *_):
            pass

        def repondre(self, code, mime, corps):
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(corps)

        def json(self, code, corps):
            self.repondre(code, "application/json", json.dumps(corps, ensure_ascii=False).encode())

        def origine_attendue(self):
            return f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            route = urlsplit(self.path)
            actif = self.service_actif()
            if self.headers.get("Host") != self.origine_attendue() or route.path != "/":
                return self.json(404, {"code": "introuvable"})
            with actif.carnet.verrou:
                if not secrets.compare_digest(route.query, actif.ouverture):
                    return self.json(404, {"code": "introuvable"})
                actif.ouverture = secrets.token_urlsafe(32)
            self.repondre(200, "text/html; charset=utf-8", actif.page)

        def do_POST(self):
            actif = self.service_actif()
            if (self.path != "/carnet" or self.headers.get("Host") != self.origine_attendue()
                    or self.headers.get("Origin") != ("http://" + self.origine_attendue())
                    or not secrets.compare_digest(self.headers.get("X-Carnet", ""), actif.jeton)):
                return self.json(403, {"code": "acces_refuse"})
            try:
                taille = int(self.headers.get("Content-Length", "0"))
                if not 0 < taille <= 28_000_000 or self.headers.get_content_type() != "application/json":
                    raise ValueError("requete_invalide")
                self.connection.settimeout(30)
                demande = json.loads(self.rfile.read(taille))
                with actif.carnet.verrou:
                    if actif is not self.service_actif():
                        return self.json(409, {"code": "reouvrir_le_disque"})
                    resultat = actif.agir(demande)
                    self.avancer_service(actif)
                return self.json(200, resultat)
            except (ValueError, TypeError, KeyError, OSError, binascii.Error) as erreur:
                code = str(erreur) if type(erreur) is ValueError and str(erreur).replace("_", "").isalnum() else "operation_refusee"
                return self.json(409 if code == "conflit_revision" else 400, {"code": code})

    return Requete


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("creer", "ouvrir", "restaurer", "creer-local", "ouvrir-local", "restaurer-local"))
    p.add_argument("dossier", type=Path)
    p.add_argument("--depuis", type=Path)
    p.add_argument("--media-fictif")
    p.add_argument("--gedcom", type=Path)
    p.add_argument("--centre", action="append")
    a = p.parse_args()
    if a.action == "creer":
        carnet = creer(a.dossier)
    elif a.action in ("restaurer", "restaurer-local"):
        if a.depuis is None:
            p.error("indiquer --depuis pour restaurer un export")
        carnet = restaurer(a.dossier, lire_fichier(a.depuis, MAX_ECHANGE), prive=a.action == "restaurer-local")
    elif a.action == "creer-local":
        if a.gedcom is None or not a.centre:
            p.error("indiquer --gedcom et --centre pour créer le carnet")
        carnet = production.initialiser(a.dossier, a.gedcom, a.centre)[0]
    elif a.action == "ouvrir-local":
        carnet = production.ouvrir(a.dossier)[0]
    else:
        carnet = Dossier(a.dossier)
    with TemporaryDirectory(dir=carnet.racine.parent) as t:
        service = Service(carnet, Path(t) / "apercu", a.media_fictif)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler(service)) as serveur:
            print(f"http://127.0.0.1:{serveur.server_port}/?{service.ouverture}", flush=True)
            serveur.serve_forever()


if __name__ == "__main__":
    main()
