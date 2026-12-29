"""« Dossier de notes » dans Chromium : coffre fictif en mémoire, FR et EN. Appelé par tests/regression.py."""
import json, pathlib, tempfile

from test_unit import gedcom, kit, lancer, reglages
from test_carnet import ARBRE, FICHES, STATUTS, commande, coffre
from navigateur_carnet import action, faites, attendre, fichier, modifier, ouvrir_page, telecharger
import carnet, disque

# Faux dossier : mêmes appels que l'API d'accès aux fichiers, chaque accès est journalisé.
FAUX = """
window.__d={},window.__acces=[],window.__perm=[],window.__refus=false,window.__panne="",window.__avant=null;
const introuvable=()=>new DOMException("introuvable","NotFoundError");
const fichier=(d,nom,chemin)=>({kind:"file",name:nom,
 async getFile(){if(!(nom in d))throw introuvable();return new File([d[nom]],nom)},
 async createWritable(){if(window.__panne&&chemin.includes(window.__panne))throw new Error("disque plein");let t;
  return{async write(x){t=x;if(window.__avant&&!chemin.includes("Sauvegardes")){window.__avant(d,nom);window.__avant=null}},
   async close(){d[nom]=new TextDecoder("utf-8",{ignoreBOM:true}).decode(t)},async abort(){}}}});
const dossier=(d,nom,chemin)=>({kind:"directory",name:nom,
 async getDirectoryHandle(n,o){window.__acces.push(chemin+n);if(!(n in d)){if(!o?.create)throw introuvable();d[n]={}}
  if(typeof d[n]!=="object")throw new DOMException("","TypeMismatchError");return dossier(d[n],n,chemin+n+"/")},
 async getFileHandle(n,o){window.__acces.push(chemin+n);if(!(n in d)){if(!o?.create)throw introuvable();d[n]=""}return fichier(d,n,chemin+n)},
 async requestPermission(o){window.__perm.push(o.mode);return window.__refus?"denied":"granted"},
 values(){throw new Error("énumération interdite")},entries(){throw new Error("énumération interdite")},keys(){throw new Error("énumération interdite")}});
window.showDirectoryPicker=async o=>{window.__perm.push("choix:"+o.mode);return dossier(window.__d,"Coffre","")};
"""
# Texte libre, marque d'ordre des octets et fins de ligne Windows : tout doit rester à l'octet près.
LIBRE = ("\ufeff# Fiches de recherche\r\n\r\nTexte libre [[lien]] é\r\n\r\n## S4\r\n- Objectif:   Ancien objectif\r\n"
         "- Preuves: acte\r\nNote manuelle\u2028suite\r\n\r\n## Divers\r\n- Objectif: à ne pas toucher")


def clic(page, zone, nom):
    cible = f'#{zone} [data-dn="{nom}"]'
    avant = page.evaluate("z=>+document.getElementById(z)?.dataset.fait||+document.getElementById('nb-panneau').dataset.dn||0", zone)
    page.click(cible)
    cle = "#nb-panneau" if zone == "dn-panneau" else "#dn-fiche"
    attribut = "dn" if zone == "dn-panneau" else "fait"
    page.wait_for_function("a=>+(document.querySelector(a[0])?.dataset[a[1]]||0)>a[2]", arg=[cle, attribut, avant])


def notes(page):
    return page.evaluate("__d['Disque généalogique']")


def poser(page, fiches=LIBRE, statuts=STATUTS):
    page.evaluate("([f,s])=>__d['Disque généalogique']={'Fiches.md':f,'Priorités et statuts.md':s}", [fiches, statuts])


def retour(page):
    return page.inner_text("#dn-retour")


def verifier_page(navigateur, langue):
    ui = disque.LANGUES[langue]["ui"]
    with tempfile.TemporaryDirectory() as tmp:
        d = pathlib.Path(tmp)
        kit(d, gedcom(*ARBRE))
        v = coffre(d)
        base = {"centre": "@I1@", "langue": langue, "coffre_obsidian": str(v)}
        reglages(d, **base)
        commande(d, "exporter", "mes.json")
        depart = (d / "mes.json").read_text(encoding="utf-8")
        reglages(d, **{**base, "coffre_obsidian": ""})
        assert lancer(d).returncode == 0
        disque_html, erreurs = d / "disque.html", []

        # Sans accès aux dossiers : rien n'est proposé.
        page = ouvrir_page(navigateur, disque_html, erreurs, False)
        page.evaluate("delete window.showDirectoryPicker")
        action(page, "creer")
        assert page.locator("#dn-panneau").count() == 0
        page.context.close()

        page = ouvrir_page(navigateur, disque_html, erreurs, False)
        page.evaluate("()=>{" + FAUX.replace("const introuvable", "var introuvable").replace("const fichier", "var fichier").replace("const dossier", "var dossier") + "}")
        poser(page)
        assert page.evaluate("__acces.length+__perm.length") == 0, "aucun accès sans clic"
        clic(page, "dn-panneau", "choisir")
        assert page.evaluate("__perm") == ["choix:read"]
        assert ui["dn_access_read"] in page.inner_text("#dn-panneau")
        assert ui["dn_need_notebook"] in page.inner_text("#dn-panneau")
        fichier(page, "ouvrir", d / "mes.json")
        revision = page.evaluate("CARNET_PAGE.etat().carnet.revision")

        # Comparaison : différences affichées, rien d'écrit ; annulation.
        modifier(page, 4, "objective", "Nouvel objectif « é »")
        avant = notes(page)
        clic(page, "dn-fiche", "comparer")
        apercu = page.inner_text("#dn-fiche")
        assert "- - Objectif:   Ancien objectif" in apercu and "+ - Objectif:   Nouvel objectif « é »" in apercu, apercu
        assert "Coffre/Disque généalogique/Fiches.md" in apercu and "S4" in apercu
        clic(page, "dn-fiche", "annuler")
        assert notes(page) == avant and page.evaluate("__perm") == ["choix:read"], "lecture seule"

        # Écriture : permission demandée, copie vérifiée, seules les lignes visées changent.
        clic(page, "dn-fiche", "comparer")
        clic(page, "dn-fiche", "confirmer")
        apres = notes(page)
        champs = next(e for e in carnet.decoder(page.evaluate("CARNET_PAGE.encoder(CARNET_PAGE.etat().carnet)").encode(), "page")["investigations"]
                      if e["path"] == "00")["fields"]
        attendu = LIBRE.replace("   Ancien objectif", "   Nouvel objectif « é »").replace("- Preuves: acte", "- Preuves: " + champs["evidence"])
        attendu = attendu.replace(champs["evidence"] + "\r\n", champs["evidence"] + "\r\n" + "".join(
            f"- {disque.LANGUES['fr']['notes']['fields'][c][0]}: {champs[c]}\r\n" for c in ("question", "next_action", "checked") if c in champs))
        assert apres["Fiches.md"] == attendu, apres["Fiches.md"]
        assert apres["Priorités et statuts.md"] == STATUTS
        (copie,) = apres["Sauvegardes AncestorScope"].values()
        assert copie == LIBRE, "copie restaurable"
        assert page.evaluate("__perm") == ["choix:read", "readwrite"]
        clic(page, "dn-fiche", "comparer")
        assert retour(page) == ui["dn_same"]

        # Refus, panne de sauvegarde, panne d'écriture, conflit : les notes restent intactes.
        for reglage, message in (("__refus=true", "dn_denied"), ("__panne='Sauvegardes'", "dn_backup_failed"),
                                 ("__panne='Disque généalogique/Fiches.md'", "dn_write_failed"),
                                 ("__avant=(d,n)=>{d[n]+='Obsidian'}", "dn_conflict")):
            poser(page)
            page.evaluate("__refus=false,__panne='',__avant=null")
            clic(page, "dn-fiche", "comparer")
            page.evaluate("()=>{" + reglage + "}")
            clic(page, "dn-fiche", "confirmer")
            assert retour(page) == ui[message], (reglage, retour(page))
            assert notes(page)["Fiches.md"] == LIBRE + ("Obsidian" if "conflict" in message else ""), reglage
        page.evaluate("__refus=false,__panne='',__avant=null")

        # Panne sur la seconde note : la première, déjà écrite, est rétablie.
        autres = STATUTS.replace("| 4 | prioritaire | Parents à trouver |", "| 4 | attente | |")
        poser(page, statuts=autres)
        clic(page, "dn-fiche", "comparer")
        page.evaluate("()=>{__panne='Disque généalogique/Fiches.md'}")
        clic(page, "dn-fiche", "confirmer")
        assert retour(page) == ui["dn_write_failed"]
        assert (notes(page)["Priorités et statuts.md"], notes(page)["Fiches.md"]) == (autres, LIBRE)
        assert sorted(notes(page)["Sauvegardes AncestorScope"].values()) == sorted([autres, LIBRE])
        page.evaluate("()=>{__panne=''}")

        # Un motif écrit à la main n'est ni supprimé avec son statut, ni passé à un autre (recette Mac de 19a4583).
        memo = STATUTS + "| 4 | attente | MEMO-MANUEL-UNIQUE |\n"
        for statuts in (memo, STATUTS.replace("prioritaire", "attente")):
            poser(page, statuts=statuts)
            page.evaluate("__perm.length=0")
            clic(page, "dn-fiche", "comparer")
            assert retour(page) == ui["dn_reason_lost"], retour(page)
            assert page.locator('#dn-fiche [data-dn="confirmer"]').count() == 0 and page.evaluate("__perm") == []
            assert notes(page) == {"Fiches.md": LIBRE, "Priorités et statuts.md": statuts}
        # Une ligne sans motif en trop est retirée ; le seul statut remplacé garde son motif.
        ecrit = lambda s, voulus: page.evaluate("([s,v])=>DOSSIER_NOTES.modifierStatuts(s,4,v)", [s, voulus])
        assert ecrit(STATUTS + "| 4 | attente | |\n", ["priority", "check"]) == STATUTS
        assert ecrit("| 4 | attente | MEMO |\n", ["check"]) == f"| 4 | {disque.LANGUES[langue]['notes']['statuses']['check'][0]} | MEMO |\n"

        # Modification entre la comparaison et la confirmation.
        poser(page)
        clic(page, "dn-fiche", "comparer")
        page.evaluate("__d['Disque généalogique']['Fiches.md']+=' '")
        clic(page, "dn-fiche", "confirmer")
        assert retour(page) == ui["dn_conflict"] and notes(page)["Fiches.md"] == LIBRE + " "

        # Structure inconnue ou ambiguë, valeur sur plusieurs lignes, fichier déplacé, cible ambiguë.
        for fiches, message in (("## S4\n- Objectif: a\n- Objectif: b\n", "dn_ambiguous"), ("## S4\n- Objectif: a\n  suite\n", "dn_ambiguous")):
            poser(page, fiches)
            clic(page, "dn-fiche", "comparer")
            assert retour(page) == ui[message].replace("{field}", ui["field_objective"]) and notes(page)["Fiches.md"] == fiches
        poser(page)
        page.evaluate("delete __d['Disque généalogique']['Fiches.md']")
        clic(page, "dn-fiche", "comparer")
        assert retour(page) == ui["dn_absent"] and "Fiches.md" not in notes(page)
        poser(page)
        page.evaluate("__d['Genealogy wheel']={}")
        clic(page, "dn-fiche", "comparer")
        assert "Genealogy wheel" in retour(page), retour(page)
        page.evaluate("delete __d['Genealogy wheel']")
        modifier(page, 4, "evidence", "deux\nlignes")
        poser(page)
        clic(page, "dn-fiche", "comparer")
        assert retour(page) == ui["dn_value"].replace("{field}", ui["field_evidence"]) and notes(page)["Fiches.md"] == LIBRE

        # Reprise des notes dans le carnet : aperçu, annulation, puis choix explicite.
        fichier(page, "ouvrir", d / "mes.json")
        poser(page, FICHES.replace("Archives", "Depuis Obsidian"))
        clic(page, "dn-panneau", "importer")
        assert page.evaluate("CARNET_PAGE.etat().carnet.revision") == revision
        action(page, "annuler")
        clic(page, "dn-panneau", "importer")
        action(page, "remplacer")
        page.evaluate("fiche(4)")
        assert page.input_value('#nb-form [name="next_action"]') == "Depuis Obsidian"

        # Seuls les noms attendus ont été demandés ; déconnexion.
        permis = {"Disque généalogique", "Genealogy wheel", "Sauvegardes AncestorScope",
                  *(l["notes"][k] for l in disque.LANGUES.values() for k in ("status_file", "cards_file"))}
        for chemin in page.evaluate("__acces"):
            assert all(p in permis or p.endswith(".md.bak") for p in chemin.split("/")), chemin
        clic(page, "dn-panneau", "deconnecter")
        page.evaluate("fiche(4)")
        assert page.locator("#dn-fiche").count() == 0 and page.locator('#dn-panneau [data-dn="choisir"]').count() == 1
        assert page.evaluate("async()=>[localStorage.length,sessionStorage.length,(await indexedDB.databases?.()||[]).length]") == [0, 0, 0]
        page.context.close()

        # Vivants masqués : aucun nom de dossier de centre dans la page.
        reglages(d, **{**base, "coffre_obsidian": "", "afficher_vivants": False, "centres_recherche": ["@I2@"]})
        assert lancer(d).returncode == 0
        assert '"centres": {}' in disque_html.read_text(encoding="utf-8")
        assert not erreurs, erreurs


def verifier(navigateur):
    for langue in ("fr", "en"):
        verifier_page(navigateur, langue)
        print(langue, "dossier de notes OK")
