(() => {
  "use strict";

  const trV3 = (cle, valeurs = {}) => TextesV3[LANG][cle].replace(/\{(\w+)\}/g, (_, k) => valeurs[k] ?? "");
  const texte = (tag, texte_) => {
    const e = document.createElement(tag);
    e.textContent = texte_;
    return e;
  };

  const controle = document.createElement("div");
  controle.id = "v3-controle";
  controle.innerHTML = '<button type="button" id="v3-importer"></button>' +
    '<input id="v3-fichier" type="file" accept=".json,application/json" hidden>' +
    '<span id="v3-import-etat" role="status"></span>';
  const outilsLocaux = document.createElement("div");
  if (CommandesV3) controle.append(outilsLocaux);
  controle.hidden = true;
  if (EditionV3?.lectureSeule || EditionV3?.web) controle.querySelector("button").hidden = true;
  document.body.append(controle);

  const boite = document.createElement("dialog");
  boite.id = "v3-carnet";
  boite.setAttribute("aria-labelledby", "v3-titre");
  boite.innerHTML = `<header>
      <div><h2 id="v3-titre"></h2><p id="v3-lecture"></p></div>
      <button type="button" id="v3-fermer"></button>
    </header>
    <div id="v3-contenu">
      <section aria-labelledby="v3-personne">
        <p id="v3-contexte"></p><h3 id="v3-personne"></h3>
        <div id="v3-galerie"></div><div id="v3-sources-medias"></div><div id="v3-gedcom-declare"></div><div id="v3-recherche-objets"></div><div id="v3-dossiers"></div>
      </section>
      <details id="v3-filtres">
        <summary id="v3-filtres-titre"></summary>
        <label><span id="v3-recherche-label"></span><input id="v3-recherche" type="search"></label>
        <label><input id="v3-priorite" type="checkbox"><span id="v3-priorite-label"></span></label>
        <label><span id="v3-certitude-label"></span><select id="v3-certitude"></select></label>
      </details>
      <section aria-labelledby="v3-notes-titre">
        <h3 id="v3-notes-titre"></h3><p id="v3-compte" role="status"></p><ul id="v3-notes"></ul>
        <button type="button" id="v3-suite" hidden></button>
      </section>
      <section id="v3-document" hidden></section>
    </div>`;
  document.body.append(boite);

  let carnet = null, consultation = null, déclencheur = null, etatImport = "", jetonImport = 0, limite = 12;
  const uuid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/;

  function ouvrirEchange(echange) {
    const prive = LienV3.prive === true;
    const schema = prive ? "ancestorscope.v3.integration-locale" : "ancestorscope.v3.integration-fictive";
    if (echange?.schema !== schema || echange.version !== 1 ||
        echange.importId !== LienV3.importId || echange.empreinte !== LienV3.empreinte ||
        echange.carnet?.provenance !== (prive ? "carnet-local-v3" : "copie-fictive-v3")) throw new TypeError();
    const index = CarnetV3.indexer(echange.carnet, prive);
    const parCentre = new Map();
    for (const vue of index.centres.values()) {
      if (vue.import !== LienV3.importId && prive) continue;
      if (vue.import !== LienV3.importId || !uuid.test(vue.personne) || parCentre.has(vue.personne) ||
          Object.values(vue.positions).some(id => !uuid.test(id))) throw new TypeError();
      parCentre.set(vue.personne, vue);
    }
    return {index, parCentre};
  }

  if (EditionV3?.lectureSeule && PortableV3?.base) carnet = ouvrirEchange(PortableV3.base);

  function liaison(s) {
    const chemin = window.contexteV3Pour(s);
    if (!chemin) return null;
    const {rang, centre: rangCentre, numero} = chemin;
    const personne = LienV3.identites[rang], centre = LienV3.identites[rangCentre];
    const a = carnet?.parCentre.get(centre);
    if (!personne || !numero || !a || N[rang]?.m || N[rang]?.rs || N[rang]?.tu ||
        a.positions[numero] !== personne) return null;
    return {personne, centre, numero, nom: nomDe(N[rang]), nomCentre: nomDe(N[rangCentre])};
  }

  boite.querySelector("#v3-lecture").hidden = !EditionV3?.lectureSeule;

  function traduireV3() {
    const etiquettes = {
      importer: "importer", titre: "titre", fermer: "fermer", lecture: "lecture", "filtres-titre": "filtres",
      "recherche-label": "recherche", "priorite-label": "priorite", "certitude-label": "certitude",
      "notes-titre": "notes", suite: "suite"
    };
    for (const [id, cle] of Object.entries(etiquettes)) $("v3-" + id).textContent = trV3(cle);
    const certitude = $("v3-certitude");
    const choix = certitude.value;
    certitude.replaceChildren(new Option(trV3("toutes"), ""),
      ...["rapportee", "hypothese", "non_evaluee"].map(c => new Option(trV3(c), c)));
    certitude.value = choix;
    $("v3-import-etat").textContent = etatImport ? trV3(etatImport) : "";
    if (CommandesV3) CommandesV3.outils(outilsLocaux, paquet => {
      carnet = ouvrirEchange(paquet);
      if (sel) fiche(sel);
    });

  }
  RENDUS.push(traduireV3);
  traduireV3();
  $("v3-importer").onclick = () => $("v3-fichier").click();
  $("v3-fichier").onchange = async e => {
    const fichier = e.target.files[0];
    e.target.value = "";
    if (!fichier) return;
    const jeton = ++jetonImport;
    etatImport = "chargement";
    traduireV3();
    try {
      if (fichier.size > 72 * 1024 ** 2) throw new TypeError();
      const paquet = ouvrirEchange(JSON.parse(await fichier.text()));
      if (jeton !== jetonImport) return;
      carnet = paquet;
      etatImport = "charge";
    } catch {
      if (jeton !== jetonImport) return;
      etatImport = "refus";
    }
    traduireV3();
    if (sel) fiche(sel);
  };

  function boutonObjet(objet, selection) {
    const bouton = texte("button", objet.titre);
    bouton.type = "button";
    bouton.onclick = () => afficherObjet(objet, selection);
    return bouton;
  }

  function afficherObjet(objet, selection) {
    const cadre = $("v3-document");
    const titre = texte("h3", objet.titre);
    const contenu = texte("p", objet.texte.slice(0, 12000));
    contenu.className = "v3-texte";
    const retour = texte("button", trV3("retour"));
    retour.onclick = () => {
      cadre.hidden = true;
      selection.focus();
    };
    cadre.replaceChildren(titre, contenu);
    if ((objet.type === "citation" && !objet.portee) || (objet.type === "journal" && (!objet.date || !objet.resultat))) {
      const avertissement = texte("p", trV3("reserve"));
      avertissement.className = "v3-reserve";
      avertissement.setAttribute("role", "status");
      cadre.append(avertissement);
    }
    if (objet.type === "note") {
      const meta = texte("p", `${trV3(objet.priorite ? "prioritaire" : "sans_priorite")} · ${trV3(objet.certitude)}`);
      cadre.append(meta);
      if (CommandesV3?.actif()) {
        const edition = document.createElement("div");
        CommandesV3.modifier(edition, objet.id, paquet => {
          carnet = ouvrirEchange(paquet);
          afficherNotes();
        });
        cadre.append(edition);
      }

    }
    const references = new Set(Object.values(objet.refs).flat().filter(id => carnet.index.objets.has(id)));
    if (references.size) {
      cadre.append(texte("h4", trV3("references")));
      const lignes = texte("ul", "");
      for (const id of references) {
        const li = texte("li", "");
        li.append(boutonObjet(carnet.index.objets.get(id), selection));
        lignes.append(li);
      }
      cadre.append(lignes);
    }
    if (objet.texte.length > 12000) {
      let suiteIndex = 12000;
      const suite = texte("button", trV3("suite"));
      suite.onclick = () => {
        contenu.textContent += objet.texte.slice(suiteIndex, suiteIndex + 12000);
        suiteIndex += 12000;
        if (suiteIndex >= objet.texte.length) suite.hidden = true;
      };
      cadre.append(suite);
    }
    cadre.append(retour);
    cadre.hidden = false;
    titre.tabIndex = -1;
    titre.focus();
  }

  function afficherNotes() {
    if (!consultation) return;
    const notes = CarnetV3.filtrer(carnet.index, {
      sujet: consultation.personne,
      recherche: $("v3-recherche").value,
      priorite: $("v3-priorite").checked,
      certitude: $("v3-certitude").value
    });
    const liste = $("v3-notes");
    liste.replaceChildren();
    for (const note of notes.slice(0, limite)) {
      const li = texte("li", "");
      const bouton = boutonObjet(note, null);
      bouton.onclick = () => afficherObjet(note, bouton);
      const priorite = texte("span", trV3(note.priorite ? "prioritaire" : "sans_priorite"));
      if (note.priorite) priorite.className = "v3-prioritaire";
      li.append(bouton, priorite, texte("span", trV3(note.certitude)));
      liste.append(li);
    }
    $("v3-compte").textContent = notes.length ? trV3("autres_notes", {n: notes.length}) : trV3("aucune");
    $("v3-suite").hidden = limite >= notes.length;
  }

  $("v3-suite").onclick = () => {
    const position = limite;
    limite += 12;
    afficherNotes();
    $("v3-notes").children[position]?.querySelector("button")?.focus();
  };
  for (const id of ["recherche", "certitude", "priorite"]) {
    $("v3-" + id).addEventListener(id === "recherche" ? "input" : "change", () => {
      limite = 12;
      $("v3-document").hidden = true;
      afficherNotes();
    });
  }

  function placerCarnet() {
    const bas = $("bandeau").getBoundingClientRect().bottom;
    boite.style.setProperty("--v3-haut-disque", Math.ceil(bas + 8) + "px");
  }
  window.addEventListener("resize", () => { if (boite.open) placerCarnet(); });

  function afficherGalerie(personne, rang) {
    const galerie = $("v3-galerie");
    galerie.replaceChildren();
    if (CommandesV3?.actif() || EditionV3?.lectureSeule) {
      void CommandesV3.galerie(galerie, personne, ReferencesMedias[rang]);
      return;
    }
    const pieces = LienV3.medias?.[personne] ?? [];
    if (!pieces.length) return;
    const liste = texte("ul", "");
    for (const piece of pieces) {
      const ligne = texte("li", "");
      const action = texte("button", "");
      action.type = "button";
      const miniature = document.createElement("img");
      miniature.src = piece.image;
      miniature.alt = "";
      action.append(miniature, texte("span", piece.portrait ? trV3("portrait") + " · " + piece.titre : piece.titre));
      action.onclick = () => {
        const cadre = $("v3-document");
        const image = document.createElement("img");
        image.src = piece.image;
        image.alt = piece.titre;
        const retour = texte("button", trV3("retour"));
        retour.onclick = () => {
          cadre.hidden = true;
          action.focus();
        };
        cadre.replaceChildren(texte("h3", piece.titre), image, texte("p", piece.source), retour);
        cadre.hidden = false;
        retour.focus();
      };
      ligne.append(action);
      liste.append(ligne);
    }
    galerie.append(texte("h4", trV3("medias")), liste);
  }

  function afficher(s, bouton) {
    const reliée = liaison(s);
    if (!reliée) return;
    consultation = reliée;
    déclencheur = bouton;
    limite = 12;
    $("v3-personne").textContent = reliée.nom;
    $("v3-contexte").textContent = trV3("raccord", {n: reliée.numero, nom: reliée.nomCentre});
    $("v3-recherche").value = "";
    $("v3-certitude").value = "";
    $("v3-priorite").checked = false;
    $("v3-filtres").open = false;
    $("v3-document").hidden = true;
    afficherGalerie(reliée.personne, CASE.get(s));
    $("v3-sources-medias").replaceChildren();
    InterfaceMedias.panneau(CASE.get(s), $("v3-sources-medias"));
    const declares = $("v3-gedcom-declare");
    declares.replaceChildren();
    const informations = LienV3.declarations?.[reliée.personne] ?? [];
    if (informations.length) {
      const liste = document.createElement("details");
      liste.append(texte("summary", trV3("donneesDeclarees")));
      for (const info of informations) {
        const article = document.createElement("article");
        article.append(texte("h4", info.titre || trV3(info.type === "note" ? "noteGedcom" : "citationGedcom")));
        article.append(texte("p", [info.portee, info.page].filter(Boolean).join(" · ")));
        if (info.manquant) article.append(texte("p", trV3("renvoiAbsent")));
        if (info.texte) article.append(texte("p", info.texte));
        if (info.commentaire) article.append(texte("p", info.commentaire));
        liste.append(article);
      }
      declares.append(liste);
    }
    if (LienV3.prive && CommandesV3?.actif()) {
      void CommandesV3.enqueter($("v3-recherche-objets"), reliée.personne, paquet => {
        carnet = ouvrirEchange(paquet);
        afficherNotes();
      });
    }
    const dossiers = $("v3-dossiers");
    dossiers.replaceChildren();
    const liens = (carnet.index.retour.get(reliée.personne) ?? [])
      .filter(lien => lien.role === "personnes").map(lien => carnet.index.objets.get(lien.id));
    if (liens.length) {
      dossiers.append(texte("h4", trV3("dossiers")));
      const liste = texte("ul", "");
      for (const dossier of liens) {
        const li = texte("li", "");
        const action = boutonObjet(dossier, null);
        action.onclick = () => afficherObjet(dossier, action);
        li.append(action);
        liste.append(li);
      }
      dossiers.append(liste);
    }
    afficherNotes();
    placerCarnet();
    boite.showModal();
    $("v3-fermer").focus();
    $("v3-contenu").scrollTop = 0;
  }

  $("v3-fermer").onclick = () => boite.close();
  boite.addEventListener("close", () => {
    consultation = null;
    déclencheur?.focus();
    déclencheur = null;
  });

  const fichePrecedente = apresFiche;
  apresFiche = (s, carte) => {
    fichePrecedente(s, carte);
    if (N[CASE.get(s)]?.m || !LienV3.identites.some(Boolean)) return;
    carte.append(controle);
    controle.hidden = false;
    if (!carnet) return;
    if (!liaison(s)) {
      const reserve = texte("p", trV3("reserve"));
      reserve.className = "d v3-reserve";
      carte.append(reserve);
      return;
    }
    const bouton = texte("button", trV3("fiche"));
    bouton.type = "button";
    bouton.id = "v3-ouvrir-fiche";
    bouton.onclick = () => afficher(s, bouton);
    // L'action principale passe avant l'enregistrement et la mise à jour du fichier.
    carte.insertBefore(bouton, controle);
    if (EditionV3?.lectureSeule) {
      const dossiers = (carnet.index.retour.get(liaison(s).personne) ?? [])
        .filter(l => l.role === "personnes").map(l => carnet.index.objets.get(l.id));
      if (dossiers.length) {
        const liste = document.createElement("ul");
        liste.className = "dossiers-de-la-fiche";
        for (const dossier of dossiers) {
          const li = texte("li", "");
          const lien = boutonObjet(dossier, null);
          lien.onclick = () => { afficher(s, lien); afficherObjet(dossier, $("v3-fermer")); };
          li.append(lien);
          liste.append(li);
        }
        carte.append(liste);
      }
    }
  };
})();
