"""Adaptateur du prototype Web : entrées et sorties seulement, tous les calculs restent dans disque.py."""
import hashlib, json, pathlib

import carnet

import disque

personnes, masquees, en_vie = {}, {}, set()
date_gedcom, demo = None, False
identites = None
refs = []
historique = disque.charger_historique()


def langues_disponibles():
    """Codes des ressources livrées avec le moteur, indépendamment des catalogues."""
    return json.dumps(list(disque.LANGUES))


def ouvrir(octets, modification=None, fictif=False):
    """Lit un GEDCOM depuis la mémoire. Le nom du fichier choisi n'est jamais transmis ici."""
    global personnes, masquees, en_vie, date_gedcom, demo, identites, refs
    identites, refs = None, []
    personnes, masquees, en_vie = {}, {}, set()
    date_gedcom, demo = disque.horodatage_gedcom(modification), bool(fictif)
    f = pathlib.Path("/tmp/arbre.ged")
    f.parent.mkdir(exist_ok=True)
    f.write_bytes(bytes(octets.to_py() if hasattr(octets, "to_py") else octets))
    try:
        personnes = disque.lire_gedcom(f)
    except disque.Illisible as e:
        return json.dumps({"erreur": "encodage" if e.ligne else "utf16", "ligne": e.ligne})
    finally:
        f.unlink()
    # Masqués : les vivants et les fiches restreintes, comme sur le disque.
    masquees, en_vie = disque.exposes(personnes, False)
    return json.dumps({"total": len(personnes)} if personnes else {"erreur": "vide"})


def chercher(question, montrer):
    """Recherche du centre. Masqués, les vivants ne sont pas proposés, comme dans la recherche du disque."""
    mots = disque.sans_accents(question).split()
    trouves = []
    # Masqués, les faits restreints (année de naissance comprise) sortent comme sur le disque.
    for i, p in (personnes if montrer else masquees).items():
        if (montrer or i not in en_vie) and mots and all(m in disque.sans_accents(p["nom"]) for m in mots):
            trouves.append({"id": i, "nom": p["nom"], "annee": disque.annee(p.get("nDATE"))})
            if len(trouves) == 20:
                break
    return json.dumps(trouves, ensure_ascii=False)


def construire_disque(centre, langue, montrer):
    global refs
    refs = list(personnes) if montrer else []
    disque.LANGUE = langue
    # Périmètre du prototype : le disque seul. Ni carnet, ni sources, ni constats de cohérence.
    page, ancetres = disque.construire(personnes, [centre], montrer, "", langue, ["fr"], historique,
                                         demo=demo, carnet_page=False, date_gedcom=date_gedcom)
    return json.dumps({"page": page, "ancetres": ancetres}, ensure_ascii=False)


def identite_note(index):
    """Clé personnelle stable si le GEDCOM fournit un identifiant unique.

    Sans identifiant persistant, on exige des repères exacts et uniques, ou
    le même export. La position Sosa ne participe jamais au rattachement.
    """
    global identites
    if demo or type(index) is not int or not 0 <= index < len(refs):
        return "null"
    ref = refs[index]
    if personnes[ref].get("reserve") or personnes[ref].get("tus"):
        return "null"
    if identites is None:
        identites = carnet.donnees_page(personnes, list(personnes), set(), True)
    fiche = identites["persons"][index]
    cles = fiche["u"]
    if len(cles) == 1:
        champs = ["id", cles[0]]
    else:
        r = fiche["c"]
        # Exiger une naissance et au moins un parent pour le lien entre exports.
        if not cles and not personnes[ref].get("uids") and fiche["k"] and r["name"] and r["birth_date"] and (
            r["father_name"] or r["mother_name"]
        ):
            champs = ["repères", *[carnet.plat(v) for k, v in r.items() if k != "death_date"]]
        else:
            champs = ["export", identites["digest"], fiche["x"]]
    return json.dumps(hashlib.sha256(json.dumps(champs).encode("utf-8")).hexdigest())
