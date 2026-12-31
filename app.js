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

const codesChamps = ["objective", "evidence", "question", "next_action", "checked"];
const dialogNote = $("dialog-note"), dialogSuivi = $("dialog-suivi");
let suivi, profilSuivi, suiviDemo;

function ficheSuivi() {
  return profilSuivi?.arbres?.[suivi?.arbre];
}

function messageSuivi(resultat) {
  $("etat-suivi").textContent = t(resultat);
}

function prioritesDisque() {
  const fiches = ficheSuivi()?.fiches ?? {};
  const indices = Object.entries(suivi.personnes)
    .filter(([, cle]) => fiches[cle]?.statuts?.includes("priority")).map(([index]) => Number(index));
  return {centre: suivi.index, indices};
}

function envoyerPriorites() {
  versDisque({priorites: prioritesDisque()});
}

async function modifierSuivi(modifier, originaux) {
  const generation = calcul, cible = suivi, revision = profilSuivi?.revision;
  let apres, conflit = false;
  const appliquer = courant => {
    if (courant?.revision !== revision) {
      conflit = true;
      return undefined;
    }
    const arbres = courant?.arbres ?? {};
    const fiches = modifier(arbres[cible.arbre]?.fiches ?? {});
    if (fiches === undefined) {
      conflit = true;
      return undefined;
    }
    const arbre = {...arbres[cible.arbre], fiches};
    if (originaux && !arbre.originaux) arbre.originaux = originaux;
    apres = {revision: crypto.randomUUID(), dernier: cible.arbre, arbres: {...arbres, [cible.arbre]: arbre}};
    return apres;
  };
  if (fichierFictif) suiviDemo = appliquer(suiviDemo) ?? suiviDemo;
  else await documentLocal("suivi-v2:" + cible.centre, appliquer);
  if (calcul !== generation) return "interrompu";
  if (conflit) return "note_conflit";
  profilSuivi = apres;
  envoyerPriorites();
  return "suivi_enregistre";
}

dialogNote.onclose = () => {
  lectureNote++;
  $("sauver-note").onclick = null;
  $("champs-note").replaceChildren();
  $("texte-note").value = "";
  $("ancienne-note").hidden = true;
  $("etat-note").textContent = "";
};
$("fermer-note").onclick = () => dialogNote.close();

addEventListener("message", async e => {
  const m = e.data;
  if (e.source !== $("vue").contentWindow || e.origin !== "null" ||
      m?.type !== "ancestorscope-note" || m.generation !== calcul ||
      !Number.isSafeInteger(m.index) || m.index < 0 ||
      !suivi || $("masquer").checked || page === null) return;
  const cle = suivi.personnes[m.index];
  if (!cle || suivi.positions[m.sosa] !== cle) return;
  const demande = ++lectureNote;
  try {
    const ancienne = fichierFictif ? null : await documentLocal("note:" + cle);
    if (demande !== lectureNote || m.generation !== calcul) return;
    const fiche = ficheSuivi()?.fiches[cle] ?? {};
    $("titre-note").textContent = t("note_titre");
    $("identite-note").textContent = t("suivi_identite", {sosa: m.sosa, nom: m.nom, centre: suivi.nom});
    $("ancienne-note").hidden = !ancienne?.texte;
    $("texte-note").value = ancienne?.texte ?? "";
    $("note-priorite").checked = fiche.statuts?.includes("priority") ?? false;
    $("etat-note").textContent = "";
    $("champs-note").replaceChildren(...codesChamps.map(code => {
      const label = document.createElement("label"), champ = document.createElement("input");
      label.textContent = t("champ_" + code);
      champ.name = code;
      champ.maxLength = 2000;
      champ.value = fiche.champs?.[code] ?? "";
      if (code === "checked") champ.placeholder = "AAAA-MM-JJ / YYYY-MM-DD";
      label.append(champ);
      return label;
    }));
    $("sauver-note").disabled = false;
    if (!dialogNote.open) dialogNote.showModal();
    $("champs-note").querySelector("input").focus();
    $("sauver-note").onclick = async () => {
      const bouton = $("sauver-note");
      bouton.disabled = true;
      try {
        const valeurs = Object.fromEntries([...$("champs-note").querySelectorAll("input")].map(e => [e.name, e.value]));
        const prioritaire = $("note-priorite").checked;
        const validation = await demander("validerSuivi", {donnees: JSON.stringify(valeurs)});
        if (demande !== lectureNote || m.generation !== calcul) return;
        if (validation.erreur) {
          $("etat-note").textContent = t("suivi_champs");
          return;
        }
        const resultat = await modifierSuivi(fiches => {
          const precedente = fiches[cle] ?? {};
          const statuts = (precedente.statuts ?? []).filter(code => code !== "priority");
          if (prioritaire) statuts.unshift("priority");
          const suivantes = {...fiches};
          if (statuts.length || Object.keys(validation.champs).length) {
            suivantes[cle] = {champs: validation.champs, statuts, motifs: precedente.motifs ?? {}};
          } else {
            delete suivantes[cle];
          }
          return suivantes;
        });
        if (demande !== lectureNote) return;
        if (resultat === "suivi_enregistre") dialogNote.close();
        else $("etat-note").textContent = t(resultat);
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

$("ouvrir-suivi").onclick = () => {
  $("centre-suivi").textContent = t("suivi_centre", {nom: suivi.nom});
  $("reprendre-suivi").hidden = Boolean(ficheSuivi()) || !profilSuivi?.dernier;
  $("importer-suivi").open = false;
  $("fichier-fiches").value = $("fichier-statuts").value = "";
  $("etat-suivi").textContent = "";
  dialogSuivi.showModal();
};
$("fermer-suivi").onclick = () => dialogSuivi.close();

const carnetImpression = $("carnet-impression");
function viderImpression() {
  carnetImpression.hidden = true;
  carnetImpression.replaceChildren();
}
addEventListener("afterprint", viderImpression);

$("imprimer-suivi").onclick = () => {
  if (!suivi || $("masquer").checked) return;
  const fiches = ficheSuivi()?.fiches ?? {}, positions = new Map();
  for (const [sosa, cle] of Object.entries(suivi.positions)) {
    if (!fiches[cle]) continue;
    if (!positions.has(cle)) positions.set(cle, []);
    positions.get(cle).push(sosa);
  }
  if (!positions.size) return messageSuivi("suivi_rien_imprimer");

  const texte = (balise, valeur) => {
    const element = document.createElement(balise);
    element.textContent = valeur;
    return element;
  };
  const carnet = document.createDocumentFragment();
  carnet.append(texte("h1", t("titre_impression_suivi")), texte("p", t("suivi_centre", {nom: suivi.nom})));
  for (const [cle, numeros] of positions) {
    const fiche = fiches[cle], valeurs = document.createElement("dl");
    carnet.append(texte("h2", numeros.map(s => "S" + s).join(", ") + " · " + (suivi.noms[cle] || "")));
    for (const code of fiche.statuts) {
      const motif = fiche.motifs?.[code];
      carnet.append(texte("p", t("statut_" + code) + (motif ? " — " + motif : "")));
    }
    for (const code of codesChamps) {
      if (fiche.champs[code]) valeurs.append(texte("dt", t("champ_" + code)), texte("dd", fiche.champs[code]));
    }
    carnet.append(valeurs);
  }
  dialogSuivi.close();
  carnetImpression.replaceChildren(carnet);
  carnetImpression.hidden = false;
  window.print();
};


function telecharger(nom, texte, mime) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([texte], {type: mime}));
  a.download = nom;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

async function exporterSuivi(index) {
  const generation = calcul;
  const contenu = {...(ficheSuivi() ?? {fiches: {}}), revision: profilSuivi?.revision};
  const r = await demander("exporterSuivi", {donnees: JSON.stringify(contenu),
    langue: $("langue").value});
  if (generation !== calcul) return;
  if (!Array.isArray(r)) return messageSuivi("suivi_refus");
  telecharger(r[index].nom, r[index].texte, "text/markdown;charset=utf-8");
}
$("exporter-fiches").onclick = () => exporterSuivi(0);
$("exporter-statuts").onclick = () => exporterSuivi(1);

$("reprendre-suivi").onclick = async () => {
  const version = profilSuivi?.arbres?.[profilSuivi.dernier]?.fiches ?? {};
  const connues = new Set(Object.values(suivi.personnes));
  const sures = Object.fromEntries(Object.entries(version).filter(([cle]) => connues.has(cle)));
  if (!Object.keys(sures).length) return messageSuivi("suivi_refus");
  try {
    const r = await modifierSuivi(fiches => Object.keys(fiches).length ? undefined : sures);
    if (r !== "interrompu") messageSuivi(r === "suivi_enregistre" ? "suivi_repris" : r);
    if (r === "suivi_enregistre") $("reprendre-suivi").hidden = true;
  } catch {
    messageSuivi("memoire_erreur");
  }
};

$("confirmer-suivi").onclick = async () => {
  const generation = calcul;
  const fiches = $("fichier-fiches").files[0], statuts = $("fichier-statuts").files[0];
  if (!fiches || !statuts || Math.max(fiches.size, statuts.size) > 2000000) return messageSuivi("suivi_fichiers_requis");
  const bouton = $("confirmer-suivi");
  bouton.disabled = true;
  try {
    const octets = await Promise.all([statuts, fiches].map(async f => new Uint8Array(await f.arrayBuffer())));
    if (generation !== calcul) return;
    const r = await demander("importerSuivi", {statuts: octets[0], fiches: octets[1]});
    if (generation !== calcul) return;
    if (r.erreur || !Object.keys(r.fiches).length) return messageSuivi("suivi_refus");
    const resultat = await modifierSuivi(existantes => {
      for (const [cle, valeur] of Object.entries(r.fiches)) {
        if (existantes[cle] && JSON.stringify(existantes[cle]) !== JSON.stringify(valeur)) return undefined;
      }
      return {...existantes, ...r.fiches};
    }, r.originaux);
    if (resultat !== "interrompu")
      messageSuivi(resultat === "note_conflit" ? "suivi_import_conflit" : resultat);
  } catch {
    if (generation === calcul) messageSuivi("memoire_erreur");
  } finally {
    bouton.disabled = false;
  }
};

function languesDisponibles(installees) {
  const selecteur = $("langue");
  const choix = Object.keys(textes).filter(code => installees.includes(code));
  if (!choix.length) throw new Error("langues");
  selecteur.replaceChildren(...choix.map(code => new Option(textes[code].langue, code)));
  const preference = languePage || navigator.language.toLowerCase().split("-")[0];
  selecteur.value = [preference, "en", "fr", ...choix].find(code => choix.includes(code));
}

const dire = (cle, valeurs) => { etat = [cle, valeurs]; $("etat").textContent = t(cle, valeurs); $("etat").classList.toggle("discret", cle === "pret"); };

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
  viderImpression();
  lectureNote++;
  if (dialogNote.open) dialogNote.close();
  if (dialogSuivi.open) dialogSuivi.close();
  suivi = profilSuivi = null;
  $("ouvrir-suivi").hidden = true;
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
  const r = await demander("disque", { centre, langue: $("langue").value, montrer: !$("masquer").checked, suivi: Boolean(memoire) });
  if (demande !== calcul) return;
  occuper(false);
  if (r.erreur) return dire(r.erreur);
  if (r.suivi) {
    try {
      const profil = fichierFictif ? suiviDemo : await documentLocal("suivi-v2:" + r.suivi.centre);
      if (demande !== calcul) return;
      suivi = r.suivi;
      profilSuivi = profil;
      $("ouvrir-suivi").hidden = false;
    } catch {
      if (demande !== calcul) return;
      $("etat-local").textContent = t("memoire_erreur");
    }
  }
  page = r.page;
  $("vue").classList.add("visible");
  document.body.classList.add("disque-actif");
  const indexes = suivi ? Object.fromEntries(Object.entries(suivi.personnes).map(([i, cle]) => [cle, Number(i)])) : {};
  const positions = suivi ? Object.fromEntries(Object.entries(suivi.positions).map(([s, cle]) => [s, indexes[cle]])) : {};
  versDisque({page, langue: $("langue").value, positions,
    note: suivi ? t("note_titre") : null, priorites: suivi ? prioritesDisque() : null});
  $("enregistrer").hidden = false;
  dire("affiche", { total: r.ancetres });
  $("accueil").scrollIntoView({ block: "start" });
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

// Retour à l’accueil, pour ouvrir un autre fichier : la page repart de zéro.
$("accueil").onclick = () => location.reload();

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
  if (page !== null) versDisque({langue: $("langue").value, note: suivi ? t("note_titre") : null});
};
$("enregistrer").onclick = () => {
  if (page === null) return;
  // Le gabarit autonome prend sa langue initiale dans <html lang>.
  const html = page.replace(/^(<!doctype html><html lang=")[a-z]{2}(">)/i,
    (_, debut, fin) => debut + $("langue").value + fin);
  telecharger("disque.html", html, "text/html");
};

try {
  textes = await (await fetch(base + "textes.json?v=v2-accueil-1")).json();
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
