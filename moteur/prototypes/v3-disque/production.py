"""Carnet V3 local explicite à partir d'un GEDCOM sélectionné."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4, uuid5
import json

import yaml

from adapter import MANIFESTE_LOCAL, MAX_ENTREES, PROFIL, SCHEMA_LOCAL
from arbre import Gedcom
import disque
from dossier import Dossier, hachage, lire_fichier, lire_json, valider_destination
from preuves import Lecteur, est_renvoi, texte

MAX_GEDCOM = 20_000_000


def id_derive(arbre, *cles):
    return str(uuid5(UUID(arbre), json.dumps(cles, ensure_ascii=False)))


def uids_declares(personnes):
    return {x: [u.split(":", 1)[1] for u in p.get("uids", []) if u.startswith("UID:")]
            for x, p in personnes.items()}


def markdown(cle, type_, titre, texte="", **champs):
    props = {"profil_ancestorscope": PROFIL, "schema": 1, "id": cle, "type": type_,
             "revision": 1, "titre": titre, **champs}
    return ("---\n" + yaml.safe_dump(props, allow_unicode=True, sort_keys=False) + "---\n" + texte).encode()


def initialiser(destination, fichier, centres):
    racine = valider_destination(destination)
    brut = lire_fichier(fichier, MAX_GEDCOM)
    # Le parseur strict refuse les GEDCOM tronqués. La copie importée garde tous les octets.
    Gedcom(brut)
    empreinte = hachage(brut)
    arbre = str(uuid4())
    import_id = id_derive(arbre, "import", empreinte)
    with TemporaryDirectory(dir=racine.parent) as temporaire:
        terrain = Path(temporaire) / "carnet"
        terrain.mkdir(mode=0o700)
        copie = terrain / "source.ged"
        copie.write_bytes(brut)
        personnes = disque.lire_gedcom(copie)
        if not centres or len(set(centres)) != len(centres) or any(i not in personnes for i in centres):
            raise ValueError("centre_a_choisir")
        uids = uids_declares(personnes)
        frequences = Counter(u for valeurs in uids.values() for u in set(valeurs))
        carte = {}
        for xref, valeurs in uids.items():
            stable = len(valeurs) == 1 and frequences[valeurs[0]] == 1
            carte[xref] = id_derive(arbre, "uid", valeurs[0]) if stable else id_derive(arbre, "position_import", empreinte, xref)
        notes = []

        def ajouter(id_, type_, titre, **champs):
            if len(notes) >= MAX_ENTREES:
                raise ValueError("inventaire_trop_grand")
            (terrain / (id_ + ".md")).write_bytes(markdown(id_, type_, titre, **champs))
            notes.append(id_)

        ajouter(arbre, "arbre", "Carnet généalogique")
        ajouter(import_id, "import_gedcom", "GEDCOM importé", ref_arbre=[arbre], empreinte=empreinte)
        for xref, p in personnes.items():
            ajouter(carte[xref], "personne", p["nom"].strip() or "Personne sans nom")
        for xref in centres:
            id_ = id_derive(arbre, "centre", carte[xref])
            ajouter(id_, "centre", personnes[xref]["nom"] or "Centre de recherche",
                    ref_arbre=[arbre], ref_racine=[carte[xref]])
            for sosa, personne in disque.positions(personnes, xref).items():
                ajouter(id_derive(arbre, "position", import_id, id_, sosa), "position", f"Sosa {sosa}",
                        ref_centre=[id_], ref_import=[import_id], ref_personne=[carte[personne]], sosa=sosa,
                        chemin=[{"0": "pere", "1": "mere"}[c] for c in bin(sosa)[3:]])
        manifeste = {"schema": SCHEMA_LOCAL, "version": 1, "notes": notes,
                     "source": {"empreinte": empreinte, "import": import_id, "arbre": arbre, "centres": centres,
                                "uids": {"INDI": uids}, "id_pilote": carte}}
        (terrain / MANIFESTE_LOCAL).write_text(json.dumps(manifeste, ensure_ascii=False), encoding="utf-8")
        ouvrir(terrain)
        terrain.rename(racine)
    return ouvrir(racine)


def ouvrir(racine):
    carnet = Dossier(racine, prive=True)
    manifeste = lire_json(lire_fichier(carnet.racine / MANIFESTE_LOCAL))
    source = manifeste["source"]
    fichier = source.get("fichier", "source.ged")
    if fichier not in {"source.ged", _nom_source(source["empreinte"])}:
        raise ValueError("import_non_scelle")
    chemin = carnet.racine / fichier
    ged = lire_fichier(chemin, MAX_GEDCOM)
    if hachage(ged) != source["empreinte"]:
        raise ValueError("import_non_scelle")
    if source["import"] not in manifeste["notes"] or source["arbre"] not in manifeste["notes"]:
        raise ValueError("import_non_scelle")
    personnes = disque.lire_gedcom(chemin)
    if source["uids"]["INDI"] != uids_declares(personnes) or personnes.keys() != source["id_pilote"].keys():
        raise ValueError("import_non_scelle")
    connus = carnet.personnes()
    if not set(source["id_pilote"].values()) <= connus or len(personnes) != len(set(source["id_pilote"].values())):
        raise ValueError("personnes_non_scellees")
    centres = {c["personne"]: c["positions"] for c in carnet.modele["centres"] if c["import"] == source["import"]}
    attendus = {source["id_pilote"][centre]: {str(s): source["id_pilote"][x]
                for s, x in disque.positions(personnes, centre).items()} for centre in source["centres"]}
    if centres != attendus:
        raise ValueError("positions_non_scellees")
    return carnet, source, ged, personnes


def declarations_gedcom(brut, carte, personnes_visibles):
    """Affiche les notes et citations déclarées, sans en faire des objets de preuve."""
    doc = Gedcom(brut)
    lire = Lecteur(doc)
    notes_partagees = doc.index("NOTE")
    sources = doc.index("SOUR")
    resultat = {}
    for xref, bloc in doc.index("INDI").items():
        id_ = carte[xref]
        if id_ not in personnes_visibles:
            continue
        declarations = []
        points = [(a, b, tag, "INDI", valeur) for a, b, tag, valeur in lire.sous(bloc, 0, len(bloc))]
        for a, b, tag, _, _ in list(points):
            if tag not in ("NOTE", "SOUR", "OBJE"):
                points.extend((x, y, type_, tag, v) for x, y, type_, v in lire.sous(bloc, a, b))
        for a, b, tag, portee, valeur in points:
            if tag == "NOTE":
                cible = notes_partagees.get(valeur) if est_renvoi(valeur) else None
                if est_renvoi(valeur):
                    contenu = texte(doc, cible, 0, len(cible)) if cible else ""
                else:
                    contenu = texte(doc, bloc, a, b)
                declarations.append({"type": "note", "portee": portee, "texte": contenu,
                                     "manquant": est_renvoi(valeur) and not cible})
            elif tag == "SOUR":
                citation, _ = lire.citation(bloc, a, b)
                declarations.append({"type": "citation", "portee": portee, "titre": citation["title"],
                                     "page": citation["page"], "texte": citation["transcription"],
                                     "commentaire": citation["analysis"],
                                     "manquant": est_renvoi(valeur) and valeur not in sources})
        if declarations:
            resultat[id_] = declarations
    return resultat


def _nom_source(empreinte):
    return "source-" + empreinte + ".ged"


def preparer_reexport(racine, brut):
    """Produit une proposition ancrée sur le manifeste actuel ; ne touche pas au carnet."""
    from pont import proposer_reexport
    carnet, ancien, _, _ = ouvrir(racine)
    if len(brut) > MAX_GEDCOM:
        raise ValueError("taille_maximale")
    Gedcom(brut)
    empreinte = hachage(brut)
    if empreinte == ancien["empreinte"]:
        raise ValueError("import_deja_actif")
    with TemporaryDirectory(dir=carnet.racine.parent) as temporaire:
        copie = Path(temporaire) / "proposition.ged"
        copie.write_bytes(brut)
        personnes = disque.lire_gedcom(copie)
    uids = uids_declares(personnes)
    # Rechercher les centres par UID unique, puis vérifier leurs positions dans l'import proposé.
    vers = {}
    for centre in ancien["centres"]:
        valeurs = ancien["uids"]["INDI"][centre]
        candidats = [x for x, v in uids.items() if v == valeurs] if len(valeurs) == 1 else []
        if len(candidats) != 1:
            raise ValueError("centre_a_confirmer")
        vers[centre] = candidats[0]
    so = {c: {str(s): x for s, x in disque.positions(personnes, c).items()} for c in vers.values()}
    precedent = {"sha_export": ancien["empreinte"], "uids": ancien["uids"], "id_pilote": ancien["id_pilote"]}
    correspondances, _, reserves = proposer_reexport(precedent, ancien["empreinte"], uids, empreinte,
                                                     {"sha_export": empreinte, "sosa": so})
    if any(correspondances.get(nouveau) != ancien["id_pilote"][vieux] for vieux, nouveau in vers.items()):
        raise ValueError("centre_a_confirmer")
    ancre = hachage(lire_fichier(carnet.racine / MANIFESTE_LOCAL))
    return {"ancre": ancre, "empreinte": empreinte, "rattaches": len(correspondances),
            "reserves": dict(reserves), "centres": len(so)}, ancien, personnes, uids, correspondances, so


def confirmer_reexport(racine, brut, proposition):
    from carnet import verrou
    from dossier import atomique
    manifeste_path = racine / MANIFESTE_LOCAL
    with verrou(manifeste_path):
        actuel, ancien, personnes, uids, carte, positions = preparer_reexport(racine, brut)
        if proposition != actuel:
            raise ValueError("proposition_obsolete")
        manifeste = lire_json(lire_fichier(manifeste_path))
        arbre, empreinte = ancien["arbre"], actuel["empreinte"]
        id_import = id_derive(arbre, "import", empreinte)
        documents = {id_import: markdown(id_import, "import_gedcom", "Nouveau GEDCOM importé", ref_arbre=[arbre],
                                         empreinte=empreinte)}
        for xref, p in personnes.items():
            if xref not in carte:
                uuid = id_derive(arbre, "position_import", empreinte, xref)
                carte[xref] = uuid
                documents[uuid] = markdown(uuid, "personne", p["nom"] or "Personne sans nom")
        connus = set(manifeste["notes"])
        for centre, positions_centre in positions.items():
            id_c = id_derive(arbre, "centre", carte[centre])
            if id_c not in connus:
                raise ValueError("centre_a_confirmer")
            for sosa, cible in positions_centre.items():
                id_s = id_derive(arbre, "position", id_import, id_c, int(sosa))
                documents[id_s] = markdown(
                    id_s, "position", f"Sosa {sosa}", ref_centre=[id_c], ref_import=[id_import],
                    ref_personne=[carte[cible]], sosa=int(sosa),
                    chemin=[{"0": "pere", "1": "mere"}[c] for c in bin(int(sosa))[3:]],
                )
        if len(connus | documents.keys()) > MAX_ENTREES:
            raise ValueError("inventaire_trop_grand")
        manifeste["notes"].extend(sorted(documents.keys() - connus))
        archives = manifeste.setdefault("archives", {})
        archives[ancien["empreinte"]] = ancien.get("fichier", "source.ged")
        manifeste["source"] = {"empreinte": empreinte, "import": id_import, "arbre": arbre,
                               "centres": list(positions), "uids": {"INDI": uids}, "id_pilote": carte,
                               "fichier": _nom_source(empreinte), "reserves": actuel["reserves"]}
        # Les fichiers ajoutés sont inertes tant que le manifeste actif ne les référence pas.
        for nom, contenu in [(f"{cle}.md", doc) for cle, doc in documents.items()] + [(_nom_source(empreinte), brut)]:
            chemin = racine / nom
            if chemin.exists() or chemin.is_symlink():
                if lire_fichier(chemin) != contenu:
                    raise ValueError("fichier_de_reprise_incompatible")
            else:
                with chemin.open("xb") as f:
                    f.write(contenu)
        with TemporaryDirectory(dir=racine.parent) as test:
            import shutil
            controle = Path(test) / "contrôle"
            controle.mkdir(mode=0o700)
            for cle in manifeste["notes"]:
                f = racine / (cle + ".md")
                if f.is_symlink():
                    raise ValueError("fichier_indirect_ou_absent")
                shutil.copyfile(f, controle / f.name)
            (controle / _nom_source(empreinte)).write_bytes(brut)
            enveloppe = json.dumps(manifeste, ensure_ascii=False).encode()
            (controle / MANIFESTE_LOCAL).write_bytes(enveloppe)
            ouvrir(controle)
            if hachage(lire_fichier(manifeste_path)) != actuel["ancre"]:
                raise ValueError("proposition_obsolete")
            atomique(manifeste_path, enveloppe)
    return ouvrir(racine)
