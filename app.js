// Interface Web. Le stockage facultatif reste dans le profil du navigateur.
const $ = id => document.getElementById(id);
// Les pages par langue (/en/, /de/…) chargent les fichiers depuis la racine et gardent leur langue.
const {racine = "./"} = document.documentElement.dataset;
const base = new URL(racine, new URL("./", location.href).href).href;
const languePage = racine === "./" ? null : document.documentElement.lang;
const attente = new Map();
let textes, ouvrier, centre = null, page = null, etat = ["demarrage"], suivant = 0, exemple;
let calcul = 0, saisie = 0;  // seules les réponses au dernier disque et à la dernière recherche comptent

const t = (cle, valeurs = {}) => textes[$("langue").value][cle].replace(/\{(\w+)\}/g, (_, k) => valeurs[k]);
const stockageWeb = isSecureContext && ["http:", "https:"].includes(location.protocol) && "indexedDB" in window;
let memoire, fichierActuel, fichierRetenu, fichierFictif = false, lectureNote = 0;

function ouvrirMemoire() {
  return new Promise((ok, erreur) => {
    const requete = indexedDB.open("ancestorscope-local", 1);
    requete.onupgradeneeded = () => requete.result.createObjectStore("documents");
    requete.onsuccess = () => ok(requete.result);
    requete.onerror = requete.onblocked = () => erreur(requete.error);
  });
}

function documentLocal(cle, modifier) {
  return new Promise((ok, erreur) => {
    const tx = memoire.transaction("documents", modifier ? "readwrite" : "readonly");
    const docs = tx.objectStore("documents"), req = docs.get(cle);
    let resultat;
    req.onsuccess = () => {
      resultat = req.result;
      if (!modifier) return;
      const valeur = modifier(resultat);
      if (valeur === undefined) return;
      if (valeur === null) docs.delete(cle);
      else docs.put(valeur, cle);
    };
    tx.oncomplete = () => ok(resultat);
    tx.onabort = () => erreur(tx.error);
  });
}

function affichageMemoire() {
  $("rouvrir").hidden = $("oublier").hidden = !fichierRetenu;
}

async function retenir(fichier) {
  $("retenir").disabled = true;
  try {
    await documentLocal("gedcom", () => fichier ?? null);
    fichierRetenu = fichier;
    affichageMemoire();
    $("etat-local").textContent = "";
    return true;
  } catch {
    $("etat-local").textContent = t("memoire_erreur");
    return false;
  } finally {
    $("retenir").disabled = false;
  }
}

$("retenir").onchange = async () => {
  const garde = $("retenir").checked;
  if (!garde || fichierActuel) {
    if (!await retenir(garde ? fichierActuel : null)) $("retenir").checked = Boolean(fichierRetenu);
  }
};
$("oublier").onclick = async () => {
  if (await retenir(null)) $("retenir").checked = false;
};

const dialogNote = $("dialog-note");
dialogNote.onclose = () => {
  lectureNote++;
  $("sauver-note").onclick = null;
  $("texte-note").value = "";
  $("titre-note").textContent = "";
  $("etat-note").textContent = "";
};
$("fermer-note").onclick = () => dialogNote.close();

addEventListener("message", async e => {
  const m = e.data;
  if (e.source !== $("vue").contentWindow || e.origin !== "null" ||
      m?.type !== "ancestorscope-note" || m.generation !== calcul ||
      !Number.isSafeInteger(m.index) || m.index < 0 ||
      !memoire || fichierFictif || $("masquer").checked || page === null) return;
  const demande = ++lectureNote;
  try {
    const cle = await demander("identiteNote", {index: m.index});
    if (typeof cle !== "string" || !/^[a-f0-9]{64}$/.test(cle)) return;
    const ancienne = await documentLocal("note:" + cle);
    if (demande !== lectureNote || m.generation !== calcul) return;
    $("titre-note").textContent = t("note_titre");
    $("texte-note").value = ancienne?.texte ?? "";
    $("etat-note").textContent = "";
    $("sauver-note").disabled = false;
    dialogNote.showModal();
    $("texte-note").focus();
    $("sauver-note").onclick = async () => {
      const bouton = $("sauver-note");
      bouton.disabled = true;
      try {
        const texte = $("texte-note").value;
        const courante = await documentLocal("note:" + cle, valeur =>
          valeur?.revision === ancienne?.revision ? {texte, revision: crypto.randomUUID()} : undefined);
        if (demande !== lectureNote) return;
        if (courante?.revision === ancienne?.revision) dialogNote.close();
        else $("etat-note").textContent = t("note_conflit");
      } catch {
        if (demande === lectureNote) $("etat-note").textContent = t("memoire_erreur");
      } finally {
        if (demande === lectureNote) bouton.disabled = false;
      }
    };
  } catch {
    if (demande === lectureNote) $("etat-local").textContent = t("memoire_erreur");
  }
});

function languesDisponibles(installees) {
  const selecteur = $("langue");
  const choix = Object.keys(textes).filter(code => installees.includes(code));
  if (!choix.length) throw new Error("langues");
  selecteur.replaceChildren(...choix.map(code => new Option(textes[code].langue, code)));
  const preference = languePage || navigator.language.toLowerCase().split("-")[0];
  selecteur.value = [preference, "en", "fr", ...choix].find(code => choix.includes(code));
}

const dire = (cle, valeurs) => { etat = [cle, valeurs]; $("etat").textContent = t(cle, valeurs); };

function traduire() {
  document.documentElement.lang = $("langue").value;
  document.querySelectorAll("[data-t]").forEach(e => e.textContent = t(e.dataset.t));
  $("langue").setAttribute("aria-label", t("choisir_langue"));
  $("vue").title = t("titre_disque");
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

function versDisque(message) {
  // Le cadre sandboxé a une origine opaque. La cible est uniquement sa fenêtre.
  $("vue").contentWindow.postMessage({type: "ancestorscope-pilote", generation: calcul, ...message}, "*");
}

// Dès qu'un autre disque est demandé, l'ancien n'est plus ni visible ni enregistrable.
function invalider() {
  lectureNote++;
  if (dialogNote.open) dialogNote.close();
  calcul++;
  page = null;
  $("enregistrer").hidden = true;
  $("vue").classList.remove("visible");
  versDisque({page: ""});
}

function effacer() {
  centre = null;
  invalider();
  viderRecherche();
}

// Dès qu'un autre fichier est choisi, l'ancien arbre disparaît, avant même la lecture.
function quitterArbre() {
  occuper(true);
  fichierActuel = null;
  effacer();
  $("centre").hidden = true;
  document.body.classList.remove("disque-actif", "choisir-centre");
  dire("lecture");
  return calcul;
}

async function ouvrir(octets, dateGedcom = null, fictif = false, arbre = quitterArbre()) {
  const r = await demander("ouvrir", { octets, dateGedcom, fictif });
  if (arbre !== calcul) return false;
  occuper(false);
  if (r.erreur) { dire(r.erreur, r); return false; }
  fichierFictif = fictif;
  $("centre").hidden = false;
  dire("lu", { total: r.total });
  if (!fictif) {  // l'arbre fictif choisit son centre tout seul
    document.body.classList.add("choisir-centre");
    $("centre").scrollIntoView({ block: "center" });
    $("recherche").focus({ preventScroll: true });
  }
  return true;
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
  versDisque({page, langue: $("langue").value,
    note: memoire && !fichierFictif && !$("masquer").checked ? t("note_titre") : null});
  $("enregistrer").hidden = false;
  dire("affiche", { total: r.ancetres });
  $("vue").scrollIntoView({ block: "nearest" });
}

$("ouvrir-fichier").onclick = () => $("fichier").click();
async function ouvrirFichier(fichier, memoriser) {
  if (!fichier) return;
  const arbre = quitterArbre();
  $("rouvrir").disabled = true;
  try {
    const octets = new Uint8Array(await fichier.arrayBuffer());
    if (arbre !== calcul || !await ouvrir(octets, fichier.lastModified, false, arbre)) return;
    fichierActuel = fichier;
    if (memoire && memoriser && $("retenir").checked) await retenir(fichier);
  } catch {
    if (arbre === calcul) { occuper(false); dire("illisible"); }
  } finally {
    $("rouvrir").disabled = false;
  }
}

$("fichier").onchange = () => {
  const fichier = $("fichier").files[0];
  $("fichier").value = "";
  ouvrirFichier(fichier, true);
};
$("rouvrir").onclick = () => ouvrirFichier(fichierRetenu, false);

$("demo").onclick = async () => {
  if (!await ouvrir(exemple, null, true)) return;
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
$("langue").onchange = () => {
  traduire();
  if (page !== null) versDisque({langue: $("langue").value, note: t("note_titre")});
};
$("enregistrer").onclick = () => {
  if (page === null) return;
  const a = document.createElement("a");
  // Le gabarit autonome prend sa langue initiale dans <html lang>.
  const html = page.replace(/^(<!doctype html><html lang=")[a-z]{2}(">)/i,
    (_, debut, fin) => debut + $("langue").value + fin);
  a.href = URL.createObjectURL(new Blob([html], { type: "text/html" }));
  a.download = "disque.html";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
};

try {
  textes = await (await fetch(base + "textes.json")).json();
} catch (erreur) {
  $("etat").textContent = "Chargement impossible : rechargez la page. / Loading failed: please reload.";
  throw erreur;
}
languesDisponibles(["fr", "en", languePage]);
traduire();
try {
  const source = await (await fetch(base + "worker.js", { cache: "no-cache" })).text();
  ouvrier = new Worker(URL.createObjectURL(new Blob([source], { type: "text/javascript" })), { type: "module" });
  ouvrier.onmessage = ({ data }) => { attente.get(data.id)(data.r); attente.delete(data.id); };
  ouvrier.onerror = () => { occuper(true); dire("indisponible"); };
  const reponse = await fetch(base + "exemple-fictif.ged");
  exemple = new Uint8Array(await reponse.arrayBuffer());
  const mesures = await demander("demarrer", { base });
  if (mesures.erreur) throw new Error();
  languesDisponibles(mesures.langues);
  traduire();
  if (stockageWeb) {
    try {
      memoire = await ouvrirMemoire();
      fichierRetenu = await documentLocal("gedcom");
      $("memoire-locale").hidden = false;
      $("retenir").checked = Boolean(fichierRetenu);
      affichageMemoire();
    } catch {
      memoire = null;
    }
  }
  window.mesures = mesures;
  occuper(false);
  dire("pret");
} catch {
  dire("indisponible");
}
