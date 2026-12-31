#!/usr/bin/env python3
"""Carnet d'enquêtes : un fichier JSON privé, versionné, qui survit à un réexport du GEDCOM.

Format et commandes : docs/CARNET.md. / Format and commands: docs/CARNET.en.md.
"""
import argparse, collections, contextlib, copy, datetime, hashlib, json, os, pathlib, re, sys, tempfile, uuid

import disque
import notes_obsidian

FORMAT = "ancestorscope.notebook"
VERSION = 1
TAILLE_MAX = 20_000_000
STATUTS = ("priority", "check", "waiting", "resolved", "deadend")
CHAMPS = ("objective", "evidence", "question", "next_action", "checked")
REPERES = ("name", "sex", "birth_date", "birth_place", "death_date", "father_name", "mother_name")


class Refus(Exception):
    """Erreur traduisible : clé de i18n/*.json (section cli) et ses valeurs."""

    def __init__(self, cle, **valeurs):
        super().__init__(cle, valeurs)
        self.cle, self.valeurs = cle, valeurs


def neuf():
    return str(uuid.uuid4())


def vide():
    return {"format": FORMAT, "schema_version": VERSION, "notebook_id": neuf(), "revision": 0,
            "exported_at": "", "trees": [], "investigations": []}


# --- Lecture, validation, écriture ------------------------------------------

def exiger(condition, ou):
    if not condition:
        raise Refus("nb_invalid", where=ou)


def objet(valeur, cles, ou):
    # Un champ inconnu serait perdu à la réécriture : on refuse le fichier au lieu de l'ignorer.
    exiger(isinstance(valeur, dict), ou)
    exiger(set(valeur) == set(cles), f"{ou} ({', '.join(sorted(set(valeur) ^ set(cles)))})")


def texte(valeur, ou, vide_permis=True):
    exiger(isinstance(valeur, str) and (vide_permis or valeur.strip()), ou)


def valider(c):
    """Lève Refus si le carnet ne peut pas être relu et réécrit sans perte."""
    exiger(isinstance(c, dict) and c.get("format") == FORMAT, "format")
    if c.get("schema_version") != VERSION or isinstance(c.get("schema_version"), bool):
        raise Refus("nb_version", version=c.get("schema_version"), supported=VERSION)
    objet(c, vide(), "$")
    texte(c["notebook_id"], "notebook_id", False)
    texte(c["exported_at"], "exported_at")
    exiger(type(c["revision"]) is int and c["revision"] >= 0, "revision")
    exiger(isinstance(c["trees"], list) and isinstance(c["investigations"], list), "trees / investigations")
    arbres = {}
    for n, a in enumerate(c["trees"]):
        ou = f"trees[{n}]"
        objet(a, ("id", "people", "centres"), ou)
        texte(a["id"], ou + ".id", False)
        exiger(a["id"] not in arbres, ou + ".id")
        exiger(isinstance(a["people"], list) and isinstance(a["centres"], list), ou)
        gens = set()
        for k, p in enumerate(a["people"]):
            op = f"{ou}.people[{k}]"
            objet(p, ("id", "xref", "gedcom_sha256", "gedcom_ids", "clues"), op)
            texte(p["id"], op + ".id", False)
            exiger(p["id"] not in gens, op + ".id")
            gens.add(p["id"])
            texte(p["xref"], op + ".xref")
            texte(p["gedcom_sha256"], op + ".gedcom_sha256")
            exiger(isinstance(p["gedcom_ids"], list) and all(isinstance(v, str) for v in p["gedcom_ids"]), op + ".gedcom_ids")
            objet(p["clues"], REPERES, op + ".clues")
            for cle, v in p["clues"].items():
                texte(v, f"{op}.clues.{cle}")
        exiger(all(isinstance(i, str) and i in gens for i in a["centres"]), ou + ".centres")
        arbres[a["id"]] = (gens, set(a["centres"]))
    vus, places = set(), set()
    for n, e in enumerate(c["investigations"]):
        ou = f"investigations[{n}]"
        objet(e, ("id", "tree", "centre", "person", "path", "statuses", "reasons", "fields"), ou)
        texte(e["id"], ou + ".id", False)
        exiger(e["id"] not in vus, ou + ".id")
        vus.add(e["id"])
        exiger(isinstance(e["tree"], str) and e["tree"] in arbres, ou + ".tree")
        gens, centres = arbres[e["tree"]]
        exiger(isinstance(e["centre"], str) and e["centre"] in centres, ou + ".centre")
        exiger(isinstance(e["person"], str) and e["person"] in gens, ou + ".person")
        exiger(isinstance(e["path"], str) and len(e["path"]) <= 40 and not set(e["path"]) - {"0", "1"}, ou + ".path")
        exiger(bool(e["path"]) or e["person"] == e["centre"], ou + ".path")
        place = (e["tree"], e["centre"], e["person"], e["path"])
        exiger(place not in places, ou)
        places.add(place)
        exiger(isinstance(e["statuses"], list) and all(s in STATUTS for s in e["statuses"])
               and len(set(e["statuses"])) == len(e["statuses"]), ou + ".statuses")
        exiger(isinstance(e["reasons"], list) and all(isinstance(v, str) for v in e["reasons"]), ou + ".reasons")
        exiger(isinstance(e["fields"], dict) and set(e["fields"]) <= set(CHAMPS)
               and all(isinstance(v, str) for v in e["fields"].values()), ou + ".fields")
    return c


def sans_doublon(paires):
    d = dict(paires)
    if len(d) != len(paires):
        raise ValueError("duplicate key")
    return d


def octets(chemin):
    try:
        with open(chemin, "rb") as f:
            brut = f.read(TAILLE_MAX + 1)
    except OSError:
        raise Refus("nb_unreadable", file=chemin) from None
    if len(brut) > TAILLE_MAX:
        raise Refus("nb_too_big", file=chemin)
    return brut


def decoder(brut, chemin):
    try:
        c = json.loads(brut.decode("utf-8-sig"), object_pairs_hook=sans_doublon)
        # Un demi-caractère échappé (\ud800) passerait la lecture mais ne pourrait pas être réécrit.
        json.dumps(c, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError):
        raise Refus("nb_unreadable", file=chemin) from None
    return valider(c)


def lire(chemin):
    return decoder(octets(chemin), chemin)


def encoder(c):
    return (json.dumps(c, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def creer_fichier(chemin, brut):
    """Écrit un nouveau fichier, sans jamais en remplacer un."""
    try:
        with open(chemin, "xb") as f:
            f.write(brut)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        raise Refus("nb_exists", file=chemin) from None
    except OSError:
        raise Refus("nb_write_failed", file=chemin) from None
    if octets(chemin) != brut:
        raise Refus("nb_write_failed", file=chemin)


def sauvegarder(chemin, brut, revision):
    for n in range(1, 1000):
        suite = "" if n == 1 else f"-{n}"
        copie = chemin.with_name(f"{chemin.name.removesuffix('.json')}.revision-{revision}{suite}.json")
        if not copie.exists():
            creer_fichier(copie, brut)
            return copie
    raise Refus("nb_write_failed", file=chemin)


@contextlib.contextmanager
def verrou(chemin):
    """Un seul écrivain à la fois, entre processus locaux. Le système libère le verrou même après un plantage.

    Le fichier `.verrou` reste en place : le supprimer rouvrirait la course."""
    if sys.platform == "emscripten":
        # Le carnet est dans la mémoire privée d'un unique worker, dont les demandes sont sérialisées.
        yield
        return
    try:
        f = open(chemin.with_name(f".{chemin.name}.verrou"), "a+b")
    except OSError:
        raise Refus("nb_write_failed", file=chemin) from None
    with f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX)
        except OSError:
            raise Refus("nb_write_failed", file=chemin) from None
        yield


def remplacer(chemin, attendu, brut):
    """Remplace un carnet en une fois, après copie de l'original ; refuse s'il a changé entre-temps."""
    chemin = pathlib.Path(chemin)
    if chemin.is_symlink():
        raise Refus("nb_write_failed", file=chemin)
    with verrou(chemin):
        copie = sauvegarder(chemin, attendu, decoder(attendu, chemin)["revision"])
        provisoire = None
        try:
            with tempfile.NamedTemporaryFile(dir=chemin.parent, prefix=".carnet-", delete=False) as f:
                provisoire = pathlib.Path(f.name)
                f.write(brut)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(provisoire, chemin.stat().st_mode & 0o777)
            if octets(chemin) != attendu:
                raise Refus("nb_changed", file=chemin)
            os.replace(provisoire, chemin)
        except OSError:
            raise Refus("nb_write_failed", file=chemin) from None
        finally:
            if provisoire and provisoire.exists():
                provisoire.unlink()
    return copie


def horodate(c, revision):
    c["revision"] = revision
    c["exported_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    return c


# --- Identité des personnes --------------------------------------------------

def reperes(personnes, i):
    p = personnes[i]
    noms = {personnes[q]["sexe"]: personnes[q]["nom"] for q in p["parents"]}
    return {"name": p["nom"], "sex": p["sexe"], "birth_date": p.get("nDATE", ""), "birth_place": p.get("nPLAC", ""),
            "death_date": p.get("dDATE", ""), "father_name": noms.get("M", ""), "mother_name": noms.get("F", "")}


def plat(v):
    return " ".join(disque.sans_accents(v).split())


def identifiants_uniques(personnes):
    """Identifiants persistants du GEDCOM portés par une seule personne."""
    porteurs = {}
    for i, p in personnes.items():
        for v in set(p.get("uids", [])):
            porteurs.setdefault(v, []).append(i)
    return {v: l[0] for v, l in porteurs.items() if len(l) == 1}


def signature(personnes):
    """Empreinte des personnes lues : inchangée tant que le GEDCOM décrit le même arbre de la même façon."""
    # Une marque de restriction ne change pas qui sont les personnes.
    lues = {i: {k: v for k, v in p.items() if k not in ("reserve", "tus", "filiation_reservee")}
            for i, p in personnes.items()}
    return hashlib.sha256(json.dumps(lues, sort_keys=True).encode("utf-8")).hexdigest()


def donnees_page(personnes, ids, en_vie, montrer, arbre=None, demo=False):
    """Repères que la page doit connaître pour rattacher un carnet. Vivants masqués : aucun."""
    base = {"masked": not montrer, "demo": demo, "tree": arbre, "digest": "", "persons": {}}
    if not montrer:
        return base
    uniques = identifiants_uniques(personnes)
    cles = [tuple(plat(v) for k, v in reperes(personnes, i).items() if k != "death_date") for i in ids]
    compte = collections.Counter(cles)
    base["digest"] = signature(personnes)
    for k, i in enumerate(ids):
        base["persons"][k] = {"x": i, "u": sorted(v for v in set(personnes[i].get("uids", [])) if v in uniques),
                              "c": reperes(personnes, i), "k": compte[cles[k]] == 1}
    return base


# --- Fiches Markdown ---------------------------------------------------------

MARQUE = "<!-- ancestorscope-markdown 1 -->"


def vers_markdown(c):
    """Fiches lisibles et modifiables ; les clés ne dépendent pas de la langue."""
    lignes = [MARQUE, "", "# AncestorScope", ""]
    for e in c["investigations"]:
        a = next(a for a in c["trees"] if a["id"] == e["tree"])
        nom = next(p["clues"]["name"] for p in a["people"] if p["id"] == e["person"])
        repere = json.dumps({k: e[k] for k in ("id", "tree", "centre", "person", "path")}, ensure_ascii=False, separators=(",", ":"))
        lignes += ["## " + (re.sub(r"[\r\n]+", " ", nom) or "?"), "", f"<!-- enquete {repere} -->"]
        champs = ([("statuses", ", ".join(e["statuses"]))] if e["statuses"] else []) + [("reason", v) for v in e["reasons"]]
        champs += [(k, e["fields"][k]) for k in CHAMPS if k in e["fields"]]
        lignes += [f"- {k}: " + "\n  ".join(re.split(r"\r\n?|\n", v)) for k, v in champs]
        lignes += ["<!-- /enquete -->", ""]
    return "\n".join(lignes)


def depuis_markdown(texte, base):
    """Carnet portant les enquêtes des fiches, rattachées aux arbres et personnes de `base`."""
    lignes = re.split(r"\r\n?|\n", texte.removeprefix("\ufeff"))
    if lignes[0] != MARQUE:
        raise Refus("nb_md_unknown")
    c = {**copy.deepcopy(base), "investigations": []}
    e, dernier = None, []

    def poser():
        if not dernier:
            return
        k, v = dernier
        dernier.clear()
        if k == "statuses":
            e["statuses"] = [x.strip() for x in v.split(",") if x.strip()]
        elif k == "reason":
            e["reasons"].append(v)
        else:
            exiger(k in CHAMPS and k not in e["fields"], "markdown " + k)
            e["fields"][k] = v

    for ligne_ in lignes[1:]:
        if e is None:
            if m := re.match(r"^<!-- enquete (\{.*\}) -->$", ligne_):
                try:
                    e = {**json.loads(m[1]), "statuses": [], "reasons": [], "fields": {}}
                except ValueError:
                    raise Refus("nb_md_unknown") from None
        elif ligne_ == "<!-- /enquete -->":
            poser()
            c["investigations"].append(e)
            e = None
        elif dernier and ligne_.startswith("  "):
            dernier[1] += "\n" + ligne_[2:]
        elif m := re.match(r"^- (\w+): ?(.*)$", ligne_):
            poser()
            dernier[:] = [m[1], m[2]]
        else:
            exiger(not ligne_.strip(), "markdown: " + ligne_[:40])
            poser()
    exiger(e is None, "markdown")
    # Des fiches d'un autre carnet portent des identités inconnues ici : rien n'est deviné.
    connus = {(a["id"], p["id"]) for a in c["trees"] for p in a["people"]}
    if any((x.get("tree"), x.get(k)) not in connus for x in c["investigations"] for k in ("centre", "person")):
        raise Refus("nb_md_foreign")
    return valider(c)


def fiche_personne(personnes, i, identite, uniques):
    return {"id": identite, "xref": i, "gedcom_sha256": signature(personnes),
            "gedcom_ids": sorted(v for v in set(personnes[i].get("uids", [])) if v in uniques),
            "clues": reperes(personnes, i)}


def correspondances(arbre, personnes):
    """Personne du carnet -> (certaine, [références GEDCOM possibles]).

    Certaine : même arbre GEDCOM que lors de l'enregistrement, identifiant persistant unique, ou nom,
    sexe, naissance et parents identiques chez une seule personne. Après un réexport, la référence
    GEDCOM (@I12@), renumérotable, ne compte plus.
    """
    courante = signature(personnes)
    uniques = identifiants_uniques(personnes)
    cle = lambda r: tuple(plat(r[k]) for k in REPERES if k != "death_date")
    empreintes, noms = {}, {}
    for i in personnes:
        r = reperes(personnes, i)
        empreintes.setdefault(cle(r), []).append(i)
        noms.setdefault(plat(r["name"]), []).append(i)
    resultat = {}
    for p in arbre["people"]:
        r = p["clues"]
        par_uid = sorted({uniques[v] for v in p["gedcom_ids"] if v in uniques})
        exacts = empreintes.get(cle(r), [])
        assez = plat(r["name"]) and (r["birth_date"] or (r["father_name"] and r["mother_name"]))
        if p["gedcom_sha256"] == courante and p["xref"] in personnes:
            resultat[p["id"]] = (True, [p["xref"]])
        elif par_uid:
            resultat[p["id"]] = (len(par_uid) == 1, par_uid)
        elif len(exacts) == 1 and assez and not (p["gedcom_ids"] and personnes[exacts[0]].get("uids")):
            resultat[p["id"]] = (True, exacts)
        else:
            resultat[p["id"]] = (False, exacts or (noms.get(plat(r["name"]), []) if plat(r["name"]) else []))
    # Deux fiches du carnet ne peuvent pas désigner la même personne sans confirmation.
    pris = [l[0] for sur, l in resultat.values() if sur]
    return {k: (sur and pris.count(l[0]) == 1, l) for k, (sur, l) in resultat.items()}


def rattacher(carnet, arbre, personnes):
    """Place chaque enquête de l'arbre : [(enquête, référence du centre, Sosa)], [(enquête, raison)]."""
    trouves = {k: l[0] for k, (sur, l) in correspondances(arbre, personnes).items() if sur}
    cases, placees, attente = {}, [], []
    for e in carnet["investigations"]:
        if e["tree"] != arbre["id"]:
            continue
        centre, cible = trouves.get(e["centre"]), trouves.get(e["person"])
        if centre is None or cible is None:
            attente.append((e, "person"))
            continue
        if centre not in cases:
            cases[centre] = disque.positions(personnes, centre)
        sosa = int("1" + e["path"], 2)
        if cases[centre].get(sosa) == cible:
            placees.append((e, centre, sosa))
        else:
            attente.append((e, "path"))
    return placees, attente


def choisir_arbre(carnet, personnes, demande=None):
    """L'arbre nommé, sinon le seul du carnet s'il reconnaît au moins un centre. Jamais de fusion devinée."""
    if demande:
        for a in carnet["trees"]:
            if a["id"] == demande:
                return a
        raise Refus("nb_unknown_tree", tree=demande)
    if len(carnet["trees"]) == 1:
        a = carnet["trees"][0]
        sur = correspondances(a, personnes)
        if any(sur[i][0] for i in a["centres"]):
            return a
    raise Refus("nb_choose_tree", trees=", ".join(a["id"] for a in carnet["trees"]) or "-")


def suivi(carnet, arbre, personnes):
    """Statuts et fiches au format de disque.notes(), par référence de centre."""
    placees, attente = rattacher(carnet, arbre, personnes)
    par_centre = {}
    for e, centre, sosa in placees:
        statuts, fiches = par_centre.setdefault(centre, ({}, {}))
        if e["statuses"]:
            statuts[sosa] = set(e["statuses"])
        if e["fields"]:
            fiches[sosa] = dict(e["fields"])
    return par_centre, attente


# --- Des notes Obsidian au carnet -------------------------------------------

def depuis_notes(personnes, centres, coffre, base=None, arbre_id=None):
    """Carnet contenant les enquêtes des notes, avec les identités de `base` quand elles sont sûres."""
    if not coffre or not pathlib.Path(coffre).expanduser().is_dir():
        raise Refus("nb_no_vault")
    carnet = vide()
    ancien = None
    if base:
        carnet["notebook_id"] = base["notebook_id"]
        if base["trees"] and arbre_id not in ("nouveau", "new"):
            ancien = choisir_arbre(base, personnes, arbre_id)
    arbre = {"id": ancien["id"] if ancien else neuf(), "people": [], "centres": []}
    carnet["trees"].append(arbre)
    connus, douteux = {}, {}
    if ancien:
        for k, (sur, l) in correspondances(ancien, personnes).items():
            if sur:
                connus[l[0]] = k
            else:
                douteux.update({i: k for i in l})
    identites, uniques = {}, identifiants_uniques(personnes)

    def personne(i):
        if i not in identites:
            # Créer une seconde identité ici dupliquerait les enquêtes : la correspondance se confirme d'abord.
            if i not in connus and i in douteux:
                raise Refus("nb_confirm_first", id=douteux[i], xref=i)
            identites[i] = connus.get(i) or neuf()
            arbre["people"].append(fiche_personne(personnes, i, identites[i], uniques))
        return identites[i]

    anciennes = {(e["centre"], e["person"], e["path"]): e["id"] for e in (base or {}).get("investigations", [])
                 if e["tree"] == arbre["id"]}
    ignorees = []
    for i in centres:
        cid = personne(i)
        arbre["centres"].append(cid)
        motifs = {}
        statuts, fiches = disque.notes(coffre, disque.sous_dossier(personnes, i, centres[0]), creer=False, motifs=motifs)
        cases = disque.positions(personnes, i)
        for sosa in sorted({*statuts, *fiches}):
            if not statuts.get(sosa) and not fiches.get(sosa) and not motifs.get(sosa):
                continue
            if sosa not in cases:
                ignorees.append((personnes[i]["nom"], sosa))
                continue
            pid, chemin = personne(cases[sosa]), bin(sosa)[3:]
            carnet["investigations"].append({
                "id": anciennes.get((cid, pid, chemin)) or neuf(), "tree": arbre["id"], "centre": cid, "person": pid,
                "path": chemin, "statuses": [s for s in STATUTS if s in statuts.get(sosa, ())],
                "reasons": motifs.get(sosa, []), "fields": {k: v for k, v in fiches.get(sosa, {}).items()}})
    return valider(horodate(carnet, 1)), ignorees


# --- Import avec aperçu ------------------------------------------------------

def fusion(cible, source, conflits=None, reperes_frais=False):
    """(carnet fusionné, rapport). `conflits` : None (signaler), "garder" la cible ou "remplacer" par la source.

    `reperes_frais` : la source vient du GEDCOM présent, ses repères de personnes remplacent les anciens."""
    r = copy.deepcopy(cible)
    rapport = {"added": [], "duplicates": 0, "conflicts": [], "people": [], "trees": []}
    arbres = {a["id"]: a for a in r["trees"]}
    for a in source["trees"]:
        if a["id"] not in arbres:
            arbres[a["id"]] = copy.deepcopy(a)
            r["trees"].append(arbres[a["id"]])
            rapport["trees"].append(a["id"])
            continue
        la = arbres[a["id"]]
        gens = {p["id"]: k for k, p in enumerate(la["people"])}
        for p in a["people"]:
            if p["id"] not in gens:
                la["people"].append(copy.deepcopy(p))
            elif la["people"][gens[p["id"]]] != p:
                if not reperes_frais:
                    rapport["people"].append(p["id"])
                if reperes_frais or conflits == "remplacer":
                    la["people"][gens[p["id"]]] = copy.deepcopy(p)
        la["centres"] += [i for i in a["centres"] if i not in la["centres"]]
    place = lambda e: (e["tree"], e["centre"], e["person"], e["path"])
    par_id = {e["id"]: k for k, e in enumerate(r["investigations"])}
    par_place = {place(e): k for k, e in enumerate(r["investigations"])}
    for e in source["investigations"]:
        k = par_id.get(e["id"], par_place.get(place(e)))
        if k is None:
            rapport["added"].append(e)
            r["investigations"].append(copy.deepcopy(e))
            continue
        ici = r["investigations"][k]
        if {**ici, "id": ""} == {**e, "id": ""}:
            rapport["duplicates"] += 1
            continue
        rapport["conflicts"].append((ici, e))
        if conflits == "remplacer":
            autre = par_place.get(place(e))
            if autre is not None and autre != k:
                raise Refus("nb_invalid", where="investigations " + e["id"])
            r["investigations"][k] = {**copy.deepcopy(e), "id": ici["id"]}
    return valider(r), rapport


# --- Ligne de commande -------------------------------------------------------

def dire(cle, **valeurs):
    print(disque.tr(cle, **valeurs))


def nom_de(carnet, e, role="person"):
    for a in carnet["trees"]:
        if a["id"] == e["tree"]:
            return next(p["clues"]["name"] for p in a["people"] if p["id"] == e[role]) or "?"


def ligne(carnet, e):
    return disque.tr("nb_line", person=nom_de(carnet, e), centre=nom_de(carnet, e, "centre"), id=e["id"])


class Poste:
    """reglages.json et le GEDCOM du dossier, quand ils existent."""

    def __init__(self):
        f = disque.ICI / "reglages.json"
        try:
            self.r = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        except ValueError:
            raise Refus("invalid_settings") from None
        # Mêmes refus que disque.py, plus les réglages propres au carnet. Seuls null et l'absence valent « vide ».
        if (not isinstance(self.r, dict) or not disque.valeurs_recevables(self.r)
                or not all(self.r.get(k) is None or isinstance(self.r[k], str) for k in ("carnet", "arbre"))):
            raise Refus("invalid_settings")

    def personnes(self):
        return disque.personnes_actives(self.r)

    def centres(self, personnes):
        if self.r.get("centre") not in personnes:
            raise Refus("center_missing")
        return [i for i in dict.fromkeys([self.r["centre"], *(self.r.get("centres_recherche") or [])]) if i in personnes]

    def carnet(self, option=None):
        if option:
            return pathlib.Path(option).expanduser()
        if self.r.get("carnet"):
            return disque.ICI / pathlib.Path(self.r["carnet"]).expanduser()
        raise Refus("nb_no_notebook")

    def enregistrer(self):
        (disque.ICI / "reglages.json").write_text(json.dumps(self.r, ensure_ascii=False, indent=2), encoding="utf-8")


def rapport_rattachement(carnet, personnes, demande):
    try:
        arbre = choisir_arbre(carnet, personnes, demande)
    except Refus as e:
        dire(e.cle, **e.valeurs)
        return
    placees, attente = rattacher(carnet, arbre, personnes)
    dire("nb_attached", count=len(placees), tree=arbre["id"])
    sur = correspondances(arbre, personnes)
    for p in arbre["people"]:
        certain, candidats = sur[p["id"]]
        if not certain:
            noms = ", ".join(f"{i} {personnes[i]['nom']} {personnes[i].get('nDATE', '')}".strip() for i in candidats)
            dire("nb_to_confirm", person=p["clues"]["name"] or "?", id=p["id"], candidates=noms or "-")
    for e, raison in attente:
        if raison == "person":
            dire("nb_pending_person", line=ligne(carnet, e))
        else:
            racine, cible = sur[e["centre"]][1][0], sur[e["person"]][1][0]
            voies = [bin(s)[3:] for s, i in disque.positions(personnes, racine).items() if i == cible]
            dire("nb_pending_path", line=ligne(carnet, e), paths=", ".join(f"{e['id']}={v}" for v in voies) or "-")


def cmd_exporter(a, poste):
    sortie = pathlib.Path(a.fichier).expanduser()
    if a.dans or poste.r.get("carnet"):
        brut = octets(poste.carnet(a.dans))
        carnet = decoder(brut, poste.carnet(a.dans))
    else:
        personnes = poste.personnes()
        carnet, ignorees = depuis_notes(personnes, poste.centres(personnes), poste.r.get("coffre_obsidian"))
        for centre, sosa in ignorees:
            dire("nb_note_ignored", centre=centre, sosa=sosa)
        brut = encoder(carnet)
    if sortie.suffix.lower() == ".md":
        brut = vers_markdown(carnet).encode("utf-8")
    creer_fichier(sortie, brut)
    dire("nb_exported", count=len(carnet["investigations"]), revision=carnet["revision"], file=sortie)
    dire("nb_private")


def cmd_verifier(a, poste):
    carnet = lire(pathlib.Path(a.fichier).expanduser())
    dire("nb_valid", id=carnet["notebook_id"], revision=carnet["revision"], count=len(carnet["investigations"]))
    if any(disque.ICI.glob("*.[gG][eE][dD]")):
        rapport_rattachement(carnet, poste.personnes(), a.arbre or poste.r.get("arbre"))


def cmd_importer(a, poste):
    chemin = poste.carnet(a.dans)
    avant = octets(chemin) if chemin.exists() else None
    cible = decoder(avant, chemin) if avant is not None else None
    brut_source = None
    if a.notes == bool(a.source):
        raise Refus("nb_one_source")
    if a.notes:
        personnes = poste.personnes()
        source, ignorees = depuis_notes(personnes, poste.centres(personnes), poste.r.get("coffre_obsidian"),
                                        cible, a.arbre or poste.r.get("arbre"))
        for centre, sosa in ignorees:
            dire("nb_note_ignored", centre=centre, sosa=sosa)
    else:
        brut_source = octets(a.source)
        if pathlib.Path(a.source).suffix.lower() == ".md":
            # Les fiches ne portent pas les identités : elles complètent un carnet existant.
            if cible is None:
                raise Refus("nb_no_notebook")
            try:
                source = depuis_markdown(brut_source.decode("utf-8"), cible)
            except UnicodeError:
                raise Refus("nb_unreadable", file=a.source) from None
            brut_source = None
        else:
            source = decoder(brut_source, a.source)
    if cible is None:
        dire("nb_new_target", count=len(source["investigations"]), revision=source["revision"], file=chemin)
        if not a.appliquer:
            return dire("nb_preview_only")
        # Restauration dans un fichier neuf : copie exacte, sans rien réinterpréter.
        creer_fichier(chemin, brut_source or encoder(source))
        return dire("nb_written", file=chemin, revision=source["revision"])
    resultat, rapport = fusion(cible, source, a.conflits, a.notes)
    dire("nb_target", file=chemin, id=cible["notebook_id"], revision=cible["revision"])
    dire("nb_source", id=source["notebook_id"], revision=source["revision"])
    if source["notebook_id"] == cible["notebook_id"] and not a.notes and source["revision"] < cible["revision"]:
        dire("nb_older")
    dire("nb_summary", added=len(rapport["added"]), duplicates=rapport["duplicates"], conflicts=len(rapport["conflicts"]))
    for t in rapport["trees"]:
        dire("nb_new_tree", tree=t)
    for e in rapport["added"]:
        dire("nb_addition", line=ligne(resultat, e))
    for ici, autre in rapport["conflicts"]:
        dire("nb_conflict", line=ligne(cible, ici))
        for cle in ("statuses", "reasons", *CHAMPS):
            x, y = (v.get(cle) if cle in v else v["fields"].get(cle) for v in (ici, autre))
            if x != y:
                dire("nb_difference", field=cle, target=json.dumps(x, ensure_ascii=False), source=json.dumps(y, ensure_ascii=False))
    for pid in rapport["people"]:
        dire("nb_person_differs", id=pid)
    if any(disque.ICI.glob("*.[gG][eE][dD]")):
        rapport_rattachement(resultat, poste.personnes(), a.arbre or poste.r.get("arbre"))
    if not a.appliquer:
        return dire("nb_preview_only")
    if rapport["conflicts"] and not a.conflits:
        raise Refus("nb_resolve_conflicts")
    if resultat == cible:
        return dire("nb_nothing")
    horodate(resultat, max(cible["revision"], source["revision"]) + 1)
    copie = remplacer(chemin, avant, encoder(resultat))
    dire("nb_backup", file=copie)
    dire("nb_written", file=chemin, revision=resultat["revision"])
    dire("nb_updated")  # réservé à un import réellement appliqué sur un carnet existant


def cmd_restaurer(a, poste):
    """Revient au contenu exact d'un fichier, l'état actuel étant d'abord copié."""
    chemin = poste.carnet(a.dans)
    source = lire(a.source)
    avant = octets(chemin)
    cible = decoder(avant, chemin)
    dire("nb_target", file=chemin, id=cible["notebook_id"], revision=cible["revision"])
    dire("nb_source", id=source["notebook_id"], revision=source["revision"])
    _, rapport = fusion(source, cible)
    dire("nb_restore_loses", added=len(rapport["added"]), conflicts=len(rapport["conflicts"]))
    if not a.appliquer:
        return dire("nb_preview_only")
    # La révision continue de croître, même en revenant à un contenu plus ancien.
    horodate(source, max(cible["revision"], source["revision"]) + 1)
    copie = remplacer(chemin, avant, encoder(source))
    dire("nb_backup", file=copie)
    dire("nb_written", file=chemin, revision=source["revision"])


def cmd_rattacher(a, poste):
    chemin = poste.carnet(a.dans)
    avant = octets(chemin)
    carnet = decoder(avant, chemin)
    ancien = copy.deepcopy(carnet)
    personnes = poste.personnes()
    arbre = choisir_arbre(carnet, personnes, a.arbre or poste.r.get("arbre") or
                          (carnet["trees"][0]["id"] if len(carnet["trees"]) == 1 else None))
    uniques = identifiants_uniques(personnes)
    for demande in a.personne:
        pid, _, xref = demande.partition("=")
        fiche = next((p for p in arbre["people"] if p["id"] == pid), None)
        if fiche is None or xref not in personnes:
            raise Refus("nb_bad_link", value=demande)
        fiche.update(fiche_personne(personnes, xref, pid, uniques))
        dire("nb_linked", id=pid, name=personnes[xref]["nom"], xref=xref)
    for demande in a.chemin:
        eid, _, voie = demande.partition("=")
        e = next((e for e in carnet["investigations"] if e["id"] == eid and e["tree"] == arbre["id"]), None)
        if e is None or set(voie) - {"0", "1"}:
            raise Refus("nb_bad_link", value=demande)
        e["path"] = voie
    valider(carnet)
    rapport_rattachement(carnet, personnes, arbre["id"])
    if not a.appliquer:
        return dire("nb_preview_only")
    if carnet == ancien:
        return dire("nb_nothing")
    horodate(carnet, carnet["revision"] + 1)
    copie = remplacer(chemin, avant, encoder(carnet))
    dire("nb_backup", file=copie)
    dire("nb_written", file=chemin, revision=carnet["revision"])


def cmd_activer(a, poste):
    """Fait afficher le carnet par disque.py ; suffit sur un poste neuf avec le GEDCOM."""
    chemin = pathlib.Path(a.fichier).expanduser().resolve()
    carnet = lire(chemin)
    personnes = poste.personnes()
    arbre = choisir_arbre(carnet, personnes, a.arbre)
    sur = correspondances(arbre, personnes)
    centres = [sur[i][1][0] for i in arbre["centres"] if sur[i][0]]
    if not poste.r.get("centre"):
        if not arbre["centres"] or not sur[arbre["centres"][0]][0]:
            raise Refus("nb_center_unsure")
        # Des réglages sans centre sont complétés sans toucher aux choix déjà enregistrés.
        poste.r = {"langue": disque.LANGUE, "pays": ["fr"], "afficher_vivants": True, "coffre_obsidian": "",
                   **poste.r, "centre": centres[0]}
    poste.r["centres_recherche"] = [i for i in dict.fromkeys([*(poste.r.get("centres_recherche") or []), *centres])
                                    if i != poste.r["centre"]]
    # Vivants affichés par défaut en usage privé (issue #8) ; un choix déjà enregistré est conservé.
    if a.masquer_vivants:
        poste.r["afficher_vivants"] = False
    poste.r.update(carnet=str(chemin), arbre=arbre["id"])
    poste.enregistrer()
    rapport_rattachement(carnet, personnes, arbre["id"])
    dire("nb_activated", file=chemin)


def analyseur():
    p = argparse.ArgumentParser(prog="carnet.py", description=disque.tr("nb_usage"))
    sous = p.add_subparsers(dest="commande", required=True)

    def commande(nom, alias, fonction):
        s = sous.add_parser(nom, aliases=[alias], help=disque.tr("nb_help_" + alias))
        s.set_defaults(fonction=fonction)
        s.add_argument("--arbre", "--tree", dest="arbre")
        return s

    def dans(s):
        s.add_argument("--dans", "--into", dest="dans")
        s.add_argument("--appliquer", "--apply", dest="appliquer", action="store_true")

    s = commande("exporter", "export", cmd_exporter)
    s.add_argument("fichier")
    s.add_argument("--dans", "--from", dest="dans")
    commande("verifier", "check", cmd_verifier).add_argument("fichier")
    s = commande("importer", "import", cmd_importer)
    s.add_argument("source", nargs="?")
    s.add_argument("--notes", action="store_true")
    s.add_argument("--conflits", "--conflicts", dest="conflits", choices=["garder", "remplacer", "keep", "replace"])
    dans(s)
    s = commande("restaurer", "restore", cmd_restaurer)
    s.add_argument("source")
    dans(s)
    s = commande("rattacher", "link", cmd_rattacher)
    s.add_argument("--personne", "--person", dest="personne", action="append", default=[])
    s.add_argument("--chemin", "--path", dest="chemin", action="append", default=[])
    dans(s)
    s = commande("activer", "use", cmd_activer)
    s.add_argument("fichier")
    s.add_argument("--masquer-vivants", "--hide-living", dest="masquer_vivants", action="store_true")
    return p


def main(arguments):
    demandee = disque.langue_demandee(arguments)
    try:
        poste = Poste()
        choisie = poste.r.get("langue")
        disque.LANGUE = demandee or (choisie if isinstance(choisie, str) and choisie in disque.LANGUES else disque.REFERENCE)
        reste, saute = [], False
        for x in arguments:
            if saute or x == "--lang" or x.startswith("--lang=") or (x.startswith("--") and x[2:] in disque.LANGUES):
                saute = x == "--lang"
                continue
            reste.append(x)
        a = analyseur().parse_args(reste)
        if getattr(a, "conflits", None):
            a.conflits = {"keep": "garder", "replace": "remplacer"}.get(a.conflits, a.conflits)
        a.fonction(a, poste)
    except Refus as e:
        sys.exit(disque.tr(e.cle, **e.valeurs))
    except notes_obsidian.Refus:
        sys.exit(disque.tr("note_unreadable"))


if __name__ == "__main__":
    main(sys.argv[1:])
