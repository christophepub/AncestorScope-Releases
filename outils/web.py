#!/usr/bin/env python3
"""Assemble le prototype Web dans web-dist/ (dossier ignoré par git, jamais publié automatiquement).

    python3 outils/web.py                       télécharge Pyodide (version et empreinte figées)
    python3 outils/web.py --pyodide FICHIER.tgz utilise une archive déjà présente
    python3 outils/web.py --servir              assemble puis sert sur http://127.0.0.1:8000
"""
import argparse, functools, gzip, hashlib, http.server, io, json, pathlib, shutil, tarfile, urllib.request

RACINE = pathlib.Path(__file__).resolve().parents[1]
VERSION = "314.0.8"
SOURCE = f"https://registry.npmjs.org/pyodide/-/pyodide-{VERSION}.tgz"
EMPREINTE = "9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb"
RUNTIME = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
PAGE = ("index.html", "app.css", "app.js", "worker.js", "vue.html", "textes.json")
AVIS = f"""Ce dossier embarque Pyodide {VERSION} (MPL-2.0), source : https://github.com/pyodide/pyodide
qui contient CPython (licence PSF) : https://docs.python.org/3/license.html
AncestorScope : licence MIT, Christophe Acher (voir LICENSE).
"""


def assembler(sortie, archive=None):
    contenu = pathlib.Path(archive).read_bytes() if archive else urllib.request.urlopen(SOURCE, timeout=60).read()
    if hashlib.sha256(contenu).hexdigest() != EMPREINTE:
        raise SystemExit("Archive Pyodide inattendue : empreinte SHA-256 différente.")
    if sortie.exists():
        if not (sortie / "moteur" / "manifeste.json").exists():
            raise SystemExit(f"{sortie} existe et n'est pas un assemblage précédent : rien n'est effacé.")
        shutil.rmtree(sortie)
    (sortie / "pyodide").mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(contenu)) as tar:
        for nom in RUNTIME:  # noms fixes : aucune extraction de chemin venant de l'archive
            (sortie / "pyodide" / nom).write_bytes(tar.extractfile("package/" + nom).read())
    for nom in PAGE:
        shutil.copyfile(RACINE / "web" / nom, sortie / nom)
    for nom in ("exemple-fictif.ged", "LICENSE"):
        shutil.copyfile(RACINE / nom, sortie / nom)
    (sortie / "AVIS-TIERS.txt").write_text(AVIS, encoding="utf-8")
    moteur = {"disque.py": RACINE / "disque.py", "gabarit.html": RACINE / "gabarit.html",
              "notes_obsidian.py": RACINE / "notes_obsidian.py", "export/export.js": RACINE / "export" / "export.js",
              "export/police.ttf": RACINE / "export" / "police.ttf",
              "moteur_web.py": RACINE / "web" / "moteur_web.py"}
    for dossier in ("i18n", "catalogues"):
        moteur.update({f"{dossier}/{f.name}": f for f in sorted((RACINE / dossier).glob("*.json"))})
    for nom, source in moteur.items():
        cible = sortie / "moteur" / nom
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, cible)
    (sortie / "moteur" / "manifeste.json").write_text(json.dumps(list(moteur)), encoding="utf-8")


class Serveur(http.server.SimpleHTTPRequestHandler):
    """Sert en local avec compression et cache de dix minutes, proche d'un hébergement statique."""
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm"}
    cache = {}

    def do_GET(self):
        chemin = pathlib.Path(self.translate_path(self.path))
        if chemin.is_dir():
            chemin = chemin / "index.html"
        if not chemin.is_file():
            return self.send_error(404)
        cle = (chemin, chemin.stat().st_mtime_ns)
        if cle not in self.cache:
            brut = chemin.read_bytes()
            self.cache[cle] = (brut, gzip.compress(brut, 6))
        brut, compresse = self.cache[cle]
        gz = "gzip" in self.headers.get("Accept-Encoding", "")
        corps = compresse if gz else brut
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(chemin)))
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "max-age=600")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        if hasattr(self.server, "journal"):  # pour les tests : ce qui est réellement demandé et transféré
            self.server.journal.append((self.command, self.path, str(self.headers), len(corps), len(brut)))
        self.wfile.write(corps)

    def log_message(self, *_):
        pass


def serveur(dossier, port=0):
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Serveur, directory=str(dossier)))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--pyodide", help="archive pyodide-%s.tgz locale" % VERSION)
    a.add_argument("--sortie", type=pathlib.Path, default=RACINE / "web-dist")
    a.add_argument("--servir", action="store_true")
    a.add_argument("--port", type=int, default=8000)
    o = a.parse_args()
    assembler(o.sortie, o.pyodide)
    print("Assemblé dans", o.sortie)
    if o.servir:
        print(f"http://127.0.0.1:{o.port}/  (Ctrl+C pour arrêter)")
        serveur(o.sortie, o.port).serve_forever()
