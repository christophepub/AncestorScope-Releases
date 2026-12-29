"""Notes d'enquête Obsidian : lecture et modification ciblée.

La lecture (disque.py) et l'écriture (compagnon.py) reconnaissent exactement les mêmes lignes.
Seules les lignes modifiées changent ; tout le reste est conservé à l'octet près.
"""
import datetime, difflib, hashlib, os, pathlib, re, shutil, tempfile, unicodedata

STATUTS = ("priority", "check", "waiting", "resolved", "deadend")
CHAMPS = ("objective", "evidence", "question", "next_action", "checked")
DOSSIER_SAUVEGARDES = "Sauvegardes AncestorScope"
LIMITE = 2000

LIGNE_STATUT = re.compile(r"^\|\s*S?(\d+)\s*\|\s*([^|]*?)\s*\|")
TITRE_FICHE = re.compile(r"^## S(\d+)\s*$")
AUTRE_TITRE = re.compile(r"^#{1,2}(\s|$)")


class Refus(Exception):
    """Écriture refusée. `code` est traduit par l'interface ; rien n'a été modifié, sauf mention contraire."""

    def __init__(self, code, detail=""):
        super().__init__(code + (" : " + detail if detail else ""))
        self.code, self.detail = code, detail


def nfc(texte):
    return unicodedata.normalize("NFC", texte)


def alias(langues, groupe):
    """Libellé normalisé (dans toutes les langues) -> code interne stable."""
    return {nfc(nom).lower(): code for langue in langues.values() for code, noms in langue["notes"][groupe].items() for nom in noms}


def corps(ligne):
    """La ligne sans sa fin de ligne ni l'éventuelle marque d'ordre des octets."""
    return (ligne.splitlines()[0] if ligne else "").lstrip("\ufeff")


def hors_bloc_de_code(lignes):
    """(indice, texte normalisé) des lignes qui ne sont pas dans un bloc ``` ou ~~~."""
    bloc = None
    for k, ligne in enumerate(lignes):
        texte = nfc(corps(ligne))
        marque = texte.lstrip()[:3]
        if marque in ("```", "~~~") and (bloc is None or marque == bloc):
            bloc = None if bloc else marque
        elif bloc is None:
            yield k, texte


def lignes_statuts(lignes, connus):
    """(indice, sosa, code ou None, libellé écrit) pour chaque ligne du tableau des statuts."""
    for k, texte in hors_bloc_de_code(lignes):
        if m := LIGNE_STATUT.match(texte):
            yield k, int(m[1]), connus.get(m[2].lower()), m[2]


def motif_de(ligne):
    """Texte qui suit le statut sur sa ligne de tableau (colonne Motif)."""
    texte = nfc(corps(ligne))
    return texte[LIGNE_STATUT.match(texte).end():].strip().removesuffix("|").strip()


def analyser_fiches(lignes, champs):
    """{sosa: {"titres": [indices], "champs": {code: [indices]}, "fin": dernier indice utile}}.
    Une fiche s'arrête au titre suivant de niveau 1 ou 2 : les autres sections restent intactes."""
    motif = re.compile(r"^- (" + "|".join(map(re.escape, champs)) + r") ?: (.+)$", re.IGNORECASE)
    fiches, cur = {}, None
    for k, texte in hors_bloc_de_code(lignes):
        if m := TITRE_FICHE.match(texte):
            cur = fiches.setdefault(int(m[1]), {"titres": [], "champs": {}, "fin": k})
            cur["titres"].append(k)
            cur["fin"] = k
        elif AUTRE_TITRE.match(texte):
            cur = None
        elif cur is not None:
            if texte.strip():
                cur["fin"] = k
            if m := motif.match(texte):
                cur["champs"].setdefault(champs[m[1].lower()], []).append(k)
    return fiches


def valeur_de(ligne):
    return nfc(corps(ligne)).split(":", 1)[1].strip()


def continuee(lignes, k):
    """Vrai si la valeur se poursuit sur des lignes en retrait, que l'on ne saurait pas déplacer."""
    suite = corps(lignes[k + 1]) if k + 1 < len(lignes) else ""
    return bool(suite.strip()) and suite[0] in " \t"


def lire(octets_statuts, octets_fiches, sosa, langues):
    """État d'une enquête : statuts, champs, et champs trop ambigus pour être modifiés ici."""
    statuts = decouper(octets_statuts)
    fiches = decouper(octets_fiches)
    presents = {code for _, s, code, _ in lignes_statuts(statuts, alias(langues, "statuses")) if s == sosa and code}
    fiche = analyser_fiches(fiches, alias(langues, "fields")).get(sosa, {"titres": [], "champs": {}})
    champs, bloques = {}, []
    for code, indices in fiche["champs"].items():
        champs[code] = valeur_de(fiches[indices[-1]])
        if len(indices) > 1 or continuee(fiches, indices[0]):
            bloques.append(code)
    if len(fiche["titres"]) > 1:
        bloques = list(CHAMPS)
    return {"statuts": [c for c in STATUTS if c in presents], "champs": champs, "bloques": sorted(bloques)}


def decouper(octets):
    try:
        return octets.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError:
        raise Refus("encodage") from None


def assembler(lignes):
    return "".join(lignes).encode("utf-8")


def fin_de_ligne(lignes):
    fins = [l[len(l.splitlines()[0]):] for l in lignes if l]
    fins = [f for f in fins if f]
    return max(set(fins), key=fins.count) if fins else "\n"


def inserer(lignes, position, nouvelles):
    """Insère des lignes avant `position`, sans coller à une dernière ligne non terminée."""
    fin = fin_de_ligne(lignes)
    if position == len(lignes) and lignes and corps(lignes[-1]) == lignes[-1].lstrip("\ufeff"):
        lignes[-1] += fin
    lignes[position:position] = [n + fin for n in nouvelles]


def langue_du_fichier(lignes, langues, modele, defaut):
    premiere = nfc(corps(lignes[0])) if lignes else ""
    for code, langue in langues.items():
        if premiere == nfc(langue["notes"][modele].splitlines()[0]):
            return code
    return defaut


def position_tableau(lignes, lignes_reconnues):
    """Après le tableau « | Sosa | » ; à défaut, après la dernière ligne de statut."""
    visibles = dict(hors_bloc_de_code(lignes))
    for k, texte in visibles.items():
        if re.match(r"^\|\s*sosa\s*\|", texte, re.IGNORECASE) and re.match(r"^\|[\s:|-]+$", visibles.get(k + 1, "")):
            k += 2
            while visibles.get(k, "").startswith("|"):
                k += 1
            return k
    if lignes_reconnues:
        return lignes_reconnues[-1] + 1
    raise Refus("structure")


def modifier_statuts(octets, sosa, voulus, langues, langue):
    lignes = decouper(octets)
    connus = alias(langues, "statuses")
    toutes = [(k, s, code) for k, s, code, _ in lignes_statuts(lignes, connus)]
    miennes = [(k, code) for k, s, code in toutes if s == sosa and code]
    voulus = [c for c in STATUTS if c in voulus]
    if {code for _, code in miennes} == set(voulus):
        return octets
    langue = langue_du_fichier(lignes, langues, "status_template", langue)
    libelle = lambda code: langues[langue]["notes"]["statuses"][code][0]
    manquants = [c for c in voulus if c not in {code for _, code in miennes}]
    surplus = [k for k, code in miennes if code not in voulus]
    # Un motif écrit à la main ne se perd pas et ne change pas de statut : seule la ligne unique
    # d'une personne, remplacée par un seul autre statut, garde le sien. Sinon, rien n'est écrit.
    seule_remplacee = len(miennes) == 1 and len(surplus) == 1 and len(manquants) == 1
    if not seule_remplacee and any(motif_de(lignes[k]) for k in surplus):
        raise Refus("motif")
    for k, code in zip(surplus, manquants):
        entier = lignes[k]
        texte = entier.splitlines()[0]
        m = re.match(r"^(\ufeff?\|\s*S?\d+\s*\|[ \t]*)([^|]*?)([ \t]*\|.*)$", texte)
        lignes[k] = m[1] + libelle(code) + m[3] + entier[len(texte):]
    apparies = min(len(surplus), len(manquants))
    for k in sorted(surplus[apparies:], reverse=True):
        del lignes[k]
    if nouveaux := manquants[apparies:]:
        reconnues = [k for k, _, code, _ in lignes_statuts(lignes, connus) if code]
        inserer(lignes, position_tableau(lignes, reconnues), [f"| {sosa} | {libelle(c)} | |" for c in nouveaux])
    # Relire ce qui va être écrit : ne jamais annoncer un enregistrement que la lecture ignorerait.
    if {code for _, s, code, _ in lignes_statuts(lignes, connus) if s == sosa and code} != set(voulus):
        raise Refus("structure")
    return assembler(lignes)


def modifier_fiche(octets, sosa, valeurs, langues, langue):
    """`valeurs` : champs voulus. Une valeur vide retire la ligne ; un champ absent n'est pas touché."""
    lignes = decouper(octets)
    connus = alias(langues, "fields")
    fiche = analyser_fiches(lignes, connus).get(sosa, {"titres": [], "champs": {}, "fin": None})
    changements = {}
    for code, valeur in valeurs.items():
        indices = fiche["champs"].get(code, [])
        ancienne = valeur_de(lignes[indices[-1]]) if indices else ""
        if nfc(valeur) != ancienne:
            if len(fiche["titres"]) > 1 or len(indices) > 1 or (indices and continuee(lignes, indices[0])):
                raise Refus("ambigu", code)
            changements[code] = valeur
    if not changements:
        return octets
    langue = langue_du_fichier(lignes, langues, "cards_template", langue)
    libelle = lambda code: langues[langue]["notes"]["fields"][code][0]
    ajouts = [f"- {libelle(c)}: {changements[c]}" for c in CHAMPS if changements.get(c) and c not in fiche["champs"]]
    retraits = []
    for code, valeur in changements.items():
        if code not in fiche["champs"]:
            continue
        k = fiche["champs"][code][0]
        if not valeur:
            retraits.append(k)
            continue
        texte = lignes[k].splitlines()[0]
        prefixe = re.match(r"^(\ufeff?- [^:]*:[ \t]*)", texte)[1]
        lignes[k] = prefixe + valeur + lignes[k][len(texte):]
    # Les ajouts suivent le dernier champ connu (ou le titre), avant le texte libre éventuel.
    if ajouts:
        if fiche["titres"]:
            dernier = max([fiche["titres"][0], *(k for v in fiche["champs"].values() for k in v)])
            while dernier != fiche["titres"][0] and continuee(lignes, dernier):
                dernier += 1
            position = dernier + 1
            inserer(lignes, position, ajouts)
        else:
            vide = [] if not lignes or not corps(lignes[-1]).strip() else [""]
            inserer(lignes, len(lignes), vide + [f"## S{sosa}"] + ajouts)
    for k in sorted(retraits, reverse=True):
        del lignes[k]
    relue = analyser_fiches(lignes, connus).get(sosa, {"champs": {}})["champs"]
    if any((valeur_de(lignes[relue[c][-1]]) if c in relue else "") != v for c, v in changements.items()):
        raise Refus("structure")
    return assembler(lignes)


def valider(champs, anciens):
    """Une ligne, sans caractère de contrôle ; une date de vérification modifiée est au format AAAA-MM-JJ."""
    propres = {}
    for code, valeur in champs.items():
        if code not in CHAMPS or not isinstance(valeur, str):
            raise Refus("valeur", str(code))
        valeur = nfc(valeur).strip()
        if len(valeur) > LIMITE or len(valeur.splitlines()) > 1 or any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in valeur):
            raise Refus("valeur", code)
        if code == "checked" and valeur and valeur != anciens.get(code, ""):
            try:
                assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", valeur)
                datetime.date.fromisoformat(valeur)
            except (AssertionError, ValueError):
                raise Refus("date") from None
        propres[code] = valeur
    return propres


# --- Fichiers --------------------------------------------------------------

def chemin_sur(coffre, *parties):
    """Chemin à l'intérieur du coffre, sans aucun lien symbolique en dessous de sa racine."""
    base = pathlib.Path(coffre).expanduser().resolve()
    chemin = base
    for partie in parties:
        if partie in ("", ".", "..") or "/" in partie or "\\" in partie:
            raise Refus("lien", partie)
        chemin = chemin / partie
        if chemin.is_symlink() or (chemin.exists() and not chemin.resolve().is_relative_to(base)):
            raise Refus("lien", partie)
    return chemin


def empreinte(*contenus):
    h = hashlib.sha256()
    for contenu in contenus:
        h.update(len(contenu).to_bytes(8, "big") + contenu)
    return h.hexdigest()


def differences(avant, apres, nom):
    lignes = lambda o: o.decode("utf-8").lstrip("\ufeff").splitlines()
    return list(difflib.unified_diff(lignes(avant), lignes(apres), nom, nom, n=2, lineterm=""))


def sauvegarder(chemin, contenu):
    """Copie vérifiée de l'original, avant toute écriture."""
    try:
        dossier = chemin.parent / DOSSIER_SAUVEGARDES
        if dossier.is_symlink():
            raise Refus("lien", DOSSIER_SAUVEGARDES)
        dossier.mkdir(exist_ok=True)
        date = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        copie = dossier / f"{chemin.stem}.{date}{chemin.suffix}.bak"
        with open(copie, "xb") as f:
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())
        if copie.read_bytes() != contenu:
            raise Refus("sauvegarde")
        return copie
    except OSError as e:
        raise Refus("sauvegarde", e.strerror or "") from None


def remplacer(chemin, attendu, contenu):
    """Écriture atomique, seulement si le fichier n'a pas changé depuis sa lecture."""
    temporaire = None
    try:
        descripteur, temporaire = tempfile.mkstemp(prefix=".ancestorscope-", suffix=".tmp", dir=chemin.parent)
        with os.fdopen(descripteur, "wb") as f:
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())
        shutil.copymode(chemin, temporaire)
        if chemin.is_symlink() or chemin.read_bytes() != attendu:
            raise Refus("conflit")
        os.replace(temporaire, chemin)
    except OSError as e:
        raise Refus("ecriture", e.strerror or "") from None
    finally:
        if temporaire and os.path.exists(temporaire):
            os.unlink(temporaire)


def enregistrer(changements):
    """changements : [(chemin, avant, après)]. Tout est sauvegardé d'abord ; un échec rétablit l'ensemble.
    Renvoie [(chemin, avant, après, copie)]."""
    for chemin, avant, _ in changements:
        if not os.access(chemin, os.W_OK):
            raise Refus("ecriture", chemin.name)
    prets = [(c, avant, apres, sauvegarder(c, avant)) for c, avant, apres in changements]
    faits = []
    try:
        for chemin, avant, apres, copie in prets:
            remplacer(chemin, avant, apres)
            faits.append((chemin, avant, apres, copie))
    except Refus as refus:
        for chemin, avant, apres, copie in faits:
            try:
                remplacer(chemin, apres, avant)
            except Refus:
                raise Refus("partiel", copie.name) from None
        raise refus
    return faits
