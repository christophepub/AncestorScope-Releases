#!/usr/bin/env python3
"""Arbre de travail : ajouter et corriger des ancêtres, exporter en GEDCOM, mettre à jour depuis un nouvel export.

Le GEDCOM d'origine n'est jamais modifié. Le fichier de travail (JSON privé) garde une copie de sa source
et, à part, les ajouts et les corrections. Format et commandes : docs/ARBRE.md / docs/ARBRE.en.md.
"""
import argparse, copy, datetime, hashlib, json, os, pathlib, re, sys, tempfile, uuid

import carnet, disque, preuves
from carnet import Refus, plat

FORMAT = "ancestorscope.tree"
VERSION = 1
# Champs modifiables -> (étiquette GEDCOM de niveau 1, de niveau 2)
EVENEMENTS = {"birth_date": ("BIRT", "DATE"), "birth_place": ("BIRT", "PLAC"),
              "death_date": ("DEAT", "DATE"), "death_place": ("DEAT", "PLAC")}
CHAMPS = ("given", "surname", "sex", *EVENEMENTS)
ROLES = {"father": "HUSB", "mother": "WIFE"}
NUMEROS = {"father": "1", "mother": "2"}
SEXES = {"father": "M", "mother": "F"}
NATURES_SAISIES = ("", "birth", "adopted")  # "" : inchangée ou non précisée
CERTITUDES_SAISIES = ("", "unknown", *disque.CERTITUDES)  # "" : inchangée ; "unknown" : redevient non précisée
MOIS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
LIGNE = re.compile(r"^\s*(\d+) (?:(@[^@]+@) )?(\w+)(?: (.*))?$")


# --- GEDCOM sans perte -------------------------------------------------------

class Recollee(str):
    """Ligne lue avec son caractère entier ; réécrite avec ses octets d'origine tant qu'elle n'est pas modifiée."""
    origine = b""

class Gedcom:
    """Toutes les lignes sont conservées à l'octet près ; seules les lignes modifiées sont réécrites."""

    def __init__(self, brut):
        if brut[:2] in (b"\xff\xfe", b"\xfe\xff"):
            self.bom, self.codage = brut[:2], "utf-16-le" if brut[:2] == b"\xff\xfe" else "utf-16-be"
        elif brut.startswith(b"\xef\xbb\xbf"):
            self.bom, self.codage = brut[:3], "utf-8"
        else:
            self.bom, self.codage = b"", "utf-8"
        corps = brut[len(self.bom):]
        lignes = None
        if self.codage == "utf-8":
            # Caractère coupé avant un CONC : lu entier, réécrit à l'octet près.
            origines = corps.splitlines(keepends=True)
            recollees = disque.recoller_conc(origines)
            if recollees != origines:
                try:
                    lignes = [l.decode("utf-8") for l in recollees]
                except UnicodeError:
                    pass
                else:
                    for k, (o, l) in enumerate(zip(origines, recollees)):
                        if o != l:
                            lignes[k] = Recollee(lignes[k])
                            lignes[k].origine = o
        try:
            texte = "".join(lignes) if lignes is not None else corps.decode(self.codage)
        except UnicodeError:
            try:
                disque.lire_texte(brut)
            except disque.Illisible as e:
                if not e.ligne:
                    raise Refus("ar_bad_utf16") from None
                raise Refus("ar_bad_encoding", line=e.ligne) from None
            if self.bom:
                raise Refus("ar_bad_file") from None
            if re.search(rb"(?:^|[\r\n])[ \t]*1 CHAR +ANSEL", corps):
                raise Refus("ar_ansel") from None
            self.codage = "cp1252"
            try:
                texte = corps.decode(self.codage)
            except UnicodeError:
                self.codage = "latin-1"
                texte = corps.decode(self.codage)
        self.fin = "\r\n" if "\r\n" in texte else "\r" if "\r" in texte else "\n"
        self.blocs = [[]]
        for ligne in lignes if lignes is not None else re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", texte):
            if re.match(r"^\s*0 ", ligne) and self.blocs[-1]:
                self.blocs.append([])
            self.blocs[-1].append(ligne)
        entetes = [self.lire_ligne(b[0]) for b in self.blocs if b]
        # Un fichier tronqué n'a pas sa fin : on ne construit rien dessus.
        if not entetes or entetes[0][2] != "HEAD" or entetes[-1][2] != "TRLR":
            raise Refus("ar_truncated")
        if re.search(r"(?:^|[\r\n])[ \t]*1 CHAR +ANSEL", texte) and not texte.isascii():
            raise Refus("ar_ansel")

    @staticmethod
    def lire_ligne(ligne):
        m = LIGNE.match(ligne.rstrip("\r\n"))
        return (int(m[1]), m[2] or "", m[3], (m[4] or "").strip()) if m else (None, "", "", "")

    def octets(self):
        try:
            return self.bom + b"".join(getattr(l, "origine", None) or l.encode(self.codage) for b in self.blocs for l in b)
        except UnicodeError:
            raise Refus("ar_encoding", encoding=self.codage) from None

    def version(self):
        dans_gedc = False
        for ligne in self.blocs[0]:
            niveau, _, tag, valeur = self.lire_ligne(ligne)
            if niveau == 1:
                dans_gedc = tag == "GEDC"
            elif niveau == 2 and dans_gedc and tag == "VERS":
                return valeur
        return ""

    def index(self, genre=None):
        resultat = {}
        for b in self.blocs:
            _, xref, tag, _ = self.lire_ligne(b[0])
            if xref and (genre is None or tag == genre):
                resultat[xref] = b
        return resultat

    def ligne(self, niveau, tag, valeur="", xref=""):
        return " ".join(v for v in (str(niveau), xref, tag, valeur) if v) + self.fin

    def ajouter_bloc(self, lignes):
        if not self.blocs[-2][-1].endswith(("\r", "\n")):
            self.blocs[-2][-1] += self.fin
        self.blocs.insert(len(self.blocs) - 1, lignes)

    def nouveau_xref(self, prefixe):
        pris, n = set(self.index()), 1
        while f"@{prefixe}{n}@" in pris:
            n += 1
        return f"@{prefixe}{n}@"

    # Une « structure » est une ligne et tout ce qui en dépend, dans un bloc.
    def enfants(self, bloc, debut, fin, niveau):
        k = debut
        while k < fin:
            n, _, tag, valeur = self.lire_ligne(bloc[k])
            if n == niveau:
                j = k + 1
                while j < fin and (self.lire_ligne(bloc[j])[0] or niveau + 1) > niveau:
                    j += 1
                if self.suites(bloc, k):
                    morceaux = [bloc[k]] + [bloc[s] for s in self.suites(bloc, k)
                                            if self.lire_ligne(bloc[s])[2] == "CONC"]
                    valeur = "".join(LIGNE.match(l.rstrip("\r\n"))[4] or "" for l in morceaux).strip()
                yield k, j, tag, valeur
                k = j
            else:
                k += 1

    def suites(self, bloc, k):
        """Positions des lignes CONC et CONT qui continuent la valeur de la ligne `k`."""
        niveau, j = self.lire_ligne(bloc[k])[0], k + 1
        while j < len(bloc) and self.lire_ligne(bloc[j])[0] == niveau + 1 and self.lire_ligne(bloc[j])[2] in ("CONC", "CONT"):
            j += 1
        return range(k + 1, j)

    def remplacer(self, bloc, k, lignes):
        """Remplace la valeur de la ligne `k`, suites comprises ; ses autres sous-éléments restent."""
        bloc[k:self.suites(bloc, k).stop] = lignes

    def premier(self, bloc, tag, debut=1, fin=None, niveau=1):
        return next((e for e in self.enfants(bloc, debut, len(bloc) if fin is None else fin, niveau) if e[2] == tag), None)

    def champ(self, bloc, champ):
        if champ in ("given", "surname"):
            nom = self.premier(bloc, "NAME")
            m = re.match(r"^([^/]*)(?:/([^/]*)/?(.*))?$", nom[3] if nom else "")
            avant, patronyme, apres = (m[1], m[2] or "", m[3] or "") if m else ("", "", "")
            return " ".join((avant + " " + apres).split()) if champ == "given" else patronyme.strip()
        if champ == "sex":
            s = self.premier(bloc, "SEX")
            return s[3][:1].upper() if s else ""
        evenement, detail = EVENEMENTS[champ]
        for k, j, tag, _ in self.enfants(bloc, 1, len(bloc), 1):
            if tag == evenement and (d := self.premier(bloc, detail, k + 1, j, 2)):
                return d[3]
        return ""

    def ecrire(self, bloc, champ, valeur):
        if not bloc[-1].endswith(("\r", "\n")):
            bloc[-1] += self.fin
        if champ in ("given", "surname"):
            prenoms = valeur if champ == "given" else self.champ(bloc, "given")
            nom = valeur if champ == "surname" else self.champ(bloc, "surname")
            ligne = self.ligne(1, "NAME", " ".join(v for v in (prenoms, f"/{nom}/" if nom else "") if v))
            ancien = self.premier(bloc, "NAME")
            if not ancien:
                bloc.insert(1, ligne)
                return
            k = ancien[0]
            self.remplacer(bloc, k, [ligne])
            j = next(e[1] for e in self.enfants(bloc, k, len(bloc), 1))
            # Les sous-éléments qui répètent le nom suivent la correction ; sources et notes restent.
            for a, b, tag, _ in reversed(list(self.enfants(bloc, k + 1, j, 2))):
                if tag == ("GIVN" if champ == "given" else "SURN"):
                    bloc[a:b] = [self.ligne(2, tag, valeur)] if valeur else []
        elif champ == "sex":
            ancien = self.premier(bloc, "SEX")
            if ancien:
                self.remplacer(bloc, ancien[0], [self.ligne(1, "SEX", valeur)] if valeur else [])
            elif valeur:
                bloc.insert(1, self.ligne(1, "SEX", valeur))
        else:
            evenement, detail = EVENEMENTS[champ]
            structures = [e for e in self.enfants(bloc, 1, len(bloc), 1) if e[2] == evenement]
            trouve = next(((k, j, d) for k, j, _, _ in structures if (d := self.premier(bloc, detail, k + 1, j, 2))), None)
            if trouve and valeur:
                self.remplacer(bloc, trouve[2][0], [self.ligne(2, detail, valeur)])
            elif trouve:
                k = trouve[0]
                del bloc[trouve[2][0]:trouve[2][1]]
                j = next(e[1] for e in self.enfants(bloc, k, len(bloc), 1))
                if j == k + 1 and not self.lire_ligne(bloc[k])[3]:
                    # Effacer la seule date d'un décès ne ressuscite pas la personne.
                    bloc[k:j] = [self.ligne(1, "DEAT", "Y")] if evenement == "DEAT" else []
            elif valeur and structures:
                bloc.insert(structures[0][0] + 1, self.ligne(2, detail, valeur))
            elif valeur:
                bloc += [self.ligne(1, evenement), self.ligne(2, detail, valeur)]

    def pointeurs(self, bloc, tag):
        return [v for _, _, t, v in self.enfants(bloc, 1, len(bloc), 1) if t == tag]

    def ajouter_lien(self, bloc, tag, cible):
        if cible not in self.pointeurs(bloc, tag):
            if not bloc[-1].endswith(("\r", "\n")):
                bloc[-1] += self.fin
            bloc.append(self.ligne(1, tag, cible))

    def filiation(self, individus, familles, enfant, siennes=None):
        """(référence, bloc) de la famille que le disque lit pour cet enfant, créée au besoin."""
        if siennes is None:
            siennes = [f for f in self.pointeurs(individus[enfant], "FAMC") if f in familles]
        fam = next((f for f in siennes if self.pointeurs(familles[f], "HUSB") + self.pointeurs(familles[f], "WIFE")),
                   next((f for f in siennes if f in self.attestees(individus[enfant])), siennes[0] if siennes else None))
        if fam is not None:
            return fam, familles[fam]
        # Une famille sans parent : aucun individu n'est inventé.
        fam = self.nouveau_xref("AF")
        bloc = [self.ligne(0, "FAM", xref=fam), self.ligne(1, "CHIL", enfant)]
        self.ajouter_bloc(bloc)
        self.ajouter_lien(individus[enfant], "FAMC", fam)
        return fam, bloc

    def attestees(self, bloc):
        """Familles sous lesquelles ce bloc individu porte une attestation."""
        return {v for k, j, t, v in self.enfants(bloc, 1, len(bloc), 1)
                if t == "FAMC" and any(e[2] == "_ANCS_UNKNOWN" for e in self.enfants(bloc, k + 1, j, 2))}

    def famille_attestee(self, individus, enfant, tag, autre, notee=""):
        """La famille visée par une attestation : `notee`, sa référence dans la source actuelle, sinon la seule
        possible. None : impossible à désigner sans risque, l'attestation reste en attente."""
        familles = self.index("FAM")
        toutes = [f for f in self.pointeurs(individus[enfant], "FAMC") if f in familles]
        lecture = lecture_de(self)
        # L'acte de naissance ne dit rien d'une filiation adoptive ou d'un autre ordre.
        siennes = [f for f in toutes if self.eligible(lecture, enfant, f, tag)]
        role = "WIFE" if tag == "HUSB" else "HUSB"
        possibles = [f for f in siennes if not autre or autre in self.pointeurs(familles[f], role)]
        ecartees = [f for f in toutes if f not in siennes]
        if not notee and not possibles and ecartees and (not autre or any(autre in self.pointeurs(familles[f], role) for f in ecartees)):
            vide = next((f for f in siennes if not self.pointeurs(familles[f], "HUSB") + self.pointeurs(familles[f], "WIFE")), None)
            if vide and not autre:
                return vide
            return self.famille_du_lien(enfant, tag, "", "")[0]
        if notee:
            return notee if notee in possibles else None
        if autre:
            return possibles[0] if len(possibles) == 1 else None
        vides = [f for f in siennes if not self.pointeurs(familles[f], "HUSB") + self.pointeurs(familles[f], "WIFE")]
        if vides:
            return next((f for f in vides if f in self.attestees(individus[enfant])), vides[0])
        if len(siennes) > 1:
            return None
        return siennes[0] if siennes else self.filiation(individus, familles, enfant, siennes)[0]

    def eligible(self, lecture, enfant, fam, tag):
        """Cette famille peut-elle porter la filiation biologique (ou non précisée) de ce rôle ?"""
        personnes, familles = lecture
        return disque.lien(personnes[enfant], familles, enfant, fam, "1" if tag == "HUSB" else "2")[0] in ("", "birth")

    def noter_lien(self, enfant, fam, tag, nature="", certitude=""):
        """Écrit la nature et la certitude d'un lien (enfant, famille, rôle). "" : inchangée.

        La précision par rôle va dans `_ANCS_LINK` ; PEDI et STAT, lus par les autres logiciels, ne sont
        écrits que s'ils restent vrais pour les deux parents. Aucune ligne d'origine n'est effacée."""
        individus, familles = self.index("INDI"), self.index("FAM")
        personnes, lues = lecture_de(self)
        numero, autre = ("1", "2") if tag == "HUSB" else ("2", "1")
        actuelle = disque.lien(personnes[enfant], lues, enfant, fam, numero)
        voulue = (nature or actuelle[0], "" if certitude == "unknown" else certitude or actuelle[1])
        partage = (not self.pointeurs(familles[fam], disque.ROLES_LIEN[autre])
                   or disque.lien(personnes[enfant], lues, enfant, fam, autre) == voulue)
        bloc = individus[enfant]
        if not bloc[-1].endswith(("\r", "\n")):
            bloc[-1] += self.fin

        def famc():
            return next((k, j) for k, j, t, v in self.enfants(bloc, 1, len(bloc), 1) if t == "FAMC" and v == fam)

        k, j = famc()
        for a, b, nom, role in reversed(list(self.enfants(bloc, k + 1, j, 2))):
            if nom == "_ANCS_LINK" and role == tag:
                del bloc[a:b]
        for nom, choisie, demandee in (("PEDI", voulue[0], nature), ("STAT", voulue[1], certitude)):
            if not demandee or not partage or choisie == "other":
                continue
            k, j = famc()
            ancienne = self.premier(bloc, nom, k + 1, j, 2)
            if ancienne:
                bloc[ancienne[0]:ancienne[1]] = [self.ligne(2, nom, choisie)] if choisie else []
            elif choisie:
                bloc.insert(j, self.ligne(2, nom, choisie))
        k, j = famc()
        lignes = [self.ligne(2, "_ANCS_LINK", tag)]
        if nature or "PEDI" in personnes[enfant].get("mentions", {}).get(fam, {}).get(tag, {}):
            lignes.append(self.ligne(3, "_ANCS_PEDI", voulue[0] or "unknown"))
        if certitude or "STAT" in personnes[enfant].get("mentions", {}).get(fam, {}).get(tag, {}):
            lignes.append(self.ligne(3, "_ANCS_STAT", voulue[1] or "unknown"))
        bloc[j:j] = lignes

    def famille_du_lien(self, enfant, tag, parent, nature):
        """(référence, bloc) de la famille qu'un parent ajouté complète, créée au besoin : la filiation
        adoptive d'un côté, la biologique (ou non précisée) de l'autre, sans jamais les confondre."""
        individus, familles = self.index("INDI"), self.index("FAM")
        lecture = lecture_de(self)
        personnes, lues = lecture
        siennes = [f for f in self.pointeurs(individus[enfant], "FAMC") if f in familles]
        biologique, adoptive = disque.vues(enfant, personnes[enfant], personnes, lues)
        if nature == "adopted":
            possibles = [f for f in siennes if any(disque.lien(personnes[enfant], lues, enfant, f, r)[0] == "adopted"
                                                   for r in ("1", "2"))]
            affichee = adoptive
        else:
            possibles = [f for f in siennes if self.eligible(lecture, enfant, f, tag)]
            affichee = biologique
        if affichee and affichee["famille"] in possibles:
            return affichee["famille"], familles[affichee["famille"]]
        if possibles and (nature != "adopted" or self.pointeurs(familles[possibles[0]], tag) in ([], [parent])):
            return possibles[0], familles[possibles[0]]
        fam = self.nouveau_xref("AF")
        bloc = [self.ligne(0, "FAM", xref=fam)]
        # Un parent biologique déjà connu dans une autre famille accompagne la nouvelle.
        autre = "WIFE" if tag == "HUSB" else "HUSB"
        connu = next((q for q in (biologique or {}).get("parents", ())
                      if nature != "adopted" and personnes[q]["sexe"] == ("F" if autre == "WIFE" else "M")), None)
        if connu:
            bloc.append(self.ligne(1, autre, connu))
        bloc.append(self.ligne(1, "CHIL", enfant))
        self.ajouter_bloc(bloc)
        self.ajouter_lien(individus[enfant], "FAMC", fam)
        if connu:
            self.ajouter_lien(individus[connu], "FAMS", fam)
        return fam, bloc

    def porte(self, bloc, fam, tag, source):
        """Cette filiation porte-t-elle déjà l'attestation ? Sans famille notée, toute filiation de l'enfant."""
        return any(t == "FAMC" and (not fam or v == fam) and any(
            e[2] == "_ANCS_UNKNOWN" and e[3] == tag and any(
                s[3] == source for s in self.enfants(bloc, e[0] + 1, e[1], 3))
            for e in self.enfants(bloc, k + 1, j, 2)) for k, j, t, v in self.enfants(bloc, 1, len(bloc), 1))

    def attester(self, individus, enfant, tag, source, fam):
        """Écrit « parent inconnu d'après un acte » sous cette filiation. Source vide : attestation retirée.
        Une attestation déjà présente avec une autre provenance est conservée à côté."""
        bloc = individus[enfant]
        for k, j, t, fam_lue in reversed(list(self.enfants(bloc, 1, len(bloc), 1))):
            if t != "FAMC" or fam_lue != fam:
                continue
            marques = [(a, b) for a, b, nom, v in self.enfants(bloc, k + 1, j, 2) if nom == "_ANCS_UNKNOWN" and v == tag]
            if not source:
                for a, b in reversed(marques):
                    del bloc[a:b]
            elif not any(e[3] == source for a, b in marques for e in self.enfants(bloc, a + 1, b, 3)):
                if not bloc[j - 1].endswith(("\r", "\n")):
                    bloc[j - 1] += self.fin
                bloc[j:j] = [self.ligne(2, "_ANCS_UNKNOWN", tag), self.ligne(3, "_ANCS_SOURCE", source)]

    def anomalies(self):
        """Références cassées entre individus et familles."""
        personnes, familles = self.index("INDI"), self.index("FAM")
        mauvaises = set()
        for blocs, tags, cibles in ((personnes, ("FAMC", "FAMS"), familles), (familles, ("HUSB", "WIFE", "CHIL"), personnes)):
            for xref, b in blocs.items():
                mauvaises |= {(xref, t, v) for t in tags for v in self.pointeurs(b, t) if v not in cibles}
        return mauvaises


def lecture_de(doc):
    """(personnes, familles) telles que disque.py les analyse, mentions de filiation comprises."""
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "a.ged"
        f.write_bytes(doc.octets())
        return disque.analyser(f)


def personnes_de(doc):
    """Les personnes telles que disque.py les lit."""
    return disque.composer(*lecture_de(doc))


# --- Saisie ------------------------------------------------------------------

def date_gedcom(saisie):
    """Accepte la forme GEDCOM, JJ/MM/AAAA et « vers, avant, après, entre … et … » ; n'invente rien."""
    v = " ".join(saisie.split())
    if not v:
        return ""
    mots = {"vers": "ABT", "about": "ABT", "avant": "BEF", "before": "BEF", "apres": "AFT", "after": "AFT",
            "entre": "BET", "between": "BET", "et": "AND", "environ": "ABT"}
    for l in disque.LANGUES.values():
        for code, texte in l["gedcom"]["months"].items():
            mots[plat(texte).rstrip(".")] = code
    v = " ".join(mots.get(plat(m).rstrip("."), m.upper()) for m in v.split())

    def chiffres(m):
        jour, mois, an = int(m[1] or 0), int(m[2]), m[3]
        if not 1 <= mois <= 12 or jour > 31:
            raise Refus("ar_bad_date", value=saisie)
        return " ".join(x for x in (str(jour) if jour else "", MOIS[mois - 1], an) if x)

    v = re.sub(r"\b(?:(\d{1,2})/)?(\d{1,2})/(\d{4})\b", chiffres, v)
    simple = rf"(?:(?:(?:[1-9]|0[1-9]|[12]\d|3[01]) )?(?:{'|'.join(MOIS)}) )?\d{{3,4}}"
    if not re.fullmatch(rf"(?:(?:ABT|CAL|EST|BEF|AFT|FROM|TO) )?{simple}|BET {simple} AND {simple}|FROM {simple} TO {simple}", v):
        raise Refus("ar_bad_date", value=saisie)
    return v


def valeur_propre(champ, saisie):
    if not isinstance(saisie, str) or len(saisie) > 200 or any(ord(c) < 32 for c in saisie):
        raise Refus("ar_bad_value", field=champ)
    v = " ".join(saisie.split())
    if champ in ("birth_date", "death_date"):
        return date_gedcom(v)
    if champ == "sex":
        v = v.upper()
        if v not in ("", "M", "F"):
            raise Refus("ar_bad_value", field=champ)
    if champ in ("given", "surname") and "/" in v or v.startswith("@"):
        raise Refus("ar_bad_value", field=champ)
    return v


# --- Fichier de travail ------------------------------------------------------

def vide(source):
    return {"format": FORMAT, "schema_version": VERSION, "revision": 0, "source": source,
            "people": [], "added": [], "links": [], "corrections": [], "conflicts": [], "attestations": [], "citations": [], "qualifications": [],
            "justifications": []}


def valider(t):
    """Refuse tout fichier qui ne peut pas être relu et réécrit sans perte."""
    try:
        t.setdefault("attestations", [])  # fichiers créés avant les attestations
        t.setdefault("citations", [])  # et avant les sources
        t.setdefault("qualifications", [])  # et avant la nature des liens
        t.setdefault("justifications", [])  # et avant les contrôles de cohérence
        for l in t["links"]:
            l.setdefault("nature", "")
        for a in t["attestations"]:
            a.setdefault("other", "")
            a.setdefault("family", "")
        if t["format"] != FORMAT or t["schema_version"] != VERSION or set(t) != set(vide({})):
            raise Refus("ar_bad_work")
        if type(t["revision"]) is not int or not re.fullmatch(r"[0-9a-f]{64}", t["source"]["sha256"]):
            raise Refus("ar_bad_work")
        formes = {"people": {"id", "xref", "gedcom_sha256", "gedcom_ids", "clues"}, "added": {"id", "xref", "fields", "deceased"},
                  "links": {"child", "parent", "role", "replace", "nature"}, "corrections": {"person", "field", "original", "value"},
                  "conflicts": {"person", "field", "incoming"}, "attestations": {"child", "role", "source", "other", "family"},
                  "citations": {"id", "person", "kind", "parent", "other", "family", "citation"},
                  "qualifications": {"id", "child", "role", "parent", "family", "nature", "status", "date"},
                  "justifications": {"id", "rule", "q", "persons", "facts", "text", "date"}}
        for cle, champs in formes.items():
            if any(set(e) != champs for e in t[cle]):
                raise Refus("ar_bad_work")
        if any(set(a["fields"]) - set(CHAMPS) or not re.fullmatch(r"@\w+@", a["xref"]) for a in t["added"]):
            raise Refus("ar_bad_work")
        if any(l["role"] not in ROLES for l in t["links"]) or any(c["field"] not in CHAMPS for c in t["corrections"]):
            raise Refus("ar_bad_work")
        if any(a["role"] not in ROLES for a in t["attestations"]):
            raise Refus("ar_bad_work")
        if any(l["nature"] not in NATURES_SAISIES for l in t["links"]):
            raise Refus("ar_bad_work")
        if any(q["role"] not in ROLES or q["nature"] not in NATURES_SAISIES or q["status"] not in CERTITUDES_SAISIES
               or not isinstance(q["date"], str) for q in t["qualifications"]):
            raise Refus("ar_bad_work")
        for j in t["justifications"]:
            if (not all(isinstance(j[k], str) for k in ("id", "rule", "q", "facts", "text", "date"))
                    or not isinstance(j["persons"], list) or not all(isinstance(x, str) for x in j["persons"])):
                raise Refus("ar_bad_work")
        for e in t["citations"]:
            c = e["citation"]
            if (e["kind"] not in preuves.NATURES or set(c) != set(preuves.CHAMPS)
                    or preuves.saisir(c, lambda d: d) != c):
                raise Refus("ar_bad_work")
        textes = [v for a in t["added"] for v in a["fields"].values()] + [c["value"] for c in t["corrections"]]
        textes += [a["source"] for a in t["attestations"]]
        if any(not isinstance(v, str) or "\n" in v or "\r" in v for v in textes):
            raise Refus("ar_bad_work")
    except (KeyError, TypeError):
        raise Refus("ar_bad_work") from None
    return t


def copie_source(chemin, sha):
    """Copie privée de la source, à côté du fichier de travail : le fichier de l'utilisateur peut changer."""
    return chemin.parent / (chemin.name.removesuffix(".json") + ".sources") / (sha[:16] + ".ged")


def ecrire_atomique(chemin, brut):
    with tempfile.NamedTemporaryFile(dir=chemin.parent, prefix=".arbre-", delete=False) as f:
        f.write(brut)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, chemin)
    finally:
        pathlib.Path(f.name).unlink(missing_ok=True)


def garder_source(chemin, brut):
    sha = hashlib.sha256(brut).hexdigest()
    copie = copie_source(chemin, sha)
    copie.parent.mkdir(exist_ok=True)
    if not copie.exists():
        ecrire_atomique(copie, brut)
    return sha


class Travail:
    def __init__(self, chemin):
        self.chemin = pathlib.Path(chemin)
        self.avant = carnet.octets(self.chemin)
        try:
            self.t = valider(json.loads(self.avant.decode("utf-8")))
        except ValueError:
            raise Refus("ar_bad_work") from None
        self.brut = carnet.octets(copie_source(self.chemin, self.t["source"]["sha256"]))
        if hashlib.sha256(self.brut).hexdigest() != self.t["source"]["sha256"]:
            raise Refus("ar_source_changed", file=self.chemin)
        self.base = Gedcom(self.brut)

    @classmethod
    def creer(cls, chemin, gedcom):
        chemin, gedcom = pathlib.Path(chemin), pathlib.Path(gedcom)
        brut = carnet.octets(gedcom)
        Gedcom(brut)  # refuse avant de créer quoi que ce soit
        if chemin.exists():
            raise Refus("nb_exists", file=chemin)
        sha = garder_source(chemin, brut)
        source = {"file": gedcom.name, "sha256": sha, "modified": disque.modification_gedcom(gedcom)}
        carnet.creer_fichier(chemin, carnet.encoder(vide(source)))
        return cls(chemin)

    def enregistrer(self, nouveau):
        """Remplace le fichier de travail après copie de la révision précédente ; refuse s'il a changé."""
        valider(nouveau)
        nouveau["revision"] = self.t["revision"] + 1
        brut = carnet.encoder(nouveau)
        if len(brut) > carnet.TAILLE_MAX:
            raise Refus("nb_too_big", file=self.chemin)
        with carnet.verrou(self.chemin):
            copie = carnet.sauvegarder(self.chemin, self.avant, self.t["revision"])
            if carnet.octets(self.chemin) != self.avant:
                raise Refus("nb_changed", file=self.chemin)
            ecrire_atomique(self.chemin, brut)
        self.__init__(self.chemin)
        return copie


# --- Application des ajouts et corrections -----------------------------------

def references(t, base_personnes, ids=None):
    """Identifiant stable -> référence GEDCOM, pour les personnes de la source retrouvées sans ambiguïté."""
    fiches = [p for p in t["people"] if ids is None or p["id"] in ids]
    return {k: l[0] for k, (sur, l) in carnet.correspondances({"people": fiches}, base_personnes).items() if sur}


def appliquer(base, t):
    """(GEDCOM enrichi, identifiant -> référence, entrées en attente). La source n'est pas touchée."""
    doc, attente = copy.deepcopy(base), []
    refs = references(t, personnes_de(base))
    for a in t["added"]:
        xref = a["xref"] if a["xref"] not in doc.index() else doc.nouveau_xref("A")
        bloc = [doc.ligne(0, "INDI", xref=xref)]
        doc.ajouter_bloc(bloc)
        for champ in CHAMPS:
            if a["fields"].get(champ):
                doc.ecrire(bloc, champ, a["fields"][champ])
        if a["deceased"] and not doc.premier(bloc, "DEAT"):
            bloc.append(doc.ligne(1, "DEAT", "Y"))
        bloc.append(doc.ligne(1, "_UID", a["id"]))
        refs[a["id"]] = xref
    individus = doc.index("INDI")
    for c in t["corrections"]:
        if refs.get(c["person"]) in individus:
            doc.ecrire(individus[refs[c["person"]]], c["field"], c["value"])
        else:
            attente.append(("correction", c))
    for l in t["links"]:
        enfant, parent = refs.get(l["child"]), refs.get(l["parent"])
        if enfant not in individus or parent not in individus:
            attente.append(("link", l))
            continue
        tag = ROLES[l["role"]]
        fam, bloc = doc.famille_du_lien(enfant, tag, parent, l["nature"])
        occupant = doc.pointeurs(bloc, tag)
        if occupant and occupant[0] != parent:
            if not l["replace"]:
                attente.append(("link", l))
                continue
            k = doc.premier(bloc, tag)[0]
            bloc[k] = doc.ligne(1, tag, parent)
            ancien = individus.get(occupant[0])
            if ancien and (s := next((e for e in doc.enfants(ancien, 1, len(ancien), 1) if e[2] == "FAMS" and e[3] == fam), None)):
                del ancien[s[0]:s[1]]
        doc.ajouter_lien(bloc, tag, parent)
        doc.ajouter_lien(individus[parent], "FAMS", fam)
        if l["nature"]:
            doc.noter_lien(enfant, fam, tag, l["nature"])
    for a in t["attestations"]:
        enfant = refs.get(a["child"])
        if enfant not in individus:
            attente.append(("attestation", a))
            continue
        tag, autre = ROLES[a["role"]], refs.get(a["other"]) if a["other"] else ""
        fam = None if autre is None else doc.famille_attestee(individus, enfant, tag, autre, a["family"])
        if fam is None:
            attente.append(("attestation", a))
            continue
        doc.attester(individus, enfant, tag, a["source"], fam)
    # Dans l'ordre de saisie : la dernière précision l'emporte, les précédentes restent l'historique.
    for q in t["qualifications"]:
        cible = cible_qualification(doc, refs, q)
        if cible is None:
            attente.append(("qualification", q))
        else:
            doc.noter_lien(cible[0], cible[1], ROLES[q["role"]], q["nature"], q["status"])
    for e in t["citations"]:
        cible = cible_citation(doc, refs, e)
        if cible is None or not preuves.citer(doc, cible[1], e["kind"], e["citation"], cible[2]):
            attente.append(("citation", e))
    return doc, refs, attente


def familles_du_fait(doc, xref, kind, parent, autre):
    """Familles d'une personne compatibles avec une filiation ou un mariage."""
    individus, familles = doc.index("INDI"), doc.index("FAM")
    liste = [f for f in doc.pointeurs(individus[xref], "FAMS" if kind == "marriage" else "FAMC") if f in familles]
    if kind == "marriage":
        return [f for f in liste if not autre or autre in doc.pointeurs(familles[f], "HUSB") + doc.pointeurs(familles[f], "WIFE")]
    autre_role = "WIFE" if kind == "father" else "HUSB"
    return [f for f in liste if parent in doc.pointeurs(familles[f], preuves.FILIATIONS[kind])
            and (not autre or autre in doc.pointeurs(familles[f], autre_role))]


def cible_citation(doc, refs, e):
    """(référence, bloc qui porte le fait, famille) d'une citation ; None si elle reste en attente.

    Une preuve de filiation ne passe jamais à un autre parent, ni à une famille qu'on ne peut pas désigner."""
    xref = refs.get(e["person"])
    if xref not in doc.index("INDI"):
        return None
    if e["kind"] not in preuves.FILIATIONS and e["kind"] != "marriage":
        return xref, doc.index("INDI")[xref], ""
    parent, autre = (refs.get(e[k]) if e[k] else "" for k in ("parent", "other"))
    if parent is None or autre is None:
        return None
    possibles = familles_du_fait(doc, xref, e["kind"], parent, autre)
    if e["family"]:
        possibles = [f for f in possibles if f == e["family"]]
    if len(possibles) != 1:
        return None
    famille = possibles[0]
    return (xref, doc.index("FAM")[famille], famille) if e["kind"] == "marriage" else (xref, doc.index("INDI")[xref], famille)


def cible_qualification(doc, refs, q):
    """(enfant, famille) du lien précisé ; None s'il ne peut plus être désigné avec certitude."""
    enfant, parent = refs.get(q["child"]), refs.get(q["parent"])
    if enfant not in doc.index("INDI") or parent is None:
        return None
    possibles = familles_du_fait(doc, enfant, q["role"], parent, "")
    if q["family"]:
        possibles = [f for f in possibles if f == q["family"]]
    return (enfant, possibles[0]) if len(possibles) == 1 else None


def historique(t, identite):
    """Les précisions successives apportées aux liens d'une personne, de la plus ancienne à la dernière."""
    return [q for q in t["qualifications"] if q["child"] == identite]


def locales(doc, refs, t):
    """Citations du fichier de travail placées dans l'arbre, pour les reconnaître à l'affichage."""
    return [(c[0], e["kind"], c[2], e["citation"], e["id"]) for e in t["citations"] if (c := cible_citation(doc, refs, e))]


def dossier_pieces(chemin):
    return chemin.parent / (chemin.name.removesuffix(".json") + ".pieces")


def preparer_piece(chemin, nom, contenu):
    """(référence relative à écrire, chemin de la copie) d'un fichier joint. Rien n'est écrit ici."""
    extension = pathlib.PurePosixPath(nom.replace("\\", "/")).suffix.lower()
    if extension not in preuves.FORMATS or not 0 < len(contenu) <= preuves.TAILLE_PIECE:
        raise Refus("ar_bad_piece", formats=" ".join(preuves.FORMATS), size=preuves.TAILLE_PIECE // 1_000_000)
    copie = dossier_pieces(chemin) / (hashlib.sha256(contenu).hexdigest()[:16] + extension)
    return copie.relative_to(chemin.parent).as_posix(), copie


def garder_piece(copie, contenu):
    """Une même pièce jointe deux fois n'est gardée qu'une fois."""
    copie.parent.mkdir(exist_ok=True)
    if not copie.exists():
        ecrire_atomique(copie, contenu)


def fiche(t, base_personnes, xref, refs):
    """Identifiant stable d'une personne de l'arbre enrichi, créé au besoin pour une personne de la source."""
    # La référence d'un ajout peut avoir changé à l'application : `refs` fait foi.
    for a in t["added"]:
        if refs.get(a["id"], a["xref"]) == xref:
            return a["id"]
    for k, v in references(t, base_personnes).items():
        if v == xref:
            return k
    if xref not in base_personnes:
        raise Refus("ar_unknown_person", value=xref)
    identite = str(uuid.uuid4())
    t["people"].append(carnet.fiche_personne(base_personnes, xref, identite, carnet.identifiants_uniques(base_personnes)))
    return identite


def ascendants(personnes, i):
    vus, file = set(), [i]
    while file:
        for q in disque.tous_parents(personnes[file.pop()]):
            if q not in vus:
                vus.add(q)
                file.append(q)
    return vus


def homonymes(personnes, prenoms, nom):
    mots = set(plat(prenoms + " " + nom).split())
    return [i for i, p in personnes.items() if mots and mots == set(plat(p["nom"]).split())]


class Plan:
    """Modification préparée sur une copie ; rien n'est écrit avant `travail.enregistrer(plan.t)`."""

    def __init__(self, travail):
        self.travail, self.t = travail, copy.deepcopy(travail.t)
        self.piece = None  # (copie, contenu) d'un fichier joint, écrit à l'enregistrement
        self.base_personnes = personnes_de(travail.base)
        self.doc, self.refs, _ = appliquer(travail.base, self.t)
        self.personnes = personnes_de(self.doc)

    def verifier_case(self, enfant, role, nature=""):
        if enfant not in self.personnes:
            raise Refus("ar_unknown_person", value=enfant)
        if role not in ROLES:
            raise Refus("ar_bad_value", field="role")
        if nature not in NATURES_SAISIES:
            raise Refus("ar_bad_value", field="nature")
        parents = disque.parents_de(self.personnes[enfant], nature == "adopted")
        if any(self.personnes[q]["sexe"] == SEXES[role] for q in parents):
            raise Refus("ar_occupied", name=self.personnes[enfant]["nom"])

    def fratrie(self, enfant):
        """Les autres enfants de la famille que le dernier lien complète reçoivent aussi ce parent."""
        doc, refs, _ = appliquer(self.travail.base, self.t)
        l = self.t["links"][-1]
        parent, familles = refs.get(l["parent"]), doc.index("FAM")
        return [x for f in doc.pointeurs(doc.index("INDI")[enfant], "FAMC")
                if f in familles and parent in doc.pointeurs(familles[f], ROLES[l["role"]])
                for x in doc.pointeurs(familles[f], "CHIL") if x != enfant and x in self.personnes]

    def relier(self, enfant, role, parent, nature=""):
        self.verifier_case(enfant, role, nature)
        if parent not in self.personnes:
            raise Refus("ar_unknown_person", value=parent)
        if parent == enfant or enfant in ascendants(self.personnes, parent):
            raise Refus("ar_cycle")
        if self.personnes[parent]["sexe"] not in ("", SEXES[role]):
            raise Refus("ar_sex")
        self.t["links"].append({"child": fiche(self.t, self.base_personnes, enfant, self.refs),
                                "parent": fiche(self.t, self.base_personnes, parent, self.refs), "role": role,
                                "replace": False, "nature": nature})
        # L'attestation de l'autre rôle suit la famille que ce lien complète.
        lien = self.t["links"][-1]
        for a in self.t["attestations"]:
            if nature != "adopted" and a["child"] == lien["child"] and a["role"] != role and not a["other"]:
                a["other"] = lien["parent"]
        return self

    def qualifier(self, enfant, role, nature="", certitude="", adoptive=None):
        """Nature (biologique ou adoptive) et certitude d'un lien existant, ajoutées à son historique."""
        parent, p = self.parent_affiche(enfant, role, adoptive)
        if nature not in NATURES_SAISIES or certitude not in CERTITUDES_SAISIES:
            raise Refus("ar_bad_value", field="nature")
        liens = p.get("adoptive", {}).get("liens", {}) if adoptive and p.get("vue") != "adopted" else p.get("liens", {})
        avant = liens.get(NUMEROS[role], {"nature": "", "certitude": ""})
        if (not nature or nature == avant["nature"]) and (not certitude or certitude == (avant["certitude"] or "unknown")):
            raise Refus("nb_nothing")
        individus, familles = self.doc.index("INDI"), self.doc.index("FAM")
        famille = avant.get("famille") or next(iter(familles_du_fait(self.doc, enfant, role, parent, "")), "")
        entree = {"id": str(uuid.uuid4()), "child": fiche(self.t, self.base_personnes, enfant, self.refs), "role": role,
                  "parent": fiche(self.t, self.base_personnes, parent, self.refs),
                  "family": famille if famille in self.travail.base.index("FAM") else "",
                  "nature": "" if nature == avant["nature"] else nature, "status": certitude,
                  "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
        self.t["qualifications"].append(entree)
        if ("qualification", entree) in appliquer(self.travail.base, self.t)[2]:
            raise Refus("ar_which_union")
        return self

    def parent_affiche(self, enfant, role, adoptive=None):
        """(parent, personne) du lien désigné ; `adoptive` None : la filiation affichée par défaut."""
        if enfant not in self.personnes:
            raise Refus("ar_unknown_person", value=enfant)
        if role not in ROLES:
            raise Refus("ar_bad_value", field="role")
        p = self.personnes[enfant]
        parents = p["parents"] if adoptive is None else disque.parents_de(p, adoptive)
        parent = next((q for q in parents if self.personnes[q]["sexe"] == SEXES[role]), "")
        if not parent:
            raise Refus("ar_no_link")
        return parent, p

    def ajouter(self, enfant, role, champs, deceased=True, homonyme_distinct=False, nature=""):
        self.verifier_case(enfant, role, nature)
        champs = {c: valeur_propre(c, v) for c, v in champs.items() if c in CHAMPS}
        champs = {c: v for c, v in champs.items() if v}
        champs["sex"] = "M" if role == "father" else "F"
        if not (champs.get("given") or champs.get("surname")):
            raise Refus("ar_name_needed")
        deja = homonymes(self.personnes, champs.get("given", ""), champs.get("surname", ""))
        if deja and not homonyme_distinct:
            raise Refus("ar_namesake", list=", ".join(f"{i} {self.personnes[i]['nom']} {self.personnes[i].get('nDATE', '')}".strip() for i in deja))
        xref = self.doc.nouveau_xref("A")
        while any(a["xref"] == xref for a in self.t["added"]):
            xref = f"@A{int(xref[2:-1]) + 1}@"
        identite = str(uuid.uuid4())
        self.t["added"].append({"id": identite, "xref": xref, "fields": champs, "deceased": bool(deceased)})
        self.t["links"].append({"child": fiche(self.t, self.base_personnes, enfant, self.refs), "parent": identite,
                                "role": role, "replace": False, "nature": nature})
        return self

    def attester(self, enfant, role, source):
        """Parent inconnu d'après un acte : la provenance est exigée, un nom ou un décès ne prouvent rien."""
        self.verifier_case(enfant, role)
        source = " ".join(source.split()) if isinstance(source, str) else ""
        if not source or len(source) > 200 or source.startswith("@") or any(ord(c) < 32 for c in source):
            raise Refus("ar_proof_needed")
        return self._noter_attestation(enfant, role, source)

    def retirer_attestation(self, enfant, role):
        if enfant not in self.personnes or role not in ROLES:
            raise Refus("ar_unknown_person", value=enfant)
        if ("1" if role == "father" else "2") not in self.personnes[enfant].get("attest", {}):
            raise Refus("nb_nothing")
        return self._noter_attestation(enfant, role, "")

    def _noter_attestation(self, enfant, role, source):
        identite = fiche(self.t, self.base_personnes, enfant, self.refs)
        sexe = "F" if role == "father" else "M"
        q = next((q for q in self.personnes[enfant]["parents"] if self.personnes[q]["sexe"] == sexe), None)
        autre = fiche(self.t, self.base_personnes, q, self.refs) if q else ""
        # La famille affichée, si la source la porte déjà ("" : elle sera créée à l'application).
        individus, familles = self.doc.index("INDI"), self.doc.index("FAM")
        siennes = [f for f in self.doc.pointeurs(individus[enfant], "FAMC") if f in familles]
        lecture = lecture_de(self.doc)
        siennes = [f for f in siennes if self.doc.eligible(lecture, enfant, f, ROLES[role])]
        affichee = next((f for f in siennes if self.doc.pointeurs(familles[f], "HUSB") + self.doc.pointeurs(familles[f], "WIFE")),
                        next((f for f in siennes if f in self.doc.attestees(individus[enfant])), siennes[0] if siennes else ""))
        famille = affichee if affichee in self.travail.base.index("FAM") else ""
        cle = (identite, role, autre, famille)
        self.t["attestations"] = [a for a in self.t["attestations"]
                                  if (a["child"], a["role"], a["other"], a["family"]) != cle]
        self.t["attestations"].append({"child": identite, "role": role, "source": source,
                                       "other": autre, "family": famille})
        return self

    def citer(self, xref, kind, saisie, conjoint="", adoptive=None):
        """Attache une source (et ses pièces) à un événement ou à une filiation de cette personne."""
        if xref not in self.personnes:
            raise Refus("ar_unknown_person", value=xref)
        if kind not in preuves.NATURES:
            raise Refus("ar_bad_value", field="target")
        c = preuves.saisir(saisie, date_gedcom)
        individus, familles = self.doc.index("INDI"), self.doc.index("FAM")
        parent = autre = famille = ""
        if kind in preuves.FILIATIONS:
            parent, p = self.parent_affiche(xref, kind, adoptive)
            autre = next((q for q in (p["parents"] if adoptive is None else disque.parents_de(p, adoptive)) if q != parent), "")
        elif kind == "marriage":
            unions = {f: next((q for q in self.doc.pointeurs(familles[f], "HUSB") + self.doc.pointeurs(familles[f], "WIFE")
                               if q != xref), "") for f in self.doc.pointeurs(individus[xref], "FAMS") if f in familles}
            if conjoint:
                unions = {f: q for f, q in unions.items() if q == conjoint}
            if len(unions) != 1:
                raise Refus("ar_which_union" if unions else "ar_no_link")
            famille, autre = next(iter(unions.items()))
        elif kind not in preuves.CREABLES and not preuves.structures(self.doc, individus[xref], kind):
            raise Refus("ar_no_event")
        if famille == "" and parent:
            famille = next(iter(familles_du_fait(self.doc, xref, kind, parent, autre)), "")
        identite = lambda x: fiche(self.t, self.base_personnes, x, self.refs) if x else ""
        entree = {"id": str(uuid.uuid4()), "person": identite(xref), "kind": kind, "parent": identite(parent),
                  "other": identite(autre),
                  # Une famille créée par un ajout n'a pas de référence stable dans la source.
                  "family": famille if famille in self.travail.base.index("FAM") else "", "citation": c}
        cle = lambda e: (e["person"], e["kind"], e["parent"], e["other"], e["family"], preuves.normalisee(e["citation"]))
        if any(cle(e) == cle(entree) for e in self.t["citations"]):
            raise Refus("nb_nothing")
        self.t["citations"].append(entree)
        self.verifier_citation(entree)
        return self

    def verifier_citation(self, entree):
        doc, _, attente = appliquer(self.travail.base, self.t)
        doc.octets()  # refuse un texte que le codage du fichier ne peut pas écrire
        if ("citation", entree) in attente:
            raise Refus("ar_which_union")

    def retirer_citation(self, identite):
        """Retire un rattachement ajouté ici ; les citations du GEDCOM d'origine ne sont pas effacées."""
        reste = [e for e in self.t["citations"] if e["id"] != identite]
        if len(reste) == len(self.t["citations"]):
            raise Refus("nb_nothing")
        self.t["citations"] = reste
        return self

    def justifier(self, cle, texte):
        """Explique un constat de cohérence. Il reste affiché ; les justifications précédentes aussi."""
        import coherence
        if not isinstance(texte, str) or not texte.strip() or len(texte) > 1000 or any(ord(c) < 32 and c not in "\r\n\t" for c in texte):
            raise Refus("ar_reason_needed")
        constat = next((c for c in coherence.constats(self.doc) if c["key"] == cle), None)
        if constat is None:
            raise Refus("ar_unknown_finding", value=cle)
        ids = {x: fiche(self.t, self.base_personnes, x, self.refs) for x in constat["persons"]}
        qualificatif = constat["q"]
        for x, identite in ids.items():
            qualificatif = qualificatif.replace(x, identite)
        self.t["justifications"].append({"id": str(uuid.uuid4()), "rule": constat["rule"], "q": qualificatif,
                                         "persons": list(ids.values()), "facts": coherence.empreinte(constat),
                                         "text": " ".join(texte.split()),
                                         "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
        return self

    def modifier(self, xref, champs):
        individus = self.doc.index("INDI")
        if xref not in individus:
            raise Refus("ar_unknown_person", value=xref)
        identite = fiche(self.t, self.base_personnes, xref, self.refs)
        ajout = next((a for a in self.t["added"] if a["id"] == identite), None)
        self.changes = []
        for champ, saisie in champs.items():
            if champ not in CHAMPS:
                raise Refus("ar_bad_value", field=champ)
            ancien = self.doc.champ(individus[xref], champ)
            # Une valeur importée que la saisie ne change pas reste telle quelle, même hors norme.
            if saisie == ancien:
                continue
            v = valeur_propre(champ, saisie)
            if v == ancien:
                continue
            self.changes.append((champ, ancien, v))
            if ajout:
                ajout["fields"][champ] = v
                continue
            c = next((c for c in self.t["corrections"] if c["person"] == identite and c["field"] == champ), None)
            self.t["conflicts"] = [k for k in self.t["conflicts"] if (k["person"], k["field"]) != (identite, champ)]
            if c is None:
                self.t["corrections"].append({"person": identite, "field": champ, "original": ancien, "value": v})
            elif v == c["original"]:
                self.t["corrections"].remove(c)
            else:
                c["value"] = v
        if not self.changes:
            raise Refus("nb_nothing")
        return self


# --- Mise à jour depuis un nouvel export --------------------------------------

def valeurs_de(doc):
    individus = doc.index("INDI")
    return {x: {c: doc.champ(b, c) for c in CHAMPS} for x, b in individus.items()}


def apparier(avant, apres, meme_fichier=False):
    """(ancienne référence -> nouvelle, candidats). Identité du carnet, complétée par la filiation :
    le même nom à la place de père ou de mère d'un enfant déjà reconnu désigne la même personne,
    même si ses dates ont changé. Un nom ou une référence seuls ne suffisent jamais."""
    uniques = carnet.identifiants_uniques(avant)
    fiches = [carnet.fiche_personne(avant, i, i, uniques) for i in avant]
    if not meme_fichier:
        for f in fiches:
            f["gedcom_sha256"] = ""
    trouves = carnet.correspondances({"people": fiches}, apres)
    paires = {i: l[0] for i, (sur, l) in trouves.items() if sur}
    change = True
    while change:
        change, pris = False, set(paires.values())
        for enfant, nouveau in list(paires.items()):
            for q in disque.tous_parents(avant[enfant]):
                if q in paires:
                    continue
                memes = [x for x in disque.tous_parents(apres[nouveau]) if x not in pris and apres[x]["sexe"] == avant[q]["sexe"]
                         and plat(apres[x]["nom"]) == plat(avant[q]["nom"]) and plat(avant[q]["nom"])]
                if len(memes) == 1 and not (avant[q].get("uids") and apres[memes[0]].get("uids")):
                    paires[q] = memes[0]
                    pris.add(memes[0])
                    change = True
    return paires, {i: l for i, (_, l) in trouves.items()}


def mettre_a_jour(travail, brut, meme=None, distinct=(), choix=None, *, date_gedcom=None):
    """Prépare la mise à jour : (travail proposé, bilan). Rien n'est écrit.

    meme : {identifiant: référence du nouveau fichier} ; distinct : ajouts à garder à part de tout importé ;
    choix : {"identifiant.champ" ou "identifiant.father|mother": "local" | "imported"}.
    """
    meme, choix, distinct = dict(meme or {}), dict(choix or {}), set(distinct)
    # Au-delà de la limite de lecture, l'arbre ne se rouvrirait plus : refus avant toute écriture.
    if len(brut) > carnet.TAILLE_MAX:
        raise Refus("ar_too_big", size=carnet.TAILLE_MAX // 1_000_000)
    nouveau = Gedcom(brut)
    ancien_t, t = travail.t, copy.deepcopy(travail.t)
    avant, apres = personnes_de(travail.base), personnes_de(nouveau)
    if not apres:
        raise Refus("ar_truncated")
    if set(meme.values()) - set(apres) or len(set(meme.values())) != len(meme):
        raise Refus("ar_unknown_person", value=", ".join(meme.values()))
    sha = hashlib.sha256(brut).hexdigest()
    bilan = {"new": [], "absent": [], "changed": [], "parents": [], "undecided": [], "conflicts": [],
             "merged": [], "same_file": sha == t["source"]["sha256"]}
    valeurs_avant, valeurs_apres = valeurs_de(travail.base), valeurs_de(nouveau)

    # Correspondance de toutes les personnes de l'ancienne source avec le nouvel export.
    paires, candidats_de = apparier(avant, apres, bilan["same_file"])
    # Les personnes suivies, avec leurs valeurs d'origine puis corrigées.
    refs_avant = references(t, avant)
    corrigees = personnes_de(appliquer(travail.base, t)[0])
    suivies = {}
    for p in t["people"]:
        ident = p["id"]
        i = refs_avant.get(ident)
        if ident in meme:
            suivies[ident] = meme[ident]
        elif i in paires:
            suivies[ident] = paires[i]
        else:
            fp = p if not i else {**carnet.fiche_personne(corrigees, i, ident, {}), "gedcom_ids": p["gedcom_ids"], "gedcom_sha256": ""}
            sur, candidats = carnet.correspondances({"people": [fp]}, apres)[ident]
            if sur:
                suivies[ident] = candidats[0]
            else:
                candidats = candidats or candidats_de.get(i, [])
                if candidats and ident not in distinct:
                    bilan["undecided"].append((ident, p["clues"]["name"], candidats))
    if not paires:
        raise Refus("ar_other_tree")

    pris = set(suivies.values())
    bilan["new"] = [x for x in apres if x not in set(paires.values()) | pris]
    bilan["absent"] = [avant[i]["nom"] for i in avant if i not in paires and not candidats_de[i]]
    for i, j in paires.items():
        bilan["changed"] += [(apres[j]["nom"], c, valeurs_avant[i][c], valeurs_apres[j][c])
                             for c in CHAMPS if valeurs_avant[i][c] != valeurs_apres[j][c]]
        a = {paires.get(q, q) for q in disque.tous_parents(avant[i])}
        if a != set(disque.tous_parents(apres[j])):
            bilan["parents"].append(apres[j]["nom"])

    # Ajouts manuels réapparus dans le nouvel export : rapprochement, jamais de doublon.
    nouveaux_uids = carnet.identifiants_uniques(apres)
    enrichis = personnes_de(appliquer(travail.base, ancien_t)[0])
    for a in list(t["added"]):
        ident = a["id"]
        nom = " ".join(v for v in (a["fields"].get("given"), a["fields"].get("surname")) if v)
        j = meme.get(ident) or (None if ident in distinct else nouveaux_uids.get("UID:" + ident))
        if j is None:
            candidats = [x for x in homonymes(apres, a["fields"].get("given", ""), a["fields"].get("surname", "")) if x not in pris]
            if candidats and ident not in distinct:
                bilan["undecided"].append((ident, nom, candidats))
            continue
        pris.add(j)
        bilan["merged"].append((ident, nom, j))
        bilan["new"] = [x for x in bilan["new"] if x != j]
        t["added"].remove(a)
        t["people"].append(carnet.fiche_personne(apres, j, ident, nouveaux_uids))
        suivies[ident] = j
        for champ, v in a["fields"].items():
            recu = valeurs_apres[j][champ]
            if v and recu != v:
                t["corrections"].append({"person": ident, "field": champ, "original": "", "value": v})
                if recu:
                    t["conflicts"].append({"person": ident, "field": champ, "incoming": recu})

    # Corrections : comparaison de l'origine, de la saisie locale et de la valeur reçue.
    for c in list(t["corrections"]):
        j = suivies.get(c["person"])
        if j is None:
            continue
        recu = valeurs_apres[j][c["field"]]
        cle = (c["person"], c["field"])
        t["conflicts"] = [k for k in t["conflicts"] if (k["person"], k["field"]) != cle]
        if recu == c["value"]:
            t["corrections"].remove(c)
            continue
        if recu == c["original"]:
            continue
        decision = choix.get(".".join(cle))
        if decision == "imported":
            t["corrections"].remove(c)
        elif decision == "local":
            c["original"] = recu
        else:
            # La correction locale reste en place tant que le conflit est ouvert.
            t["conflicts"].append({"person": c["person"], "field": c["field"], "incoming": recu})
            bilan["conflicts"].append((c["person"], apres[j]["nom"], c["field"], c["original"], c["value"], recu))

    # Fiches rafraîchies sur la nouvelle source ; les introuvables restent telles quelles, en attente.
    nouvelle_sha = carnet.signature(apres)
    for k, p in enumerate(t["people"]):
        if p["id"] in suivies:
            t["people"][k] = carnet.fiche_personne(apres, suivies[p["id"]], p["id"], nouveaux_uids)
        else:
            t["people"][k] = {**p, "gedcom_sha256": "", "xref": ""} if p["gedcom_sha256"] != nouvelle_sha else p

    # Liens manuels : déjà présents, compatibles, ou en désaccord avec le nouvel export.
    ajoutes = {a["id"] for a in t["added"]}
    for l in list(t["links"]):
        enfant = suivies.get(l["child"])
        # Un parent manuel encore à rapprocher n'ouvre pas un second désaccord.
        if enfant is None or any(u[0] == l["parent"] for u in bilan["undecided"]):
            continue
        recus = (disque.parents_de(apres[enfant], l["nature"] == "adopted") if l["nature"] else apres[enfant]["parents"])
        recu = next((q for q in recus if apres[q]["sexe"] == SEXES[l["role"]]), None)
        if recu is None:
            continue
        if recu == suivies.get(l["parent"]):
            t["links"].remove(l)
            continue
        cle = f"{l['child']}.{l['role']}"
        if choix.get(cle) == "imported":
            t["links"].remove(l)
        elif choix.get(cle) == "local":
            l["replace"] = True
        else:
            nom = enrichis.get(references_locales(ancien_t, avant, l["parent"]), {}).get("nom", "?")
            bilan["undecided"].append((cle, apres[enfant]["nom"], ["local: " + nom, "imported: " + apres[recu]["nom"]]))
    ancien, refs_ancien, _ = appliquer(travail.base, ancien_t)
    enrichi, refs_nouveau, _ = appliquer(nouveau, {**t, "attestations": [], "citations": [], "qualifications": []})
    for q in t["qualifications"]:
        enfant = suivies.get(q["child"]) or refs_nouveau.get(q["child"])
        parent = suivies.get(q["parent"]) or refs_nouveau.get(q["parent"])
        if enfant is None or not q["family"]:
            continue
        q["family"] = "?" if parent is None else retrouver_famille(
            ancien, nouveau, {"family": q["family"], "role": q["role"]}, refs_ancien.get(q["child"]), enfant,
            None, "", paires, bilan["same_file"])
        if q["family"] == "?":
            bilan["parents"].append(apres[enfant]["nom"] + " ⚠" if enfant in apres else "⚠")
    for e in list(t["citations"]):
        xref = suivies.get(e["person"]) or refs_nouveau.get(e["person"])
        if xref is None:
            continue
        if e["family"]:
            autre = "other" if e["kind"] == "marriage" or e["other"] else None
            recu = (suivies.get(e["other"]) or refs_nouveau.get(e["other"])) if e["other"] else ""
            if autre and recu is None:
                e["family"] = "?"
            else:
                e["family"] = retrouver_famille(
                    ancien, nouveau, {"family": e["family"], "role": e["kind"]}, refs_ancien.get(e["person"]), xref,
                    refs_ancien.get(e["other"]), recu, paires, bilan["same_file"])
            if e["family"] == "?":
                bilan["parents"].append(apres[xref]["nom"] + " ⚠" if xref in apres else "⚠")
        # Déjà dans la nouvelle source, sur le même fait : pas de doublon.
        cible = cible_citation(enrichi, refs_nouveau, e)
        if cible and preuves.porte(enrichi, cible[1], e["kind"], cible[2], e["citation"]):
            t["citations"].remove(e)
    for a in list(t["attestations"]):
        enfant = suivies.get(a["child"])
        if enfant is None:
            continue
        if a["family"]:
            autre = (suivies.get(a["other"]) or refs_nouveau.get(a["other"])) if a["other"] else ""
            a["family"] = "?" if autre is None else retrouver_famille(
                ancien, nouveau, a, refs_ancien.get(a["child"]), enfant, refs_ancien.get(a["other"]), autre,
                paires, bilan["same_file"])
            if a["family"] == "?":
                bilan["parents"].append(apres[enfant]["nom"] + " ⚠")
        # Reprise par la source : seulement si la famille visée porte elle-même cette provenance.
        individus = enrichi.index("INDI")
        if a["family"] != "?" and enfant in individus and enrichi.porte(
                individus[enfant], a["family"], ROLES[a["role"]], a["source"]):
            t["attestations"].remove(a)
    bilan["pending_additions"] = len(ajoutes)
    date_gedcom = disque.horodatage_gedcom(date_gedcom)
    if date_gedcom is None and bilan["same_file"]:
        date_gedcom = t["source"].get("modified")
    t["source"] = {"file": t["source"]["file"], "sha256": sha}
    if date_gedcom is not None:
        t["source"]["modified"] = date_gedcom
    # Un parent identifié dans la famille attestée : signalé, l'attestation et sa provenance restent.
    enrichi = personnes_de(appliquer(nouveau, t)[0])
    for p in enrichi.values():
        presents = {"2" if enrichi[q]["sexe"] == "F" else "1" for q in p["parents"]}
        if presents & set(p.get("attest", {})):
            bilan["parents"].append(p["nom"] + " ⚠")
    return t, bilan, suivies


def retrouver_famille(ancien, nouveau, a, enfant_avant, enfant, autre_avant, autre, paires, meme_fichier):
    """Référence, dans la nouvelle source, de la famille d'une attestation ; "?" si elle n'est pas certaine."""
    if a["family"] == "?" or meme_fichier:
        return a["family"]
    # Filiation (father, mother) : les familles de l'enfant. Mariage : celles de l'époux.
    lien, roles = (("FAMS", ("HUSB", "WIFE")) if a["role"] == "marriage"
                   else ("FAMC", ("WIFE" if a["role"] == "father" else "HUSB",)))

    def possibles(doc, qui, parent):
        individus, familles = doc.index("INDI"), doc.index("FAM")
        return [f for f in doc.pointeurs(individus[qui], lien) if f in familles
                and (not parent or any(parent in doc.pointeurs(familles[f], r) for r in roles))] if qui in individus else []

    def signature(doc, f, traduire):
        bloc = doc.index("FAM")[f]
        membres = tuple(sorted((tag, traduire.get(x, "?" + x)) for tag in ("HUSB", "WIFE", "CHIL")
                               for x in doc.pointeurs(bloc, tag)))
        mariage = tuple((nom, v) for k, j, tag, _ in doc.enfants(bloc, 1, len(bloc), 1) if tag == "MARR"
                        for _, _, nom, v in doc.enfants(bloc, k + 1, j, 2) if nom in ("DATE", "PLAC"))
        return membres, mariage

    anciennes, recues = possibles(ancien, enfant_avant, autre_avant), possibles(nouveau, enfant, autre)
    if len(anciennes) == 1 and len(recues) == 1:
        return recues[0]
    if a["family"] not in anciennes:
        return "?"
    voulue = signature(ancien, a["family"], paires)
    memes = [f for f in recues if signature(nouveau, f, {x: x for x in paires.values()}) == voulue]
    unique = sum(signature(ancien, f, paires) == voulue for f in anciennes) == 1
    return memes[0] if unique and len(memes) == 1 else "?"


def references_locales(t, avant, identite):
    a = next((a for a in t["added"] if a["id"] == identite), None)
    return a["xref"] if a else references(t, avant, {identite}).get(identite)


def suivre_references(ancien_doc, nouveau_doc, forcees=None):
    """Ancienne référence -> nouvelle, pour les réglages et le carnet. Seules les correspondances sûres."""
    paires = apparier(personnes_de(ancien_doc), personnes_de(nouveau_doc))[0]
    paires.update(forcees or {})
    return paires


# --- Export ------------------------------------------------------------------

def chemin_local_absolu(valeur):
    """Chemin qui décrit la machine de l'auteur : absolu, lecteur Windows, partage, dossier personnel,
    remontée par « .. » ou adresse autre que http(s). Une adresse avec identifiants compte aussi."""
    v = valeur.replace("\\", "/")
    if re.match(r"(?i)https?://", v):
        return "@" in v.split("/")[2]
    return v.startswith(("/", "~")) or bool(re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", v)) or ".." in v.split("/")


def est_restreint(doc, bloc, debut, fin, niveau):
    return any(tag == "RESN" and {m.strip().lower() for m in v.split(",")} & {"privacy", "confidential"}
               for _, _, tag, v in doc.enfants(bloc, debut, fin, niveau))


def restreindre(doc):
    """Retire, avant une sortie publique, les faits marqués « RESN privacy » ou « confidential » et les
    chemins locaux absolus. Retourne (personnes et familles à masquer entièrement, blocs interdits,
    références citées par ce qui a été retiré, lignes retirées)."""
    individus, familles = doc.index("INDI"), doc.index("FAM")
    masques, interdits, cites, retires = set(), set(), set(), 0

    def restreint(bloc, debut, fin, niveau):
        return est_restreint(doc, bloc, debut, fin, niveau)

    def retirer(lignes):
        nonlocal retires
        retires += len(lignes)
        cites.update(v for v in (doc.lire_ligne(l)[3] for l in lignes) if v.startswith("@"))

    def filtrer(bloc, debut, fin, niveau):
        """Les lignes gardées sous ce niveau."""
        gardees = []
        for k, j, tag, valeur in doc.enfants(bloc, debut, fin, niveau):
            if restreint(bloc, k + 1, j, niveau + 1):
                # Un lien de famille reste (le GEDCOM doit rester cohérent), tout ce qui en dépend part.
                garde = [bloc[k]] if valeur in individus or valeur in familles else []
                retirer(bloc[k + len(garde):j])
                gardees += garde
            elif tag == "FILE" and chemin_local_absolu(valeur):
                retirer(bloc[k:j])
            else:
                dessous = filtrer(bloc, k + 1, j, niveau + 1)
                fichiers = lambda lignes: any(doc.lire_ligne(l)[2] == "FILE" for l in lignes)
                if tag == "OBJE" and not valeur and fichiers(bloc[k + 1:j]) and not fichiers(dessous):
                    retirer(bloc[k:j])  # une pièce sans fichier n'en est plus une, son titre part aussi
                else:
                    gardees += [bloc[k], *dessous]
        return gardees

    for bloc in doc.blocs[1:-1]:
        _, xref, genre, _ = doc.lire_ligne(bloc[0])
        if restreint(bloc, 1, len(bloc), 1):
            (masques if xref in individus or xref in familles else interdits).add(xref)
        avait_fichier = genre == "OBJE" and any(doc.lire_ligne(l)[2] == "FILE" for l in bloc)
        bloc[1:] = filtrer(bloc, 1, len(bloc), 1)
        if avait_fichier and not any(doc.lire_ligne(l)[2] == "FILE" for l in bloc):
            interdits.add(xref)
    return masques, interdits, cites, retires


def masquer_vivants(doc, libelle):
    """Retire du fichier tout ce qui concerne les vivants. Retourne le bilan des pertes.

    Les notes, médias et sources autonomes ne restent que s'ils sont atteints depuis un contenu public.
    Ceux qu'un vivant atteint aussi, même indirectement, ou qui désignent un vivant, sont retirés ;
    seule une source partagée reste citée, réduite à sa référence bibliographique. Les faits restreints et
    les chemins locaux absolus sortent aussi (restreindre). Tests : tests/test_masque.py, tests/test_preuves.py."""
    personnes = personnes_de(doc)
    en_vie = disque.vivants(personnes)
    # Un bloc sans référence, ou dont la référence est reprise ailleurs, échapperait aux règles : retiré.
    uniques = doc.index()
    doc.blocs = [doc.blocs[0],
                 *(b for b in doc.blocs[1:-1] if uniques.get(doc.lire_ligne(b[0])[1]) is b),
                 doc.blocs[-1][:1]]
    # Avant restreindre : une nature ou une adoption restreinte, une fois retirée, ferait passer le lien pour biologique.
    coupes = couper_filiations(doc, en_vie)
    masques, interdits, cites_restreints, retires = restreindre(doc)
    individus, familles = doc.index("INDI"), doc.index("FAM")
    autonomes = {x: b for x, b in doc.index().items() if x not in individus and x not in familles}
    genre = {x: doc.lire_ligne(b[0])[2] for x, b in autonomes.items()}
    en_vie |= set(individus) - set(personnes)
    vivantes = len(en_vie)
    en_vie |= masques & set(individus)
    couples = {x for x, f in familles.items() if set(doc.pointeurs(f, "HUSB") + doc.pointeurs(f, "WIFE")) & en_vie}
    couples |= masques & set(familles)
    designes = en_vie | couples

    def renvois(lignes):
        return {v for v in (doc.lire_ligne(l)[3] for l in lignes[1:]) if v in autonomes}

    def fin_de(bloc, k):
        niveau, j = doc.lire_ligne(bloc[k])[0], k + 1
        while j < len(bloc) and (doc.lire_ligne(bloc[j])[0] is None or doc.lire_ligne(bloc[j])[0] > niveau):
            j += 1
        return j

    def detacher(bloc):
        """Retire ce qui est écrit sous un renvoi vers un vivant (relation, témoin, note).
        Retourne les références qui n'étaient citées que là."""
        nonlocal retires
        cites, k = set(), 1
        while k < len(bloc):
            niveau, _, tag, valeur = doc.lire_ligne(bloc[k])
            if niveau is None or valeur not in designes:
                k += 1
                continue
            j = fin_de(bloc, k)
            debut = k if tag in ("ASSO", "_ASSO", "_SHAR", "WITN", "_WITN") else k + 1
            cites |= {v for v in (doc.lire_ligne(l)[3] for l in bloc[debut:j]) if v in autonomes}
            retires += j - debut
            del bloc[debut:j]
            k = debut
        return cites

    def atteints(departs, traverser=lambda x: True):
        vus, file = set(), list(departs)
        while file:
            x = file.pop()
            if x not in vus and traverser(x):
                vus.add(x)
                file += renvois(autonomes[x])
        return vus

    def filtrer(bloc, debut, fin, niveau, permis):
        """Lignes autorisées à chaque niveau : `permis` donne, par étiquette, ce qui reste en dessous."""
        nonlocal retires
        lignes = []
        for k, j, tag, _ in doc.enfants(bloc, debut, fin, niveau):
            if tag in permis:
                lignes += [bloc[k]] + filtrer(bloc, k + 1, j, niveau + 1, permis[tag])
            else:
                retires += 1
        return lignes

    def reduire(bloc, gardes, avec_dependances=False):
        nonlocal retires
        lignes = [bloc[0]]
        for k, j, tag, valeur in doc.enfants(bloc, 1, len(bloc), 1):
            if tag in gardes:
                lignes += bloc[k:j] if avec_dependances else [doc.ligne(1, tag, valeur)]
            else:
                retires += 1
        bloc[:] = lignes

    def recopie(bloc, k, j):
        """Note où un autre logiciel a recopié une attestation, référence de l'acte comprise (Gramps)."""
        return "_ANCS_" in "".join(doc.lire_ligne(l)[3] for l in bloc[k:j])

    for b in [*individus.values(), *familles.values(), *autonomes.values()]:
        k = 1
        while k < len(b):
            if doc.lire_ligne(b[k])[2] == "NOTE" and recopie(b, k, fin_de(b, k)):
                retires += fin_de(b, k) - k
                del b[k:fin_de(b, k)]
            else:
                k += 1

    sensibles = [individus[x] for x in en_vie] + [familles[x] for x in couples]
    departs = {x for b in sensibles for x in renvois(b)}
    # Ce qui n'était cité que par une filiation retirée reste privé.
    departs |= renvois(["", *coupes])
    # Une note ou un média qui désigne un vivant le concerne, même s'il n'est cité que par un mort.
    departs |= {x for x, b in autonomes.items() if any(doc.lire_ligne(l)[3] in designes for l in b[1:])}
    departs |= {x for x, b in autonomes.items() if genre[x] == "NOTE" and recopie(b, 0, len(b))}
    departs |= (cites_restreints | interdits) & set(autonomes)
    departs |= {v for x in interdits & set(autonomes) for v in renvois(autonomes[x])}
    for x, b in [*individus.items(), *familles.items()]:
        if x not in designes:
            departs |= detacher(b)
    prives = atteints(departs)

    for x in en_vie:
        reduire(individus[x], ("SEX", "FAMC", "FAMS"))
        individus[x].insert(1, doc.ligne(1, "NAME", libelle))
    for x in couples:
        reduire(familles[x], ("HUSB", "WIFE", "CHIL"))
    # L'attestation reste, sa provenance (citation privée, texte libre) ne sort pas.
    for b in individus.values():
        for k in range(len(b) - 1, 0, -1):
            if doc.lire_ligne(b[k])[2] == "_ANCS_SOURCE":
                del b[k:fin_de(b, k)]
                retires += 1
    # Métadonnées : l'en-tête et le déposant désignent souvent l'auteur du fichier.
    entete = doc.blocs[0]
    entete[:] = [entete[0]] + filtrer(entete, 1, len(entete), 1, {
        "SOUR": {}, "GEDC": {"VERS": {}, "FORM": {}}, "CHAR": {"VERS": {}}, "LANG": {}, "DEST": {},
        "DATE": {"TIME": {}}, "SUBM": {}})
    for x, b in autonomes.items():
        if genre[x] in ("SUBM", "SUBN"):
            reduire(b, ())
            if genre[x] == "SUBM":
                b.append(doc.ligne(1, "NAME", libelle))
        elif genre[x] == "SOUR" and x in prives:
            # Jusqu'au dernier sous-niveau : le dépôt et la cote restent, pas leurs notes.
            suite = {"CONT": {}, "CONC": {}}
            b[:] = [b[0]] + filtrer(b, 1, len(b), 1, {"TITL": suite, "AUTH": suite, "PUBL": suite, "ABBR": suite,
                                                       "REPO": {"CALN": {"MEDI": {}}}})
        elif genre[x] == "REPO" and x in prives:
            reduire(b, ("NAME",))

    declarations = {x for x in autonomes if genre[x] in ("SUBM", "SUBN")}
    racines = [entete, *individus.values(), *familles.values()]
    publics = atteints({x for b in racines for x in renvois(b)} | declarations,
                       lambda x: x not in interdits and (x not in prives or genre[x] in ("SOUR", "REPO", "SUBM", "SUBN")))
    for x in publics - prives:
        detacher(autonomes[x])
    exclus = set(autonomes) - publics
    for bloc in list(doc.blocs):
        if doc.lire_ligne(bloc[0])[1] in exclus:
            doc.blocs.remove(bloc)
            continue
        k = 1
        while k < len(bloc):
            niveau, _, _, valeur = doc.lire_ligne(bloc[k])
            if valeur not in exclus:
                k += 1
                continue
            j = k + 1
            while j < len(bloc) and (doc.lire_ligne(bloc[j])[0] or niveau + 1) > niveau:
                j += 1
            del bloc[k:j]
    return {"living": vivantes, "lines": retires, "records": len(exclus)}


def couper_filiations(doc, en_vie):
    """Retire, avant tout autre masquage, ce qu'une adoption (ou un autre lien qualifié) dirait d'un vivant
    ou d'un fait restreint.

    Quand l'enfant ou l'un de ses parents, de quelque famille que ce soit, est vivant : le lien non
    biologique est retiré en entier (le garder sans sa nature le ferait passer pour biologique), et les
    mentions de nature disparaissent des autres. Retourne les lignes retirées."""
    personnes, familles = lecture_de(doc)
    individus, blocs = doc.index("INDI"), doc.index("FAM")
    coupes = []
    # Une personne ou une famille marquée « privacy » ou « confidential » se protège comme un vivant.
    reserves = {x for x, b in [*individus.items(), *blocs.items()] if est_restreint(doc, b, 1, len(b), 1)}
    caches = en_vie | (reserves & set(individus))

    def retirer(bloc, garder):
        for k, j, tag, valeur in reversed(list(doc.enfants(bloc, 1, len(bloc), 1))):
            if not garder(tag, valeur):
                coupes.extend(bloc[k:j])
                del bloc[k:j]

    for i, p in personnes.items():
        siennes = [f for f in dict.fromkeys(p["famc"]) if f in familles]
        bloc = individus[i]
        # Une famille désignée par le seul événement d'adoption compte aussi.
        adoptions = [v for k, j, t, _ in doc.enfants(bloc, 1, len(bloc), 1) if t == "ADOP"
                     for _, _, nom, v in doc.enfants(bloc, k + 1, j, 2) if nom == "FAMC" and v in familles]
        membres = {i} | {q for f in siennes + adoptions for q in (familles[f]["pere"], familles[f]["mere"])}
        # Une adoption ou une filiation elle-même marquée restreinte.
        reservee = any(t in ("ADOP", "FAMC") and est_restreint(doc, bloc, k + 1, j, 2)
                       for k, j, t, _ in doc.enfants(bloc, 1, len(bloc), 1))
        if not (membres & caches or reservee or reserves & set(siennes + adoptions)) or not (
                p.get("mentions") or any(familles[f].get("rel", {}).get(i) for f in siennes) or doc.premier(bloc, "ADOP")):
            continue
        ecartees = {f for f in siennes if any(disque.lien(p, familles, i, f, r)[0] not in ("", "birth") for r in ("1", "2"))}
        retirer(bloc, lambda tag, v: tag != "ADOP" and not (tag == "FAMC" and v in ecartees))
        for k, j, tag, v in reversed(list(doc.enfants(bloc, 1, len(bloc), 1))):
            if tag != "FAMC":
                continue
            for a, b, nom, _ in reversed(list(doc.enfants(bloc, k + 1, j, 2))):
                if nom in ("PEDI", "STAT", "_ANCS_LINK"):
                    coupes.extend(bloc[a:b])
                    del bloc[a:b]
        for f in siennes:
            famille = blocs[f]
            if f in ecartees:
                retirer(famille, lambda tag, v: not (tag == "CHIL" and v == i))
                continue
            for k, j, tag, v in doc.enfants(bloc=famille, debut=1, fin=len(famille), niveau=1):
                if tag == "CHIL" and v == i:
                    coupes.extend(famille[k + 1:j])
                    del famille[k + 1:j]
                    break
    return coupes


def exporter(travail, sortie, montrer=True, libelle="Vivant"):
    """Écrit un nouveau GEDCOM, jamais par-dessus un fichier existant. Retourne le bilan."""
    sortie = pathlib.Path(sortie)
    doc, _, attente = appliquer(travail.base, travail.t)
    pertes = None if montrer else masquer_vivants(doc, libelle)
    if doc.anomalies() - travail.base.anomalies():
        raise Refus("ar_broken_export")
    carnet.creer_fichier(sortie, doc.octets())
    return {"people": len(doc.index("INDI")), "version": doc.version(), "encoding": doc.codage,
            "pending": len(attente), "masked": pertes}


# --- Intégration au disque et au carnet --------------------------------------

def chemin_travail(reglages):
    return disque.ICI / pathlib.Path(reglages["arbre_travail"]).expanduser()


def personnes_actives(reglages, *, avec_date=False):
    travail = Travail(chemin_travail(reglages))
    personnes = personnes_de(appliquer(travail.base, travail.t)[0])
    return (personnes, travail.t["source"].get("modified")) if avec_date else personnes


def rafraichir_carnet(reglages, ancien_doc, nouveau_doc, paires):
    """Les enquêtes suivent les personnes corrigées ou renumérotées : mêmes identifiants, repères à jour."""
    if not reglages.get("carnet"):
        return None
    chemin = disque.ICI / pathlib.Path(reglages["carnet"]).expanduser()
    brut = carnet.octets(chemin)
    c = carnet.decoder(brut, chemin)
    avant, apres = personnes_de(ancien_doc), personnes_de(nouveau_doc)
    arbre = carnet.choisir_arbre(c, avant, reglages.get("arbre"))
    surs = carnet.correspondances(arbre, avant)
    uniques, change = carnet.identifiants_uniques(apres), False
    for k, p in enumerate(arbre["people"]):
        sur, l = surs[p["id"]]
        if sur and l[0] in paires:
            fraiche = carnet.fiche_personne(apres, paires[l[0]], p["id"], uniques)
            change |= fraiche != p
            arbre["people"][k] = fraiche
    if not change:
        return None
    carnet.horodate(c, c["revision"] + 1)
    return carnet.remplacer(chemin, brut, carnet.encoder(carnet.valider(c)))


def enregistrer_plan(reglages, travail, t, paires=None):
    """Écrit la modification puis fait suivre le carnet actif et les centres des réglages."""
    ancien = appliquer(travail.base, travail.t)[0]
    copie = travail.enregistrer(t)
    nouveau = appliquer(travail.base, travail.t)[0]
    if paires is None:
        paires = {x: x for x in ancien.index("INDI")}
    try:
        rafraichir_carnet(reglages, ancien, nouveau, paires)
    except Refus as e:
        print(disque.tr("ar_notebook_not_updated", reason=disque.tr(e.cle, **e.valeurs)))
    return copie


# --- Ligne de commande -------------------------------------------------------

def dire(cle, **valeurs):
    print(disque.tr(cle, **valeurs))


def lire_reglages():
    f = disque.ICI / "reglages.json"
    try:
        r = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except ValueError:
        r = None
    textes = ("carnet", "arbre")
    if not isinstance(r, dict) or not disque.valeurs_recevables(r) or not all(r.get(k) is None or isinstance(r[k], str) for k in textes):
        raise Refus("invalid_settings")
    return r


def ecrire_reglages(r):
    ecrire_atomique(disque.ICI / "reglages.json", json.dumps(r, ensure_ascii=False, indent=2).encode("utf-8"))


def ouvrir(r, gedcom=None, nom="mon-arbre.ancestorscope-tree.json"):
    """Le travail actif, créé au premier usage à partir du GEDCOM présent."""
    if r.get("arbre_travail"):
        return Travail(chemin_travail(r))
    chemin = disque.ICI / nom
    travail = Travail(chemin) if chemin.exists() else Travail.creer(chemin, gedcom or disque.chercher_gedcom())
    r["arbre_travail"] = nom
    ecrire_reglages(r)
    return travail


def appliquer_mise_a_jour(r, travail, brut, t, suivies):
    """Enregistre la nouvelle source, puis reporte les centres et le carnet sur ses références."""
    ancien = appliquer(travail.base, travail.t)[0]
    refs_avant = appliquer(travail.base, travail.t)[1]
    garder_source(travail.chemin, brut)
    nouveau, refs_apres, _ = appliquer(Gedcom(brut), t)
    forcees = {refs_avant[k]: v for k, v in refs_apres.items() if k in refs_avant}
    paires = suivre_references(ancien, nouveau, forcees)
    if r.get("centre") and r["centre"] not in paires:
        raise Refus("ar_center_lost")
    copie = enregistrer_plan(r, travail, t, paires)
    if r.get("centre"):
        r["centre"] = paires[r["centre"]]
        r["centres_recherche"] = [paires[i] for i in (r.get("centres_recherche") or []) if i in paires]
        ecrire_reglages(r)
    return copie


def champs_saisis(a):
    return {c: getattr(a, c) for c in CHAMPS if getattr(a, c, None) is not None}


def paires_cli(valeurs):
    resultat = {}
    for v in valeurs:
        cle, egal, val = v.partition("=")
        if not egal:
            raise Refus("ar_bad_value", field=v)
        resultat[cle] = val
    return resultat


def montrer_bilan(bilan):
    dire("ar_update_summary", new=len(bilan["new"]), changed=len(bilan["changed"]), parents=len(bilan["parents"]),
         absent=len(bilan["absent"]), merged=len(bilan["merged"]), conflicts=len(bilan["conflicts"]))
    for nom, champ, a, b in bilan["changed"][:50]:
        dire("ar_changed", name=nom, field=champ, before=a or "-", after=b or "-")
    for nom in bilan["parents"][:50]:
        dire("ar_parents_changed", name=nom)
    for nom in bilan["absent"][:50]:
        dire("ar_absent", name=nom)
    for ident, nom, j in bilan["merged"]:
        dire("ar_merged", name=nom, xref=j)
    for ident, nom, champ, origine, local, recu in bilan["conflicts"]:
        dire("ar_conflict", key=f"{ident}.{champ}", name=nom, original=origine or "-", local=local or "-", incoming=recu or "-")
    for cle, nom, candidats in bilan["undecided"]:
        dire("ar_undecided", key=cle, name=nom, candidates=", ".join(candidats))


def montrer_sources(reglages, travail, xref):
    doc, refs, attente = appliquer(travail.base, travail.t)
    personnes = personnes_de(doc)
    if xref not in personnes:
        raise Refus("ar_unknown_person", value=xref)
    if not disque.montrer_vivants(reglages) and xref in disque.vivants(personnes):
        raise Refus("ar_living_hidden")
    pieces = preuves.pour_page(doc, (travail.chemin.parent, disque.ICI), disque.ICI, locales(doc, refs, travail.t))
    for f in pieces.get(xref, []):
        print(f"{f['kind']} {f['date']} {'⚠' if f['conflict'] else ''}".rstrip())
        for m in f["media"]:
            print(f"    {m['f']} [{m['e']}]")
        for c in f["citations"]:
            print("  - " + " ; ".join(c[k] for k in (*preuves.SOURCE, "page", "says_date", "says_place") if c.get(k)))
            for m in c.get("media", []):
                print(f"      {m['f']} [{m['e']}]")
            if c.get("id"):
                print("      " + c["id"])
    for genre, e in attente:
        if genre == "citation" and refs.get(e["person"]) == xref:
            print(f"⚠ {e['kind']} : {e['citation']['title']} {e['id']}")


def montrer_coherence(r, travail):
    import coherence
    montrer = disque.montrer_vivants(r)
    textes = disque.LANGUES[disque.LANGUE]["ui"]
    liste = coherence.du_travail(travail, montrer, textes["living"])
    personnes = personnes_de(appliquer(travail.base, travail.t)[0])
    dire("ar_findings", count=len(liste))
    for c in liste:
        regle = textes["coh_" + c["rule"] + ("_" + c["q"].split(":")[0] if c["q"] and c["rule"] in ("event_order", "age_parent", "parent_birth", "parent_death", "two_parents", "unknown_named") else "")]
        print(f"{c['key']}  [{textes['coh_level_' + c['level']]}] {regle} : " + " ; ".join(f"{x} {personnes[x]['nom']}" for x in c["persons"])
              + ("" if c["state"] == "open" else f"  ({textes['coh_state_' + c['state']]})"))
        for x, evenement, date in c["facts"]:
            print(f"    {x} {textes['fact_' + evenement]} : {date}")
        if c["clues"]:
            print("    " + ", ".join(textes["coh_clue_" + i] for i in c["clues"]))
        for n in c["notes"]:
            print(f"    > {n['date'][:10]} {n['text']}")


def executer(a, r):
    if a.commande == "ouvrir":
        return dire("ar_opened", file=ouvrir(r).chemin)
    travail = ouvrir(r)
    if a.commande == "etat":
        doc, _, attente = appliquer(travail.base, travail.t)
        return dire("ar_status", revision=travail.t["revision"], added=len(travail.t["added"]),
                    corrections=len(travail.t["corrections"]), conflicts=len(travail.t["conflicts"]), pending=len(attente))
    if a.commande == "chercher":
        personnes = personnes_de(appliquer(travail.base, travail.t)[0])
        mots = plat(a.texte).split()
        for i, p in personnes.items():
            if all(m in plat(p["nom"]) for m in mots):
                print(f"{i}  {p['nom']}  {p.get('nDATE', '')}")
        return
    if a.commande == "exporter":
        bilan = exporter(travail, pathlib.Path(a.fichier).expanduser(), disque.montrer_vivants(r) and not a.masquer_vivants,
                         disque.LANGUES[disque.LANGUE]["ui"]["living"])
        dire("ar_exported", count=bilan["people"], file=a.fichier, version=bilan["version"] or "?", encoding=bilan["encoding"])
        if bilan["masked"]:
            dire("ar_masked", **bilan["masked"])
        if bilan["pending"]:
            dire("ar_pending", count=bilan["pending"])
        return
    if a.commande == "mettre-a-jour":
        chemin = pathlib.Path(a.fichier).expanduser()
        brut = carnet.octets(chemin)
        t, bilan, suivies = mettre_a_jour(travail, brut, paires_cli(a.meme), a.distinct, paires_cli(a.choisir),
                                         date_gedcom=disque.modification_gedcom(chemin))
        montrer_bilan(bilan)
        if not a.appliquer:
            return dire("nb_preview_only")
        if bilan["undecided"]:
            raise Refus("ar_decide_first")
        if t == travail.t:
            return dire("nb_nothing")
        dire("nb_backup", file=appliquer_mise_a_jour(r, travail, brut, t, suivies))
        return dire("ar_saved", file=travail.chemin)
    if a.commande == "restaurer":
        ancien = carnet.octets(pathlib.Path(a.fichier).expanduser())
        try:
            t = valider(json.loads(ancien.decode("utf-8")))
        except ValueError:
            raise Refus("ar_bad_work") from None
        brut = carnet.octets(copie_source(travail.chemin, t["source"]["sha256"]))
        dire("ar_restore", revision=t["revision"], added=len(t["added"]), corrections=len(t["corrections"]))
        if not a.appliquer:
            return dire("nb_preview_only")
        if t["source"] == travail.t["source"]:
            dire("nb_backup", file=enregistrer_plan(r, travail, t))
        else:
            dire("nb_backup", file=appliquer_mise_a_jour(r, travail, brut, t, {}))
        return dire("ar_saved", file=travail.chemin)

    if a.commande == "coherence":
        return montrer_coherence(r, travail)
    if a.commande == "sources":
        return montrer_sources(r, travail, a.personne)
    plan = Plan(travail)
    piece = None
    if a.commande == "citer":
        saisie = {c: getattr(a, c) for c in (*preuves.COURTS, *preuves.LONGS) if getattr(a, c)}
        saisie["media"] = [{"file": preuves.lien(x), "title": ""} for x in a.lien]
        adoptive = True if a.adoptive and a.cible in preuves.FILIATIONS else None
        if a.piece:
            source = pathlib.Path(a.piece).expanduser()
            contenu = carnet.octets(source)
            reference, copie = preparer_piece(travail.chemin, source.name, contenu)
            saisie["media"].append({"file": reference, "title": source.name[:200]})
            piece = copie, contenu
        plan.citer(a.personne, a.cible, saisie, a.conjoint or "", adoptive)
        dire("ar_will_cite", title=plan.t["citations"][-1]["citation"]["title"], name=plan.personnes[a.personne]["nom"])
    elif a.commande == "justifier":
        if not disque.montrer_vivants(r):
            raise Refus("ar_living_hidden")
        plan.justifier(a.constat, a.motif)
        dire("ar_will_justify", key=a.constat)
    elif a.commande == "retirer-citation":
        plan.retirer_citation(a.citation)
        dire("ar_will_uncite")
    elif a.commande == "ajouter":
        champs = champs_saisis(a)
        plan.ajouter(a.enfant, a.role, champs, not a.vivant, a.homonyme_distinct, a.nature)
        dire("ar_will_add", role=disque.tr("ar_" + a.role), name=plan.personnes[a.enfant]["nom"],
             new=" ".join(v for v in (champs.get("given"), champs.get("surname")) if v))
    elif a.commande in ("attester", "retirer"):
        if a.commande == "attester":
            plan.attester(a.enfant, a.role, a.acte)
        else:
            plan.retirer_attestation(a.enfant, a.role)
        dire("ar_will_attest" if a.commande == "attester" else "ar_will_retract",
             role=disque.tr("ar_" + a.role), name=plan.personnes[a.enfant]["nom"])
    elif a.commande == "qualifier":
        plan.qualifier(a.enfant, a.role, a.nature, a.certitude, True if a.adoptive else None)
        q = plan.t["qualifications"][-1]
        dire("ar_will_qualify", role=disque.tr("ar_" + a.role), name=plan.personnes[a.enfant]["nom"],
             value=", ".join(disque.tr("ar_link_" + v) for v in (q["nature"], q["status"]) if v))
    elif a.commande == "relier":
        plan.relier(a.enfant, a.role, a.parent, a.nature)
        dire("ar_will_add", role=disque.tr("ar_" + a.role), name=plan.personnes[a.enfant]["nom"],
             new=plan.personnes[a.parent]["nom"])
    else:
        plan.modifier(a.personne, champs_saisis(a))
        for champ, avant, apres in plan.changes:
            dire("ar_changed", name=plan.personnes[a.personne]["nom"], field=champ, before=avant or "-", after=apres or "-")
    if a.commande in ("ajouter", "relier") and a.nature != "adopted" and NUMEROS[a.role] in plan.personnes[a.enfant].get("attest", {}):
        dire("ar_attest_conflict")
    if a.commande in ("ajouter", "relier") and (freres := plan.fratrie(a.enfant)):
        dire("ar_siblings", names=", ".join(plan.personnes[i]["nom"] for i in freres))
    if not a.appliquer:
        return dire("nb_preview_only")
    if piece:
        garder_piece(*piece)
    enregistrer_plan(r, travail, plan.t)
    dire("ar_saved", file=travail.chemin)


def lire_nature(v):
    return {"biologique": "birth", "biological": "birth", "adoptive": "adopted"}.get(v, v)


def lire_certitude(v):
    return {"inconnue": "unknown", "non-precisee": "unknown", "etablie": "proven", "établie": "proven",
            "contestee": "challenged", "contestée": "challenged", "refutee": "disproven", "réfutée": "disproven"}.get(v, v)


def lire_role(v):
    return {"pere": "father", "père": "father", "mere": "mother", "mère": "mother"}.get(v, v)


def analyseur():
    p = argparse.ArgumentParser(prog="arbre.py", description=disque.tr("ar_usage"))
    sous = p.add_subparsers(dest="commande", required=True)

    def commande(nom, alias, ecrit=False):
        s = sous.add_parser(nom, aliases=[alias], help=disque.tr("ar_help_" + alias))
        s.set_defaults(nom=nom)
        if ecrit:
            s.add_argument("--appliquer", "--apply", dest="appliquer", action="store_true")
        return s

    def champs(s):
        for champ, options in (("given", ("--prenoms", "--given")), ("surname", ("--nom", "--surname")),
                               ("birth_date", ("--naissance", "--birth-date")), ("birth_place", ("--lieu-naissance", "--birth-place")),
                               ("death_date", ("--deces", "--death-date")), ("death_place", ("--lieu-deces", "--death-place"))):
            s.add_argument(*options, dest=champ)

    commande("ouvrir", "open")
    commande("etat", "status")
    commande("chercher", "find").add_argument("texte")
    for nom, alias in (("ajouter", "add"), ("relier", "link")):
        s = commande(nom, alias, True)
        s.add_argument("enfant")
        s.add_argument("role", type=lambda v: {"pere": "father", "père": "father", "mere": "mother", "mère": "mother"}.get(v, v),
                       choices=list(ROLES))
        s.add_argument("--nature", dest="nature", type=lire_nature, choices=NATURES_SAISIES, default="")
        if nom == "relier":
            s.add_argument("parent")
        else:
            champs(s)
            s.add_argument("--vivant", "--living", dest="vivant", action="store_true")
            s.add_argument("--homonyme-distinct", "--distinct-namesake", dest="homonyme_distinct", action="store_true")
    for nom, alias in (("attester", "attest"), ("retirer", "retract")):
        s = commande(nom, alias, True)
        s.add_argument("enfant")
        s.add_argument("role", type=lambda v: {"pere": "father", "père": "father", "mere": "mother", "mère": "mother"}.get(v, v),
                       choices=list(ROLES))
        if nom == "attester":
            s.add_argument("--acte", "--record", dest="acte", required=True)
    s = commande("citer", "cite", True)
    s.add_argument("personne")
    s.add_argument("cible", type=lambda v: {"naissance": "birth", "bapteme": "baptism", "baptême": "baptism", "deces": "death",
                                             "décès": "death", "inhumation": "burial", "mariage": "marriage",
                                             "pere": "father", "père": "father", "mere": "mother", "mère": "mother"}.get(v, v),
                   choices=list(preuves.NATURES))
    for champ, options in (("title", ("--titre", "--title")), ("author", ("--auteur", "--author")),
                           ("repository", ("--depot", "--repository")), ("call", ("--cote", "--call-number")),
                           ("page", ("--vue", "--page")), ("says_date", ("--date",)), ("says_place", ("--lieu", "--place")),
                           ("transcription", ("--transcription",)), ("analysis", ("--analyse", "--analysis")),
                           ("quality", ("--fiabilite", "--quality"))):
        s.add_argument(*options, dest=champ)
    s.add_argument("--piece", "--file", dest="piece")
    s.add_argument("--lien", "--link", dest="lien", action="append", default=[])
    s.add_argument("--conjoint", "--spouse", dest="conjoint")
    s.add_argument("--adoptive", action="store_true")
    s = commande("qualifier", "qualify", True)
    s.add_argument("enfant")
    s.add_argument("role", type=lire_role, choices=list(ROLES))
    s.add_argument("--nature", dest="nature", type=lire_nature, choices=NATURES_SAISIES, default="")
    s.add_argument("--certitude", "--certainty", dest="certitude", type=lire_certitude, choices=CERTITUDES_SAISIES, default="")
    s.add_argument("--adoptive", action="store_true")
    commande("coherence", "check")
    s = commande("justifier", "justify", True)
    s.add_argument("constat")
    s.add_argument("--motif", "--reason", dest="motif", required=True)
    commande("retirer-citation", "uncite", True).add_argument("citation")
    commande("sources", "list-sources").add_argument("personne")
    s = commande("modifier", "edit", True)
    s.add_argument("personne")
    champs(s)
    s.add_argument("--sexe", "--sex", dest="sex")
    s = commande("exporter", "export")
    s.add_argument("fichier")
    s.add_argument("--masquer-vivants", "--hide-living", dest="masquer_vivants", action="store_true")
    s = commande("mettre-a-jour", "update", True)
    s.add_argument("fichier")
    s.add_argument("--meme", "--same", dest="meme", action="append", default=[])
    s.add_argument("--distinct", action="append", default=[])
    s.add_argument("--choisir", "--choose", dest="choisir", action="append", default=[])
    commande("restaurer", "restore", True).add_argument("fichier")
    return p


def main(arguments):
    demandee = disque.langue_demandee(arguments)
    try:
        r = lire_reglages()
        choisie = r.get("langue")
        disque.LANGUE = demandee or (choisie if isinstance(choisie, str) and choisie in disque.LANGUES else disque.REFERENCE)
        reste, saute = [], False
        for x in arguments:
            if saute or x == "--lang" or x.startswith("--lang=") or (x.startswith("--") and x[2:] in disque.LANGUES):
                saute = x == "--lang"
                continue
            reste.append(x)
        a = analyseur().parse_args(reste)
        a.commande = a.nom
        executer(a, r)
    except Refus as e:
        sys.exit(disque.tr(e.cle, **e.valeurs))


if __name__ == "__main__":
    main(sys.argv[1:])
