"""Adaptateur du prototype Web : entrées et sorties seulement, tous les calculs restent dans disque.py."""
import json, pathlib

import disque

personnes, masquees, en_vie = {}, {}, set()
date_gedcom, demo = None, False
historique = disque.charger_historique()


def langues_disponibles():
    """Codes des ressources livrées avec le moteur, indépendamment des catalogues."""
    return json.dumps(list(disque.LANGUES))


def ouvrir(octets, modification=None, fictif=False):
    """Lit un GEDCOM depuis la mémoire. Le nom du fichier choisi n'est jamais transmis ici."""
    global personnes, masquees, en_vie, date_gedcom, demo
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
    disque.LANGUE = langue
    # Périmètre du prototype : le disque seul. Ni carnet, ni sources, ni constats de cohérence.
    page, ancetres = disque.construire(personnes, [centre], montrer, "", langue, ["fr"], historique,
                                         demo=demo, carnet_page=False, date_gedcom=date_gedcom)
    return json.dumps({"page": page, "ancetres": ancetres}, ensure_ascii=False)
