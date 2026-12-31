"""Construit uniquement un disque et un échange V3 fictifs, prêts pour une recette locale."""
import argparse
import base64
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[1]
LECTURE = ICI.parent / "v3-lecture"
sys.path[:0] = [str(RACINE), str(LECTURE)]

import disque
from medias import Medias, Reference
from dossier import Dossier
from adapter import adapter
from fixture import fabriquer, uid
from pont import resoudre


def arbre_fictif(url_media=None):
    personnes = (
        ("p-iris", "Iris /Exemple/", "F", 1840, "iris"),
        ("p-alban", "Alban /Exemple/", "M", 1808, "alban"),
        ("p-celia", "Célia /Exemple/", "F", 1813, "celia"),
        ("p-remi", "Rémi /Exemple/", "M", 1770, ""),
        ("p-luc", "Luc /Démonstration/", "M", 1843, "luc"),
        ("p-homonyme", "Alban /Exemple/", "F", 1817, ""),
        ("p-double1", "Camille /Ambigu/", "F", 1774, ""),
        ("p-double2", "Camille /Ambigu/", "F", 1776, ""),
    )
    id_ged = {cle: f"@I{n}@" for n, (cle, *_) in enumerate(personnes, start=1)}
    lignes = ["0 HEAD", "1 CHAR UTF-8"]
    uids, identites_carnet = {}, {}
    for cle, nom, sexe, an, fam in personnes:
        identite = "serie-test/" + ("collision" if cle.startswith("p-double") else cle)
        uids[id_ged[cle]] = [identite]
        identites_carnet[id_ged[cle]] = uid(cle)
        lignes.extend([f"0 {id_ged[cle]} INDI", f"1 NAME {nom}", f"1 SEX {sexe}", f"1 _UID {identite}",
                       "1 BIRT", f"2 DATE {an}", "1 DEAT", f"2 DATE {an+65}"])
        if fam:
            lignes.append(f"1 FAMC @F{fam}@")
        if url_media and cle == "p-alban":
            lignes.extend(["1 OBJE", f"2 FILE {url_media}", "2 TITL Pièce de recette", "2 _PRIM Y"])
    familles = (
        ("iris", "p-alban", "p-celia"),
        ("alban", "p-remi", "p-double1"),
        ("celia", "p-remi", "p-double2"),
        ("luc", "p-alban", "p-homonyme"),
    )
    for fam, pere, mere in familles:
        lignes.extend([f"0 @F{fam}@ FAM", f"1 HUSB {id_ged[pere]}", f"1 WIFE {id_ged[mere]}"])
    gedcom = ("\n".join(lignes + ["0 TRLR"]) + "\n").encode()
    registre = {"sha_export": hashlib.sha256(gedcom).hexdigest(), "uids": {"INDI": uids},
                "id_pilote": identites_carnet}
    return gedcom, [id_ged[k] for k in ("p-iris", "p-luc")], registre


def embarquer_configuration(personnes, montrer, gedcom, registre, import_id):
    affichees, _ = disque.exposes(personnes, montrer)
    observations = {
        xref: [v.split(":", 1)[1] for v in p.get("uids", []) if v.startswith("UID:")]
        for xref, p in personnes.items()
    }
    empreinte = hashlib.sha256(gedcom).hexdigest()
    carte, _ = resoudre(observations, registre, empreinte)
    identites = [carte.get(xref) if montrer and not (p.get("reserve") or p.get("tus")) else None
                  for xref, p in affichees.items()]
    return {"importId": import_id, "empreinte": empreinte, "identites": identites}


def json_html(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def proteger(page, local=False):
    # Les scripts embarqués sont connus à la construction. Le document ne charge aucun script externe.
    scripts = set(re.findall(r"<script>(.*?)</script>", page, flags=re.S))
    empreintes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"
                           for s in sorted(scripts))
    connexion = "'self'" if local else "'none'"
    politique = (f"default-src 'none'; script-src {empreintes}; style-src 'unsafe-inline'; "
                 f"img-src data: blob:; font-src data: blob:; frame-src blob:; connect-src {connexion}; "
                 "base-uri 'none'; form-action 'none'; object-src 'none'")
    meta = '<meta http-equiv="Content-Security-Policy" content="' + escape(politique, quote=True) + '">'
    return page.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + meta, 1)


def galerie_fictive(racine):
    """Insère dans le disque de recette des médias locaux générés pour le test."""
    photo = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a3WQAAAAASUVORK5CYII=")
    medias = Medias(racine)
    personne = uid("p-alban")
    ref = Reference(personne, "photo-fictive.png", "Portrait fictif", "", "fichier_local", False)
    portrait = medias.joindre(ref, photo)
    medias.definir_portrait(personne, portrait)
    return {personne: [{
        "titre": ref.titre, "source": ref.fichier, "portrait": True,
        "image": "data:image/png;base64," + base64.b64encode(photo).decode("ascii"),
    }]}


def construire(dest, local=None, url_media=None):
    dest.mkdir(mode=0o700)
    gedcom, centres, registre = arbre_fictif(url_media)
    ged = dest / "arbre-fictif.ged"
    ged.write_bytes(gedcom)
    personnes = disque.lire_gedcom(ged)
    cfg = embarquer_configuration(personnes, True, gedcom, registre, uid("import"))
    with TemporaryDirectory(dir=dest) as temp:
        notes = Path(temp) / "notes"
        fabriquer(notes)
        copie = adapter(notes)
        cfg["medias"] = galerie_fictive(Path(temp))
        portable = Dossier(notes).exporter().decode("utf-8")
    # Les originaux Markdown ne font pas partie de cet échange de lecture dérivé.
    copie.pop("originaux")
    copie.pop("normalisation", None)
    echange = {"schema": "ancestorscope.v3.integration-fictive", "version": 1,
               "importId": cfg["importId"], "empreinte": cfg["empreinte"], "carnet": copie}
    (dest / "carnet-fictif.json").write_text(json_html(echange), encoding="utf-8")
    for nom, montrer in (("disque-v3-fictif.html", True), ("disque-v3-fictif-masque.html", False)):
        configuration = cfg if montrer else embarquer_configuration(personnes, False, gedcom, registre, uid("import"))
        page = greffer(personnes, centres, montrer, configuration, local,
                       {"base": echange, "graine": portable} if montrer else None, demo=True)
        if local and montrer:
            return page
        (dest / nom).write_bytes(page)



def greffer_references(page, refs):
    textes = json.loads((ICI / "textes.json").read_text())
    visuel = {k: v["referencesMedias"] for k, v in textes.items()}
    script = ("const ReferencesMedias = " + json_html(refs) + ";\n" +
              "const TextesMedias = " + json_html(visuel) + ";\n" +
              (ICI / "references-medias.js").read_text())
    return page + "\n<script>" + script + "</script>\n"

def greffer(personnes, centres, montrer, cfg, local, portable=None, *, demo=False, langue="fr", page=None):
    css = (ICI / "carnet.css").read_text()
    script = ("const LienV3 = " + json_html(cfg) + ";\n" +
              "const EditionV3 = " + json_html(local) + ";\n" +
              (ICI / "portable.js").read_text() + "\n" +
              "const PortableV3 = " + json_html(portable) + ";\n" +
              (LECTURE / "modele.js").read_text() + "\n" +
              "const TextesV3 = " + json_html(json.loads((ICI / "textes.json").read_text())) + ";\n" +
              (ICI / "edition.js").read_text() + "\n" +
              (ICI / "carnet.js").read_text())
    if page is None:
        disque.LANGUE = langue
        page, _ = disque.construire(personnes, centres, montrer, "", langue, ["fr"],
                                    disque.charger_historique(), demo=demo, carnet_page=True)
    marque = "const CHEMIN=new Map();"
    if page.count(marque) != 1:
        raise ValueError("Point de liaison du disque introuvable")
    page = page.replace(marque, marque + """
window.contexteV3Pour = s => {
  const rang = CASE.get(s), numero = CHEMIN.get(s);
  return rang !== undefined && CENTRES[contexte]?.cases[numero] === rang
    ? {rang, centre: contexte, numero} : null;
};
""", 1)
    page = greffer_references(page, cfg.get("referencesMedias", {}))
    return proteger(page + "\n<style>" + css + "</style>\n<script>" + script + "</script>\n",
                    local=bool(local and not local.get("web"))).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    construire(parser.parse_args().destination)
