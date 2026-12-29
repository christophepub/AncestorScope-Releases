"""Sources et pièces justificatives (issue #35) : lecture et écriture des citations d'un GEDCOM.

Le GEDCOM enrichi fait foi : ce qui vient du fichier d'origine et ce qui est ajouté se lisent de la même
façon. Un fait se désigne par la personne et le type d'événement ; une filiation par l'enfant, sa famille
et le rôle parental. Format : docs/SOURCES.md / docs/SOURCES.en.md.
"""
import pathlib, re, urllib.parse

from carnet import Refus

EVENEMENTS = {"birth": ("BIRT",), "baptism": ("BAPM", "CHR"), "death": ("DEAT",), "burial": ("BURI",),
              "marriage": ("MARR",)}
FILIATIONS = {"father": "HUSB", "mother": "WIFE"}
NATURES = (*EVENEMENTS, *FILIATIONS)
# Citer un décès ou une inhumation n'en crée pas : cela changerait le statut de la personne.
CREABLES = ("birth", "baptism", "marriage")
SOURCE = ("title", "author", "repository", "call")
COURTS = (*SOURCE, "page", "quality", "says_date", "says_place")
LONGS = ("transcription", "analysis")
CHAMPS = (*COURTS, *LONGS, "media")
# Pièces copiées dans le dossier de travail : aucun format capable d'exécuter un script (HTML, SVG).
FORMATS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
           ".webp": "image/webp", ".tif": "image/tiff", ".tiff": "image/tiff", ".pdf": "application/pdf",
           ".txt": "text/plain; charset=utf-8"}
TAILLE_PIECE = 20_000_000
BRUT = re.compile(r"^\s*\d+ (?:@[^@]+@ )?\w+(?: (.*))?$")


def vide():
    return {**{c: "" for c in (*COURTS, *LONGS)}, "media": []}


def saisir(donnees, date_gedcom):
    """Citation contrôlée à partir d'une saisie. Un titre de source est exigé, rien n'est inventé."""
    if not isinstance(donnees, dict) or set(donnees) - set(CHAMPS):
        raise Refus("ar_bad_value", field="citation")
    c = vide()
    for champ in (*COURTS, *LONGS):
        v = donnees.get(champ) or ""
        long = champ in LONGS
        if not isinstance(v, str) or len(v) > (4000 if long else 200) or any(ord(x) < 32 and x not in ("\r\n\t" if long else "") for x in v):
            raise Refus("ar_bad_value", field=champ)
        if long:
            v = v.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
            c[champ] = "\n".join(l.strip() for l in v.strip().split("\n"))
        else:
            c[champ] = " ".join(v.split())
    if not c["title"]:
        raise Refus("ar_source_needed")
    if c["quality"] not in ("", "0", "1", "2", "3"):
        raise Refus("ar_bad_value", field="quality")
    c["says_date"] = date_gedcom(c["says_date"])
    for m in donnees.get("media") or []:
        if not isinstance(m, dict) or set(m) - {"file", "title"}:
            raise Refus("ar_bad_value", field="media")
        fichier, titre = m.get("file") or "", " ".join((m.get("title") or "").split())
        if not fichier or len(fichier) > 500 or len(titre) > 200 or any(ord(x) < 32 for x in fichier + titre):
            raise Refus("ar_bad_value", field="media")
        c["media"].append({"file": fichier.strip(), "title": titre})
    return c


def lien(adresse):
    """Un lien distant n'est accepté qu'en http(s) ; il n'est jamais téléchargé."""
    adresse = adresse.strip()
    morceaux = urllib.parse.urlsplit(adresse)
    if morceaux.scheme not in ("http", "https") or not morceaux.netloc or any(x.isspace() for x in adresse):
        raise Refus("ar_bad_value", field="link")
    return adresse


# --- Lecture -----------------------------------------------------------------

def brut(doc, ligne):
    m = BRUT.match(ligne.rstrip("\r\n"))
    return (m[1] or "") if m else ""


def texte(doc, bloc, k, j):
    """Valeur d'une ligne avec ses suites CONT et CONC."""
    valeur, niveau = brut(doc, bloc[k]), doc.lire_ligne(bloc[k])[0]
    for n in range(k + 1, j):
        profondeur, _, tag, _ = doc.lire_ligne(bloc[n])
        if profondeur == niveau + 1 and tag in ("CONT", "CONC"):
            valeur += ("\n" if tag == "CONT" else "") + brut(doc, bloc[n])
    return valeur.replace("@@", "@").strip()


def est_renvoi(valeur):
    return len(valeur) > 2 and valeur[0] == valeur[-1] == "@" and "@" not in valeur[1:-1]


class Lecteur:
    def __init__(self, doc):
        self.doc = doc
        self.records = doc.index()

    def sous(self, bloc, k, j):
        """Les structures directement sous la ligne k."""
        return self.doc.enfants(bloc, k + 1, j, self.doc.lire_ligne(bloc[k])[0] + 1)

    def valeur(self, bloc, k, j, *chemin):
        for a, b, tag, _ in self.sous(bloc, k, j):
            if tag == chemin[0]:
                return texte(self.doc, bloc, a, b) if len(chemin) == 1 else self.valeur(bloc, a, b, *chemin[1:])
        return ""

    def media(self, bloc, k, j):
        """[{file, title}] pour une ligne OBJE : renvoi vers un bloc, ou fichier écrit sur place."""
        renvoi = self.doc.lire_ligne(bloc[k])[3]
        if est_renvoi(renvoi):
            if renvoi not in self.records:
                return []
            bloc, k, j = self.records[renvoi], 0, len(self.records[renvoi])
        titre = self.valeur(bloc, k, j, "TITL")
        return [{"file": texte(self.doc, bloc, a, b),
                 "title": titre or self.valeur(bloc, a, b, "TITL") or self.valeur(bloc, a, b, "FORM", "TITL")}
                for a, b, tag, _ in self.sous(bloc, k, j) if tag == "FILE"]

    def source(self, renvoi):
        champs = dict.fromkeys(SOURCE, "")
        medias = []
        bloc = self.records.get(renvoi)
        if bloc:
            j = len(bloc)
            champs["title"] = self.valeur(bloc, 0, j, "TITL") or self.valeur(bloc, 0, j, "ABBR")
            champs["author"] = self.valeur(bloc, 0, j, "AUTH")
            for a, b, tag, valeur in self.sous(bloc, 0, j):
                if tag == "REPO":
                    depot = self.records.get(valeur)
                    champs["repository"] = self.valeur(depot, 0, len(depot), "NAME") if depot else ""
                    champs["call"] = self.valeur(bloc, a, b, "CALN")
                elif tag == "OBJE":
                    medias += self.media(bloc, a, b)
        return champs, medias

    def citation(self, bloc, k, j):
        """La citation écrite à la ligne SOUR k, et les pièces attachées à la fiche de la source."""
        c, renvoi, de_la_source = vide(), self.doc.lire_ligne(bloc[k])[3], []
        if est_renvoi(renvoi):
            champs, de_la_source = self.source(renvoi)
            c.update(champs)
        else:
            c["title"] = texte(self.doc, bloc, k, j)
        notes = []
        for a, b, tag, valeur in self.sous(bloc, k, j):
            if tag == "PAGE":
                c["page"] = texte(self.doc, bloc, a, b)
            elif tag == "DATA":
                c["transcription"] = "\n".join(texte(self.doc, bloc, x, y) for x, y, t, _ in self.sous(bloc, a, b) if t == "TEXT")
            elif tag == "TEXT":
                c["transcription"] = texte(self.doc, bloc, a, b)
            elif tag == "NOTE":
                note = self.records.get(valeur) if est_renvoi(valeur) else None
                notes.append(texte(self.doc, note, 0, len(note)) if note else "" if est_renvoi(valeur) else texte(self.doc, bloc, a, b))
            elif tag == "QUAY":
                c["quality"] = valeur
            elif tag == "OBJE":
                c["media"] += self.media(bloc, a, b)
            elif tag == "_ANCS_DATE":
                c["says_date"] = valeur
            elif tag == "_ANCS_PLAC":
                c["says_place"] = texte(self.doc, bloc, a, b)
        c["analysis"] = "\n".join(n for n in notes if n)
        return c, de_la_source

    def citations(self, bloc, k, j):
        return [self.citation(bloc, a, b) for a, b, tag, _ in self.sous(bloc, k, j) if tag == "SOUR"]


def faits(doc):
    """{référence: [fait]} pour chaque fait qui porte au moins une citation.

    fait = {kind, other (conjoint ou parent cité), family, date, place, media (pièces posées sur l'événement
    lui-même par un autre logiciel), citations: [(citation, pièces de la source)]}.
    `kind` vaut une clé d'EVENEMENTS ou de FILIATIONS, "person" ou "union" (citation générale) ou "other" (avec `tag`)."""
    lecteur, resultat = Lecteur(doc), {}
    individus, familles = doc.index("INDI"), doc.index("FAM")
    natures = {tag: nature for nature, tags in EVENEMENTS.items() for tag in tags}

    def evenements(bloc, **contexte):
        """Les structures d'un même type forment un seul fait : des dates divergentes s'y comparent."""
        groupes = {}
        for k, j, tag, _ in doc.enfants(bloc, 1, len(bloc), 1):
            if tag in ("SOUR", "FAMC", "FAMS", "CHAN", "OBJE", "NOTE", "NAME", "SEX"):
                continue
            nature = natures.get(tag, "other")
            date, lieu = lecteur.valeur(bloc, k, j, "DATE"), lecteur.valeur(bloc, k, j, "PLAC")
            fait = groupes.get((nature, tag if nature == "other" else ""))
            premier = fait is None
            if premier:
                fait = groupes[nature, tag if nature == "other" else ""] = {
                    "kind": nature, "tag": tag, "other": "", "family": "", "date": date, "place": lieu,
                    "media": [], "citations": [], **contexte}
            for a, b, nom, _ in doc.enfants(bloc, k + 1, j, 2):
                if nom == "OBJE":
                    fait["media"] += lecteur.media(bloc, a, b)
            for c, pieces in lecteur.citations(bloc, k, j):
                # Un second événement du même type avec sa propre date est la façon GEDCOM de noter un désaccord.
                if not premier:
                    c["says_date"] = c["says_date"] or (date if date != fait["date"] else "")
                    c["says_place"] = c["says_place"] or (lieu if lieu != fait["place"] else "")
                fait["citations"].append((c, pieces))
        return [f for f in groupes.values() if f["citations"] or f["media"]]

    for xref, bloc in individus.items():
        liste = evenements(bloc)
        # Citations de la personne, de son nom ou de son sexe.
        generales = lecteur.citations(bloc, 0, len(bloc))
        for k, j, tag, _ in doc.enfants(bloc, 1, len(bloc), 1):
            if tag in ("NAME", "SEX"):
                generales += lecteur.citations(bloc, k, j)
        if generales:
            liste.append({"kind": "person", "tag": "", "other": "", "family": "", "date": "", "place": "", "media": [], "citations": generales})
        for f in doc.pointeurs(bloc, "FAMS"):
            if f in familles:
                famille = familles[f]
                conjoint = next((q for q in doc.pointeurs(famille, "HUSB") + doc.pointeurs(famille, "WIFE") if q != xref), "")
                liste += evenements(famille, other=conjoint, family=f)
                if generales := lecteur.citations(famille, 0, len(famille)):
                    liste.append({"kind": "union", "tag": "", "other": conjoint, "family": f, "date": "", "place": "",
                                  "media": [], "citations": generales})
        for k, j, tag, f in doc.enfants(bloc, 1, len(bloc), 1):
            if tag != "FAMC" or f not in familles:
                continue
            for a, b, nom, role in doc.enfants(bloc, k + 1, j, 2):
                kind = next((n for n, t in FILIATIONS.items() if t == role), None)
                if nom == "_ANCS_CITE" and kind:
                    cites = lecteur.citations(bloc, a, b)
                    parent = next(iter(doc.pointeurs(familles[f], role)), "")
                    if cites:
                        liste.append({"kind": kind, "tag": "", "other": parent, "family": f, "date": "", "place": "", "media": [], "citations": cites})
        if liste:
            resultat[xref] = liste
    return resultat


# --- Écriture ----------------------------------------------------------------

def lignes_texte(doc, niveau, tag, valeur, xref=""):
    """Valeur libre : retours à la ligne en CONT, lignes longues en CONC, arobases doublées."""
    sortie = []
    for i, ligne in enumerate(valeur.replace("@", "@@").split("\n")):
        morceaux = []
        while len(ligne) > 200:
            # Jamais de coupe sur une espace ni entre deux arobases : un lecteur les perdrait.
            n = next((n for n in range(200, 1, -1) if not (ligne[n - 1].isspace() or ligne[n].isspace()
                                                           or ligne[n - 1] == ligne[n] == "@")), 200)
            morceaux.append(ligne[:n])
            ligne = ligne[n:]
        morceaux.append(ligne)
        if i == 0:
            sortie.append(doc.ligne(niveau, tag, morceaux[0], xref))
        else:
            sortie.append(doc.ligne(niveau + 1, "CONT", morceaux[0]))
        sortie += [doc.ligne(niveau + 1, "CONC", m) for m in morceaux[1:]]
    return sortie


def nouveau_bloc(doc, prefixe, lignes):
    xref = doc.nouveau_xref(prefixe)
    doc.ajouter_bloc([lignes(xref)[0], *lignes(xref)[1:]])
    return xref


def fiche_depot(doc, nom):
    lecteur = Lecteur(doc)
    for x, b in doc.index("REPO").items():
        if lecteur.valeur(b, 0, len(b), "NAME") == nom:
            return x
    return nouveau_bloc(doc, "AR", lambda x: [doc.ligne(0, "REPO", xref=x), *lignes_texte(doc, 1, "NAME", nom)])


def fiche_source(doc, c):
    """La même source (titre, auteur, dépôt, cote) n'est écrite qu'une fois."""
    lecteur = Lecteur(doc)
    for x in doc.index("SOUR"):
        if lecteur.source(x)[0] == {k: c[k] for k in SOURCE}:
            return x
    lignes = lignes_texte(doc, 1, "TITL", c["title"])
    if c["author"]:
        lignes += lignes_texte(doc, 1, "AUTH", c["author"])
    if c["repository"] or c["call"]:
        lignes.append(doc.ligne(1, "REPO", fiche_depot(doc, c["repository"]) if c["repository"] else ""))
        if c["call"]:
            lignes += lignes_texte(doc, 2, "CALN", c["call"])
    return nouveau_bloc(doc, "AS", lambda x: [doc.ligne(0, "SOUR", xref=x), *lignes])


def fiche_media(doc, m):
    """La même pièce (fichier ou lien, et titre) n'est écrite qu'une fois."""
    lecteur = Lecteur(doc)
    for x, b in doc.index("OBJE").items():
        if lecteur.media([doc.ligne(1, "OBJE", x)], 0, 1) == [m]:
            return x
    extension = pathlib.PurePosixPath(urllib.parse.urlsplit(m["file"]).path).suffix.lower()
    lignes = lignes_texte(doc, 1, "FILE", m["file"])
    if extension in FORMATS:
        lignes.append(doc.ligne(2, "FORM", {".jpeg": "jpg", ".tiff": "tif"}.get(extension, extension[1:])))
    if m["title"]:
        lignes += lignes_texte(doc, 2, "TITL", m["title"])
    return nouveau_bloc(doc, "AM", lambda x: [doc.ligne(0, "OBJE", xref=x), *lignes])


def lignes_citation(doc, niveau, c):
    lignes = [doc.ligne(niveau, "SOUR", fiche_source(doc, c))]
    if c["page"]:
        lignes += lignes_texte(doc, niveau + 1, "PAGE", c["page"])
    if c["transcription"]:
        lignes += [doc.ligne(niveau + 1, "DATA"), *lignes_texte(doc, niveau + 2, "TEXT", c["transcription"])]
    if c["quality"]:
        lignes.append(doc.ligne(niveau + 1, "QUAY", c["quality"]))
    if c["analysis"]:
        lignes += lignes_texte(doc, niveau + 1, "NOTE", c["analysis"])
    lignes += [doc.ligne(niveau + 1, "OBJE", fiche_media(doc, m)) for m in c["media"]]
    if c["says_date"]:
        lignes.append(doc.ligne(niveau + 1, "_ANCS_DATE", c["says_date"]))
    if c["says_place"]:
        lignes += lignes_texte(doc, niveau + 1, "_ANCS_PLAC", c["says_place"])
    return lignes


def normalisee(c):
    return {**c, "media": sorted(c["media"], key=lambda m: (m["file"], m["title"]))}


def porte(doc, bloc, kind, famille, c):
    """Ce fait porte-t-il déjà exactement cette citation ? `famille` désigne la filiation d'un enfant."""
    lecteur = Lecteur(doc)
    return any(normalisee(lu) == normalisee(c) for k, j in structures(doc, bloc, kind, famille)
               for lu, _ in lecteur.citations(bloc, k, j))


def structures(doc, bloc, kind, famille=""):
    """Positions des lignes sous lesquelles les citations de ce fait s'écrivent."""
    if kind in EVENEMENTS:
        return [(k, j) for k, j, tag, _ in doc.enfants(bloc, 1, len(bloc), 1) if tag in EVENEMENTS[kind]]
    return [(a, b) for k, j, tag, f in doc.enfants(bloc, 1, len(bloc), 1) if tag == "FAMC" and f == famille
            for a, b, nom, role in doc.enfants(bloc, k + 1, j, 2) if nom == "_ANCS_CITE" and role == FILIATIONS[kind]]


def citer(doc, bloc, kind, c, famille=""):
    """Écrit la citation sous le fait. Retourne False s'il n'existe pas et ne doit pas être créé."""
    if porte(doc, bloc, kind, famille, c):
        return True
    if not bloc[-1].endswith(("\r", "\n")):
        bloc[-1] += doc.fin
    trouvees = structures(doc, bloc, kind, famille)
    if not trouvees:
        if kind in CREABLES:
            bloc.append(doc.ligne(1, EVENEMENTS[kind][0]))
        elif kind in FILIATIONS:
            k, j = next((k, j) for k, j, tag, f in doc.enfants(bloc, 1, len(bloc), 1) if tag == "FAMC" and f == famille)
            bloc.insert(j, doc.ligne(2, "_ANCS_CITE", FILIATIONS[kind]))
        else:
            return False
        trouvees = structures(doc, bloc, kind, famille)
    k, j = trouvees[0]
    # Les blocs de la source, du dépôt et des pièces s'ajoutent ailleurs : les positions ici restent justes.
    bloc[j:j] = lignes_citation(doc, doc.lire_ligne(bloc[k])[0] + 1, c)
    return True


def sources(doc):
    """Les sources déjà dans l'arbre, pour en réutiliser une sans la ressaisir."""
    lecteur = Lecteur(doc)
    liste = [lecteur.source(x)[0] for x in doc.index("SOUR")]
    return [s for s in liste if s["title"]]


# --- Affichage ---------------------------------------------------------------

def disponibilite(fichier, dossiers, racine):
    """(état, adresse relative) d'une pièce. Rien n'est téléchargé ; seul le disque local est consulté."""
    if re.match(r"(?i)https?://", fichier):
        return "link", fichier
    if re.match(r"(?i)[a-z][a-z0-9+.-]+:", fichier):
        return "missing", ""
    for dossier in dossiers:
        try:
            chemin = (dossier / fichier.replace("\\", "/")).resolve()
            if chemin.is_file():
                if chemin.is_relative_to(racine.resolve()) and chemin.suffix.lower() in FORMATS:
                    return "available", urllib.parse.quote(chemin.relative_to(racine.resolve()).as_posix())
                return "available", ""
        except (OSError, ValueError):
            pass
    return "missing", ""


def pour_page(doc, dossiers, racine, locales=()):
    """faits() prêts à écrire dans la page : pièces avec leur état, divergences signalées, ajouts repérés.

    `locales` : [(référence, kind, famille, citation, identifiant)] des citations du fichier de travail."""
    restantes = list(locales)
    resultat = {}

    def piece(m):
        etat, adresse = disponibilite(m["file"], dossiers, racine)
        nom = m["file"] if etat == "link" else re.split(r"[\\/]", m["file"])[-1]
        return {"n": m["title"] or nom, "f": nom, "e": etat, "h": adresse}

    for xref, liste in faits(doc).items():
        sortie = []
        for f in liste:
            citations = []
            for c, de_la_source in f["citations"]:
                medias = [piece(m) for m in c["media"] + [m for m in de_la_source if m not in c["media"]]]
                entree = {k: v for k, v in c.items() if v and k != "media"}
                if medias:
                    entree["media"] = medias
                for i, (x, kind, famille, voulue, identite) in enumerate(restantes):
                    if x == xref and kind == f["kind"] and (kind in EVENEMENTS and kind != "marriage" or famille == f["family"]) \
                            and normalisee(voulue) == normalisee(c):
                        entree["id"] = identite
                        del restantes[i]
                        break
                citations.append(entree)
            divergent = [champ for champ, cle in (("says_date", "date"), ("says_place", "place"))
                         if len({c[champ].casefold() for c, _ in f["citations"] if c[champ]}) > 1]
            sortie.append({**{k: f[k] for k in ("kind", "tag", "other", "date", "place")},
                           "conflict": bool(divergent), "media": [piece(m) for m in f["media"]], "citations": citations})
        resultat[xref] = sortie
    return resultat
