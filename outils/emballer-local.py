#!/usr/bin/env python3
"""Assemble le disque hors ligne depuis les fichiers statiques de la branche pilote-web."""

import argparse
import base64
import html
import json
from pathlib import Path
import re


def remplacer(source, ancien, nouveau):
    if source.count(ancien) != 1:
        raise ValueError(f"Une occurrence attendue pour {ancien!r}")
    return source.replace(ancien, nouveau, 1)


def assembler(site):
    def lire(nom):
        return (site / nom).read_text(encoding="utf-8")

    moteur = json.loads(lire("moteur/manifeste.json"))
    runtime = ["pyodide/" + nom for nom in (
        "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm",
        "python_stdlib.zip", "pyodide-lock.json",
    )]
    ressources = runtime + ["moteur/manifeste.json"] + ["moteur/" + nom for nom in moteur]
    empaquete = {
        nom: base64.b64encode((site / nom).read_bytes()).decode("ascii")
        for nom in ressources
    }
    # Le worker n'a accès qu'aux ressources embarquées. Une URL inconnue échoue localement.
    chargeur = r'''
const embarque = __RESSOURCES__;
const origine = "https://ancestorscope.invalid/";
function octets(nom) {
  if (!Object.hasOwn(embarque, nom)) throw new Error("ressource embarquée absente");
  return Uint8Array.from(atob(embarque[nom]), c => c.charCodeAt(0));
}
// Ne charger que les modules embarqués, y compris dans le worker classique de Chromium.
globalThis.importScripts = () => { throw new TypeError("chargement de script indisponible"); };
globalThis.fetch = async entree => {
  const url = typeof entree === "string" ? entree : (entree.url || entree.href);
  if (!url.startsWith(origine)) throw new Error("accès réseau indisponible");
  const fichier = url.slice(origine.length);
  const type = fichier.endsWith(".wasm") ? "application/wasm" : "application/octet-stream";
  return new Response(octets(fichier), { headers: { "Content-Type": type } });
};
async function moduleEmbarque(nom) {
  if (self.location.protocol === "data:") return import("data:text/javascript;base64," + embarque[nom]);
  const url = URL.createObjectURL(new Blob([octets(nom)], {type:"text/javascript"}));
  try { return await import(url); } finally { URL.revokeObjectURL(url); }
}
'''
    worker = chargeur.replace("__RESSOURCES__", json.dumps(empaquete, separators=(",", ":")))
    worker += remplacer(
        lire("worker.js"),
        'const { loadPyodide } = await import(base + "pyodide/pyodide.mjs");\n'
        '  const py = await loadPyodide({ indexURL: base + "pyodide/" });',
        'const { loadPyodide } = await moduleEmbarque("pyodide/pyodide.mjs");\n'
        '  const { default: createPyodideModule } = await moduleEmbarque("pyodide/pyodide.asm.mjs");\n'
        '  const py = await loadPyodide({indexURL: base + "pyodide/", createPyodideModule});',
    )

    textes = json.loads(lire("textes.json"))
    textes["fr"].update(
        prototype="Version locale",
        confidentialite="Ce disque fonctionne hors ligne. Votre GEDCOM reste sur votre ordinateur.",
        demarrage="Chargement du disque…",
        indisponible="Le disque n’a pas démarré. Essayez d’ouvrir ce fichier dans Chrome ou Edge.",
    )
    textes["en"].update(
        prototype="Offline edition",
        confidentialite="This wheel works offline. Your GEDCOM stays on your device.",
        demarrage="Loading the wheel…",
        indisponible="The wheel did not start. Try opening this file in Chrome or Edge.",
    )
    app = lire("app.js")
    app = remplacer(app, 'new URL("./", location.href).href', '"https://ancestorscope.invalid/"')
    app = remplacer(app, 'await (await fetch("textes.json")).json()', json.dumps(textes, ensure_ascii=False))
    app = remplacer(
        app, 'const source = await (await fetch("worker.js", { cache: "no-cache" })).text();',
        'const chargeur = document.getElementById("moteur-local");\n'
        '  const source = chargeur.textContent;\n  chargeur.remove();',
    )
    debut = app.index("  ouvrier = new Worker(")
    fin = app.index("  if (mesures.erreur)", debut)
    app = app[:debut] + r"""
  const essai = async (url, options) => {
    const candidat = new Worker(url, options);
    ouvrier = candidat;
    const echec = new Promise((_, rejeter) => {
      candidat.onerror = e => { e.preventDefault(); rejeter(new Error("worker")); };
    });
    candidat.onmessage = ({ data }) => {
      attente.get(data.id)?.(data.r);
      attente.delete(data.id);
    };
    try {
      const resultat = await Promise.race([demander("demarrer", { base }), echec]);
      if (resultat.erreur) throw new Error("moteur");
      candidat.onerror = () => { occuper(true); dire("indisponible"); };
      return resultat;
    } catch (e) {
      candidat.terminate();
      attente.clear();
      throw e;
    }
  };
  const url = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
  let mesures;
  try {
    mesures = await essai(url);
  } catch {
    // WebKit refuse le worker blob: depuis une page file:.
    mesures = await essai("data:text/javascript;charset=utf-8," + encodeURIComponent(source), {type: "module"});
  } finally {
    URL.revokeObjectURL(url);
  }
  exemple = __EXEMPLE__;
""" + app[fin:]
    exemple = base64.b64encode((site / "exemple-fictif.ged").read_bytes()).decode("ascii")
    app = app.replace("__EXEMPLE__", 'Uint8Array.from(atob("' + exemple + '"), c => c.charCodeAt(0))')
    # Empêche les données embarquées de fermer l'élément script.
    app = re.sub(r"</script", r"<\\/script", app, flags=re.IGNORECASE)
    page = lire("index.html")
    page = remplacer(page, "AncestorScope · Page pilote", "AncestorScope · Version locale")
    page = remplacer(page, '<small data-t="prototype">Page pilote</small>',
                     '<small data-t="prototype">Version locale</small>')
    page = remplacer(
        page, "script-src 'self' blob: 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self'; frame-src 'self'; style-src 'self'; img-src 'self' data:",
        "script-src 'unsafe-inline' blob: data: 'wasm-unsafe-eval'; worker-src blob: data:; connect-src 'none'; frame-src 'self' about: blob:; style-src 'unsafe-inline'; img-src data: blob:",
    )
    page = remplacer(page, '<link rel="stylesheet" href="app.css">', "<style>\n" + lire("app.css") + "</style>")
    logo = "data:image/svg+xml;base64," + base64.b64encode((site / "logo.svg").read_bytes()).decode("ascii")
    page = remplacer(page, 'href="logo.svg"', 'href="' + logo + '"')
    page = remplacer(page, 'src="logo.svg"', 'src="' + logo + '"')
    page = remplacer(page, 'src="vue.html"', 'srcdoc="' + html.escape(lire("vue.html"), quote=True) + '"')
    page, compte = re.subn(r'  <p class="alternative">.*?</p>\n', "", page, flags=re.DOTALL)
    if compte != 1:
        raise ValueError("Lien de téléchargement attendu")
    mentions = "\n\n".join(lire(nom) for nom in ("LICENSE", "AVIS-TIERS.txt"))
    page = remplacer(
        page, '</main>',
        '<details class="alternative"><summary>Licences / Licenses</summary>'
        '<pre style="white-space:pre-wrap">' + html.escape(mentions) + '</pre></details>\n</main>',
    )
    page, compte = re.subn(r'<script src="app\.js(?:\?v=[a-zA-Z0-9._-]+)?" type="module"></script>',
                           '<script src="app.js" type="module"></script>', page)
    if compte != 1:
        raise ValueError("Script du pilote attendu")
    payload = re.sub(r"</script", r"<\\/script", worker, flags=re.IGNORECASE)
    return remplacer(
        page, '<script src="app.js" type="module"></script>',
        '<script id="moteur-local" type="application/octet-stream">' + payload + '</script>\n'
        '<script type="module">\n' + app + '\n</script>',
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("site", type=Path)
    cli.add_argument("sortie", type=Path)
    args = cli.parse_args()
    args.sortie.write_text(assembler(args.site), encoding="utf-8")
