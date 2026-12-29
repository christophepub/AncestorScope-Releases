"""Contrôles de cohérence et doublons potentiels (issue #36). Rien n'est corrigé ni fusionné.

Un constat désigne une règle, des personnes et les faits écrits qui le fondent. Trois gravités pour les
chronologies : erreur certaine, improbabilité, donnée insuffisante ; les doublons potentiels sont à part.
Règles et limites : docs/COHERENCE.md / docs/COHERENCE.en.md.
"""
import calendar, copy, hashlib, re

import arbre, disque
from carnet import plat

# Seuils des âges atypiques, en années révolues (décision de Christophe, #36). Toujours une improbabilité.
SEUILS = {"mother_min": 15, "mother_max": 50, "father_min": 15, "father_max": 70, "marriage_min": 15, "death_max": 105}
NIVEAUX = ("error", "improbable", "unknown", "duplicate")
EVENEMENTS = {"BIRT": "birth", "BAPM": "baptism", "CHR": "baptism", "DEAT": "death", "BURI": "burial"}
# (premier, second) : le premier ne peut pas suivre le second.
ORDRES = (("birth", "baptism"), ("birth", "death"), ("birth", "burial"), ("death", "burial"))
MOIS = {m: k for k, m in enumerate(arbre.MOIS, 1)}


# --- Dates -------------------------------------------------------------------

def jour_de(mots):
    """(au plus tôt, au plus tard) d'une date simple « [jour] [mois] année », ou None."""
    m = re.fullmatch(r"(\d{3,4})(?:/(\d{2}))?", mots[-1]) if 1 <= len(mots) <= 3 else None
    if not m or len(mots) > 1 and mots[-2] not in MOIS:
        return None
    an = int(m[1])
    dernier = an + 1 if m[2] else an  # double millésime « 1750/51 »
    if len(mots) == 1:
        return (an, 1, 1), (dernier, 12, 31)
    mois = MOIS[mots[-2]]
    if len(mots) == 2:
        return (an, mois, 1), (dernier, mois, calendar.monthrange(dernier, mois)[1])
    jour = int(mots[0]) if mots[0].isdigit() else 0
    # Calendrier grégorien : pas de 31 avril, ni de 29 février hors année bissextile (l'une des deux d'un double millésime).
    if not any(1 <= jour <= calendar.monthrange(a, mois)[1] for a in (an, dernier) if a):
        return None
    return (an, mois, jour), (dernier, mois, jour)


def intervalle(date):
    """{lo, hi, approx, etendue} d'une date GEDCOM ; None si elle n'est pas lisible.

    Aucune marge n'est inventée : « vers » garde son année mais ne prouve rien avec certitude."""
    v = " ".join((date or "").upper().replace("@#DGREGORIAN@", "").split())
    v = re.sub(r"\s*\(.*\)$", "", v)
    mots = v.split()
    if not mots or "@" in v or "B.C" in v:
        return None
    mot = mots[0].rstrip(".")
    resultat = lambda lo, hi, approx=False, etendue=False: {"lo": lo, "hi": hi, "approx": approx, "etendue": etendue}
    if mot in ("BET", "FROM"):
        liaison = "AND" if mot == "BET" else "TO"
        if liaison in mots:
            k = mots.index(liaison)
            a, b = jour_de(mots[1:k]), jour_de(mots[k + 1:])
            return resultat(a[0], b[1], etendue=True) if a and b and a[0] <= b[1] else None
        if mot == "BET":
            return None
    qualifie = mot in ("ABT", "EST", "CAL", "INT", "BEF", "AFT", "FROM", "TO")
    d = jour_de(mots[1:] if qualifie else mots)
    if not d:
        return None
    lo, hi = d
    if mot == "BEF":
        return resultat(None, (lo[0], lo[1], lo[2] - 1))
    if mot == "AFT":
        return resultat((hi[0], hi[1], hi[2] + 1), None)
    if mot == "FROM":
        return resultat(lo, None)
    if mot == "TO":
        return resultat(None, hi)
    return resultat(lo, hi, mot in ("ABT", "EST", "CAL", "INT"))


def reunion(dates):
    """Enveloppe de plusieurs écritures d'un même fait : rien n'est certain si l'une d'elles l'autorise."""
    lus = [i for i in map(intervalle, dates) if i]
    if not lus:
        return None
    borne = lambda cle, f: None if any(i[cle] is None for i in lus) else f(i[cle] for i in lus)
    return {"lo": borne("lo", min), "hi": borne("hi", max),
            "approx": any(i["approx"] for i in lus), "etendue": any(i["etendue"] for i in lus)}


def decale(i, ans):
    return i and {**i, "lo": i["lo"] and (i["lo"][0] + ans, *i["lo"][1:]), "hi": i["hi"] and (i["hi"][0] + ans, *i["hi"][1:])}


def au_dela(date, naissance, maximum):
    """La date tombe-t-elle certainement après le maximum d'années révolues (dès l'anniversaire suivant) ?"""
    limite = decale(naissance, maximum + 1)
    if limite and limite["hi"]:
        limite = {**limite, "hi": (limite["hi"][0], limite["hi"][1], limite["hi"][2] - 1)}
    return apres(date, limite) in ("error", "improbable")


def apres(a, b):
    """Le fait `a`, qui ne peut pas suivre `b`, le suit-il ? "error", "improbable", "unknown" ou None."""
    if not a or not b:
        return None
    if a["lo"] is not None and b["hi"] is not None and a["lo"] > b["hi"]:
        return "improbable" if a["approx"] or b["approx"] else "error"
    if a["hi"] is not None and b["lo"] is not None and a["hi"] <= b["lo"]:
        return None
    # Seul un intervalle écrit (« entre ... et ... ») qui chevauche l'autre date empêche vraiment de trancher.
    if (a["etendue"] or b["etendue"]) and (a["hi"] is None or b["lo"] is None or a["hi"] > b["lo"]):
        return "unknown"
    return None


def disjointes(a, b):
    """Deux dates écrites sans approximation qui ne peuvent pas désigner le même jour."""
    if not a or not b or a["approx"] or b["approx"]:
        return False
    return any(x["lo"] is not None and y["hi"] is not None and x["lo"] > y["hi"] for x, y in ((a, b), (b, a)))


# --- Lecture -----------------------------------------------------------------

def fiches(doc, exclus):
    """Personnes et familles analysées. Les personnes de `exclus` n'existent pas pour les contrôles."""
    personnes, familles = arbre.lecture_de(doc)
    for i, bloc in doc.index("INDI").items():
        if i not in personnes:
            continue
        p = personnes[i]
        p["dates"], p["lieux"], p["mariages"] = {}, {}, {}
        for k, j, tag, _ in doc.enfants(bloc, 1, len(bloc), 1):
            if tag in EVENEMENTS:
                for _, _, t, v in doc.enfants(bloc, k + 1, j, 2):
                    if t in ("DATE", "PLAC") and v:
                        p["dates" if t == "DATE" else "lieux"].setdefault(EVENEMENTS[tag], []).append(v)
            elif tag == "NAME" and "patronyme" not in p:
                p["patronyme"] = plat(doc.champ(bloc, "surname"))
    for f, bloc in doc.index("FAM").items():
        if f not in familles:
            continue
        familles[f]["dates"] = [v for k, j, tag, _ in doc.enfants(bloc, 1, len(bloc), 1) if tag == "MARR"
                                for _, _, t, v in doc.enfants(bloc, k + 1, j, 2) if t == "DATE" and v]
    personnes = {i: p for i, p in personnes.items() if i not in exclus}
    for f in familles.values():
        for role in ("pere", "mere"):
            if f[role] not in personnes:
                f[role] = None
    return personnes, familles


def liens(personnes, familles):
    """(enfant, parent, rôle "1"|"2", nature, certitude, famille) de chaque lien non réfuté."""
    for i, p in personnes.items():
        for f in dict.fromkeys(p["famc"]):
            for role, cle in (("1", "pere"), ("2", "mere")):
                q = familles.get(f, {}).get(cle)
                if q in personnes:
                    nature, certitude = disque.lien(p, familles, i, f, role)
                    if certitude != "disproven":
                        yield i, q, role, nature, certitude, f


def boucles(parents):
    """Composantes où une personne est son propre ancêtre (Tarjan, sans récursion)."""
    indice, bas, pile, dans, resultat = {}, {}, [], set(), []
    for depart in parents:
        if depart in indice:
            continue
        travail = [(depart, iter(parents[depart]))]
        indice[depart] = bas[depart] = len(indice)
        pile.append(depart)
        dans.add(depart)
        while travail:
            x, suite = travail[-1]
            y = next(suite, None)
            if y is None:
                travail.pop()
                if travail:
                    bas[travail[-1][0]] = min(bas[travail[-1][0]], bas[x])
                if bas[x] == indice[x]:
                    membres = []
                    while True:
                        m = pile.pop()
                        dans.discard(m)
                        membres.append(m)
                        if m == x:
                            break
                    if len(membres) > 1 or x in parents[x]:
                        resultat.append(sorted(membres))
            elif y not in indice:
                indice[y] = bas[y] = len(indice)
                pile.append(y)
                dans.add(y)
                travail.append((y, iter(parents.get(y, ()))))
            elif y in dans:
                bas[x] = min(bas[x], indice[y])
    return resultat


def cle_constat(rule, q, persons):
    return hashlib.sha256("|".join([rule, q, *sorted(persons)]).encode()).hexdigest()[:10]


# --- Constats ----------------------------------------------------------------

def constats(doc, exclus=frozenset(), seuils=None):
    """[{key, rule, q, level, persons, facts: [(référence, événement, date écrite)], clues}], du plus grave
    au moins grave. `persons` est l'ordre d'affichage : l'enfant avant le parent."""
    seuils = SEUILS if seuils is None else seuils
    personnes, familles = fiches(doc, exclus)
    resultat = {}

    def noter(rule, level, persons, q="", facts=(), clues=()):
        cle = cle_constat(rule, q, persons)
        ancien = resultat.get(cle)
        # Un même couple peut être lié par deux familles : le constat le plus grave suffit.
        if ancien and NIVEAUX.index(ancien["level"]) <= NIVEAUX.index(level):
            return
        resultat[cle] = {"key": cle, "rule": rule, "q": q, "level": level, "persons": list(persons),
                         "facts": [(x, e, d) for x, e, d in facts], "clues": list(clues)}

    def dates(i, evenement):
        return personnes[i]["dates"].get(evenement, [])

    def faits(*paires):
        return [(i, e, d) for i, e in paires for d in dates(i, e)]

    lu = {i: {e: reunion(d) for e, d in p["dates"].items()} for i, p in personnes.items()}
    for i, p in personnes.items():
        for evenement, liste in p["dates"].items():
            lisibles = [(d, v) for d, v in ((d, intervalle(d)) for d in liste) if v]
            if len(lisibles) < len(liste):
                noter("unreadable_date", "unknown", [i], evenement, faits((i, evenement)))
            if any(disjointes(a, b) for _, a in lisibles for _, b in lisibles):
                noter("dates_differ", "improbable", [i], evenement, faits((i, evenement)))
        for a, b in ORDRES:
            if niveau := apres(lu[i].get(a), lu[i].get(b)):
                noter("event_order", niveau, [i], f"{a}_{b}", faits((i, a), (i, b)))
        if "death_max" in seuils and au_dela(lu[i].get("death"), lu[i].get("birth"), seuils["death_max"]):
            noter("age_death", "improbable", [i], "", faits((i, "birth"), (i, "death")))

    for f in familles.values():
        mariage = reunion(f["dates"])
        epoux = [q for q in (f["pere"], f["mere"]) if q]
        if epoux and any(intervalle(d) is None for d in f["dates"]):
            noter("unreadable_date", "unknown", epoux, "marriage", [(epoux[0], "marriage", d) for d in f["dates"]])
        for q in (f["pere"], f["mere"]):
            if not q:
                continue
            autre = [x for x in (f["pere"], f["mere"]) if x and x != q]
            ecrit = [(q, "marriage", d) for d in f["dates"]]
            for niveau, qual, evenement in ((apres(lu[q].get("birth"), mariage), "birth_marriage", "birth"),
                                            (apres(mariage, lu[q].get("death")), "marriage_death", "death")):
                if niveau:
                    noter("event_order", niveau, [q, *autre], f"{qual}:{q}", faits((q, evenement)) + ecrit)
            if "marriage_min" in seuils and apres(decale(lu[q].get("birth"), seuils["marriage_min"]), mariage) in ("error", "improbable"):
                noter("age_marriage", "improbable", [q, *autre], q, faits((q, "birth")) + ecrit)

    parents, biologiques = {i: [] for i in personnes}, {}
    for i, q, role, nature, certitude, _ in liens(personnes, familles):
        parents[i].append(q)
        if nature == "birth":
            biologiques.setdefault((i, role), {}).setdefault(q, certitude)
        # Aucune contrainte biologique sur une filiation adoptive ou d'un autre ordre.
        if nature not in ("", "birth"):
            continue
        ne, parent = lu[i].get("birth"), lu[q].get("birth")
        nom = "father" if role == "1" else "mother"
        if niveau := apres(parent, ne):
            noter("parent_birth", niveau, [i, q], nom, faits((i, "birth"), (q, "birth")))
        # Un père peut mourir avant la naissance, de quelques mois : au plus l'année suivante.
        mort = lu[q].get("death")
        if niveau := apres(ne, decale(mort, 1) if role == "1" else mort):
            noter("parent_death", niveau, [i, q], nom, faits((i, "birth"), (q, "death")))
        jeune = f"{nom}_min" in seuils and apres(decale(parent, seuils[f"{nom}_min"]), ne) in ("error", "improbable")
        vieux = f"{nom}_max" in seuils and au_dela(ne, parent, seuils[f"{nom}_max"])
        for borne, trop in (("min", jeune), ("max", vieux)):
            # Un parent né après l'enfant est déjà signalé comme impossible.
            if trop and apres(parent, ne) not in ("error", "improbable"):
                noter("age_parent", "improbable", [i, q], f"{nom}_{borne}", faits((i, "birth"), (q, "birth")))

    for (i, role), trouves in biologiques.items():
        if len(trouves) > 1:
            niveau = "improbable" if "challenged" in trouves.values() else "error"
            noter("two_parents", niveau, [i, *trouves], "father" if role == "1" else "mother")
    for i, p in personnes.items():
        for f, roles in p.get("attest_fam", {}).items():
            for role in roles:
                q = familles.get(f, {}).get("pere" if role == "1" else "mere")
                if q in personnes:
                    noter("unknown_named", "improbable", [i, q], "father" if role == "1" else "mother")
    for membres in boucles(parents):
        noter("own_ancestor", "error", membres)

    for a, b, indices in doublons(personnes, familles, lu, parents):
        noter("duplicate", "duplicate", [a, b], "",
              faits((a, "birth"), (b, "birth"), (a, "death"), (b, "death")), indices)
    return sorted(resultat.values(), key=lambda c: (NIVEAUX.index(c["level"]), c["rule"], c["q"], c["persons"]))


def doublons(personnes, familles, lu, parents):
    """(a, b, indices) des couples qui désignent peut-être la même personne. Un implexe n'est qu'une
    personne atteinte par deux chemins : il ne forme jamais de couple."""
    conjoints = {}
    for f in familles.values():
        if f["pere"] and f["mere"]:
            conjoints.setdefault(f["pere"], set()).add(f["mere"])
            conjoints.setdefault(f["mere"], set()).add(f["pere"])
    groupes, mots = {}, {}
    for i, p in personnes.items():
        mots[i] = set(plat(p["nom"]).split())
        if len(mots[i]) > 1 and not disque.declare_inconnu(p["nom"]):
            groupes.setdefault(p.get("patronyme") or " ".join(sorted(mots[i])), []).append(i)

    def ascendants(i):
        vus, file = set(), [i]
        while file:
            for q in parents.get(file.pop(), ()):
                if q not in vus:
                    vus.add(q)
                    file.append(q)
        return vus

    def annee(i, evenement):
        d = lu[i].get(evenement)
        return d["lo"][0] if d and d["lo"] and d["hi"] and d["lo"][0] == d["hi"][0] else None

    def lieux(i, evenement):
        return {plat(v) for v in personnes[i]["lieux"].get(evenement, [])}

    def noms(references):
        return {plat(personnes[q]["nom"]) for q in references if len(plat(personnes[q]["nom"]).split()) > 1}

    for groupe in groupes.values():
        for k, a in enumerate(groupe):
            for b in groupe[k + 1:]:
                if not (mots[a] <= mots[b] or mots[b] <= mots[a]):
                    continue
                sexes = {personnes[a]["sexe"], personnes[b]["sexe"]} - {""}
                if len(sexes) > 1 or any(disjointes(lu[a].get(e), lu[b].get(e)) for e in ("birth", "death")):
                    continue
                indices = ["same_name" if mots[a] == mots[b] else "close_name"]
                for evenement in ("birth", "death"):
                    if annee(a, evenement) is not None and annee(a, evenement) == annee(b, evenement):
                        indices.append(f"{evenement}_year")
                    if lieux(a, evenement) & lieux(b, evenement):
                        indices.append(f"{evenement}_place")
                pa, pb = set(parents[a]), set(parents[b])
                ca, cb = conjoints.get(a, set()), conjoints.get(b, set())
                for commun, semblable, x, y in (("parent", "parent_name", pa, pb), ("spouse", "spouse_name", ca, cb)):
                    if x & y:
                        indices.append(commun)
                    elif noms(x) & noms(y):
                        indices.append(semblable)
                if set(personnes[a].get("uids", [])) & set(personnes[b].get("uids", [])):
                    indices.append("identifier")
                # Un lieu seul ne désigne personne ; un nom seulement proche demande deux indices.
                forts = [x for x in indices[1:] if not x.endswith("_place")]
                if len(forts) < (1 if mots[a] == mots[b] else 2):
                    continue
                if a in ascendants(b) or b in ascendants(a):
                    continue
                yield a, b, indices


def publics(doc, libelle):
    """(document sans rien des vivants, personnes à ignorer) : les contrôles d'une sortie masquée.

    On analyse exactement ce que porterait l'export public, sans les vivants ni les fiches restreintes :
    aucun constat, compteur compris, ne peut naître d'une donnée retirée."""
    # Même définition que le disque : les vivants et les fiches « RESN privacy » ou « confidential ».
    personnes = arbre.personnes_de(doc)
    exclus = disque.proteges(personnes)
    masque = copy.deepcopy(doc)
    arbre.masquer_vivants(masque, libelle)
    # Comme le disque : un lieu ou une date restreints font taire toute la naissance, ou tout le décès.
    individus = masque.index("INDI")
    for i, p in personnes.items():
        if i in individus and p.get("tus"):
            bloc = individus[i]
            for k, j, tag, _ in reversed(list(masque.enfants(bloc, 1, len(bloc), 1))):
                if tag in p["tus"]:
                    del bloc[k:j]
    return masque, frozenset(exclus)


# --- Justifications ----------------------------------------------------------

def empreinte(constat):
    """Ce sur quoi porte une justification, sans référence GEDCOM : un renumérotage ne la remet pas en cause."""
    return ";".join(sorted(f"{e}:{d}" for _, e, d in constat["facts"]) + sorted(constat["clues"]))


def justifies(liste, justifications, refs):
    """Chaque constat avec ses justifications et son état : "open", "justified", "review" (les faits ont
    changé depuis la dernière justification). Une justification n'efface jamais un constat."""
    par_cle = {}
    for j in justifications:
        xrefs = [refs.get(x) for x in j["persons"]]
        if all(xrefs):
            qualificatif = j["q"]
            # Le qualificatif d'un mariage désigne l'un des époux, par son identifiant stable.
            for x in j["persons"]:
                qualificatif = qualificatif.replace(x, refs[x])
            par_cle.setdefault(cle_constat(j["rule"], qualificatif, xrefs), []).append(j)
    sortie = []
    for c in liste:
        notes = par_cle.get(c["key"], [])
        etat = "open" if not notes else "justified" if notes[-1]["facts"] == empreinte(c) else "review"
        sortie.append({**c, "state": etat, "notes": [{"text": j["text"], "date": j["date"]} for j in notes]})
    return sortie


def du_travail(travail, montrer=True, libelle="Vivant"):
    """Les constats de l'arbre de travail. Sans les vivants, aucune justification : leur texte est libre."""
    doc, refs, _ = arbre.appliquer(travail.base, travail.t)
    if montrer:
        return justifies(constats(doc), travail.t["justifications"], refs)
    return justifies(constats(*publics(doc, libelle)), [], {})


def du_gedcom(doc, montrer=True, libelle="Vivant"):
    return justifies(constats(doc) if montrer else constats(*publics(doc, libelle)), [], {})
