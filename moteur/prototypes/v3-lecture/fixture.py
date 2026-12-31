"""Fabrique le dossier de recette à partir du seul générateur fictif du lecteur."""
from pathlib import Path
import argparse
import json
import subprocess
from uuid import NAMESPACE_URL, uuid5

import yaml

from adapter import MANIFESTE, PROFIL


def uid(cle):
    return str(uuid5(NAMESPACE_URL, "ancestorscope-v3-lot2-fictif:" + cle))


def fabriquer(dest, volume=False):
    source = json.loads(subprocess.check_output(["node", "-e",
        "console.log(JSON.stringify(require('./modele.js').jeuFictif()))"], cwd=Path(__file__).parent))
    dest.mkdir(mode=0o700)
    ordre = []

    def ajouter(cle, type_, titre, corps="", ref=None, profil="plat", **attrs):
        id_ = uid(cle)
        d = {"profil_ancestorscope": PROFIL, "schema": 1, "id": id_, "type": type_,
             "revision": 1, "titre": titre, "fictif": True, **attrs}
        d.update({"ref_" + k: [uid(v) for v in valeurs] for k, valeurs in (ref or {}).items()})
        if profil == "relationnel":
            d = {"schema": 1, "id": id_, "type": type_, "revision": 3, "titre": titre, "fictif": True,
                 "attrs": attrs, "refs": {r: d["ref_" + r] for r in (ref or {})}}
        elif profil == "historique":
            d = {"profil_ancestorscope": PROFIL, "id_ancestorscope": id_, "schema_ancestorscope": 1,
                 "type_ancestorscope": "dossier_preuve", "revision_ancestorscope": 2, "fictif": True,
                 "titre": titre, "type": "propriete Obsidian fictive", "extension": ["0007", "été"]}
        brut = "---\n" + yaml.safe_dump(d, sort_keys=False, allow_unicode=True) + "---\n" + corps
        (dest / (id_ + ".md")).write_bytes(brut.encode())
        ordre.append(id_)

    ajouter("arbre", "arbre", "Arbre fictif")
    ajouter("import", "import_gedcom", "Instantané fictif", ref={"arbre": ["arbre"]})
    for p in source["personnes"]:
        ajouter(p["id"], "personne", p["nom"])
    for p in source["personnes"]:
        for n, fait in enumerate(p["faits"]):
            ajouter(f"{p['id']}-fait-{n}", "evenement", fait["titre"], ref={"sujets": [p["id"]]},
                    date=fait["date"], lieu=fait["lieu"])
        for n, proche in enumerate(p["proches"]):
            if proche["personne"]:
                ajouter(f"{p['id']}-lien-{n}", "relation", proche["role"],
                        ref={"enfant": [p["id"]], "parent": [proche["personne"]]})
    for c in source["centres"]:
        ajouter(c["id"], "centre", "Centre fictif", ref={"arbre": ["arbre"], "racine": [c["personne"]]})
        for s, personne in c["positions"].items():
            rang = int(s)
            ajouter(f"{c['id']}-sosa-{s}", "position", f"Position {s}", sosa=rang,
                    chemin=[{"0": "pere", "1": "mere"}[b] for b in bin(rang)[3:]],
                    ref={"centre": [c["id"]], "import": ["import"], "personne": [personne]})

    if volume:
        ajouter("import-b", "import_gedcom", "Instantané fictif suivant", ref={"arbre": ["arbre"]}, profil="relationnel")
        for rang, personne in ((1, "p-iris"), (2, "p-luc")):
            ajouter(f"import-b-sosa-{rang}", "position", f"Position {rang} du réexport",
                    chemin=[] if rang == 1 else ["pere"], sosa=rang, profil="relationnel",
                    ref={"centre": ["c-iris"], "import": ["import-b"], "personne": [personne]})
        for i in range(1585 - len(source["personnes"])):
            ajouter(f"personne-volume-{i}", "personne", f"Personne fictive {i:04d}", profil="relationnel")
        for i in range(799):
            ajouter(f"famille-volume-{i}", "famille", f"Famille fictive {i:04d}", profil="relationnel",
                    ref={"membres": [f"personne-volume-{i}", f"personne-volume-{i + 799 if i < 780 else i + 1}"]})
        for i in range(200):
            ajouter(f"date-volume-{i}", "evenement", f"Événement fictif {i:04d}", profil="relationnel",
                    ref={"sujets": [f"personne-volume-{i}"]}, date="1900")
        ajouter("relation-sans-direction", "relation", "Lien fictif sans direction", profil="relationnel",
                ref={"sujets": ["p-iris", "p-luc"]})
        ajouter("observation-sujets", "observation", "Observation sur sujets réservés",
                "Les trois références sont explicites dans le document source.", profil="relationnel",
                ref={"sujets": ["import-b-sosa-2", "relation-sans-direction", "date-volume-0"],
                     "citation": ["q-bapteme"]})

    ajouter("doc-registre", "document", "Vue du registre fictif", ref={"source": ["s-registre"]})
    ajouter("piece-registre", "piece", "Pièce fictive non chargée", ref={"document": ["doc-registre"]},
            chemin="../hors-perimetre-fictif.png")
    ajouter("s-journal", "source", "Registre fictif des tentatives")
    ajouter("doc-journal", "document", "Déroulé de la tentative", ref={"source": ["s-journal"]})
    ajouter("q-journal", "citation", "Trace de la tentative bloquée", "Le registre est resté inaccessible.",
            ref={"document": ["doc-journal"]}, repere="Tentative fictive du 17", portee="Aucune vue lue.")
    ajouter("observation-fictive", "observation", "Lecture consignée dans le carnet",
            "L’observation porte seulement sur la mention du baptême.",
            ref={"sujets": ["p-alban"], "citation": ["q-bapteme"]})
    ajouter("constat-fictif", "assertion", "Baptême mentionné dans l’extrait",
            "Assertion documentaire du carnet, indépendante du GEDCOM.",
            ref={"sujets": ["p-alban"], "appuis": ["observation-fictive"]}, nature="documentee")

    for o in source["objets"]:
        k, type_, titre, corps, refs = (o[x] for x in ("id", "type", "titre", "texte", "refs"))
        if type_ == "dossier":
            ajouter(k, "enquete", titre, corps, {"sujets": refs["personnes"], "citations": refs["citations"],
                     "assertions": refs.get("hypotheses", []) + ["constat-fictif"], "documents": ["doc-registre"]})
        elif type_ == "citation":
            ajouter(k, type_, titre, corps, {"document": ["doc-registre"], "piece": ["piece-registre"]},
                    repere=o["repere"], portee=o["portee"])
        elif type_ == "hypothese":
            ajouter(k, "assertion", titre, corps, {"appuis": refs["appuis"], "contradictions": refs["objections"],
                    "sujets": ["p-alban"]}, nature="hypothese")
        elif type_ == "journal":
            ajouter(k, type_, titre, corps, {"enquete": refs["dossier"], "trace": refs.get("traces", ["q-journal"])},
                    date=o["date"], resultat=o["resultat"], perimetre_lu=o.get("perimetre"))
        elif type_ == "note":
            attrs = {"categorie": o["categorie"], "etat": o["etat"], "certitude": o["certitude"], "priorite": o["priorite"]}
            if k == "n-1":
                attrs["extension_fictive"] = {"valeur": "0007", "liste": ["été", None]}
                corps += "\r\n![[../hors-perimetre-fictif.png]]\r\n<em>Témoin fictif littéral</em>\r\n"
            if k == "n-2":
                attrs["categorie"] = "Catégorie fictive supplémentaire"
            profil = "plat"
            if volume:
                numero = int(k.split("-")[1])
                profil = ("historique", "relationnel", "plat")[numero % 3]
                ligne = "Ligne de recherche fictive, été 1900. Lien historique [[Fiche fictive#Vue]].\r\n"
                taille = 1_650_000 if numero <= 4 else 30_000
                corps = (corps + "\r\n" + ligne * (taille // len(ligne.encode())) +
                         f"Fin de la note fictive {numero:03d}.")
            ajouter(k, type_, titre, corps, {"enquete": refs.get("dossier", []), "sujets": refs.get("sujet", [])},
                    profil=profil, **attrs)
        else:
            ajouter(k, type_, titre, corps, refs)
    (dest / MANIFESTE).write_text(json.dumps({"schema": "ancestorscope.v3.coffre-fictif", "version": 1,
                                            "notes": ordre}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dossier_neuf", type=Path)
    p.add_argument("--volume", action="store_true")
    args = p.parse_args()
    fabriquer(args.dossier_neuf, args.volume)
