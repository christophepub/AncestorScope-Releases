// Interface du prototype. Aucun stockage, aucune donnée dans les URL, aucun message dans la console.
const $ = id => document.getElementById(id);
const base = new URL("./", location.href).href;
const attente = new Map();
let textes, ouvrier, centre = null, page = null, etat = ["demarrage"], suivant = 0, exemple;
let calcul = 0, saisie = 0;  // seules les réponses au dernier disque et à la dernière recherche comptent

const t = (cle, valeurs = {}) => textes[$("langue").value][cle].replace(/\{(\w+)\}/g, (_, k) => valeurs[k]);
const dire = (cle, valeurs) => { etat = [cle, valeurs]; $("etat").textContent = t(cle, valeurs); };

function traduire() {
  document.documentElement.lang = $("langue").value;
  document.querySelectorAll("[data-t]").forEach(e => e.textContent = t(e.dataset.t));
  dire(...etat);
}

function demander(action, donnees = {}) {
  const id = ++suivant;
  ouvrier.postMessage({ id, action, ...donnees });
  return new Promise(ok => attente.set(id, ok));
}

const occuper = oui => ["fichier", "ouvrir-fichier", "demo", "masquer", "langue", "recherche"].forEach(i => $(i).disabled = oui);

function viderRecherche() {
  saisie++;
  $("recherche").value = "";
  $("resultats").replaceChildren();
}

// Dès qu'un autre disque est demandé, l'ancien n'est plus ni visible ni enregistrable.
function invalider() {
  calcul++;
  page = null;
  $("enregistrer").hidden = true;
  $("vue").classList.remove("visible");
  $("vue").contentWindow.postMessage({ page: "" }, "*");
}

function effacer() {
  centre = null;
  invalider();
  viderRecherche();
}

// Dès qu'un autre fichier est choisi, l'ancien arbre disparaît, avant même la lecture.
function quitterArbre() {
  occuper(true);
  effacer();
  $("centre").hidden = true;
  dire("lecture");
}

async function ouvrir(octets) {
  quitterArbre();
  const r = await demander("ouvrir", { octets });
  occuper(false);
  if (r.erreur) return dire(r.erreur, r);
  $("centre").hidden = false;
  dire("lu", { total: r.total });
}

async function dessiner() {
  if (!centre) return;
  invalider();
  const demande = calcul;
  occuper(true);
  dire("calcul");
  const r = await demander("disque", { centre, langue: $("langue").value, montrer: !$("masquer").checked });
  if (demande !== calcul) return;
  occuper(false);
  if (r.erreur) return dire(r.erreur);
  page = r.page;
  $("vue").classList.add("visible");
  document.body.classList.add("disque-actif");
  $("vue").contentWindow.postMessage({ page }, "*");
  $("enregistrer").hidden = false;
  dire("affiche", { total: r.ancetres });
}

$("ouvrir-fichier").onclick = () => $("fichier").click();
$("fichier").onchange = async () => {
  const f = $("fichier").files[0];
  if (!f) return;
  quitterArbre();
  let octets;
  try {
    octets = new Uint8Array(await f.arrayBuffer());
  } catch {
    occuper(false);
    return dire("illisible");
  } finally {
    $("fichier").value = "";  // ni nom ni chemin conservés ; le même fichier peut être rechoisi
  }
  await ouvrir(octets);
};
$("demo").onclick = async () => {
  await ouvrir(exemple);
  const arbre = calcul;
  // Centre fictif choisi directement : la démonstration reste possible avec le masquage.
  const [p] = await demander("chercher", { question: "François Exemple", montrer: true });
  if (arbre !== calcul) return;  // un autre fichier a été choisi entre-temps
  centre = p.id;
  dessiner();
};

async function chercher() {
  const demande = ++saisie;
  $("resultats").replaceChildren();
  const r = await demander("chercher", { question: $("recherche").value, montrer: !$("masquer").checked });
  if (demande !== saisie) return;
  $("resultats").replaceChildren(...(r.erreur ? [] : r).map(p => {
    const b = document.createElement("button"), li = document.createElement("li");
    b.textContent = p.annee ? `${p.nom} (${p.annee})` : p.nom;
    b.onclick = () => { centre = p.id; $("resultats").replaceChildren(); dessiner(); };
    li.append(b);
    return li;
  }));
}
$("recherche").oninput = chercher;
$("masquer").onchange = () => { $("note-masque").hidden = !$("masquer").checked; viderRecherche(); dessiner(); };
$("langue").onchange = () => { traduire(); dessiner(); };
$("enregistrer").onclick = () => {
  if (page === null) return;
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([page], { type: "text/html" }));
  a.download = "disque.html";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};

textes = await (await fetch("textes.json")).json();
$("langue").value = navigator.language.startsWith("fr") ? "fr" : "en";
traduire();
try {
  const source = await (await fetch("worker.js")).text();
  ouvrier = new Worker(URL.createObjectURL(new Blob([source], { type: "text/javascript" })), { type: "module" });
  ouvrier.onmessage = ({ data }) => { attente.get(data.id)(data.r); attente.delete(data.id); };
  ouvrier.onerror = () => { occuper(true); dire("indisponible"); };
  const reponse = await fetch("exemple-fictif.ged");
  exemple = new Uint8Array(await reponse.arrayBuffer());
  const mesures = await demander("demarrer", { base });
  if (mesures.erreur) throw new Error();
  window.mesures = mesures;
  occuper(false);
  dire("pret");
} catch {
  dire("indisponible");
}
