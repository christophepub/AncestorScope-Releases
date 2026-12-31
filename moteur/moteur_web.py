"""Adaptateur du prototype Web : entrées et sorties seulement, tous les calculs restent dans disque.py."""
import base64, hashlib, json, pathlib, re, shutil, sys, tempfile
from uuid import UUID

import carnet

import disque
import notes_obsidian as markdown

personnes, masquees, en_vie = {}, {}, set()
date_gedcom, demo = None, False
identites = None
refs = []
contexte_suivi = None
historique = disque.charger_historique()
v3_source = None
v3_service = None
v3_racines = None
v3_lecture = False
references_medias = {}


def modules_v3():
    chemin = pathlib.Path(__file__).resolve().parent / "prototypes"
    for branche in ("v3-lecture", "v3-disque"):
        chemin_branche = str(chemin / branche)
        if chemin_branche not in sys.path:
            sys.path.insert(0, chemin_branche)
    import production
    from dossier import restaurer
    from service_local import Service
    return production, restaurer, Service


def emplacement_v3():
    return pathlib.Path(tempfile.mkdtemp(prefix="ancestorscope-web-"))


def activer_v3(centre):
    global v3_service, v3_racines
    if v3_service:
        return json.dumps({"centre": v3_service.centres[0]})
    if v3_source is None or centre not in personnes:
        return json.dumps({"erreur": "vide"})
    production, _, Service = modules_v3()
    emplacement = emplacement_v3()
    try:
        source = emplacement / "initial.ged"
        source.write_bytes(v3_source)
        carnet = production.initialiser(emplacement / "carnet", source, [centre])[0]
        nouveau = Service(carnet, emplacement, web=True)
        source.unlink()
    except Exception:
        shutil.rmtree(emplacement, ignore_errors=True)
        raise
    v3_service, v3_racines = nouveau, emplacement
    return json.dumps({"centre": centre})


def restaurer_v3(octets, lecture=False):
    global v3_service, v3_racines, v3_lecture
    production, restaurer, Service = modules_v3()
    emplacement = emplacement_v3()
    try:
        brut = bytes(octets.to_py() if hasattr(octets, "to_py") else octets)
        carnet = restaurer(emplacement / "carnet", brut, prive=True)
        _, _, ged, _ = production.ouvrir(carnet.racine)
        titres = {}
        if lecture:
            fichier_manifeste = carnet.racine / "carnet-v3.json"
            meta = json.loads(fichier_manifeste.read_bytes())
            champs = meta.get("titres_lecture", {})
            if not isinstance(champs, dict) or any(
                    cle not in carnet.modele["originaux"] or not isinstance(titre, str)
                    or not 0 < len(titre) <= 255 for cle, titre in champs.items()):
                raise ValueError("inventaire_invalide")
            titres = champs
        nouveau = Service(carnet, emplacement, web=True)
    except Exception:
        shutil.rmtree(emplacement, ignore_errors=True)
        raise
    ouvrir(ged)
    v3_service, v3_racines, v3_lecture = nouveau, emplacement, lecture
    centres = [{"id": ref, "nom": personnes[ref]["nom"]} for ref in nouveau.centres] if lecture else []
    return json.dumps({"centre": nouveau.centres[0], "centres": centres, "titres": titres})


def agir_v3(requete):
    global v3_service, personnes, masquees, en_vie, v3_source, references_medias
    if v3_service is None or not isinstance(requete, str) or len(requete) > 28_000_000:
        return json.dumps({"code": "operation_refusee"})
    try:
        demande = json.loads(requete)
        if v3_lecture and demande != {"action": "lecture"} and demande.get("action") not in ("galerie", "piece"):
            return json.dumps({"code": "operation_refusee"})
        ret = v3_service.agir(demande)
        if v3_service.suivant:
            v3_service = v3_service.suivant
            personnes = v3_service.personnes
            v3_source = v3_service.ged
            references_medias = {}
            masquees, en_vie = disque.exposes(personnes, False)
            ret["centre"] = v3_service.centres[0]
        return json.dumps(ret, ensure_ascii=False)
    except Exception as e:
        code = str(e)
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", code):
            code = "operation_refusee"
        return json.dumps({"code": code})



def langues_disponibles():
    """Codes des ressources livrées avec le moteur, indépendamment des catalogues."""
    return json.dumps(list(disque.LANGUES))


def ouvrir(octets, modification=None, fictif=False):
    """Lit un GEDCOM depuis la mémoire. Le nom du fichier choisi n'est jamais transmis ici."""
    global personnes, masquees, en_vie, date_gedcom, demo, identites, refs, contexte_suivi
    global v3_source, v3_service, v3_racines, v3_lecture, references_medias
    references_medias = {}
    v3_source, v3_service, v3_lecture = None, None, False
    if v3_racines is not None:
        shutil.rmtree(v3_racines, ignore_errors=True)
        v3_racines = None
    identites, refs, contexte_suivi = None, [], None
    personnes, masquees, en_vie = {}, {}, set()
    date_gedcom, demo = disque.horodatage_gedcom(modification), bool(fictif)
    f = pathlib.Path("/tmp/arbre.ged")
    f.parent.mkdir(exist_ok=True)
    brut = bytes(octets.to_py() if hasattr(octets, "to_py") else octets)
    f.write_bytes(brut)
    try:
        personnes = disque.lire_gedcom(f)
    except disque.Illisible as e:
        return json.dumps({"erreur": "encodage" if e.ligne else "utf16", "ligne": e.ligne})
    finally:
        f.unlink()
    # Masqués : les vivants et les fiches restreintes, comme sur le disque.
    masquees, en_vie = disque.exposes(personnes, False)
    v3_source = brut if personnes else None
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


def construire_disque(centre, langue, montrer, suivi=False, v3=False):
    global refs, contexte_suivi
    contexte_suivi = None
    refs = list(personnes) if montrer else []
    disque.LANGUE = langue
    # Périmètre du prototype : le disque seul. Ni carnet, ni sources, ni constats de cohérence.
    # Démonstration : deux branches arrêtées marquées « recherche prioritaire », pour montrer le filtre.
    exemple = None
    if demo:
        arretees = sorted(s for s, p in disque.positions(personnes, centre).items() if s >= 64 and not personnes[p]["parents"])
        exemple = {centre: ({s: {"priority"} for s in arretees[2:4]}, {})}
    page, ancetres = disque.construire(personnes, [centre], montrer, "", langue, ["fr"], historique, suivi=exemple,
                                         demo=demo, carnet_page=False, date_gedcom=date_gedcom)
    resultat = {"page": page, "ancetres": ancetres}
    if v3 and montrer and v3_service and centre in v3_service.centres:
        from construire import greffer
        lecture = {"base": v3_service.lier()} if v3_lecture else None
        resultat["pageV3"] = greffer(personnes, [centre], montrer, v3_service.configuration,
                                      {**v3_service.local, "lectureSeule": v3_lecture},
                                      portable=lecture, langue=langue, page=page).decode("utf-8")
    elif v3_source is not None:
        if montrer not in references_medias:
            scan = v3_source.replace(b"\0", b"") if v3_source.startswith((b"\xff\xfe", b"\xfe\xff")) else v3_source
            references_medias[montrer] = {}
            if re.search(rb"(?:^|[\r\n])[ \t]*\d+[ \t]+OBJE(?:[ \t]|[\r\n])", scan):
                modules_v3()
                from medias import references_par_fiche
                # Identifiants propres à cette lecture, sans écriture dans le carnet.
                identifiants = {x: str(UUID(int=i)) for i, x in enumerate(personnes, 1)}
                references_medias[montrer] = references_par_fiche(
                    v3_source, personnes, identifiants, montrer=montrer)
        if references_medias[montrer]:
            from construire import greffer_references
            resultat["page"] = greffer_references(page, references_medias[montrer])
    # Le cadre ne peut demander que les références associées au disque courant.
    if montrer and "pageV3" in resultat:
        resultat["medias"] = v3_service.configuration.get("referencesMedias", {})
        if v3_lecture:
            resultat["mediasLecture"] = {"gedcom": v3_service.empreinte,
                                        "identites": v3_service.configuration["identites"]}
    else:
        resultat["medias"] = references_medias.get(montrer, {})
    if suivi and montrer and not (v3 and "pageV3" in resultat):
        rang = {ref: i for i, ref in enumerate(refs)}
        positions = disque.positions(personnes, centre)
        cles = {str(rang[ref]): cle for ref in set(positions.values()) if (cle := cle_note(rang[ref]))}
        cle_centre = cle_note(rang[centre])
        if cle_centre:
            contexte_suivi = {"arbre": identites["digest"], "centre": cle_centre, "index": rang[centre],
                              "nom": personnes[centre]["nom"],
                              "noms": {cles[str(rang[ref])]: personnes[ref]["nom"] for ref in set(positions.values())
                                       if str(rang[ref]) in cles},
                              "positions": {str(s): cles[str(rang[ref])] for s, ref in positions.items()
                                            if str(rang[ref]) in cles}, "personnes": cles}
            resultat["suivi"] = contexte_suivi
    return json.dumps(resultat, ensure_ascii=False)


def cle_note(index):
    """Clé personnelle stable si le GEDCOM fournit un identifiant unique.

    Sans identifiant persistant, on exige des repères exacts et uniques, ou
    le même export. La position Sosa ne participe jamais au rattachement.
    """
    global identites
    if type(index) is not int or not 0 <= index < len(refs):
        return None
    ref = refs[index]
    if personnes[ref].get("reserve") or personnes[ref].get("tus"):
        return None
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
    return hashlib.sha256(json.dumps(champs).encode("utf-8")).hexdigest()


def identite_note(index):
    return json.dumps(None if demo else cle_note(index))


MARQUE_SUIVI = re.compile(rb"^<!-- ancestorscope-suivi-v2 ([A-Za-z0-9_=-]+) -->\r?$", re.M)
LIMITE_MARKDOWN = 2_000_000


def valider_suivi(donnees):
    try:
        propres = markdown.valider(json.loads(donnees), {})
    except (ValueError, AttributeError, markdown.Refus):
        return json.dumps({"erreur": "champs"})
    return json.dumps({"champs": {k: v for k, v in propres.items() if v}}, ensure_ascii=False)


def exporter_suivi(donnees, langue):
    if not contexte_suivi:
        return json.dumps({"erreur": "contexte"})
    contenu = json.loads(donnees)
    fiches = contenu["fiches"]
    originaux = contenu.get("originaux")
    modeles = disque.LANGUES[langue]["notes"]
    cartes = (originaux["fiches"] if originaux else modeles["cards_template"]).encode()
    statuts = (originaux["statuts"] if originaux else modeles["status_template"]).encode()
    reperes = {}
    connus = set(contexte_suivi["positions"].values())
    try:
        # Conserver la prose, les titres et les autres lignes des copies importées.
        # Les Sosa importés non édités gardent leurs octets tels quels.
        importes = originaux["positions"] if originaux else {}
        for numero, cle in contexte_suivi["positions"].items():
            f = fiches.get(cle)
            ancienne_position = numero in importes
            if not f and not ancienne_position:
                continue
            f = f or {}
            sosa = int(numero)
            propres = markdown.valider(f.get("champs", {}), {})
            codes = f.get("statuts", [])
            if ancienne_position:
                ancien = markdown.lire(statuts, cartes, sosa, disque.LANGUES)
                changements = {k: propres.get(k, "") for k in set(ancien["champs"]) | set(propres)}
                cartes = markdown.modifier_fiche(cartes, sosa, changements, disque.LANGUES, langue)
                statuts = markdown.modifier_statuts(statuts, sosa, codes, disque.LANGUES, langue)
            elif cle not in importes.values():
                cartes = markdown.modifier_fiche(cartes, sosa, propres, disque.LANGUES, langue)
                nouvelles = []
                for code in markdown.STATUTS:
                    if code in codes:
                        libelle = modeles["statuses"][code][0]
                        motif = f.get("motifs", {}).get(code, "")
                        if "|" in motif or len(motif.splitlines()) > 1:
                            raise markdown.Refus("motif")
                        nouvelles.append(f"| {numero} | {libelle} | {motif} |")
                if nouvelles:
                    lignes = markdown.decouper(statuts)
                    reconnues = [k for k, _, code, _ in markdown.lignes_statuts(lignes, markdown.alias(disque.LANGUES, "statuses")) if code]
                    markdown.inserer(lignes, markdown.position_tableau(lignes, reconnues), nouvelles)
                    statuts = markdown.assembler(lignes)
            else:
                continue
            if f:
                reperes[numero] = cle
        if set(fiches) - connus:
            return json.dumps({"erreur": "correspondance"})
        meta = {k: contexte_suivi[k] for k in ("arbre", "centre")} | {"positions": reperes, "revision": contenu.get("revision")}
        marque = b"\n<!-- ancestorscope-suivi-v2 " + base64.urlsafe_b64encode(json.dumps(meta).encode()) + b" -->\n"
        if max(len(cartes), len(statuts)) + len(marque) > LIMITE_MARKDOWN:
            raise markdown.Refus("taille")
        return json.dumps([{"nom": modeles["cards_file"], "texte": (cartes + marque).decode()},
                           {"nom": modeles["status_file"], "texte": (statuts + marque).decode()}], ensure_ascii=False)
    except markdown.Refus:
        return json.dumps({"erreur": "champs"})


def importer_suivi(octets_statuts, octets_fiches):
    """Lit des copies. Avec repères AncestorScope, rattache seulement les identités reconnues."""
    if not contexte_suivi:
        return json.dumps({"erreur": "contexte"})
    fichiers = [bytes(x.to_py() if hasattr(x, "to_py") else x) for x in (octets_statuts, octets_fiches)]
    if any(len(x) > LIMITE_MARKDOWN for x in fichiers):
        return json.dumps({"erreur": "taille"})
    try:
        mentions = [MARQUE_SUIVI.findall(x) for x in fichiers]
        if any(mentions) and (len(mentions[0]) != 1 or mentions[0] != mentions[1]):
            raise markdown.Refus("contexte")
        meta = json.loads(base64.urlsafe_b64decode(mentions[0][0])) if mentions[0] else None
        if any(mentions) and (not isinstance(meta, dict) or meta["centre"] != contexte_suivi["centre"]):
            raise markdown.Refus("contexte")
        lignes_statuts, lignes_fiches = map(markdown.decouper, fichiers)
        tous_statuts = list(markdown.lignes_statuts(lignes_statuts, markdown.alias(disque.LANGUES, "statuses")))
        if any(code is None for _, _, code, _ in tous_statuts):
            raise markdown.Refus("statut")
        fiches_md = markdown.analyser_fiches(lignes_fiches, markdown.alias(disque.LANGUES, "fields"))
        if any(len(f["titres"]) != 1 for f in fiches_md.values()):
            raise markdown.Refus("ambigu")
        numerotes = {s for _, s, _, _ in tous_statuts} | {s for s, f in fiches_md.items() if f["champs"]}
        resultat, liens = {}, {}
        positions = contexte_suivi["positions"]
        presentes = set(positions.values())
        statuts_par_sosa = {}
        for k, s, code, _ in tous_statuts:
            motifs = statuts_par_sosa.setdefault(s, {})
            if code in motifs:
                raise markdown.Refus("ambigu")
            if motif := markdown.motif_de(lignes_statuts[k]):
                motifs[code] = motif
            else:
                motifs[code] = ""
        for s in sorted(numerotes):
            cle = meta["positions"].get(str(s)) if meta else positions.get(str(s))
            if meta and not cle and meta["arbre"] == contexte_suivi["arbre"]:
                cle = positions.get(str(s))
            if cle not in presentes:
                raise markdown.Refus("correspondance")
            champs = {}
            for code, indices in fiches_md.get(s, {}).get("champs", {}).items():
                if len(indices) != 1 or markdown.continuee(lignes_fiches, indices[0]):
                    raise markdown.Refus("ambigu")
                champs[code] = markdown.valeur_de(lignes_fiches[indices[0]])
            statuts = statuts_par_sosa.get(s, {})
            suivi = {"champs": champs, "statuts": [c for c in markdown.STATUTS if c in statuts],
                     "motifs": {code: motif for code, motif in statuts.items() if motif}}
            if cle in resultat and resultat[cle] != suivi:
                raise markdown.Refus("ambigu")
            resultat[cle] = suivi
            liens[str(s)] = cle
        originaux = None
        if all(positions.get(s) == cle for s, cle in liens.items()):
            # Repartir des copies tant que chaque Sosa désigne la même personne.
            originaux = {"positions": liens, **{nom: MARQUE_SUIVI.sub(b"", octets).decode("utf-8")
                         for nom, octets in zip(("statuts", "fiches"), fichiers, strict=True)}}
        return json.dumps({"fiches": resultat, "originaux": originaux}, ensure_ascii=False)
    except (ValueError, KeyError, TypeError, markdown.Refus) as e:
        return json.dumps({"erreur": e.code if isinstance(e, markdown.Refus) else "structure"})
