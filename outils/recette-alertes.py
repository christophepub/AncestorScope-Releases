"""Contrôle du pilote et du fichier autonome avec un arbre fictif."""
import base64
import re
import sys
import threading
from pathlib import Path
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright


def arbre():
    memes = {20: 16, 21: 17, 24: 16, 25: 17}
    lignes = ["0 HEAD", "1 CHAR UTF-8"]
    for i in range(1, 32):
        if i not in memes:
            lignes += [f"0 @I{i}@ INDI", f"1 NAME Personne{i} /Fictive/",
                       "1 SEX " + ("F" if i % 2 and i > 1 else "M"), "1 DEAT Y"]
            if i < 16:
                lignes.append(f"1 FAMC @F{i}@")
    for enfant in range(1, 16):
        pere, mere = 2 * enfant, 2 * enfant + 1
        lignes += [f"0 @F{enfant}@ FAM", f"1 HUSB @I{memes.get(pere, pere)}@",
                   f"1 WIFE @I{memes.get(mere, mere)}@", f"1 CHIL @I{enfant}@"]
    return ("\n".join(lignes + ["0 TRLR"]) + "\n").encode()


def verifier(browser, adresse):
    local = adresse.startswith("file:")
    with browser.new_context(offline=local, viewport={"width": 1500, "height": 1000}) as contexte:
        page = contexte.new_page()
        page.goto(adresse)
        expect(page.locator("#demo")).to_be_enabled(timeout=40000)
        page.locator("#fichier").set_input_files({
            "name": "fictif.ged", "mimeType": "text/plain", "buffer": arbre(),
        })
        page.locator("#recherche").fill("Personne1 Fictive")
        page.locator("#resultats button").first.click()
        cadre = page.frame_locator("#vue").frame_locator("#disque")
        canevas = cadre.locator("canvas#c")
        expect(canevas).to_be_visible(timeout=30000)
        for langue in ("fr", "en"):
            cadre.locator("#lang").select_option(langue)
            for alertes, attendu in (([20], [10]), ([24], [12]), ([20, 24], [10, 12])):
                rendu = canevas.evaluate("""(canvas, numeros) => {
                    const initial = enquete;
                    enquete = s => ({...initial(s), pr:false, dk:numeros.includes(s)});
                    const f = vueExport(false).familles(disposition())[0];
                    const ecart = (a,b) => Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)));
                    const marques = [];
                    z = Math.max(z, 22 / (R[4] - R[3]));
                    const original = x.fillText;
                    x.fillText = function(t,...a) {
                        if(t==='!'){
                            const m=this.getTransform(), d=devicePixelRatio;
                            const angle=Math.atan2(m.f/d-H/2-py,m.e/d-W/2-px);
                            const enfant=f.enfants.reduce((u,v)=>ecart(angle,u.a)<ecart(angle,v.a)?u:v);
                            marques.push(enfant.c.s);
                        }
                        return original.call(this,t,...a);
                    };
                    try {
                        draw();
                        const e = AncestorExport.produire({theme:'nuit',marques:true});
                        let pdf='';
                        for (const b of e.pdf()) pdf += String.fromCharCode(b);
                        return {marques,pdf:btoa(pdf),svg:e.svg()};
                    } finally {
                        x.fillText=original;
                        enquete=initial;
                    }
                }""", alertes)
                assert sorted(rendu["marques"]) == attendu, (langue, alertes, rendu["marques"])
                pdf = base64.b64decode(rendu["pdf"])
                glyphe = next(g for g, u in re.findall(rb"<([0-9a-f]{4})> <([0-9a-f]{4})>", pdf) if u == b"0021")
                positions_pdf = re.findall(rb" ([\d.-]+ [\d.-]+) Tm <" + glyphe + rb"> Tj", pdf)
                svg = ElementTree.fromstring(rendu["svg"])
                positions_svg = [
                    el.attrib["transform"] for el in svg.iter("{http://www.w3.org/2000/svg}use")
                    if el.attrib.get("{http://www.w3.org/1999/xlink}href") == "#g" + str(int(glyphe, 16))
                ]
                assert len(set(positions_pdf)) == len(positions_pdf) == len(attendu), positions_pdf
                assert len(set(positions_svg)) == len(positions_svg) == len(attendu), positions_svg
        print(f"Alertes écran, PDF et SVG validées en FR/EN ({'hors ligne' if local else 'web'}).")


if __name__ == "__main__":
    with sync_playwright() as pw, pw.chromium.launch() as navigateur:
        for argument in sys.argv[1:]:
            if argument.startswith(("http://", "https://")):
                verifier(navigateur, argument)
                continue
            chemin = Path(argument).resolve()
            if chemin.is_dir():
                sys.path.insert(0, str(Path.cwd() / "outils"))
                from web import serveur
                service = serveur(chemin)
                threading.Thread(target=service.serve_forever, daemon=True).start()
                try:
                    verifier(navigateur, f"http://127.0.0.1:{service.server_port}/")
                finally:
                    service.shutdown()
            else:
                verifier(navigateur, chemin.as_uri())
