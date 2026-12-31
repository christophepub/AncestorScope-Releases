"""Raccord explicite GEDCOM → UUID de carnet. Les clés GEDCOM sont opaques."""
from collections import Counter
from uuid import UUID


def uuid_canonique(valeur):
    try:
        return isinstance(valeur, str) and str(UUID(valeur)) == valeur
    except ValueError:
        return False


def uid_valides(valeurs):
    if not isinstance(valeurs, list):
        return set()
    return {v for v in valeurs if isinstance(v, str) and v.strip()}


def resoudre(observations, registre, empreinte):
    """Réserve une identité dès qu'une observation ou une entrée du registre est ambiguë."""
    if registre.get("sha_export") != empreinte:
        return {}, Counter({"import_incompatible": len(observations)})
    ancres = registre["uids"]["INDI"]
    ids = registre["id_pilote"]
    frequences = Counter(v for vs in observations.values() for v in uid_valides(vs))
    frequences_ancres = Counter(v for vs in ancres.values() for v in uid_valides(vs))
    frequences_ids = Counter(x for x in ids.values() if uuid_canonique(x))
    carte, reserves = {}, Counter()
    for xref, valeurs in observations.items():
        valides = uid_valides(valeurs)
        if len(valides) != 1 or len(valeurs) != 1:
            reserves["uid_absent_ou_multiple"] += 1
            continue
        uid = next(iter(valides))
        if frequences[uid] != 1 or frequences_ancres[uid] > 1:
            reserves["uid_en_collision"] += 1
            continue
        if xref not in ancres or xref not in ids:
            reserves["xref_non_enregistre"] += 1
            continue
        if ancres[xref] != [uid]:
            reserves["uid_non_concordant"] += 1
            continue
        id_carnet = ids[xref]
        if not uuid_canonique(id_carnet) or frequences_ids[id_carnet] != 1:
            reserves["uuid_ambigu_ou_invalide"] += 1
            continue
        carte[xref] = id_carnet
    return carte, reserves


def positions_rattachees(projection, registre, carte, empreinte):
    """Calcule les positions de la projection exacte dont le centre et la cible ont un UUID."""
    if projection.get("sha_export") != empreinte or registre.get("sha_export") != empreinte:
        return {}, Counter({"projection_import_incompatible": 1})
    positions, reserves = {}, Counter()
    for centre, cases in projection["sosa"].items():
        if centre not in carte or cases.get("1") != centre:
            reserves["centre_sans_racine_verifiee"] += len(cases)
            continue
        connexes = {}
        for sosa, xref in cases.items():
            if not isinstance(sosa, str) or not sosa.isascii() or not sosa.isdecimal() or sosa.startswith("0"):
                reserves["position_invalide"] += 1
            elif xref not in carte:
                reserves["position_sans_identite_verifiee"] += 1
            else:
                connexes[sosa] = carte[xref]
        positions[carte[centre]] = connexes
    return positions, reserves


def proposer_reexport(precedent, empreinte_precedente, observations, empreinte, projection):
    """Propose les identités par UID ; toute position nouvelle reste à valider."""
    anciens, reserves = resoudre(precedent["uids"]["INDI"], precedent, empreinte_precedente)
    if not anciens or projection.get("sha_export") != empreinte:
        reserves["projection_import_incompatible"] += 1
        return {}, {}, reserves
    par_uid = {precedent["uids"]["INDI"][x][0]: id_ for x, id_ in anciens.items()}
    frequences = Counter(v for vs in observations.values() for v in uid_valides(vs))
    carte = {}
    for xref, valeurs in observations.items():
        uniques = uid_valides(valeurs)
        if len(uniques) != 1 or len(valeurs) != 1:
            reserves["uid_absent_ou_multiple"] += 1
        else:
            uid = next(iter(uniques))
            if frequences[uid] != 1 or uid not in par_uid:
                reserves["uid_nouveau_ou_ambigu"] += 1
            else:
                carte[xref] = par_uid[uid]
    registre = {"sha_export": empreinte, "uids": {"INDI": observations}, "id_pilote": carte}
    positions, a_verifier = positions_rattachees(projection, registre, carte, empreinte)
    reserves.update(a_verifier)
    return carte, positions, reserves
