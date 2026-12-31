"""Projection locale en lecture seule d'une copie fictive Markdown/YAML v1."""
import argparse
import base64
from collections import defaultdict
import json
import os
import re
import stat
from pathlib import Path
import sys
from uuid import NAMESPACE_URL, UUID, uuid5

try:
    import yaml
except ImportError:
    yaml = None


PROFIL = "ancestorscope-v3-plat"
MANIFESTE = "manifest-fictif.json"
MANIFESTE_LOCAL = "carnet-v3.json"
SCHEMA_LOCAL = "ancestorscope.v3.carnet-local"
MAX_FICHIER = 4 * 1024**2
MAX_CORPUS = 24 * 1024**2
MAX_COPIE = 72 * 1024**2
MAX_ENTREES = 5_000
SUJETS = ("personne", "position", "relation", "evenement")
ENTETE = re.compile(rb"\A(?:\xef\xbb\xbf)?---\r?\n(.*?)^---\r?\n", re.S | re.M)
ROLES = {
    "arbre": {},
    "import_gedcom": {"arbre": ("arbre", 1, 1)},
    "personne": {},
    "centre": {"arbre": ("arbre", 1, 1), "racine": ("personne", 0, 1)},
    "position": {"centre": ("centre", 1, 1), "import": ("import_gedcom", 1, 1),
                 "personne": ("personne", 0, 1), "observation": ("identite_import", 0, 1)},
    "identite_import": {"import": ("import_gedcom", 1, 1), "personne": ("personne", 0, 1),
                        "candidats": ("personne", 0, None)},
    "evenement": {"sujets": (SUJETS, 1, None)},
    "relation": {"parent": ("personne", 0, 1), "enfant": ("personne", 0, 1),
                 "sujets": ("personne", 0, 2)},
    "famille": {"membres": ("personne", 1, None)},
    "enquete": {"sujets": (SUJETS, 1, None), "citations": ("citation", 0, None),
                "assertions": ("assertion", 0, None), "documents": ("document", 0, None)},
    "source": {},
    "document": {"source": ("source", 1, 1), "derive_de": ("document", 0, None)},
    "piece": {"document": ("document", 1, 1)},
    "citation": {"document": ("document", 1, 1), "piece": ("piece", 0, 1), "note": ("note", 0, 1)},
    "observation": {"sujets": (SUJETS, 1, None), "citation": ("citation", 1, None)},
    "assertion": {"sujets": (SUJETS, 1, None), "appuis": (("observation", "citation"), 0, None),
                  "contradictions": (("observation", "citation"), 0, None)},
    "journal": {"enquete": ("enquete", 1, 1), "trace": ("citation", 0, None),
                "source": ("source", 0, None), "corrige": ("journal", 0, 1)},
    "correspondance": {"enquete": ("enquete", 0, 1), "trace": ("citation", 0, None),
                       "pieces": ("piece", 0, None)},
    "audit": {"sujets": (SUJETS, 0, None), "import": ("import_gedcom", 0, 1),
              "citations": ("citation", 0, None), "precedent": ("audit", 0, 1)},
    "note": {"enquete": ("enquete", 0, 1), "sujets": (SUJETS, 0, 1)},
}


class Refus(ValueError):
    """Le code de diagnostic ne contient jamais de nom, de chemin ni d'UUID."""


def exiger(condition, code):
    if not condition:
        raise Refus(code)


def mapping_unique(paires):
    mapping = {}
    for cle, valeur in paires:
        exiger(isinstance(cle, str), "cle_non_textuelle")
        exiger(cle not in mapping, "cle_repetee")
        mapping[cle] = valeur
    return mapping


if yaml is not None:
    class YAMLStrict(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            return mapping_unique(
                (self.construct_object(cle, deep=deep), self.construct_object(valeur, deep=deep))
                for cle, valeur in node.value
            )


def uuid_canonique(valeur):
    try:
        return isinstance(valeur, str) and str(UUID(valeur)) == valeur
    except ValueError:
        return False


def lire(repertoire, nom):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    if isinstance(repertoire, int):
        descripteur = os.open(nom, flags, dir_fd=repertoire)
        attendu = None
    else:
        chemin = repertoire / nom
        attendu = chemin.lstat()
        exiger(stat.S_ISREG(attendu.st_mode), "fichier_non_ordinaire")
        descripteur = os.open(chemin, flags)
    with os.fdopen(descripteur, "rb") as fichier:
        avant = os.fstat(fichier.fileno())
        exiger(stat.S_ISREG(avant.st_mode), "fichier_non_ordinaire")
        exiger(attendu is None or os.path.samestat(attendu, avant), "copie_instable")
        exiger(avant.st_size <= MAX_FICHIER, "fichier_trop_grand")
        brut = fichier.read(MAX_FICHIER + 1)
        apres = os.fstat(fichier.fileno())
        exiger((avant.st_ino, avant.st_size, avant.st_mtime_ns, avant.st_ctime_ns) ==
               (apres.st_ino, apres.st_size, apres.st_mtime_ns, apres.st_ctime_ns) and
               len(brut) == avant.st_size, "copie_instable")
        return brut


def charger_note(brut, *, prive=False):
    entree = ENTETE.match(brut[:48_000])
    exiger(entree and entree.end() <= 48_000, "entete_absente_ou_trop_longue")
    texte = entree[1].decode("utf-8")
    exiger(not any(isinstance(t, (yaml.AliasToken, yaml.AnchorToken, yaml.TagToken)) for t in yaml.scan(texte)),
           "yaml_hors_profil")
    d = yaml.load(texte, Loader=YAMLStrict)
    exiger(isinstance(d, dict) and ((d.get("fictif") is not True) if prive else d.get("fictif") is True), "profil_non_autorise")
    d, profil = normaliser(d)
    exiger(type(d.get("schema")) is int and d["schema"] == 1, "version_source_non_prise_en_charge")
    exiger(uuid_canonique(d.get("id")) and isinstance(d.get("type"), str) and d["type"] in ROLES and
           type(d.get("revision")) is int and d["revision"] > 0, "identite_ou_type_invalide")
    exiger(isinstance(d.get("titre"), str) and d["titre"].strip(), "titre_invalide")
    return d, brut[entree.end():].decode("utf-8"), profil


def normaliser(d):
    if "id_ancestorscope" in d or "schema_ancestorscope" in d:
        exiger(d.get("profil_ancestorscope") == PROFIL, "profil_non_autorise")
        lot = d.get("type_ancestorscope")
        exiger(isinstance(lot, str) and lot.strip(), "type_historique_absent")
        titre = d.get("titre")
        return {"id": d.get("id_ancestorscope"), "schema": d.get("schema_ancestorscope"),
                "revision": d.get("revision_ancestorscope"), "type": "note",
                "titre": titre if isinstance(titre, str) and titre.strip() else "Note historique",
                "lot_transport": lot}, "historique"
    if d.get("profil_ancestorscope") == PROFIL:
        return d, "plat"
    if "profil_ancestorscope" not in d and ("attrs" in d or "refs" in d):
        attrs, refs = d.get("attrs", {}), d.get("refs", {})
        exiger(isinstance(attrs, dict) and isinstance(refs, dict), "profil_relationnel_invalide")
        exiger(not any(k.startswith("ref_") for k in d), "profils_melanges")
        entete = {k: d.get(k) for k in ("schema", "id", "type", "revision", "titre")}
        # Les champs étrangers restent dans l'original. Aucun alias de statut ni de preuve.
        champs = ("sosa", "chemin", "date", "lieu", "repere", "portee", "nature", "resultat",
                  "perimetre_lu", "categorie", "priorite", "etat", "certitude")
        normalise = {k: attrs[k] for k in champs if k in attrs}
        normalise.update(entete)
        normalise.update({"ref_" + k: v for k, v in refs.items()})
        return normalise, "relationnel"
    raise Refus("profil_non_autorise")


def cible(d, role):
    objets = d.get("ref_" + role, [])
    return objets[0] if objets else None


def valider_refs(notes):
    for d in notes.values():
        regles = ROLES[d["type"]]
        exiger(all(k[4:] in regles for k in d if k.startswith("ref_")), "role_inconnu")
        for role, (genre, mini, maxi) in regles.items():
            refs = d.get("ref_" + role, [])
            exiger(isinstance(refs, list) and all(uuid_canonique(r) for r in refs) and
                   mini <= len(refs) and (maxi is None or len(refs) <= maxi), "reference_invalide")
            exiger(len(set(refs)) == len(refs), "reference_repetee")
            exiger(all(ref in notes for ref in refs), "lien_pendant")
            genres = (genre,) if isinstance(genre, str) else genre
            exiger(all(notes[ref]["type"] in genres for ref in refs), "type_de_reference_invalide")


def texte(d, champ, obligatoire=False):
    v = d.get(champ, "")
    exiger(isinstance(v, str) and (not obligatoire or v.strip()), "champ_textuel_invalide")
    return v


def projection(notes, corps, *, prive=False, lecture_sans_centre=False):
    personnes, racines, vues, objets, reserves = {}, {}, {}, [], []

    def reserver(id_, code, refs=None):
        reserves.append({"id": id_, "code": code, "refs": refs or {}})

    def sujets_personnes(id_, d):
        sujets = d.get("ref_sujets", [])
        non_projetes = [s for s in sujets if s not in personnes]
        if non_projetes:
            reserver(id_, "sujets_non_projetes", {"sujets": non_projetes})
        return [s for s in sujets if s in personnes]
    for id_, d in notes.items():
        type_ = d["type"]
        if type_ == "personne":
            personnes[id_] = {"id": id_, "nom": d["titre"], "faits": [], "proches": []}
        elif type_ == "centre":
            racines[id_] = cible(d, "racine")

    positions = set()
    imports = defaultdict(list)
    for id_, d in notes.items():
        type_ = d["type"]
        if type_ == "position":
            centre, import_, personne = (cible(d, r) for r in ("centre", "import", "personne"))
            sosa = d.get("sosa")
            exiger(type(sosa) is int and 1 <= sosa < 2**53, "sosa_invalide")
            chemin = d.get("chemin")
            exiger(chemin == [{"0": "pere", "1": "mere"}[b] for b in bin(sosa)[3:]], "chemin_sosa_incoherent")
            exiger(cible(notes[centre], "arbre") == cible(notes[import_], "arbre"), "position_hors_arbre")
            cle = (centre, import_, sosa)
            exiger(cle not in positions, "position_sosa_repetee")
            positions.add(cle)
            if (centre, import_) not in vues:
                vues[centre, import_] = {}
                imports[centre].append(import_)
            if personne:
                vues[centre, import_][str(sosa)] = personne
            else:
                reserver(id_, "position_sans_personne", {"centre": [centre], "import": [import_]})
            observation = cible(d, "observation")
            if observation:
                exiger(cible(notes[observation], "import") == import_, "observation_hors_import")
                personne_observee = cible(notes[observation], "personne")
                exiger(not (personne and personne_observee) or personne == personne_observee,
                       "position_et_observation_incoherentes")
        elif type_ == "evenement":
            fait = {"titre": d["titre"], "date": texte(d, "date"), "lieu": texte(d, "lieu")}
            for sujet in sujets_personnes(id_, d):
                personnes[sujet]["faits"].append(fait)
        elif type_ == "relation":
            parent, enfant = cible(d, "parent"), cible(d, "enfant")
            participants = d.get("ref_sujets", [])
            if participants and not parent and not enfant:
                exiger(len(participants) == 2, "relation_invalide")
                reserver(id_, "relation_non_orientee", {"sujets": participants})
            else:
                exiger(parent and enfant and parent != enfant and not participants, "relation_invalide")
                personnes[enfant]["proches"].append({"role": d["titre"], "personne": parent})
        elif type_ in {"arbre", "import_gedcom", "centre", "personne"}:
            continue
        elif type_ in {"famille", "identite_import", "correspondance", "audit"}:
            reserver(id_, "objet_non_projete", {r: d["ref_" + r] for r in ROLES[type_] if d.get("ref_" + r)})
        else:
            objet = {"id": id_, "type": type_, "titre": d["titre"], "texte": corps[id_], "refs": {}}
            non_projetes = {"document": ("derive_de",), "citation": ("note",), "journal": ("source", "corrige")}
            reste = {r: d["ref_" + r] for r in non_projetes.get(type_, ()) if d.get("ref_" + r)}
            if reste:
                reserver(id_, "roles_non_projetes", reste)
            if type_ == "enquete":
                objet["type"] = "dossier"
                assertions = d.get("ref_assertions", [])
                objet["refs"] = {"personnes": sujets_personnes(id_, d), "citations": d.get("ref_citations", []),
                                 "hypotheses": [a for a in assertions if notes[a].get("nature") == "hypothese"],
                                 "constats": [a for a in assertions if notes[a].get("nature") == "documentee"],
                                 "documents": d.get("ref_documents", [])}
            elif type_ in {"document", "piece", "citation"}:
                objet["refs"] = {r: d["ref_" + r] for r in ROLES[type_] if d.get("ref_" + r) and r not in reste}
                if type_ == "citation":
                    objet["repere"] = texte(d, "repere", True)
                    if prive and (d.get("portee") is None or isinstance(d["portee"], str) and not d["portee"].strip()):
                        objet["portee"] = ""
                        reserver(id_, "citation_sans_portee")
                    else:
                        objet["portee"] = texte(d, "portee", True)
                    piece = cible(d, "piece")
                    exiger(not piece or cible(notes[piece], "document") == cible(d, "document"), "piece_hors_document")
            elif type_ == "observation":
                objet["refs"] = {"sujet": sujets_personnes(id_, d), "citations": d["ref_citation"]}
            elif type_ == "assertion":
                nature = d.get("nature")
                exiger(nature in ("hypothese", "documentee"), "assertion_hors_profil")
                objet["type"] = "hypothese" if nature == "hypothese" else "constat"
                appuis, objections = d.get("ref_appuis", []), d.get("ref_contradictions", [])
                exiger(nature != "documentee" or appuis, "constat_sans_appui")
                exiger(not set(appuis) & set(objections), "appui_contradictoire")
                objet["refs"] = {"sujet": sujets_personnes(id_, d), "appuis": appuis, "objections": objections}
            elif type_ == "journal":
                for k in ("date", "resultat"):
                    if prive and (d.get(k) is None or isinstance(d[k], str) and not d[k].strip()):
                        objet[k] = ""
                        reserver(id_, "journal_sans_" + k)
                    else:
                        objet[k] = texte(d, k, True)
                perimetre = texte(d, "perimetre_lu") if d.get("perimetre_lu") is not None else ""
                exiger(objet["resultat"] in {"lecture", "acces_bloque", "negatif_circonscrit"} or
                       (prive and not objet["resultat"]), "resultat_inconnu")
                exiger(objet["resultat"] != "acces_bloque" or not perimetre, "blocage_avec_perimetre")
                exiger(objet["resultat"] != "negatif_circonscrit" or perimetre.strip(), "negatif_sans_perimetre")
                objet["perimetre"] = perimetre
                objet["refs"] = {"dossier": d["ref_enquete"], "traces": d.get("ref_trace", [])}
            elif type_ == "note":
                categorie = d.get("categorie")
                exiger(categorie is None or (isinstance(categorie, str) and 0 < len(categorie.strip()) <= 90),
                       "categorie_invalide")
                priorite = d.get("priorite", False)
                exiger(type(priorite) is bool, "priorite_invalide")
                etat, certitude = d.get("etat", "non_renseigne"), d.get("certitude", "non_evaluee")
                exiger(etat in ("ouverte", "en_attente", "terminee", "non_renseigne") and
                       certitude in ("rapportee", "hypothese", "non_evaluee"), "statut_note_invalide")
                objet.update(categorie=categorie, etat=etat, certitude=certitude, priorite=priorite,
                             refs={"dossier": d.get("ref_enquete", []), "sujet": sujets_personnes(id_, d)})
            objets.append(objet)
    centres = []
    for centre, racine in racines.items():
        if not imports[centre]:
            reserver(centre, "centre_sans_positions")
        for ordre, import_ in enumerate(imports[centre], start=1):
            pos = vues[centre, import_]
            if not racine or pos.get("1") != racine:
                reserver(centre, "racine_non_resolue", {"import": [import_]})
                continue
            multiple = len(imports[centre]) > 1
            id_vue = str(uuid5(NAMESPACE_URL, "ancestorscope-v3-vue:" + centre + ":" + import_)) if multiple else centre
            centres.append({"id": id_vue, "centre": centre, "import": import_, "personne": racine,
                            "positions": pos, "nom_import": notes[import_]["titre"] if multiple else "",
                            "ordre_import": ordre})
    exiger(centres or (prive and lecture_sans_centre and racines), "racine_ou_import_incoherent")
    return {"schema": "ancestorscope.v3.lecture", "version": 1, "provenance": "carnet-local-v3" if prive else "copie-fictive-v3",
            "personnes": list(personnes.values()), "centres": centres, "objets": objets, "reserves": reserves}


def adapter(racine, *, prive=False, lecture_sans_centre=False):
    exiger(yaml is not None, "dependance_pyyaml_absente")
    racine = Path(racine)
    exiger(racine.is_dir() and not racine.is_symlink(), "repertoire_indirect")
    repertoire = (os.open(racine, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                  if os.open in os.supports_dir_fd and hasattr(os, "O_DIRECTORY") else racine)
    try:
        manifeste_brut = lire(repertoire, MANIFESTE_LOCAL if prive else MANIFESTE)
        manifeste = json.loads(manifeste_brut, object_pairs_hook=mapping_unique)
        exiger(isinstance(manifeste, dict) and manifeste.get("schema") == (SCHEMA_LOCAL if prive else "ancestorscope.v3.coffre-fictif") and
               type(manifeste.get("version")) is int and manifeste["version"] == 1, "coffre_non_autorise")
        ids = manifeste.get("notes")
        exiger(isinstance(ids, list) and 1 <= len(ids) <= MAX_ENTREES and all(uuid_canonique(u) for u in ids),
               "inventaire_invalide")
        exiger(len(set(ids)) == len(ids), "inventaire_repetee")
        notes, corps, originaux, entrees = {}, {}, {}, {}
        volume = 0
        for id_ in ids:
            brut = lire(repertoire, id_ + ".md")
            volume += len(brut)
            exiger(volume <= MAX_CORPUS, "corpus_trop_grand")
            note, texte_note, profil = charger_note(brut, prive=prive)
            exiger(note["id"] not in notes, "identite_repetee")
            notes[note["id"]] = note
            corps[note["id"]] = texte_note
            entree = {"profil": profil, "schema": note["schema"], "type": note["type"],
                      "revision": note["revision"]}
            if profil == "historique":
                entree["lot_transport"] = note["lot_transport"]
            entrees[note["id"]] = entree
            # Le document canonique complet, extensions et fins de ligne comprises, reste opaque pour l'interface.
            originaux[note["id"]] = base64.b64encode(brut).decode("ascii")
        exiger(list(notes) == ids, "identite_distincte_du_manifeste")
        valider_refs(notes)
        resultat = projection(notes, corps, prive=prive, lecture_sans_centre=lecture_sans_centre)
        return {**resultat, "normalisation": {"version": 1, "entrees": entrees,
                                                     "manifeste": base64.b64encode(manifeste_brut).decode("ascii")},
                "originaux": originaux}
    finally:
        if isinstance(repertoire, int):
            os.close(repertoire)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dossier")
    args = p.parse_args()
    try:
        resultat = adapter(args.dossier)
        sortie = json.dumps(resultat, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        exiger(len(sortie) + 1 <= MAX_COPIE, "copie_trop_volumineuse")
    except Refus as erreur:
        return signaler(str(erreur))
    except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
        return signaler("copie_illisible")
    except yaml.YAMLError:
        return signaler("yaml_invalide")
    sys.stdout.buffer.write(sortie + b"\n")
    return 0


def signaler(code):
    print(json.dumps({"erreur": code}), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
