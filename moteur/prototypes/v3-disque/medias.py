"""Inventaire et copie volontaire de médias dans un carnet de recette local."""
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from ipaddress import ip_address
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import json
import os
import re
import socket
from time import monotonic
import tempfile
from uuid import UUID

import disque
from arbre import Gedcom, Refus

from carnet import verrou
from preuves import Lecteur, TAILLE_PIECE, est_renvoi


@dataclass(frozen=True)
class Reference:
    personne: str
    fichier: str
    titre: str
    objet: str
    portee: str
    portrait_declare: bool


def inventaire(doc, identites):
    """Les identités proviennent du raccord qualifié du même import."""
    lecteur = Lecteur(doc)
    objets = doc.index("OBJE")
    resultat = []
    for xref, bloc in doc.index("INDI").items():
        if xref not in identites:
            continue
        personne = identite(identites[xref])
        for debut, fin, portee, _ in lecteur.sous(bloc, 0, len(bloc)):
            if portee == "OBJE":
                points = [(debut, fin, "INDI")]
            else:
                points = [(a, b, portee) for a, b, tag, _ in lecteur.sous(bloc, debut, fin) if tag == "OBJE"]
            for a, b, parent in points:
                objet = doc.lire_ligne(bloc[a])[3]
                cible = objets.get(objet) if est_renvoi(objet) else None
                if est_renvoi(objet) and cible is None:
                    resultat.append(Reference(personne, "", "", objet, parent, False))
                    continue
                portrait = lecteur.valeur(bloc, a, b, "_PRIM").upper() == "Y"
                if cible:
                    portrait |= lecteur.valeur(cible, 0, len(cible), "_PRIM").upper() == "Y"
                medias = lecteur.media(bloc, a, b)
                for media in medias or [{"file": "", "title": ""}]:
                    resultat.append(Reference(personne, media["file"], media["title"], objet, parent, portrait))
    return list(dict.fromkeys(resultat))


def cle_reference(ref):
    ref = replace(ref, portee=ref.portee.removeprefix("association:"))
    return sha256(json.dumps(asdict(ref), sort_keys=True).encode()).hexdigest()


def presentation(ref):
    """Décrit une référence sans accéder au fichier ni au réseau."""
    fichier = ref.fichier
    distant = bool(origine(fichier))
    nom = fichier.replace("\\", "/").split("/")[-1] if not distant else ""
    # Les chemins locaux ne quittent pas le lecteur et ne deviennent jamais des liens.
    suffixe = Path(urlsplit(fichier).path if distant else nom).suffix.lower()
    return {"cle": cle_reference(ref), "titre": ref.titre or nom, "format": {".jpg": "JPEG", ".jpeg": "JPEG",
            ".png": "PNG", ".pdf": "PDF"}.get(suffixe, ""), "portee": ref.portee,
            "portrait": ref.portrait_declare, "url": fichier if distant else None,
            "etat": "distant" if distant else "local" if fichier and
                    (not re.match(r"^[a-z][a-z0-9+.-]*:", fichier, re.I) or re.match(r"^[a-z]:[/\\]", fichier, re.I))
                    else "indisponible"}


def references_par_fiche(brut, personnes, identites, *, montrer):
    """Les rangs correspondent aux fiches du disque, les personnes masquées sont exclues."""
    return {
        rang: [presentation(ref) for ref in refs]
        for rang, refs in references_indexees(brut, personnes, identites, montrer=montrer).items()
    }


def references_indexees(brut, personnes, identites, *, montrer):
    affichees, caches = disque.exposes(personnes, montrer)
    valides = {xref: identites[xref] for xref, p in affichees.items()
               if xref in identites and (montrer or xref not in caches)
               and not (p.get("reserve") or p.get("tus"))}
    rangs = {valide: i for i, xref in enumerate(affichees) if (valide := valides.get(xref))}
    resultat = {}
    try:
        doc = Gedcom(brut)
    except Refus:
        # Le visualiseur de base accepte certains exports incomplets : garder son parcours.
        return resultat
    for ref in inventaire(doc, valides):
        resultat.setdefault(rangs[ref.personne], []).append(ref)
    return resultat

def identite(valeur):
    if str(UUID(valeur)) != valeur:
        raise ValueError("identite_invalide")
    return valeur


def origine(url, *, recette=False):
    try:
        u = urlsplit(url)
        if u.username is not None or u.password is not None or not u.hostname or "\\" in url or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
            return None
        if u.port == 0:
            return None
        if u.scheme == "https" or (recette and u.scheme == "http" and u.hostname in ("127.0.0.1", "::1")):
            return u.scheme, u.hostname.encode("idna").decode("ascii"), u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        return None
    return None


class SansRedirection(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def telecharger_recette(url):
    lecteur = build_opener(ProxyHandler({}), SansRedirection())
    demande = Request(url, headers={"Accept": "image/jpeg, image/png, application/pdf"})
    try:
        with lecteur.open(demande, timeout=8) as reponse:
            return reponse.read(TAILLE_PIECE + 1)
    except HTTPError as erreur:
        erreur.close()
        raise


def destinations_publiques(hote, port):
    adresses = socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    if not adresses:
        raise ValueError("adresse_introuvable")
    for famille, _, _, _, cible in adresses:
        ip = ip_address(cible[0])
        if (famille not in (socket.AF_INET, socket.AF_INET6) or not ip.is_global or ip.is_multicast
                or ip.is_reserved or getattr(ip, "ipv4_mapped", None) is not None
                or getattr(ip, "scope_id", None) is not None):
            raise ValueError("adresse_non_publique")
    return adresses


def telecharger(url, *, delai=12):
    import ssl
    cible = origine(url)
    if cible is None:
        raise ValueError("adresse_https_requise")
    _, hote, port = cible
    limite = monotonic() + delai

    def temps_restant():
        reste = limite - monotonic()
        if reste <= 0:
            raise TimeoutError()
        return reste

    adresses = destinations_publiques(hote, port)
    politique_tls = ssl.create_default_context()
    connexion = HTTPSConnection(hote, port, timeout=temps_restant(), context=politique_tls)
    prises = None
    try:
        # Connexion à l'adresse vérifiée, TLS et Host conservant le nom de l'origine.
        for famille, type_, protocole, _, adresse in adresses:
            prises = socket.socket(famille, type_, protocole)
            try:
                prises.settimeout(temps_restant())
                prises.connect(adresse)
                prises.settimeout(temps_restant())
                connexion.sock = politique_tls.wrap_socket(prises, server_hostname=hote)
                break
            except ssl.SSLError:
                raise
            except OSError:
                prises.close()
        if connexion.sock is None:
            raise OSError("connexion_impossible")
        parsed = urlsplit(url)
        chemin = parsed.path or "/"
        if parsed.query:
            chemin += "?" + parsed.query
        connexion.sock.settimeout(temps_restant())
        connexion.request("GET", chemin, headers={"Accept": "image/jpeg, image/png, application/pdf"})
        with connexion.getresponse() as reponse:
            if reponse.status in (401, 403):
                raise ValueError("acces_media_refuse")
            if 300 <= reponse.status < 400:
                raise ValueError("redirection_refusee")
            if reponse.status != 200:
                raise ValueError("media_indisponible")
            taille = reponse.getheader("Content-Length")
            if taille is not None and (not taille.isdecimal() or int(taille) > TAILLE_PIECE):
                raise ValueError("fichier_trop_grand")
            brut = bytearray()
            while len(brut) <= TAILLE_PIECE:
                temps_restant()
                bloc = reponse.read1(min(65_536, TAILLE_PIECE + 1 - len(brut)))
                if not bloc:
                    break
                brut.extend(bloc)
            if taille is not None and len(brut) != int(taille):
                raise ValueError("reponse_incomplete")
            return bytes(brut)
    finally:
        connexion.close()
        if prises is not None:
            prises.close()


def format_media(brut):
    if len(brut) > TAILLE_PIECE:
        raise ValueError("fichier_trop_grand")
    for signature, suffixe in ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"), (b"%PDF-", ".pdf")):
        if brut.startswith(signature):
            return suffixe
    raise ValueError("format_non_pris_en_charge")


def atomique(chemin, donnees):
    with tempfile.NamedTemporaryFile(dir=chemin.parent, delete=False) as f:
        stage = Path(f.name)
        try:
            f.write(donnees)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            stage.replace(chemin)
        finally:
            stage.unlink(missing_ok=True)


class Medias:
    """Chaque modification est sérialisée, par la même convention de verrou local."""
    def __init__(self, dossier):
        self.racine = dossier.resolve(strict=True)
        self.dossier = self.racine / "medias"
        if self.dossier.is_symlink():
            raise ValueError("dossier_media_indirect")
        self.dossier.mkdir(mode=0o700, exist_ok=True)
        self.registre = self.dossier / "registre.json"

    def lire(self):
        if self.registre.is_symlink():
            raise ValueError("registre_indirect")
        if self.registre.exists():
            compte = json.loads(self.registre.read_bytes())
            if compte.get("version") != 1:
                raise ValueError("registre_incompatible")
            for cle, piece in compte["pieces"].items():
                nom = piece["fichier"]
                if not re.fullmatch(r"[0-9a-f]{64}\.(jpg|png|pdf)", nom) or Path(nom).stem != cle:
                    raise ValueError("registre_incompatible")
            return compte
        return {"version": 1, "pieces": {}, "portraits": {}}

    def modifier(self, action):
        if self.registre.with_name(f".{self.registre.name}.verrou").is_symlink():
            raise ValueError("verrou_indirect")
        with verrou(self.registre):
            etat = self.lire()
            resultat = action(etat)
            atomique(self.registre, json.dumps(etat, ensure_ascii=False, sort_keys=True).encode())
            return resultat

    def joindre(self, reference, brut):
        identite(reference.personne)
        suffixe = format_media(brut)
        empreinte = sha256(brut).hexdigest()
        piece = self.dossier / (empreinte + suffixe)

        def ajouter(etat):
            if piece.is_symlink() or (piece.exists() and sha256(piece.read_bytes()).hexdigest() != empreinte):
                raise ValueError("piece_locale_non_conforme")
            if not piece.exists():
                atomique(piece, brut)
            entree = etat["pieces"].setdefault(empreinte, {"fichier": piece.name, "octets": len(brut), "origines": []})
            provenance = asdict(reference)
            if provenance not in entree["origines"]:
                entree["origines"].append(provenance)
            return empreinte

        return self.modifier(ajouter)

    def ajouter_fichier(self, personne, chemin, titre=""):
        with chemin.open("rb") as f:
            brut = f.read(TAILLE_PIECE + 1)
        return self.joindre(Reference(personne, chemin.name, titre, "", "fichier_local", False), brut)

    def definir_portrait(self, personne, empreinte):
        identite(personne)

        def choisir(etat):
            m = etat["pieces"].get(empreinte)
            if not m or not m["fichier"].endswith((".jpg", ".png")) or not any(
                r["personne"] == personne for r in m["origines"]
            ):
                raise ValueError("portrait_non_disponible")
            etat["portraits"][personne] = empreinte

        self.modifier(choisir)

    def galerie(self, personne):
        identite(personne)
        etat = self.lire()
        return etat["portraits"].get(personne), {
            k: {**r, "origines": [o for o in r["origines"] if o["personne"] == personne]}
            for k, r in etat["pieces"].items() if any(o["personne"] == personne for o in r["origines"])
        }

    def copies_connues(self):
        etat = self.lire()
        return {o["fichier"]: p["octets"] for p in etat["pieces"].values() for o in p["origines"]
                    if not o["portee"].startswith("association:") and p["fichier"] and (self.dossier / p["fichier"]).is_file() and not (self.dossier / p["fichier"]).is_symlink()}

    def apercu(self, references, *, recette=False):
        urls = {r.fichier for r in references if origine(r.fichier, recette=recette)}
        trouvees = self.copies_connues()
        return {"urls_distinctes": len(urls), "sans_url_eligible": sum(not origine(r.fichier, recette=recette) for r in references),
                "taille_connue_octets": sum(trouvees[u] for u in urls & trouvees.keys()),
                "tailles_inconnues": len(urls - trouvees.keys())}

    def copier_selection(self, references, autorisations, *, confirme=False, recette=False):
        if not confirme:
            raise ValueError("confirmation_requise")
        lots = {}
        for ref in references:
            lots.setdefault(ref.fichier, []).append(ref)
        if len(lots) > 100:
            raise ValueError("lot_trop_grand")
        etat = self.lire()
        deja = {o["fichier"]: p["fichier"] for p in etat["pieces"].values() for o in p["origines"]
                 if not o["portee"].startswith("association:")}
        resultats = {}
        limite = monotonic() + 35
        for url, origines in lots.items():
            res = origine(url, recette=recette)
            if not res or res not in autorisations:
                resultats[url] = "origine_non_autorisee"
                continue
            try:
                copie = self.dossier / deja[url] if url in deja else None
                if copie and copie.is_symlink():
                    raise ValueError("piece_locale_non_conforme")
                if copie and copie.exists():
                    with copie.open("rb") as f:
                        brut = f.read(TAILLE_PIECE + 1)
                    if sha256(brut).hexdigest() != copie.stem:
                        raise ValueError("piece_locale_non_conforme")
                else:
                    reste = limite - monotonic()
                    if reste <= 0:
                        resultats[url] = "temps_du_lot_depasse"
                        continue
                    brut = telecharger_recette(url) if recette else telecharger(url, delai=min(12, reste))
                for ref in origines:
                    self.joindre(ref, brut)
                resultats[url] = "copie_locale"
            except (OSError, URLError, HTTPException, ValueError) as erreur:
                resultats[url] = str(erreur) if type(erreur) is ValueError else "telechargement_echoue"
        return resultats
