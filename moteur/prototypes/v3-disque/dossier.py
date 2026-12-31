"""Dossier de carnet fictif, échange portable explicite et édition avec révision."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import RLock
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile, is_zipfile

import yaml

from adapter import ENTETE, MANIFESTE, MAX_CORPUS, MAX_ENTREES, adapter, charger_note, mapping_unique
from carnet import verrou
from fixture import fabriquer
from medias import Medias, atomique, format_media, identite

SCHEMA = "ancestorscope.v3.portable-fictif"
SCHEMA_PORTABLE_LOCAL = "ancestorscope.v3.portable-local"
MAX_ECHANGE = 72 * 1024 ** 2
PIECE = re.compile(r"[0-9a-f]{64}\.(jpg|png|pdf)")
CERTITUDES = {"rapportee", "hypothese", "non_evaluee"}


def hachage(brut):
    return sha256(brut).hexdigest()


def lire_fichier(chemin, maximum=MAX_ECHANGE):
    if not chemin.is_file() or chemin.is_symlink():
        raise ValueError("fichier_indirect_ou_absent")
    with chemin.open("rb") as f:
        brut = f.read(maximum + 1)
    if len(brut) > maximum:
        raise ValueError("taille_maximale")
    return brut


def lire_json(brut):
    return json.loads(brut, object_pairs_hook=mapping_unique)


def valider_destination(choix):
    if not choix.is_absolute() or choix.exists() or choix.is_symlink() or not choix.parent.is_dir():
        raise ValueError("choisir_un_nouveau_dossier")
    return choix.parent.resolve(strict=True) / choix.name


def creer(choix):
    destination = valider_destination(choix)
    with TemporaryDirectory(dir=destination.parent) as temp:
        contenu = Path(temp) / "carnet"
        fabriquer(contenu)
        adapter(contenu)
        contenu.rename(destination)
    return Dossier(destination)


def valider_medias(registre, noms, personnes):
    if set(registre) != {"version", "pieces", "portraits"} or type(registre["version"]) is not int or registre["version"] != 1:
        raise ValueError("registre_incompatible")
    attendus = set()
    for cle, valeur in registre["pieces"].items():
        nom = valeur["fichier"]
        if not PIECE.fullmatch(nom) or Path(nom).stem != cle or type(valeur["octets"]) is not int:
            raise ValueError("piece_invalide")
        attendus.add(nom)
        for o in valeur["origines"]:
            if (set(o) != {"personne", "fichier", "titre", "objet", "portee", "portrait_declare"}
                    or o["personne"] not in personnes or type(o["portrait_declare"]) is not bool
                    or any(not isinstance(o[k], str) for k in ("fichier", "titre", "objet", "portee"))):
                raise ValueError("provenance_invalide")
    if attendus != noms:
        raise ValueError("pieces_absentes_ou_en_trop")
    for personne, cle in registre["portraits"].items():
        m = registre["pieces"].get(cle)
        if not m or not m["fichier"].endswith((".jpg", ".png")) or not any(o["personne"] == personne for o in m["origines"]):
            raise ValueError("portrait_invalide")


class Dossier:
    def __init__(self, choix, *, prive=False):
        if choix.is_symlink():
            raise ValueError("dossier_indirect")
        self.racine = choix.resolve(strict=True)
        self.verrou = RLock()
        self.prive = prive
        self.modele = adapter(self.racine, prive=prive)

    def personnes(self):
        return {p["id"] for p in self.modele["personnes"]}

    def note(self, cle):
        f = self.racine / (identite(cle) + ".md")
        if cle not in self.modele["originaux"] and (not self.prive or cle not in lire_json(lire_fichier(self.racine / "carnet-v3.json"))["notes"]):
            raise ValueError("note_hors_carnet")
        brut = lire_fichier(f, MAX_CORPUS)
        entete, texte, profil = charger_note(brut, prive=self.prive)
        if entete["type"] != "note" or entete["id"] != cle or profil != "plat":
            raise ValueError("note_non_editable")
        return f, brut, {"id": cle, "revision": entete["revision"], "empreinte": hachage(brut),
                         "texte": texte, "priorite": entete.get("priorite", False),
                         "certitude": entete.get("certitude", "non_evaluee")}

    def modifier_note(self, cle, revision, empreinte, texte, priorite, certitude):
        if not isinstance(texte, str) or len(texte.encode()) > 256_000 or type(priorite) is not bool or certitude not in CERTITUDES:
            raise ValueError("champ_invalide")
        verrou_note = self.racine / (cle + ".md")
        identite(cle)
        if verrou_note.with_name(f".{verrou_note.name}.verrou").is_symlink():
            raise ValueError("verrou_indirect")
        with self.verrou, verrou(verrou_note):
            f, avant, etat = self.note(cle)
            if type(revision) is not int or etat["revision"] != revision or etat["empreinte"] != empreinte:
                raise ValueError("conflit_revision")
            entete = ENTETE.match(avant)
            corps = entete[1].decode("utf-8")
            for k, v in {"revision": str(revision + 1), "priorite": str(priorite).lower(), "certitude": certitude}.items():
                # Ne modifier que la valeur YAML de la propriété ciblée, en conservant les autres lignes.
                noeuds = yaml.compose(corps).value
                valeur = next((value for key, value in noeuds if key.value == k), None)
                if valeur:
                    debut, fin = valeur.start_mark, valeur.end_mark
                    if not isinstance(valeur, yaml.ScalarNode) or debut.line != fin.line:
                        raise ValueError("champ_multiligne_non_editable")
                    corps = corps[:debut.index] + v + corps[fin.index:]
                else:
                    corps += k + ": " + v + ("\r\n" if "\r\n" in corps else "\n")
            nouveau = avant[:entete.start(1)] + corps.encode() + avant[entete.end(1):entete.end()] + texte.encode()
            charger_note(nouveau, prive=self.prive)
            backup = f.with_name(f".{cle}.revision-{revision}-{empreinte}.md")
            if backup.is_symlink():
                raise ValueError("sauvegarde_indirecte")
            if not backup.exists():
                with backup.open("xb") as sauvegarde:
                    sauvegarde.write(avant)
            if lire_fichier(backup, MAX_CORPUS) != avant or lire_fichier(f, MAX_CORPUS) != avant:
                raise ValueError("conflit_revision")
            atomique(f, nouveau)
            return self.note(cle)[2]

    def recherche(self, cle, personne, revision, *, type_, titre, sujets, texte):
        """Écrit un dossier ou une relation de recherche avec contrôle de l'empreinte."""
        from adapter import MANIFESTE_LOCAL
        from production import markdown
        if not self.prive or type_ not in ("enquete", "relation", "note") or not isinstance(titre, str) or not 1 <= len(titre.strip()) <= 240:
            raise ValueError("champ_invalide")
        if not isinstance(texte, str) or len(texte.encode()) > 256_000 or not isinstance(sujets, list):
            raise ValueError("champ_invalide")
        if len(sujets) != len(set(sujets)) or personne not in sujets or any(i not in self.personnes() for i in sujets):
            raise ValueError("relation_invalide")
        if (type_ == "relation" and len(sujets) != 2) or (type_ == "note" and len(sujets) != 1):
            raise ValueError("relation_invalide")
        manifeste = self.racine / MANIFESTE_LOCAL
        with self.verrou, verrou(manifeste):
            avant_manifeste = lire_fichier(manifeste)
            if cle:
                fichier = self.racine / (identite(cle) + ".md")
                if cle not in lire_json(avant_manifeste)["notes"]:
                    raise ValueError("objet_hors_carnet")
                avant = lire_fichier(fichier, MAX_CORPUS)
                d, _, profil = charger_note(avant, prive=True)
                if profil != "plat" or d["type"] != type_ or personne not in d.get("ref_sujets", []):
                    raise ValueError("objet_non_editable")
                if type(revision) is not int or revision != d["revision"]:
                    raise ValueError("conflit_revision")
                # Les objets créés par cette interface ont un profil volontairement borné.
                if set(d) - {"profil_ancestorscope", "schema", "id", "type", "revision", "titre", "ref_sujets"}:
                    raise ValueError("proprietes_a_conserver")
                d.update(revision=revision + 1, titre=titre.strip(), ref_sujets=sujets)
                nouveau = ("---\n" + yaml.safe_dump(d, allow_unicode=True, sort_keys=False) + "---\n" + texte).encode()
                backup = fichier.with_name(f".{cle}.revision-{revision}-{hachage(avant)}.md")
                if backup.is_symlink():
                    raise ValueError("sauvegarde_indirecte")
                if not backup.exists():
                    with backup.open("xb") as f:
                        f.write(avant)
                if lire_fichier(backup) != avant or lire_fichier(fichier) != avant:
                    raise ValueError("conflit_revision")
                atomique(fichier, nouveau)
            else:
                cle = str(uuid4())
                fichier = self.racine / (cle + ".md")
                d = lire_json(avant_manifeste)
                if len(d["notes"]) >= MAX_ENTREES:
                    raise ValueError("inventaire_trop_grand")
                with fichier.open("xb") as f:
                    attrs = {"priorite": False, "certitude": "non_evaluee", "categorie": "Recherche",
                             "etat": "ouverte"} if type_ == "note" else {}
                    f.write(markdown(cle, type_, titre.strip(), texte, ref_sujets=sujets, **attrs))
                d["notes"].append(cle)
                if lire_fichier(manifeste) != avant_manifeste:
                    raise ValueError("conflit_revision")
                atomique(manifeste, json.dumps(d, ensure_ascii=False).encode())
            return cle

    def objets_recherche(self, personne):
        from adapter import MANIFESTE_LOCAL
        resultat = []
        for cle in lire_json(lire_fichier(self.racine / MANIFESTE_LOCAL))["notes"]:
            fichier = self.racine / (identite(cle) + ".md")
            note, texte, profil = charger_note(lire_fichier(fichier, MAX_CORPUS), prive=True)
            if profil == "plat" and note["type"] in ("enquete", "relation") and personne in note.get("ref_sujets", []):
                resultat.append({"id": cle, "revision": note["revision"], "titre": note["titre"],
                                 "type": note["type"], "sujets": note["ref_sujets"], "texte": texte})
        return resultat


    def apercu_note_externe(self, brut, personne):
        from adapter import MANIFESTE_LOCAL
        if not self.prive or len(brut) > 300_000:
            raise ValueError("taille_maximale")
        d, texte, profil = charger_note(brut, prive=True)
        if profil != "plat" or d["type"] != "note" or d.get("ref_sujets") != [personne]:
            raise ValueError("note_non_rattachee")
        manifeste = lire_fichier(self.racine / MANIFESTE_LOCAL)
        etat = lire_json(manifeste)
        cle = d["id"]
        archive = None
        if cle in etat["notes"]:
            _, original, archive = self.note(cle)
            props, _, _ = charger_note(original, prive=True)
            if props.get("ref_sujets") != [personne]:
                raise ValueError("note_non_rattachee")
        return {"id": cle, "texte": texte, "titre": d["titre"], "revision": d["revision"],
                "avant": archive, "manifeste": hachage(manifeste), "empreinte": hachage(brut),
                "conflit": bool(archive and d["revision"] != archive["revision"] + 1)}

    def adopter_note_externe(self, brut, personne, proposition):
        from adapter import MANIFESTE_LOCAL
        manifeste = self.racine / MANIFESTE_LOCAL
        cle = identite(proposition["id"])
        fichier = self.racine / (cle + ".md")
        with self.verrou, verrou(manifeste), verrou(fichier):
            actuel = self.apercu_note_externe(brut, personne)
            if actuel != proposition or actuel["conflit"]:
                raise ValueError("conflit_revision")
            etat_brut = lire_fichier(manifeste)
            etat = lire_json(etat_brut)
            if cle not in etat["notes"]:
                if len(etat["notes"]) >= MAX_ENTREES:
                    raise ValueError("inventaire_trop_grand")
                etat["notes"].append(cle)
            with TemporaryDirectory(dir=self.racine.parent) as tmp:
                copie = Path(tmp)
                for id_ in etat["notes"]:
                    doc = brut if id_ == cle else lire_fichier(self.racine / (identite(id_) + ".md"), MAX_CORPUS)
                    (copie / (id_ + ".md")).write_bytes(doc)
                nouveau = json.dumps(etat, ensure_ascii=False).encode()
                (copie / MANIFESTE_LOCAL).write_bytes(nouveau)
                adapter(copie, prive=True)
                if self.apercu_note_externe(brut, personne) != proposition:
                    raise ValueError("conflit_revision")
                if actuel["avant"]:
                    ancien = lire_fichier(fichier, MAX_CORPUS)
                    if hachage(ancien) != actuel["avant"]["empreinte"]:
                        raise ValueError("conflit_revision")
                    sauvegarde = fichier.with_name(f".{cle}.revision-{actuel['avant']['revision']}-{hachage(ancien)}.md")
                    if not sauvegarde.exists():
                        with sauvegarde.open("xb") as f:
                            f.write(ancien)
                            f.flush()
                            os.fsync(f.fileno())
                    if lire_fichier(sauvegarde) != ancien:
                        raise ValueError("conflit_revision")
                    atomique(fichier, brut)
                else:
                    with fichier.open("xb") as f:
                        f.write(brut)
                        f.flush()
                        os.fsync(f.fileno())
                    atomique(manifeste, nouveau)
            self.modele = adapter(self.racine, prive=True)
        return cle


    def exporter(self):
        with self.verrou:
            projection = adapter(self.racine, prive=self.prive)
            enregistrements = {"notes": projection["originaux"], "manifeste": projection["normalisation"]["manifeste"]}
            if self.prive:
                manifeste = lire_json(base64.b64decode(enregistrements["manifeste"], validate=True))
                from production import ouvrir
                _, _, source, _ = ouvrir(self.racine)
                if hachage(source) != manifeste["source"]["empreinte"]:
                    raise ValueError("import_non_scelle")
                enregistrements["gedcom"] = base64.b64encode(source).decode()
                from production import _nom_source
                archives = {}
                for empreinte, nom in manifeste.get("archives", {}).items():
                    if not re.fullmatch(r"[0-9a-f]{64}", empreinte) or nom not in {"source.ged", _nom_source(empreinte)}:
                        raise ValueError("import_non_scelle")
                    ancien = lire_fichier(self.racine / nom, 20_000_000)
                    if hachage(ancien) != empreinte:
                        raise ValueError("import_non_scelle")
                    archives[empreinte] = base64.b64encode(ancien).decode()
                    if sum(map(len, archives.values())) > MAX_ECHANGE:
                        raise ValueError("echange_trop_grand")
                enregistrements["archives"] = archives
            repertoire = self.racine / "medias"
            if repertoire.exists() or repertoire.is_symlink():
                medias = Medias(self.racine)
                registre = medias.lire()
                noms = {x["fichier"] for x in registre["pieces"].values()}
                valider_medias(registre, noms, self.personnes())
                pieces = {}
                for nom in sorted(noms):
                    brut = lire_fichier(repertoire / nom, 20_000_000)
                    if hachage(brut) != Path(nom).stem or format_media(brut) != Path(nom).suffix:
                        raise ValueError("piece_locale_non_conforme")
                    if registre["pieces"][Path(nom).stem]["octets"] != len(brut):
                        raise ValueError("taille_de_piece_incoherente")
                    pieces[nom] = base64.b64encode(brut).decode()
                    if sum(map(len, pieces.values())) > MAX_ECHANGE:
                        raise ValueError("echange_trop_grand")
                enregistrements.update(registre=registre, pieces=pieces)
            contenu = json.dumps(enregistrements, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            paquet = json.dumps({"schema": SCHEMA_PORTABLE_LOCAL if self.prive else SCHEMA, "version": 1, "contenu": base64.b64encode(contenu).decode(),
                                 "sha256": hachage(contenu)}, separators=(",", ":")).encode()
            if len(paquet) > MAX_ECHANGE:
                raise ValueError("echange_trop_grand")
            return paquet

    def exporter_dossier(self):
        if not self.prive:
            raise ValueError("profil_non_autorise")
        echange = lire_json(self.exporter())
        contenu = lire_json(base64.b64decode(echange["contenu"], validate=True))
        manifeste = base64.b64decode(contenu["manifeste"], validate=True)
        source = lire_json(manifeste)["source"]
        sortie = BytesIO()
        with ZipFile(sortie, "w", compression=ZIP_DEFLATED) as zip_:
            zip_.writestr("carnet-v3.json", manifeste)
            for cle, note in contenu["notes"].items():
                zip_.writestr(identite(cle) + ".md", base64.b64decode(note, validate=True))
            zip_.writestr(source.get("fichier", "source.ged"), base64.b64decode(contenu["gedcom"], validate=True))
            for empreinte, nom in lire_json(manifeste).get("archives", {}).items():
                zip_.writestr(nom, base64.b64decode(contenu["archives"][empreinte], validate=True))
            if "registre" in contenu:
                zip_.writestr("medias/registre.json", json.dumps(contenu["registre"], ensure_ascii=False))
                for nom, data in contenu["pieces"].items():
                    zip_.writestr("medias/" + nom, base64.b64decode(data, validate=True))
        return sortie.getvalue()


def dossier_vers_echange(brut):
    def encoder(data):
        return base64.b64encode(data).decode()

    with ZipFile(BytesIO(brut)) as z:
        entrees = z.infolist()
        noms = {e.filename for e in entrees}
        if (len(noms) != len(entrees) or len(noms) > 12_000 or sum(e.file_size for e in entrees) > MAX_ECHANGE
                or any(e.file_size > 20_000_000 or e.is_dir() for e in entrees) or "carnet-v3.json" not in noms):
            raise ValueError("echange_incompatible")
        manifeste = z.read("carnet-v3.json")
        d = lire_json(manifeste)
        source = d["source"]
        nom_source = source.get("fichier", "source.ged")
        archives = d.get("archives", {})
        from production import _nom_source
        for empreinte, nom in {source["empreinte"]: nom_source, **archives}.items():
            if not re.fullmatch(r"[0-9a-f]{64}", empreinte) or nom not in {"source.ged", _nom_source(empreinte)}:
                raise ValueError("import_non_scelle")
        notes = {identite(x): identite(x) + ".md" for x in d["notes"]}
        attendus = {"carnet-v3.json", nom_source, *archives.values(), *notes.values()}
        if not attendus <= noms:
            raise ValueError("echange_incompatible")
        contenu = {"manifeste": encoder(manifeste), "gedcom": encoder(z.read(nom_source)),
                   "notes": {x: encoder(z.read(n)) for x, n in notes.items()},
                   "archives": {x: encoder(z.read(n)) for x, n in archives.items()}}
        if "medias/registre.json" in noms:
            registre = lire_json(z.read("medias/registre.json"))
            reste = noms - attendus - {"medias/registre.json"}
            if any(not n.startswith("medias/") or not PIECE.fullmatch(n.removeprefix("medias/")) for n in reste):
                raise ValueError("piece_invalide")
            contenu.update(registre=registre, pieces={n.removeprefix("medias/"): encoder(z.read(n)) for n in reste})
        elif noms != attendus:
            raise ValueError("echange_incompatible")
    binaire = json.dumps(contenu, ensure_ascii=False).encode()
    return {"schema": SCHEMA_PORTABLE_LOCAL, "version": 1, "contenu": encoder(binaire), "sha256": hachage(binaire)}


def restaurer(choix, brut, *, prive=False):
    destination = valider_destination(choix)
    paquet = (dossier_vers_echange(brut) if prive and is_zipfile(BytesIO(brut)) else lire_json(brut)) if len(brut) <= MAX_ECHANGE else {}
    if paquet.get("schema") != (SCHEMA_PORTABLE_LOCAL if prive else SCHEMA) or type(paquet.get("version")) is not int or paquet["version"] != 1:
        raise ValueError("echange_incompatible")
    contenu = base64.b64decode(paquet["contenu"], validate=True)
    if hachage(contenu) != paquet["sha256"]:
        raise ValueError("echange_altere")
    donnees = lire_json(contenu)
    notes = donnees["notes"]
    if not isinstance(notes, dict) or not 1 <= len(notes) <= MAX_ENTREES:
        raise ValueError("inventaire_invalide")
    with TemporaryDirectory(dir=destination.parent) as temp:
        dossier = Path(temp) / "carnet"
        dossier.mkdir(mode=0o700)
        from adapter import MANIFESTE_LOCAL
        (dossier / (MANIFESTE_LOCAL if prive else MANIFESTE)).write_bytes(base64.b64decode(donnees["manifeste"], validate=True))
        if prive:
            from production import _nom_source
            meta = lire_json((dossier / MANIFESTE_LOCAL).read_bytes())["source"]
            nom_source = meta.get("fichier", "source.ged")
            if nom_source not in {"source.ged", _nom_source(meta["empreinte"])}:
                raise ValueError("import_non_scelle")
            (dossier / nom_source).write_bytes(base64.b64decode(donnees["gedcom"], validate=True))
            archive = lire_json((dossier / MANIFESTE_LOCAL).read_bytes()).get("archives", {})
            if archive.keys() != donnees.get("archives", {}).keys():
                raise ValueError("archives_incompatibles")
            for empreinte, nom in archive.items():
                if (not re.fullmatch(r"[0-9a-f]{64}", empreinte) or nom not in {"source.ged", _nom_source(empreinte)}
                        or nom == nom_source or (dossier / nom).exists()):
                    raise ValueError("archive_incompatible")
                ancien = base64.b64decode(donnees["archives"][empreinte], validate=True)
                if len(ancien) > 20_000_000 or hachage(ancien) != empreinte:
                    raise ValueError("archive_alteree")
                (dossier / nom).write_bytes(ancien)
        for cle, note in notes.items():
            (dossier / (identite(cle) + ".md")).write_bytes(base64.b64decode(note, validate=True))
        if prive:
            from production import ouvrir
            carnet = ouvrir(dossier)[0]
        else:
            carnet = Dossier(dossier)
        if "registre" in donnees or "pieces" in donnees:
            registre, pieces = donnees["registre"], donnees["pieces"]
            valider_medias(registre, set(pieces), carnet.personnes())
            medias = Medias(dossier)
            for nom, contenu in pieces.items():
                binaire = base64.b64decode(contenu, validate=True)
                if (hachage(binaire) != Path(nom).stem or format_media(binaire) != Path(nom).suffix
                        or registre["pieces"][Path(nom).stem]["octets"] != len(binaire)):
                    raise ValueError("piece_alteree")
                (medias.dossier / nom).write_bytes(binaire)
            atomique(medias.registre, json.dumps(registre, ensure_ascii=False).encode())
        dossier.rename(destination)
    return Dossier(destination, prive=prive)


def ecarts_carnet(avant, courant, propose, *, type_objet="notes"):
    """Signale les écarts entre trois instantanés sans valider ni fusionner des notes."""
    def coder(copie):
        if type_objet == "pieces":
            return {cle: hachage(json.dumps(meta, sort_keys=True, ensure_ascii=False).encode())
                    for cle, meta in copie.get("pieces", {}).items()}
        return {cle: hachage(base64.b64decode(brut, validate=True))
                for cle, brut in copie.get("originaux", {}).items()}

    base, present, candidat = map(coder, (avant, courant, propose))
    ecarts = {}
    for cle in sorted(base.keys() | present.keys() | candidat.keys()):
        a, b, c = base.get(cle), present.get(cle), candidat.get(cle)
        if a == b == c:
            continue
        if b == c:
            ecarts[cle] = "commun_a_relire"
        elif a == c:
            if a is None:
                ecarts[cle] = "nouvelle_piece_externe" if type_objet == "pieces" else "nouvelle_note_externe"
            else:
                ecarts[cle] = "modification_externe_a_relire"
        elif a == b:
            ecarts[cle] = "proposition_a_relire"
        else:
            ecarts[cle] = "conflit_a_resoudre"
    return ecarts
