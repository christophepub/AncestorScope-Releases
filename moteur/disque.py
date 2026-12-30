#!/usr/bin/env python3
"""Disque généalogique : GEDCOM (+ notes Obsidian facultatives) -> disque.html, sans connexion internet.

Lancer : double-cliquer sur lancer.command (Mac) ou lancer.bat (Windows).
Pour changer de réponses : supprimer le fichier reglages.json puis relancer.
Langue : --fr, --en ou --lang=CODE. Les textes sont dans i18n/, l'histoire dans catalogues/.

Run: double-click lancer.command (Mac) or lancer.bat (Windows). See GUIDE.en.md.
"""
import base64, contextlib, datetime, hashlib, html, io, json, pathlib, re, sys, unicodedata, webbrowser

from notes_obsidian import Refus, alias, analyser_fiches, decouper, lignes_statuts, motif_de, valeur_de

ICI = pathlib.Path(__file__).resolve().parent
AN = datetime.date.today().year
for flux in (sys.stdout, sys.stderr):
    if hasattr(flux, "reconfigure"):
        flux.reconfigure(errors="replace")

# Le français est la langue de référence : toute clé absente d'une autre langue y est reprise.
REFERENCE = "fr"
# Seule la version publique est reprise dans un signalement.
VERSION = "1.1-dev"
MOTIFS = ("problem", "improvement", "question")
# Adresse de réception, à fournir par Christophe. Vide : « Préparer un e-mail » reste masqué.
ADRESSE_SIGNALEMENT = ""


def charger_langues():
    # Garder les deux premiers numéros du menu lors de l'installation d'une traduction.
    fichiers = sorted((ICI / "i18n").glob("*.json"),
                      key=lambda f: (0 if f.stem == REFERENCE else 1 if f.stem == "en" else 2, f.stem))
    if not fichiers or fichiers[0].stem != REFERENCE:
        sys.exit("Fichier i18n/fr.json manquant / i18n/fr.json is missing.")
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in fichiers}


LANGUES = charger_langues()
LANGUE = REFERENCE


def tr(cle, **valeurs):
    texte = LANGUES[LANGUE]["cli"].get(cle) or LANGUES[REFERENCE]["cli"][cle]
    return texte.format(**valeurs)


def texte_signalement(motif, mode):
    """Modèle à compléter : aucune donnée lue hors version, langue et mode."""
    ui = LANGUES[LANGUE]["ui"]
    texte = "\n".join([*ui["report_body_" + motif], "", *ui["report_body_common"]])
    for cle, valeur in (("version", VERSION), ("language", LANGUES[LANGUE]["meta"]["name"]), ("mode", ui["report_mode_" + mode])):
        texte = texte.replace("{" + cle + "}", valeur)
    return texte


def langue_enregistree():
    try:
        code = json.loads((ICI / "reglages.json").read_text(encoding="utf-8")).get("langue")
    except (OSError, ValueError, AttributeError):
        return REFERENCE
    return code if isinstance(code, str) and code in LANGUES else REFERENCE


def aide_ou_signalement(arguments):
    """--help et --report : sans GEDCOM, sans réglages écrits, sans réseau. Vrai si traité."""
    global LANGUE
    motifs = [a.partition("=")[2] for a in arguments if a.partition("=")[0] in ("--report", "--signaler")]
    if not motifs and not {"--help", "-h", "--aide"} & set(arguments):
        return False
    demandee = langue_demandee(arguments)
    LANGUE = demandee if demandee in LANGUES else langue_enregistree()
    if motifs and motifs[0] in MOTIFS:
        ui = LANGUES[LANGUE]["ui"]
        # Avertissement sur la sortie d'erreur : une redirection ne garde que le texte.
        print(ui["report_warning"] + "\n" + tr("report_hint") + "\n", file=sys.stderr)
        print(texte_signalement(motifs[0], "cli"))
    else:
        print("\n".join(LANGUES[LANGUE]["cli"]["usage"]))
    return True


def charger_historique():
    """Catalogues d'événements (un fichier par pays, plus l'international) et territoires datés."""
    dossier = ICI / "catalogues"
    lire = lambda f: json.loads(f.read_text(encoding="utf-8"))
    territoires = lire(dossier / "territoires.json")
    territoires.pop("subdivisions", None)  # lu par calculer(), inutile dans la page
    catalogues = sorted((lire(f) for f in dossier.glob("*.json") if f.name != "territoires.json"), key=lambda c: (c["order"], c["id"]))
    evenements = {}
    for c in catalogues:
        for e in c["events"]:
            if e["id"] in evenements:
                raise ValueError("Événement défini deux fois / duplicate event id: " + e["id"])
            evenements[e["id"]] = e
    listes = []
    for c in catalogues:
        ids = [e["id"] for e in c["events"]] + c.get("include", [])
        inconnus = [i for i in ids if i not in evenements]
        if inconnus:
            raise ValueError("Événement inconnu / unknown event id: " + ", ".join(inconnus))
        listes.append({"id": c["id"], "labels": c["labels"], "events": ids})
    return {"catalogs": listes, "events": evenements, **territoires}


# Filiations (docs/FILIATIONS.md) : seules les filiations biologique et adoptive se naviguent. Toute autre
# mention (accueil, beau-parent, hypothèse...) reste dans le fichier sans jamais devenir l'une des deux.
NATURES_LIEN = {"": "", "unknown": "", "birth": "birth", "natural": "birth", "biological": "birth",
                "adopted": "adopted", "adoptive": "adopted"}
CERTITUDES = ("proven", "challenged", "disproven")
ROLES_LIEN = {"1": "HUSB", "2": "WIFE"}


def mentions(personne, famille):
    return personne.setdefault("mentions", {}).setdefault(famille, {})


# --- Lecture des octets ------------------------------------------------------

SUITE_CONC = re.compile(rb"[ \t]*\d+[ \t]+CONC ?")
# Une valeur continuée : le texte qui suit « CONC » et son unique espace se colle à la ligne précédente.
SUITE_TEXTE = re.compile(r"^[ \t]*\d+[ \t]+CONC(?: (.*))?$")


class Illisible(ValueError):
    """Fichier dont le codage ne peut pas être établi. `ligne` : première ligne en cause d'un fichier UTF-8 ;
    None : fichier UTF-16 mal formé."""

    def __init__(self, ligne=None):
        super().__init__(ligne)
        self.ligne = ligne


def manque(corps):
    """Nombre d'octets qui manquent au dernier caractère UTF-8 de `corps`."""
    for k in range(1, min(3, len(corps)) + 1):
        o = corps[-k]
        if o & 0xC0 != 0x80:
            n = 2 if 0xC2 <= o <= 0xDF else 3 if 0xE0 <= o <= 0xEF else 4 if 0xF0 <= o <= 0xF4 else 0
            return max(n - k, 0)
    return 0


def recoller_conc(lignes):
    """Rend leur caractère entier aux lignes qu'un logiciel a coupées au milieu avant un CONC.

    Seuls les octets de ce caractère changent de ligne ; le GEDCOM sur le disque n'est pas modifié."""
    lignes = list(lignes)
    for i in range(len(lignes)):
        corps = lignes[i].rstrip(b"\r\n")
        reste, fin, j = manque(corps), lignes[i][len(corps):], i + 1
        while reste and j < len(lignes):
            suite = lignes[j].rstrip(b"\r\n")
            m = SUITE_CONC.match(suite)
            if not m:
                break
            valeur, pris = suite[m.end():], 0
            while pris < min(reste, len(valeur)) and valeur[pris] & 0xC0 == 0x80:
                pris += 1
            corps, reste = corps + valeur[:pris], reste - pris
            lignes[j] = suite[:m.end()] + valeur[pris:] + lignes[j][len(suite):]
            if valeur[pris:]:
                break
            j += 1
        lignes[i] = corps + fin
    return lignes


def valeurs_entieres(texte):
    """Lignes du GEDCOM, chaque suite CONC recollée à la valeur qu'elle continue."""
    lignes = []
    for ligne in texte.splitlines():
        suite = SUITE_TEXTE.match(ligne)
        if suite and lignes:
            lignes[-1] += suite[1] or ""
        else:
            lignes.append(ligne)
    return lignes


def lire_texte(brut):
    """Texte d'un GEDCOM. Un fichier qui a un BOM ou se déclare en UTF-8 n'est jamais relu dans un autre codage.

    Le repli Windows-1252 (Latin-1 pour les cinq octets qu'il ne définit pas) ne vaut que sans BOM : pour un
    autre codage déclaré (ANSI...), ou sans déclaration quand aucun caractère n'est en UTF-8."""
    if brut[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return brut.decode("utf-16")
        except UnicodeError:
            raise Illisible() from None
    bom = brut.startswith(b"\xef\xbb\xbf")
    corps = brut[3:] if bom else brut
    lignes = recoller_conc(corps.splitlines(keepends=True))
    try:
        return b"".join(lignes).decode("utf-8")
    except UnicodeError:
        pass
    declare = re.search(rb"(?:^|[\r\n])[ \t]*1 CHAR[ \t]+([\w-]+)", corps)
    if (bom or declare and declare[1].upper() in (b"UTF-8", b"UTF8", b"UNICODE")
            or not declare and not corps.decode("utf-8", "ignore").isascii()):
        for n, ligne in enumerate(lignes, 1):
            try:
                ligne.decode("utf-8")
            except UnicodeError:
                raise Illisible(n) from None
    try:
        return corps.decode("cp1252")
    except UnicodeError:
        return corps.decode("latin-1")


def analyser(chemin):
    """(personnes, familles) telles qu'écrites, chaque personne avec ses mentions de filiation par famille."""
    texte = lire_texte(chemin.read_bytes())
    personnes, familles, cur, ev = {}, {}, None, None
    detail = ""
    atteste = filiation = role_lien = None
    # Niveaux des lieux déclarés par le fichier (HEAD.PLAC.FORM) ou par le lieu lui-même (PLAC.FORM).
    entete, forme_entete, lieu_de = False, "", None
    for ligne in valeurs_entieres(texte):
        m = re.match(r"^\s*(\d+) (@[^@]+@ )?(\w+) ?(.*)$", ligne)
        if not m:
            continue
        niv, xid, tag, val = int(m[1]), (m[2] or "").strip(), m[3], m[4].strip()
        if niv < 3:
            atteste = role_lien = None
        if niv == 2:
            detail = tag
        if tag == "RESN" and cur is not None and niv >= 1 \
                and {m.strip().lower() for m in val.split(",")} & {"privacy", "confidential"}:
            # Fiche ou nom restreint : la personne entière. Filiation, adoption, naissance ou décès : ce fait seulement.
            if niv == 1 or ev == "NAME":
                cur["reserve"] = True
            elif niv == 2 and ev in ("FAMC", "ADOP"):
                cur["filiation_reservee"] = True
            elif ev in ("BIRT", "DEAT") and (niv == 2 or niv == 3 and detail in ("DATE", "PLAC")):
                cur.setdefault("tus", []).append(ev)
        if niv <= 2:
            lieu_de = None
        if niv == 0:
            cur, ev = None, None
            entete = tag == "HEAD"
            if tag == "INDI":
                cur = personnes[xid] = {"nom": "", "sexe": "", "famc": []}
            elif tag == "FAM":
                cur = familles[xid] = {"pere": None, "mere": None, "mariage": ""}
        elif entete:
            if niv == 1:
                ev = tag
            elif niv == 2 and ev == "PLAC" and tag == "FORM":
                forme_entete = val
        elif cur is None:
            continue
        elif niv == 3 and tag == "FORM" and lieu_de:
            cur.setdefault(lieu_de, val)
        elif niv == 1:
            ev, filiation = tag, val
            if tag == "NAME" and not cur.get("nom"):
                cur["nom"] = " ".join(val.replace("/", " ").split())
            elif tag == "SEX":
                cur["sexe"] = val[:1].upper()
            elif tag == "FAMC":
                cur["famc"].append(val)
            elif tag == "HUSB":
                cur["pere"] = val
            elif tag == "WIFE":
                cur["mere"] = val
            elif tag == "CHIL":
                filiation = val
            elif tag in ("DEAT", "BURI"):
                cur["mort"] = True
            elif tag in ("_UID", "UID", "_FSFTID", "_FID") and val:
                # Identifiants persistants, pour retrouver la personne après un réexport (carnet.py).
                cur.setdefault("uids", []).append(tag.lstrip("_") + ":" + val)
        elif niv == 2 and ev == "FAMC" and tag in ("PEDI", "STAT"):
            mentions(cur, filiation)[tag] = val
        elif niv == 2 and ev == "FAMC" and tag == "_ANCS_LINK" and val in ("HUSB", "WIFE"):
            role_lien = mentions(cur, filiation).setdefault(val, {})
        elif niv == 3 and ev == "FAMC" and role_lien is not None and tag in ("_ANCS_PEDI", "_ANCS_STAT"):
            role_lien[tag[6:]] = val
        elif niv == 2 and ev == "ADOP" and tag == "FAMC":
            atteste, filiation = None, val
        elif niv == 3 and ev == "ADOP" and tag == "ADOP":
            mentions(cur, filiation)["ADOP"] = val.upper() or "BOTH"
        elif niv == 2 and ev == "CHIL" and tag in ("_FREL", "_MREL"):
            cur.setdefault("rel", {}).setdefault(filiation, {})["HUSB" if tag == "_FREL" else "WIFE"] = val
        elif niv == 2 and ev == "FAMC" and tag == "_ANCS_UNKNOWN" and val in ("HUSB", "WIFE"):
            # Extension AncestorScope (docs/ARBRE.md) : parent inconnu d'après un acte, sur cette filiation.
            atteste = "1" if val == "HUSB" else "2"
            cur.setdefault("attest_fam", {}).setdefault(filiation, {}).setdefault(atteste, [])
        elif niv == 3 and ev == "FAMC" and tag == "_ANCS_SOURCE" and atteste and val:
            cur["attest_fam"][filiation][atteste].append(val)
        elif niv == 2 and ev in ("BIRT", "DEAT", "MARR") and tag in ("DATE", "PLAC"):
            cur.setdefault({"BIRT": "n", "DEAT": "d", "MARR": "mariage"}[ev] + ("" if ev == "MARR" else tag), val)
            if tag == "PLAC" and ev != "MARR":
                lieu_de = ("n" if ev == "BIRT" else "d") + "FORM"
    for p in personnes.values():
        for prefixe in "nd":
            if forme_entete and p.get(prefixe + "PLAC"):
                p.setdefault(prefixe + "FORM", forme_entete)
    return personnes, familles


def lien(personne, familles, enfant, fam, role):
    """(nature, certitude) du lien de cet enfant avec le parent `role` ("1" père, "2" mère) de cette famille.

    Nature : "birth", "adopted", "" (non précisée) ou "other" (ni l'une ni l'autre). Jamais déduite de l'ordre."""
    nom = ROLES_LIEN[role]
    m = personne.get("mentions", {}).get(fam, {})
    propre = m.get(nom, {})
    if "PEDI" in propre:
        nature = propre["PEDI"]
    elif m.get("ADOP") in (nom, "BOTH"):
        nature = "adopted"
    else:
        relation = familles.get(fam, {}).get("rel", {}).get(enfant, {}).get(nom, "")
        nature = relation if NATURES_LIEN.get(relation.lower(), "other") else m.get("PEDI", "")
    certitude = propre.get("STAT", m.get("STAT", "")).lower()
    return NATURES_LIEN.get(nature.lower(), "other"), certitude if certitude in CERTITUDES else ""


def vues(enfant, p, personnes, familles):
    """(filiation biologique, filiation adoptive), chacune {parents, famille, att, liens} ou None.

    La biologique retient la famille documentée comme telle, sinon une famille non précisée ; la position d'un
    FAMC ne départage que des familles que rien d'autre ne distingue."""
    attestees = p.get("attest_fam", {})
    lus = {}
    for f in dict.fromkeys(p["famc"]):
        fam = familles.get(f, {})
        lus[f] = {r: {"parent": q if q in personnes else None, "att": attestees.get(f, {}).get(r)}
                  for r, q in (("1", fam.get("pere")), ("2", fam.get("mere")))}
        for r, e in lus[f].items():
            e["nature"], e["certitude"] = lien(p, familles, enfant, f, r)

    def vue(f, roles, complements=()):
        resultat = {"parents": [], "famille": f, "att": {}, "liens": {}}
        for r in ("1", "2"):
            e, source = lus[f][r], f
            if r not in roles or (not e["parent"] and e["att"] is None):
                # Un rôle manquant se complète depuis une autre famille, seulement s'il y est documenté biologique.
                source = next((g for g in complements if lus[g][r]["nature"] == "birth" and lus[g][r]["parent"]), None)
                if source:
                    e = lus[source][r]
                elif r not in roles:
                    continue
                else:
                    source = f
            if e["parent"]:
                resultat["parents"].append(e["parent"])
            if e["att"] is not None:
                resultat["att"][r] = e["att"]
            if e["parent"] or e["att"] is not None:
                resultat["liens"][r] = {"nature": e["nature"], "certitude": e["certitude"], "famille": source}
        return resultat

    def rang(f):
        notes = [4 if e["nature"] == "birth" and (e["parent"] or e["att"] is not None) else 3 if e["nature"] == "birth"
                 else -1 if e["nature"] else 2 if e["parent"] else 1 if e["att"] is not None else 0 for e in lus[f].values()]
        return max(notes)

    biologiques = [f for f in lus if rang(f) >= 0]
    biologique = None
    if biologiques:
        f = max(biologiques, key=rang)  # à rang égal, la première
        roles = [r for r in ("1", "2") if lus[f][r]["nature"] in ("", "birth")]
        biologique = vue(f, roles, [g for g in biologiques if g != f])
        biologique["rang"] = rang(f)
    adoptives = [f for f in lus if any(e["nature"] == "adopted" for e in lus[f].values())]
    adoptive = None
    if adoptives:
        f = max(adoptives, key=lambda f: (any(e["parent"] for e in lus[f].values()), any(e["att"] is not None for e in lus[f].values())))
        adoptive = vue(f, [r for r in ("1", "2") if lus[f][r]["nature"] != "other"])
    return biologique, adoptive


def composer(personnes, familles):
    """Fixe pour chacun les parents affichés (biologiques par défaut) et, s'il y en a, la filiation adoptive."""
    for i, p in personnes.items():
        biologique, adoptive = vues(i, p, personnes, familles)
        if adoptive and (not biologique or biologique.pop("rang") < 1):
            affichee, autre, p["vue"] = adoptive, None, "adopted"
        else:
            affichee, autre = biologique, adoptive
        p["parents"] = affichee["parents"] if affichee else []
        if affichee and affichee["att"]:
            p["attest"] = affichee["att"]
        documentee = any(lien(p, familles, i, f, r) != ("", "") for f in p["famc"] for r in ("1", "2"))
        # Rien de plus quand aucune mention n'existe : l'empreinte des arbres déjà suivis ne change pas.
        if documentee:
            p["famille"] = affichee["famille"] if affichee else ""
            p["liens"] = affichee["liens"] if affichee else {}
            p["entourage"] = [q for f in p["famc"] for q in (familles.get(f, {}).get("pere"), familles.get(f, {}).get("mere"))
                              if q in personnes]
            if autre:
                autre.pop("rang", None)
                p["adoptive"] = autre
    for p in personnes.values():
        for q in p["parents"] + p.get("adoptive", {}).get("parents", []):
            if not personnes[q]["sexe"]:
                fam = next((f for f in familles.values() if q in (f["pere"], f["mere"])), None)
                if fam:
                    personnes[q]["sexe"] = "M" if fam["pere"] == q else "F"
    for p in personnes.values():
        if any(familles.get(f, {}).get("reserve") for f in p["famc"]):
            p["filiation_reservee"] = True
        p.pop("attest_fam", None)
        p.pop("mentions", None)
    return personnes


def lire_gedcom(chemin):
    return composer(*analyser(chemin))


def parents_de(p, adoptive=False):
    """Parents de la filiation adoptive ou biologique de cette personne."""
    if not adoptive:
        return [] if p.get("vue") == "adopted" else p["parents"]
    return p["parents"] if p.get("vue") == "adopted" else p.get("adoptive", {}).get("parents", [])


def tous_parents(p):
    return list(dict.fromkeys(p["parents"] + p.get("adoptive", {}).get("parents", [])))


def proteges(personnes):
    """Ce qu'une vue sans les vivants masque : les vivants et les fiches marquées « privacy » ou « confidential »."""
    return vivants(personnes) | {i for i, p in personnes.items() if p.get("reserve")}


def filiation_protegee(personnes, i, caches):
    """Rien de la nature des liens de `i` ne se montre : un protégé est touché, ou un lien est restreint."""
    p = personnes[i]
    return "famille" in p and bool(i in caches or set(p.get("entourage", [])) & caches or p.get("filiation_reservee"))


def discretion(personnes, caches):
    """Sortie sans les vivants : rien d'une adoption (ni d'un autre lien qualifié) qui est protégée."""
    resultat = {}
    for i, p in personnes.items():
        if filiation_protegee(personnes, i, caches):
            parents = [] if p.get("vue") == "adopted" else p["parents"]
            p = {k: v for k, v in p.items() if k not in ("adoptive", "liens", "vue")} | {"parents": parents}
        resultat[i] = p
    return resultat


def annee(date):
    m = re.findall(r"\b(1\d{3}|20\d{2})\b", date or "")
    return int(m[0]) if m else None


def bornes(date):
    """(année affichée, [au plus tôt, au plus tard, approximative] ou None si l'année est certaine).

    Aucune marge inventée : « vers » reste une correspondance possible, « avant » et « après » restent ouverts."""
    ans = [int(a) for a in re.findall(r"\b(1\d{3}|20\d{2})\b", date or "")]
    if not ans:
        return "", None
    a, mot = ans[0], date.split()[0].upper().rstrip(".")
    if mot in ("BET", "FROM") and len(ans) > 1:
        return f"{a}/{ans[1]}", [a, ans[1], 0]
    if mot in ("ABT", "EST", "CAL"):
        return f"~{a}", [a, a, 1]
    if mot in ("BEF", "TO"):
        return f"<{a}", [None, a - (mot == "BEF"), 0]
    if mot in ("AFT", "FROM"):
        return f">{a}", [a + (mot == "AFT"), None, 0]
    return str(a), None


def vivants(personnes):
    """Vivant = aucun décès noté et rien n'indique une naissance ancienne (la personne ou ses descendants)."""
    au_plus = {i: annee(p.get("nDATE")) for i, p in personnes.items()}
    for _ in range(40):
        change = False
        for i, p in personnes.items():
            if au_plus[i] is None:
                continue
            for q in p["parents"]:
                borne = au_plus[i] - 15
                if au_plus[q] is None or borne < au_plus[q]:
                    if annee(personnes[q].get("nDATE")) is None:
                        au_plus[q], change = borne, True
        if not change:
            break
    return {i for i, p in personnes.items() if not p.get("mort") and not (au_plus[i] is not None and au_plus[i] < AN - 105)}


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))


# Mentions explicites de doute ou d'absence : la valeur déclarée reste dans la fiche, pas dans les filtres.
INCERTAIN = re.compile(r"\?|\ba (confirmer|verifier|preciser)\b|\bincertain|\bdouteu|\bdoubt|\bdubious|\bprobabl|\bpresum|\bsuppos|\bpossibl"
                       r"|\bpeut-etre\b|\bmaybe\b|\bperhaps\b|\buncertain|\bunconfirmed\b|\bunverified\b|\bto (be )?(confirm|check|verif)| ou | or "
                       r"|\binconnu|\bunknown\b|\bindetermin|\bundetermined\b|\bunspecified\b|\bunidentified\b"
                       r"|\bnon (determine|precise|renseigne|connu|identifie)|\bnot (known|specified|determined|stated)|^n/?a$")
NIVEAUX = (("departement", "department", "dept"), ("county", "comte"), ("province",))
CODE = re.compile(r"\s*\(\d[\dAB]*\)$")  # « Marne (51) »


def plat(t):
    return sans_accents(t.replace("’", "'")).strip(" .")


def subdivisions():
    """(groupes (noms, {région: noms}, pays), noms qui sont aussi des villes), tous sans accents ni majuscules."""
    s = json.loads((ICI / "catalogues" / "territoires.json").read_text(encoding="utf-8"))["subdivisions"]
    ensemble = lambda noms: {plat(n) for n in noms}
    groupes = [(ensemble(g["names"]), {plat(r): ensemble(n) for r, n in g["regions"].items()}, ensemble(g["countries"]))
               for g in s["groups"]]
    return groupes, ensemble(s["also_towns"])


def departement(lieu, forme, connus):
    """Département ou équivalent établi par le lieu, tel qu'il y est écrit ; "" s'il ne l'est pas.

    Les niveaux déclarés par le GEDCOM (FORM) font foi. Sans eux, seul un nom reconnu compte, suivi de
    sa région ou de son pays : jamais la composante qui reste après eux."""
    parties = [p.strip() for p in (lieu or "").split(",")]
    niveaux = [plat(n) for n in (forme or "").split(",")]
    if forme and len(niveaux) == len(parties):
        for mots in NIVEAUX:
            for niveau, partie in zip(niveaux, parties):
                if niveau in mots:
                    valeur = CODE.sub("", partie)
                    cle = plat(valeur)
                    douteux = INCERTAIN.search(cle) or not re.search(r"[^\W\d]", cle)
                    return "" if douteux else valeur
        return ""
    groupes, villes = connus
    parties = [p for p in parties if p and not p.isdigit()]
    if len(parties) < 2:
        return ""
    if plat(parties[-1]) == "luxembourg":  # le pays, et non la province belge
        candidats = len(parties) - 1
    else:
        candidats = len(parties)
    for k in range(candidats - 1, -1, -1):
        partie = CODE.sub("", parties[k])
        comte = re.match(r"(?i)^(?:co\.|county)\s+(.+)$", partie)
        cle = plat(partie)
        suite = [plat(p) for p in parties[k + 1:]]
        for noms, regions, pays in groupes:
            prefixe = bool(comte) and plat(comte[1]) in noms
            nom = plat(comte[1]) if prefixe else cle
            # Un autre pays, ou une région qui n'est pas la sienne : ce n'est pas cette subdivision.
            if nom not in noms or any(x not in pays and nom not in regions.get(x, ()) for x in suite):
                continue
            if prefixe:
                return comte[1]
            if k or cle not in villes:
                return partie
    return ""


def declare_inconnu(nom):
    """Parent déclaré inconnu dans les actes : le nom n'est fait QUE de « inconnu », « père inconnu »...
    Un prénom connu (« Jeanne Inconnu ») ou un patronyme voisin (« Linconnu ») ne suffit pas."""
    marques = {m for l in LANGUES.values() for m in l["gedcom"]["unknown_markers"]}
    autour = {m for l in LANGUES.values() for m in l["gedcom"]["parent_words"]}
    mots = re.findall(r"[a-z]+", sans_accents(nom))
    return any(m in marques for m in mots) and all(m in marques or m in autour for m in mots)


def oui(reponse):
    """Accepte le oui de toutes les langues installées (o, y...)."""
    debuts = {m[0] for l in LANGUES.values() for m in l["cli"]["yes_answers"]}
    return reponse.strip().lower()[:1] in debuts


def sans_faits_restreints(personnes):
    """Les personnes sans les dates et lieux des naissances et décès marqués restreints."""
    champs = {"BIRT": ("nDATE", "nPLAC"), "DEAT": ("dDATE", "dPLAC")}
    resultat = {}
    for i, p in personnes.items():
        tus = {c for ev in p.get("tus", []) for c in champs[ev]}
        resultat[i] = {k: v for k, v in p.items() if k not in tus} if tus else p
    return resultat


def montrer_vivants(reglages):
    """Affichés par défaut : seul un choix explicite enregistré les masque."""
    valeur = reglages.get("afficher_vivants")
    return True if valeur in (None, "") else bool(valeur)


def demander(question, defaut=""):
    rep = input(question + (f" [{defaut}]" if defaut else "") + " : ").strip().strip('"').strip("'")
    return rep or defaut


def chercher_gedcom():
    geds = sorted([*ICI.glob("*.ged"), *ICI.glob("*.GED")], key=lambda p: (p.name.startswith("exemple"), -p.stat().st_mtime))
    if not geds:
        sys.exit(tr("no_gedcom"))
    return geds[0]


def langue_demandee(arguments):
    for k, a in enumerate(arguments):
        if a == "--lang" and k + 1 < len(arguments):
            return arguments[k + 1].lower()
        if a.startswith("--lang="):
            return a[7:].lower()
        if a.startswith("--") and a[2:] in LANGUES:
            return a[2:]
    return None


def choisir_langue():
    codes = list(LANGUES)
    print(" / ".join(l["cli"]["language_prompt"] for l in LANGUES.values()))
    for k, c in enumerate(codes, 1):
        print(f"  {k}. {LANGUES[c]['meta']['name']}")
    while True:
        choix = demander(" / ".join(l["cli"]["number_prompt"] for l in LANGUES.values()), "1")
        if choix.lower() in codes:
            return choix.lower()
        if choix.isdigit() and 1 <= int(choix) <= len(codes):
            return codes[int(choix) - 1]


def trouver(personnes, question):
    cherche = sans_accents(demander(question))
    return [(i, p) for i, p in personnes.items() if cherche and all(m in sans_accents(p["nom"]) for m in cherche.split())][:20]


def lister(trouves):
    for k, (_, p) in enumerate(trouves, 1):
        print(f"  {k}. {p['nom']}  {annee(p.get('nDATE')) or ''}")


def personnes_du_gedcom(chemin):
    try:
        personnes = lire_gedcom(chemin)
    except Illisible as e:
        sys.exit(tr("bad_encoding" if e.ligne else "bad_utf16", file=chemin.name, line=e.ligne))
    if not personnes:
        sys.exit(tr("empty_gedcom", file=chemin.name))
    return personnes


def horodatage_gedcom(valeur):
    """Millisecondes depuis l’époque Unix, représentables par Date dans le navigateur."""
    if type(valeur) in (int, float) and abs(valeur) <= 8_640_000_000_000_000 and int(valeur) == valeur:
        return int(valeur)
    return None


def modification_gedcom(chemin):
    try:
        return horodatage_gedcom(chemin.stat().st_mtime_ns // 1_000_000)
    except OSError:
        return None


def personnes_actives(r, *, avec_date=False):
    """L'arbre de travail s'il est activé (ajouts et corrections compris), sinon le GEDCOM du dossier."""
    if not r.get("arbre_travail"):
        chemin = chercher_gedcom()
        personnes = personnes_du_gedcom(chemin)
        return (personnes, modification_gedcom(chemin)) if avec_date else personnes
    import arbre, carnet
    try:
        return arbre.personnes_actives(r, avec_date=avec_date)
    except carnet.Refus as e:
        # Jamais de repli silencieux sur un GEDCOM choisi par son nom ou sa date.
        sys.exit(tr(e.cle, **e.valeurs))


def preuves_actives(r):
    """Sources et pièces de l'arbre affiché (GEDCOM seul ou arbre de travail), pour une page privée.

    Rien quand les vivants sont masqués : titres, transcriptions et pièces sont des textes libres."""
    if not montrer_vivants(r):
        return {}
    import arbre, carnet, preuves
    try:
        if r.get("arbre_travail"):
            travail = arbre.Travail(arbre.chemin_travail(r))
            doc, refs, _ = arbre.appliquer(travail.base, travail.t)
            return preuves.pour_page(doc, (travail.chemin.parent, ICI), ICI, arbre.locales(doc, refs, travail.t))
        chemin = chercher_gedcom()
        return preuves.pour_page(arbre.Gedcom(chemin.read_bytes()), (chemin.parent,), ICI)
    except carnet.Refus as e:
        # Le disque reste lisible : seul l'affichage des sources manque, et il est signalé.
        print(tr("ar_no_sources", reason=tr(e.cle, **e.valeurs)))
        return {}


def coherence_active(r):
    """Constats de cohérence et doublons potentiels de l'arbre affiché ; None s'ils ne peuvent pas être établis."""
    import arbre, carnet, coherence
    montrer, libelle = montrer_vivants(r), LANGUES[LANGUE]["ui"]["living"]
    try:
        if r.get("arbre_travail"):
            return coherence.du_travail(arbre.Travail(arbre.chemin_travail(r)), montrer, libelle)
        return coherence.du_gedcom(arbre.Gedcom(chercher_gedcom().read_bytes()), montrer, libelle)
    except carnet.Refus as e:
        print(tr("ar_no_findings", reason=tr(e.cle, **e.valeurs)))
        return None


def valeurs_recevables(r):
    """Types attendus des réglages enregistrés ; une valeur absente ou null reste permise."""
    textes = all(r.get(k) is None or isinstance(r[k], str) for k in ("centre", "coffre_obsidian", "arbre_travail"))
    return textes and all(r.get(k) is None or isinstance(r[k], list) and all(isinstance(v, str) for v in r[k])
                          for k in ("centres_recherche", "pays"))


def reglages():
    """Charge ou crée reglages.json et fixe la langue de cette exécution."""
    global LANGUE
    f = ICI / "reglages.json"
    demandee = langue_demandee(sys.argv[1:])
    if demandee and demandee not in LANGUES:
        sys.exit(tr("unknown_language", code=demandee, list=", ".join(LANGUES)))
    if f.exists():
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            r = None
        if not isinstance(r, dict):
            LANGUE = demandee or REFERENCE
            sys.exit(tr("invalid_settings"))
        # Les réglages 1.1 n'ont pas de langue : ils restent en français sans nouvelle question.
        choisie = r.get("langue")
        LANGUE = demandee or (choisie if isinstance(choisie, str) and choisie in LANGUES else REFERENCE)
        if not valeurs_recevables(r):
            sys.exit(tr("invalid_settings"))
        return r
    LANGUE = demandee or choisir_langue()
    ged = chercher_gedcom()
    print(tr("using_gedcom", file=ged.name))
    personnes = personnes_du_gedcom(ged)
    while True:
        trouves = trouver(personnes, tr("ask_name"))
        if not trouves:
            print(tr("not_found"))
            continue
        lister(trouves)
        choix = demander(tr("ask_number"), "1")
        if choix.isdigit() and 1 <= int(choix) <= len(trouves):
            break
    r = {"centre": trouves[int(choix) - 1][0],
         "langue": LANGUE,
         "pays": ["fr"],
         "afficher_vivants": not oui(demander(tr("ask_hide_living"))),
         "coffre_obsidian": demander(tr("ask_vault"))}
    f.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    return r


def existant(parent, cle):
    """Réutilise le dossier ou la note déjà créés dans n'importe quelle langue ; sinon nom de la langue courante."""
    for langue in LANGUES.values():
        chemin = parent / langue["notes"][cle]
        if chemin.exists():
            return chemin
    return parent / LANGUES[LANGUE]["notes"][cle]


def fichiers_notes(coffre, sous_dossier=None):
    """Dossier et fichiers d'un centre de recherche (créés au besoin par notes())."""
    dossier = existant(coffre, "folder")
    if sous_dossier:
        dossier = dossier / sous_dossier
    return dossier, existant(dossier, "status_file"), existant(dossier, "cards_file")


def positions(personnes, racine):
    """Numéro Sosa -> référence GEDCOM, vu depuis la personne `racine`."""
    cases = {1: racine}
    file = [1]
    for s in file:
        if s >= 2**15:
            continue
        for q in personnes[cases[s]]["parents"]:
            n = 2*s + (personnes[q]["sexe"]=="F")
            cases[n] = q
            file.append(n)
    return cases


def sous_dossier(personnes, racine, centre):
    """Dossier des notes d'un centre additionnel ; aucun pour le centre principal."""
    if racine == centre:
        return None
    nom = personnes[racine]["nom"]
    # Le dossier additionnel dépend de l'identifiant GEDCOM, pas des homonymes.
    propre = re.sub(r'[<>:"/\\|?*]', "_", nom).strip(" .")[:80] or LANGUES[REFERENCE]["notes"]["default_center_folder"]
    return propre + " - " + hashlib.sha256(racine.encode()).hexdigest()[:10]


def notes(coffre, sous_dossier=None, creer=True, motifs=None):
    """Statuts et fiches des notes. creer=False : lecture seule, aucun dossier ni fichier créé."""
    statuts, fiches = {}, {}
    if not coffre:
        return statuts, fiches
    coffre = pathlib.Path(coffre).expanduser()
    if not coffre.is_dir():
        print(tr("vault_missing", path=coffre))
        return statuts, fiches
    dossier, fs, ff = fichiers_notes(coffre, sous_dossier)
    if creer:
        dossier.mkdir(parents=True, exist_ok=True)
        _, fs, ff = fichiers_notes(coffre, sous_dossier)
    for f, modele in ((fs, "status_template"), (ff, "cards_template")):
        if creer and not f.exists():
            f.write_text(LANGUES[LANGUE]["notes"][modele], encoding="utf-8")
            print(tr("note_created", file=f.name))
    contenu = lambda f: decouper(f.read_bytes()) if creer or f.exists() else []
    lignes = contenu(fs)
    for k, s, code, ecrit in lignes_statuts(lignes, alias(LANGUES, "statuses")):
        if code:
            statuts.setdefault(s, set()).add(code)
            if motifs is not None and (motif := motif_de(lignes[k])):
                motifs.setdefault(s, []).append(motif)
        else:
            print(tr("unknown_status", line=lignes[k].strip()))
    lignes = contenu(ff)
    for s, fiche in analyser_fiches(lignes, alias(LANGUES, "fields")).items():
        fiches[s] = {code: valeur_de(lignes[indices[-1]]) for code, indices in fiche["champs"].items()}
    return statuts, fiches


def centres_configures(r, personnes):
    # Le premier centre conserve les notes de la version précédente.
    # Chaque autre centre possède ses propres numéros Sosa et notes.
    centres = list(dict.fromkeys([r["centre"]] + (r.get("centres_recherche") or [])))
    return [i for i in centres if i in personnes]


def main():
    if aide_ou_signalement(sys.argv[1:]):
        return
    r = reglages()
    personnes, date_gedcom = personnes_actives(r, avec_date=True)
    centre = r.get("centre")
    if centre not in personnes:
        sys.exit(tr("center_missing"))
    centres = centres_configures(r, personnes)
    if r.get("coffre_obsidian") and "--sans-ouvrir" not in sys.argv and sys.stdin.isatty():
        while oui(demander(tr("ask_more_center"), "n")):
            trouves = trouver(personnes, tr("ask_center_name"))
            lister(trouves)
            choix = demander(tr("ask_center_number"), "0")
            if choix.isdigit() and 1 <= int(choix) <= len(trouves):
                i = trouves[int(choix)-1][0]
                if i not in centres:
                    centres.append(i)
        r["centres_recherche"] = centres[1:]
        (ICI/"reglages.json").write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding="utf-8")

    historique = charger_historique()
    connus = [c["id"] for c in historique["catalogs"]]
    pays = ["fr"] if r.get("pays") is None else r["pays"]
    for code in pays:
        if code not in connus:
            print(tr("unknown_catalog", code=code))
    coffre, suivi = source_suivi(r, personnes)
    if coffre or suivi:
        print(tr("notes_private"))
    page, ancetres = construire(personnes, centres, montrer_vivants(r), coffre,
                                LANGUE, [c for c in pays if c in connus], historique, suivi, r.get("arbre"),
                                preuves=preuves_actives(r), constats=coherence_active(r), date_gedcom=date_gedcom)
    sortie = ICI / "disque.html"
    sortie.write_text(page, encoding="utf-8")
    print(tr("done", count=ancetres, total=len(personnes), file=sortie))
    if "--sans-ouvrir" not in sys.argv:
        webbrowser.open(sortie.as_uri())


def source_suivi(r, personnes):
    """(coffre, suivi) à passer à construire() : la source des enquêtes affichées, pour tout rendu du disque.

    Carnet activé : lui seul, même illisible (GEDCOM seul) ou différent des notes. Sinon les notes facultatives.
    """
    if not r.get("carnet"):
        return r.get("coffre_obsidian"), None
    if r.get("coffre_obsidian"):
        print(tr("nb_notes_not_read"))
    return "", lire_carnet(r, personnes)


class CarnetIllisible(dict):
    """Suivi vide d'un carnet refusé, à distinguer d'un carnet lisible sans enquête."""


def lire_carnet(r, personnes):
    """Enquêtes du carnet par centre. En cas de refus, le disque est produit avec le seul GEDCOM."""
    import carnet
    try:
        c = carnet.lire(ICI / pathlib.Path(r["carnet"]).expanduser())
        par_centre, attente = carnet.suivi(c, carnet.choisir_arbre(c, personnes, r.get("arbre")), personnes)
    except carnet.Refus as e:
        print(tr(e.cle, **e.valeurs))
        return CarnetIllisible()
    print(tr("nb_displayed", revision=c["revision"]))
    if attente:
        print(tr("nb_waiting", count=len(attente)))
    return par_centre


def donnees_notes(personnes, centres, montrer, rang):
    """Seuls noms que la page peut demander au dossier de notes choisi. Vivants masqués : aucun centre."""
    titre = lambda modele: modele.splitlines()[0]
    return {"principal": rang[centres[0]],
            "centres": {str(rang[i]): sous_dossier(personnes, i, centres[0]) for i in centres} if montrer else {},
            "langues": {code: {**{k: l["notes"][k] for k in ("folder", "status_file", "cards_file", "statuses", "fields")},
                               "status_title": titre(l["notes"]["status_template"]), "cards_title": titre(l["notes"]["cards_template"])}
                        for code, l in LANGUES.items()}}


def construire(personnes, centres, montrer, coffre, langue, pays, historique, suivi=None, arbre=None, demo=False,
               carnet_page=True, preuves=None, constats=None, date_gedcom=None):
    """Renvoie la page HTML autonome et le nombre d'ancêtres. Les données restent neutres en langue.

    Avec `suivi` (enquêtes d'un carnet, par centre), les notes ne sont pas lues."""
    N, tables, ancetres = calculer(personnes, centres, montrer, coffre, suivi, preuves)
    page = habiller(N, tables, bool(coffre) or bool(suivi), langue, pays, historique,
                    modele_masque(personnes, centres, montrer, coffre, suivi, N),
                    date_gedcom=date_gedcom, demo=demo)
    if constats is not None:
        page = ajouter_constats(page, personnes, montrer, constats)
    if carnet_page:
        page = ajouter_mes_enquetes(page, personnes, centres, montrer, arbre, demo)
    return page, ancetres

def modele_masque(personnes, centres, montrer, coffre, suivi, N):
    """Ce qu'un export « masquer les vivants » d'une page privée doit reprendre : le disque tel qu'il serait
    généré sans eux (filiations protégées comprises). Fiches qui diffèrent de N, et tableaux par centre."""
    if not montrer:
        return {}
    with contextlib.redirect_stdout(io.StringIO()):  # les avis sur les notes ont déjà été donnés
        masquees, tables, _ = calculer(personnes, centres, False, coffre, suivi)
    return {"n": {str(k): m for k, (m, d) in enumerate(zip(masquees, N)) if m != d}, "c": tables}

def exposes(personnes, montrer):
    """(personnes telles qu'affichées, masqués). Sans les vivants, les fiches restreintes se masquent comme eux."""
    if montrer:
        return personnes, vivants(personnes)
    caches = proteges(personnes)
    return discretion(sans_faits_restreints(personnes), caches), caches

def calculer(personnes, centres, montrer, coffre, suivi=None, preuves=None):
    """Personnes, tableaux par centre de recherche et nombre d'ancêtres."""
    centre = centres[0]
    personnes, en_vie = exposes(personnes, montrer)
    racines = {i:positions(personnes, i) for i in centres}
    sosa = {}
    for s,i in racines[centre].items():
        sosa.setdefault(i,s)

    connus = subdivisions()
    ids = list(personnes)
    rang = {i: k for k, i in enumerate(ids)}
    N = []
    for i in ids:
        p, s, vivant = personnes[i], sosa.get(i, 0), i in en_vie
        d = {"n": p["nom"], "s": s, "x": 1 if p["sexe"] == "F" else 0, "par": [rang[q] for q in p["parents"]], "v": vivant}
        # Page privée : l’écran montre tout, mais un export masqué doit savoir ce qui est restreint.
        if montrer and p.get("reserve"):
            d["rs"] = 1
        if montrer and p.get("tus"):
            d["tu"] = 1
        if declare_inconnu(p["nom"]):
            d["u"] = 1
        def filiation(parents, attestations, liens):
            """Ce qui dépend de la filiation affichée. Attestations : pi ferme la branche (1 père, 2 mère),
            pc signale qu'un parent est pourtant identifié ; lk porte la nature et la certitude des liens."""
            f = {}
            presents = {"2" if personnes[q]["sexe"] == "F" else "1" for q in parents}
            # Rien pour un vivant masqué, et aucune citation dans une sortie masquée.
            for role, sources in (attestations if montrer or not vivant else {}).items():
                cle = "pc" if role in presents else "pi"
                f[cle] = f.get(cle, 0) | int(role)
                f.setdefault("pr", {})[role] = " ; ".join(dict.fromkeys(sources)) if montrer else ""
            lk = {r: [l["nature"], l["certitude"]] for r, l in (liens or {}).items() if l["nature"] or l["certitude"]}
            if lk:
                f["lk"] = lk
            return f

        d.update(filiation(p["parents"], p.get("attest", {}), p.get("liens")))
        if a := p.get("adoptive"):
            d["ad"] = {"par": [rang[q] for q in a["parents"]], **filiation(a["parents"], a["att"], a["liens"])}
        if p.get("vue"):
            d["fa"] = 1
        # Plusieurs familles que rien ne distingue : la fiche le dit plutôt que de laisser croire à un choix établi.
        if "famille" not in p and len(set(p.get("famc", []))) > 1 and (montrer or not vivant):
            d["fp"] = 1
        if montrer and preuves and i in preuves:
            d["pv"] = [{**f, "other": rang.get(f["other"], -1)} for f in preuves[i]]
        naissance = annee(p.get("nDATE"))
        ne, nb = bornes(p.get("nDATE"))
        if vivant:
            if not montrer:
                d["n"], d["m"] = "", 1
                d.pop("u", None)
            else:
                d["bp"] = p.get("nPLAC", "")
                if naissance:
                    d.update(an=naissance, bd=p["nDATE"], y=f"{ne}–")
                    if nb:
                        d["nb"] = nb
        else:
            d["bd"], d["dd"] = p.get("nDATE", ""), p.get("dDATE", "")
            d["bp"], d["dp"] = p.get("nPLAC", ""), p.get("dPLAC", "")
            mort, db = bornes(p.get("dDATE"))
            d["y"] = f"{ne}–{mort}" if ne or mort else ""
            if nb:
                d["nb"] = nb
            if db:
                d["db"] = db
        # Départements des filtres, déduits des seuls lieux écrits dans la page.
        for cle, lieu, forme in (("bz", "bp", "nFORM"), ("dz", "dp", "dFORM")):
            if zone := departement(d.get(lieu), p.get(forme), connus):
                d[cle] = zone
        N.append(d)
    tables = {}
    supplementaires = 0
    for racine, cases in racines.items():
        nom = personnes[racine]["nom"]
        if suivi is None:
            statuts, fiches = notes(coffre, sous_dossier(personnes, racine, centre))
        else:
            statuts, fiches = suivi.get(racine, ({}, {}))
        table = {}
        for s,i in cases.items():
            n = N[rang[i]]
            st = statuts.get(s,set())
            bloque = st & {"resolved","deadend"} or any("deadend" in statuts.get(s>>k,()) for k in range(1,s.bit_length()))
            if bloque:
                continue
            pr = "priority" in st and len(n["par"])<2
            dk = "check" in st or "?" in n["n"]
            if pr or dk:
                # Les notes d'un vivant masqué ne sont pas écrites dans la page.
                table[str(s)] = {"pr":int(pr),"dk":int(dk),"f":dict(fiches.get(s,{})) if montrer or not n["v"] else {}}
        entree = {"nom": nom, "cases":{str(s):rang[i] for s,i in cases.items()}, "statuts":table}
        if racine != centre:
            supplementaires += 1
        if not montrer and racine in en_vie:
            entree["nom"] = ""
            entree["numero"] = 0 if racine == centre else supplementaires
        tables[str(rang[racine])] = entree
    # Les statuts restent dans ces tables, liés aux positions de chaque centre de recherche :
    # le navigateur choisit le contexte et suit le chemin de chaque case.
    return N, tables, len(sosa) - 1


def ajouter_mes_enquetes(page, personnes, centres, montrer, arbre=None, demo=False):
    """« Mes enquêtes » : repères et script du disque enregistré. La page servie par le compagnon,
    qui a son propre panneau de modification, ne les reçoit pas."""
    import carnet
    personnes, en_vie = exposes(personnes, montrer)
    ids = list(personnes)
    rang = {i: k for k, i in enumerate(ids)}
    identites = carnet.donnees_page(personnes, ids, en_vie, montrer, arbre, demo)
    identites = json.dumps(identites, ensure_ascii=False).replace("<", "\\u003c")
    script = "const NOTES=" + json.dumps(donnees_notes(personnes, centres, montrer, rang), ensure_ascii=False).replace("<", "\\u003c") + ";\n"
    script += "".join((ICI / nom).read_text(encoding="utf-8") for nom in ("mesenquetes.js", "dossiernotes.js"))
    return page.rstrip("\n") + "\n<script>\nconst CARNET=" + identites + ";\n" + script + "</script>\n"


def habiller(N, tables, avec_notes, langue, pays, historique, masque, *, date_gedcom=None, demo=False):
    gabarit = (ICI / "gabarit.html").read_text(encoding="utf-8")
    remplacements = {
        "DONNEES": N, "CENTRES": tables, "MASQUE": masque, "CATALOGUES": historique,
        "I18N": {c: {k: l[k] for k in ("meta", "gedcom", "ui")} for c, l in LANGUES.items()},
        "CONFIG": {"lang": langue, "countries": pays, "notes": avec_notes, "version": VERSION, "support": ADRESSE_SIGNALEMENT,
                   "gedcomModified": None if demo else horodatage_gedcom(date_gedcom), "gedcomDemo": demo},
    }
    assert all(f"/*{nom}*/" in gabarit for nom in remplacements)
    # Une seule passe : un texte saisi qui imiterait un marqueur n'est jamais remplacé.
    page = re.sub(r"/\*(" + "|".join(remplacements) + r")\*/(?:\[\]|\{\})",
                  lambda m: json.dumps(remplacements[m[1]], ensure_ascii=False).replace("<", "\\u003c"), gabarit)
    # Impression et export : script et police embarqués, la page reste autonome. Les données échappent
    # « < » : un texte saisi ne peut pas imiter ce marqueur.
    police = base64.b64encode((ICI / "export" / "police.ttf").read_bytes()).decode("ascii")
    script = (ICI / "export" / "export.js").read_text(encoding="utf-8")
    page = page.replace("<!--EXPORT-->", '<script>const POLICE="' + police + '";\n' + script + "</script>", 1)
    page = page.replace('<html lang="fr">', f'<html lang="{langue}">', 1)
    titre = LANGUES[langue]["ui"].get("page_title", LANGUES[REFERENCE]["ui"]["page_title"])
    page = page.replace("<title>Mon disque généalogique</title>", "<title>" + html.escape(titre) + "</title>", 1)
    return page


def ajouter_constats(page, personnes, montrer, constats):
    """Constats de cohérence. Seconde garde : jamais un constat qui touche un vivant masqué."""
    personnes, en_vie = exposes(personnes, montrer)
    rang = {i: k for k, i in enumerate(personnes)}
    liste = [{"k": c["key"], "r": c["rule"], "q": c["q"].split(":")[0], "l": c["level"], "s": c["state"],
              "p": [rang[x] for x in c["persons"]], "f": [[rang[x], e, d] for x, e, d in c["facts"]],
              "c": c["clues"], "j": c["notes"] if montrer else []}
             for c in constats if all(x in rang and (montrer or x not in en_vie) for x in c["persons"])]
    script = (ICI / "coherence.js").read_text(encoding="utf-8")
    embarque = json.dumps(liste, ensure_ascii=False).replace("<", "\\u003c")
    page = page.rstrip("\n") + "\n<script>\nconst CONSTATS=" + embarque + ";\n" + script + "</script>\n"
    return page


if __name__ == "__main__":
    try:
        main()
    except Refus:
        sys.exit(tr("note_unreadable"))
    except (EOFError, KeyboardInterrupt):
        sys.exit("\n" + tr("interrupted"))
