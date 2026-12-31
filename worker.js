// Démarré depuis un blob pour hériter de la politique de sécurité de la page (GitHub Pages n'envoie pas d'en-têtes).
let api;

async function demarrer(base) {
  const debut = performance.now();
  const { loadPyodide } = await import(base + "pyodide/pyodide.mjs");
  const py = await loadPyodide({ indexURL: base + "pyodide/" });
  const interprete = performance.now();
  const lire = async chemin => {
    const reponse = await fetch(base + "moteur/" + chemin, { cache: "no-cache" });
    if (!reponse.ok) throw new Error("ressource");
    return new Uint8Array(await reponse.arrayBuffer());
  };
  const fichiers = JSON.parse(new TextDecoder().decode(await lire("manifeste.json")));
  const contenus = await Promise.all(fichiers.map(lire));
  fichiers.forEach((chemin, k) => {
    py.FS.mkdirTree("/moteur/" + chemin.split("/").slice(0, -1).join("/"));
    py.FS.writeFile("/moteur/" + chemin, contenus[k]);
  });
  py.runPython("import sys; sys.path.insert(0, '/moteur'); import moteur_web");
  api = py.pyimport("moteur_web");
  return { interprete: interprete - debut, moteur: performance.now() - interprete, python: py.runPython("sys.version.split()[0]"),
           langues: JSON.parse(api.langues_disponibles()) };
}

const actions = {
  demarrer: m => demarrer(m.base),
  ouvrir: m => api.ouvrir(m.octets, m.dateGedcom, m.fictif),
  chercher: m => api.chercher(m.question, m.montrer),
  identiteNote: m => api.identite_note(m.index),
  validerSuivi: m => api.valider_suivi(m.donnees),
  exporterSuivi: m => api.exporter_suivi(m.donnees, m.langue),
  importerSuivi: m => api.importer_suivi(m.statuts, m.fiches),
  activerV3: m => api.activer_v3(m.centre),
  restaurerV3: m => api.restaurer_v3(m.octets, Boolean(m.lecture)),
  agirV3: m => api.agir_v3(m.requete),
  disque: m => api.construire_disque(m.centre, m.langue, m.montrer, Boolean(m.suivi), Boolean(m.v3)),
};

let file = Promise.resolve();
onmessage = ({ data }) => {
  file = file.then(async () => {
    try {
      let r = await actions[data.action](data);
      if (typeof r === "string") r = JSON.parse(r);
      postMessage({ id: data.id, r });
    } catch {
      // Jamais de trace : elle pourrait reprendre un contenu du fichier.
      postMessage({ id: data.id, r: { erreur: "interne" } });
    }
  });
};
