import { interfaceMedias } from "./medias-web.js?v=medias-web-4";

// Interface Web. Le stockage facultatif reste dans le profil du navigateur.
const $ = id => document.getElementById(id);
// Les pages par langue (/en/, /de/…) chargent les fichiers depuis la racine et gardent leur langue.
const {racine = "./"} = document.documentElement.dataset;
const base = new URL(racine, new URL("./", location.href).href).href;
const languePage = racine === "./" ? null : document.documentElement.lang;
const attente = new Map();
let textes, ouvrier, centre = null, page = null, etat = ["demarrage"], suivant = 0, exemple;
let v3 = false, pageV3 = false, brouillonV3 = false;
let dossierLecture = null, titresDossier = null, indexDossier = null, limiteDossier = 40;
let dossierMediaActif = null, mediasDisque = {}, contexteMedias = null;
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

async function modifierSuivi(modifier, {originaux, revision} = {revision: profilSuivi?.revision}) {
  const generation = calcul, cible = suivi;
  let apres, conflit = false;
  const appliquer = courant => {
    if (courant?.revision !== revision) {
      conflit = true;
      return undefined;
    }
    const arbres = courant?.arbres ?? {};
    const precedent = arbres[cible.arbre];
    const fiches = modifier(precedent?.fiches ?? {});
    if (originaux && precedent?.originaux && !memesOriginaux(precedent.originaux, originaux)) {
      conflit = true;
      return undefined;
    }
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
    const cible = suivi;
    const [ancienne, courant] = fichierFictif ? [null, suiviDemo] : await Promise.all([
      documentLocal("note:" + cle), documentLocal("suivi-v2:" + cible.centre),
    ]);
    if (demande !== lectureNote || m.generation !== calcul || cible !== suivi || $("masquer").checked) return;
    if (profilSuivi?.revision !== courant?.revision) {
      profilSuivi = courant;
      envoyerPriorites();
    }
    const revisionOuverture = courant?.revision;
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
        }, {revision: revisionOuverture});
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

function memesChamps(a = {}, b = {}) {
  return [...new Set([...Object.keys(a), ...Object.keys(b)])]
    .every(cle => (a[cle] ?? "") === (b[cle] ?? ""));
}

function memesOriginaux(a, b) {
  return a.fiches === b.fiches && a.statuts === b.statuts && memesChamps(a.positions, b.positions);
}

function memesFiches(a, b) {
  const x = new Set(a.statuts ?? []), y = new Set(b.statuts ?? []);
  return x.size === y.size && [...x].every(v => y.has(v)) &&
    memesChamps(a.champs, b.champs) && memesChamps(a.motifs, b.motifs);
}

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
    if (!r.originaux) return messageSuivi("suivi_import_conflit");
    const resultat = await modifierSuivi(existantes => {
      for (const [cle, valeur] of Object.entries(r.fiches)) {
        if (existantes[cle] && !memesFiches(existantes[cle], valeur)) return undefined;
      }
      return {...existantes, ...r.fiches};
    }, {originaux: r.originaux, revision: profilSuivi?.revision});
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

const dire = (cle, valeurs) => { etat = [cle, valeurs]; $("etat").textContent = t(cle, valeurs); $("etat").classList.toggle("discret", cle === "pret"); if ($("dialog-carnet").open) $("etat-carnet").textContent = $("etat").textContent; };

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

const occuper = oui => ["fichier", "ouvrir-fichier", "demo", "masquer", "langue", "recherche", "restaurer-v3", "activer-v3", "dossier-v3", "dossier-v3-changer", "notes-dossier-v3", "selection-carnet-local", "mon-carnet"].forEach(i => $(i).disabled = oui);

function viderRecherche() {
  saisie++;
  $("recherche").value = "";
  $("resultats").replaceChildren();
}

const mediaWeb = interfaceMedias(base, () => $("langue").value);
addEventListener("message", e => {
  const m = e.data;
  if (e.source !== $("vue").contentWindow || e.origin !== "null" ||
      m?.type !== "ancestorscope-medias" || m.generation !== calcul ||
      !page || !Number.isSafeInteger(m.rang) || m.rang < 0) return;
  const personne = contexteMedias?.identites[m.rang];
  const registre = personne && !$("masquer").checked && dossierMediaActif
    ? {dossier: dossierMediaActif, personne, gedcom: contexteMedias.gedcom}
    : null;
  const refs = mediasDisque[m.rang] ?? [];
  if (refs.length || registre) mediaWeb.ouvrir(refs, registre);
});

// Le cadre du disque n'a aucun stockage : la page garde pour lui le seul nom du style choisi.
const STYLE_CONNU = /^(nuit|parchemin|bleuplan|noiror|branches|laiton|vitrail|kintsugi|comics)$/;
let style = "";
try { style = localStorage.getItem("ancestorscope-style") ?? ""; } catch {}
addEventListener("message", e => {
  if (e.source !== $("vue").contentWindow || e.origin !== "null" ||
      e.data?.type !== "ancestorscope-style" || typeof e.data.style !== "string" || !STYLE_CONNU.test(e.data.style)) return;
  style = e.data.style;
  try { localStorage.setItem("ancestorscope-style", style); } catch {}
});

function versDisque(message) {
  // Le cadre sandboxé a une origine opaque. La cible est uniquement sa fenêtre.
  $("vue").contentWindow.postMessage({type: "ancestorscope-pilote", generation: calcul, style, ...message}, "*");
}

// Dès qu'un autre disque est demandé, l'ancien n'est plus ni visible ni enregistrable.
function invalider() {
  mediaWeb.fermer();
  $("dialog-carnet").close();
  $("mon-carnet").hidden = true;
  mediasDisque = {};
  contexteMedias = null;
  viderImpression();
  lectureNote++;
  if (dialogNote.open) dialogNote.close();
  if (dialogSuivi.open) dialogSuivi.close();
  suivi = profilSuivi = null;
  $("ouvrir-suivi").hidden = true;
  calcul++;
  page = null;
  pageV3 = false;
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
  dossierMediaActif = null;
  v3 = false;
  $("centre-carnet-local").hidden = true;
  $("notes-dossier-v3").hidden = true;
  titresDossier = indexDossier = null;
  brouillonV3 = false;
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
  const r = await demander("disque", { centre, langue: $("langue").value, montrer: !$("masquer").checked, suivi: Boolean(memoire), v3 });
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
  mediasDisque = r.medias ?? {};
  contexteMedias = r.mediasLecture ?? null;
  $("vue").classList.add("visible");
  document.body.classList.add("disque-actif");
  const indexes = suivi ? Object.fromEntries(Object.entries(suivi.personnes).map(([i, cle]) => [cle, Number(i)])) : {};
  const positions = suivi ? Object.fromEntries(Object.entries(suivi.positions).map(([s, cle]) => [s, indexes[cle]])) : {};
  pageV3 = typeof r.pageV3 === "string";
  $("centre-carnet-local").hidden = !pageV3 || !titresDossier || $("selection-carnet-local").options.length < 2;
  $("notes-dossier-v3").hidden = !pageV3 || !titresDossier || !Object.keys(titresDossier).length;
  $("activer-v3").hidden = pageV3;
  $("mon-carnet").hidden = $("masquer").checked;
  versDisque({page: r.pageV3 ?? page, langue: $("langue").value, positions,
    note: suivi ? t("note_titre") : null, priorites: suivi ? prioritesDisque() : null});
  $("enregistrer").hidden = false;
  dire("affiche", { total: r.ancetres });
  $("accueil").scrollIntoView({ block: "start" });
}

function montrerCarnet() {
  $("etat-carnet").textContent = pageV3 ? t("carnet_ouvert") : "";
  $("dialog-carnet").showModal();
}
$("mon-carnet").onclick = montrerCarnet;
$("fermer-carnet").onclick = () => $("dialog-carnet").close();

$("activer-v3").onclick = async () => {
  if (!centre || $("masquer").checked) return;
  const demande = calcul;
  occuper(true);
  try {
    const r = await demander("activerV3", {centre});
    if (demande !== calcul) return;
    if (r.erreur) { dire("carnet_v3_refus"); return; }
    centre = r.centre;
    v3 = true;
    await dessiner();
    if (pageV3) montrerCarnet();
  } finally {
    if (demande === calcul) occuper(false);
  }
};

$("restaurer-v3").onclick = () => $("archive-v3").click();
$("archive-v3").onchange = () => {
  const fichier = $("archive-v3").files[0];
  $("archive-v3").value = "";
  if (!fichier || (brouillonV3 && !window.confirm(t("brouillon_v3")))) return;
  restaurerArchiveV3(fichier);
};

async function restaurerArchiveV3(fichier, lecture = false, dossier = null) {
  if (fichier.size > 72 * 1024 ** 2) { dire("carnet_v3_refus"); return; }
  occuper(true);
  const demande = calcul;
  try {
    const octets = new Uint8Array(await fichier.arrayBuffer());
    if (demande !== calcul) return;
    const r = await demander("restaurerV3", {octets, lecture});
    if (demande !== calcul) return;
    if (r.erreur) { dire("carnet_v3_refus"); return; }
    const centrePrecedent = lecture && titresDossier ? centre : null;
    centre = (r.centres ?? []).some(c => c.id === centrePrecedent) ? centrePrecedent : r.centre;
    const choix = $("selection-carnet-local");
    choix.replaceChildren(...(r.centres ?? []).map(c => new Option(c.nom, c.id)));
    choix.value = centre;
    titresDossier = lecture ? r.titres : null;
    dossierMediaActif = lecture ? dossier : null;
    indexDossier = null;
    v3 = true;
    brouillonV3 = false;
    fichierFictif = false;
    fichierActuel = null;
    $("centre").hidden = false;
    await dessiner();
    if (pageV3) montrerCarnet();
    return true;
  } catch {
    if (demande === calcul) dire("carnet_v3_refus");
    return false;
  } finally {
    if (demande === calcul) occuper(false);
  }
}

$("selection-carnet-local").onchange = e => {
  centre = e.target.value;
  dessiner();
};

async function ouvrirDossierV3(choisir) {
  if (brouillonV3) { dire("dossier_v3_brouillon"); return; }
  const arbre = calcul;
  try {
    const selection = choisir
      ? window.showDirectoryPicker({mode: "read"})
      : dossierLecture.requestPermission({mode: "read"});
    occuper(true);
    const reponse = await selection;
    if (!choisir && reponse !== "granted") { dire("dossier_v3_refuse"); return; }
    const dossier = choisir ? reponse : dossierLecture;
    // Carnet-lecture.zip s'ouvre en lecture seule ; à défaut, le carnet enregistré par le site.
    let lecture = true;
    const poignee = await dossier.getFileHandle("Carnet-lecture.zip").catch(() => {
      lecture = false;
      return dossier.getFileHandle("carnet-ancestorscope.zip");
    });
    const fichier = await poignee.getFile();
    if (arbre !== calcul) return;
    if (await restaurerArchiveV3(fichier, lecture, dossier)) {
      dossierLecture = dossier;
      $("dossier-v3-changer").hidden = false;
      if (memoire && choisir) {
        try { await documentLocal("dossier-lecture-v3", () => dossier); } catch {}
      }
    }
  } catch (erreur) {
    if (erreur.name !== "AbortError") dire("dossier_v3_refuse");
  } finally {
    occuper(false);
  }
}

$("dossier-v3").onclick = () => ouvrirDossierV3(!dossierLecture);
$("dossier-v3-changer").onclick = () => ouvrirDossierV3(true);

const rechercheDossier = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
function afficherIndexDossier() {
  const mots = rechercheDossier($("chercher-note-dossier-v3").value).trim().split(/\s+/);
  const notes = indexDossier.filter(n => mots.every(m => n.recherche.includes(m)));
  $("liste-notes-dossier-v3").replaceChildren(...notes.slice(0, limiteDossier).map(n => {
    const li = document.createElement("li"), b = document.createElement("button");
    b.textContent = n.titre;
    b.onclick = () => {
      $("titre-note-dossier-v3").textContent = n.titre;
      $("texte-note-dossier-v3").textContent = n.texte;
    };
    li.append(b);
    return li;
  }));
  $("compte-notes-dossier-v3").value = String(notes.length);
  $("suite-notes-dossier-v3").hidden = notes.length <= limiteDossier;
}
$("notes-dossier-v3").onclick = async () => {
  const titres = titresDossier;
  if (!titres || $("masquer").checked) return;
  if (!indexDossier) {
    const r = await demander("agirV3", {requete:'{"action":"lecture"}'});
    if (!r.carnet || titres !== titresDossier || $("masquer").checked || !pageV3) return;
    indexDossier = r.carnet.objets.filter(o => Object.hasOwn(titres, o.id)).map(o => {
      const titre = titres[o.id];
      return {titre, texte:o.texte, recherche:rechercheDossier(titre + " " + o.texte)};
    }).sort((a,b) => a.titre.localeCompare(b.titre, $("langue").value));
  }
  $("chercher-note-dossier-v3").value = "";
  $("chercher-note-dossier-v3").oninput();
  $("index-dossier-v3").showModal();
};
$("chercher-note-dossier-v3").oninput = () => {
  limiteDossier = 40;
  $("titre-note-dossier-v3").textContent = "";
  $("texte-note-dossier-v3").textContent = "";
  afficherIndexDossier();
};
$("suite-notes-dossier-v3").onclick = () => { limiteDossier += 40; afficherIndexDossier(); };
$("fermer-index-dossier-v3").onclick = () => $("index-dossier-v3").close();

addEventListener("message", async e => {
  const m = e.data;
  if (!pageV3 || $("masquer").checked || e.source !== $("vue").contentWindow || e.origin !== "null" ||
      m?.type !== "ancestorscope-v3-demande" || m.generation !== calcul ||
      !Number.isSafeInteger(m.id) || typeof m.requete !== "string" || m.requete.length > 28_000_000) return;
  const r = await demander("agirV3", {requete: m.requete});
  if (m.generation !== calcul || !pageV3) return;
  if (!r.code && !r.erreur) {
    try {
      const action = JSON.parse(m.requete).action;
      if (["modifier", "ajouter", "lier_media", "portrait", "sauver_recherche", "confirmer_reexport", "confirmer_note_externe"].includes(action))
        brouillonV3 = true;
      // Le navigateur ne confirme pas l’enregistrement du téléchargement.
    } catch {}
  }
  versDisque({v3: {id: m.id, r}});
  if (r.reouvrir_web) {
    centre = r.centre;
    dessiner();
  }
});

$("ouvrir-fichier").onclick = () => $("fichier").click();
async function ouvrirFichier(fichier, memoriser) {
  if (!fichier || (brouillonV3 && !window.confirm(t("brouillon_v3")))) return;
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
$("accueil").onclick = () => {
  if (!brouillonV3 || window.confirm(t("brouillon_v3"))) {
    brouillonV3 = false;
    location.reload();
  }
};
addEventListener("beforeunload", e => {
  if (brouillonV3) { e.preventDefault(); e.returnValue = ""; }
});

$("demo").onclick = async () => {
  if (brouillonV3 && !window.confirm(t("brouillon_v3"))) return;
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
  textes = await (await fetch(base + "textes.json?v=carnet-1")).json();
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
      if (typeof window.showDirectoryPicker === "function") {
        dossierLecture = await documentLocal("dossier-lecture-v3");
        if (typeof dossierLecture?.requestPermission !== "function") dossierLecture = null;
      }
    } catch {
      memoire = null;
    }
  }
  $("carnet-avance").hidden = !stockageWeb || typeof window.showDirectoryPicker !== "function";
  $("dossier-v3-changer").hidden = !dossierLecture;
  window.mesures = mesures;
  occuper(false);
  dire("pret");
} catch {
  dire("indisponible");
}
