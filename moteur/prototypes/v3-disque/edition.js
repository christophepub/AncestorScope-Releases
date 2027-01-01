/* Commandes du compagnon local de recette, limitées au carnet explicitement ouvert. */
const CommandesV3 = (() => {
  if (!EditionV3 && !PortableV3) return null;
  const portable = EditionV3 ? null : ouvrirPortableV3(PortableV3.base, PortableV3.graine);
  let actif = !portable;
  let brouillon = false;
  let numero = 0;
  const enAttente = new Map();
  if (EditionV3?.web) addEventListener("message", e => {
    if (e.source !== parent || e.origin !== "null" || e.data?.type !== "ancestorscope-v3-reponse") return;
    const retour = enAttente.get(e.data.id);
    if (!retour) return;
    enAttente.delete(e.data.id);
    retour(e.data.r);
  });

  async function appelWeb(action, valeurs) {
    const id = ++numero;
    const r = await new Promise(ok => {
      const limite = setTimeout(() => {
        enAttente.delete(id);
        ok({code: "operation_refusee"});
      }, 45000);
      enAttente.set(id, v => { clearTimeout(limite); ok(v); });
      parent.postMessage({type: "ancestorscope-v3-demande", id, requete: JSON.stringify({action, ...valeurs})}, "*");
    });
    if (r?.code || r?.erreur) throw new Error(r.code ?? r.erreur);
    return r;
  }

  async function appel(action, valeurs = {}) {
    if (portable) {
      const resultat = await portable(action, valeurs);
      if (["modifier", "ajouter", "portrait"].includes(action)) brouillon = true;
      if (["importer", "creer"].includes(action)) brouillon = false;
      return resultat;
    }
    if (EditionV3.web) return appelWeb(action, valeurs);
    const r = await fetch("/carnet", {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-Carnet": EditionV3.jeton},
      body: JSON.stringify({action, ...valeurs})
    });
    const donnees = await r.json();
    if (!r.ok) throw new Error(donnees.code);
    return donnees;
  }

  function element(tag, contenu = "") {
    const e = document.createElement(tag);
    e.textContent = contenu;
    return e;
  }

  function bouton(texte, agir, etat) {
    const b = element("button", texte);
    b.type = "button";
    b.onclick = async () => {
      b.disabled = true;
      try {
        await agir(b);
      } catch (erreur) {
        etat.textContent = TextesV3[LANG].edition[erreur.message] ?? TextesV3[LANG].edition.erreur;
      } finally {
        b.disabled = false;
      }
    };
    return b;
  }

  function telecharger(contenu, nom, type) {
    const octets = Uint8Array.from(atob(contenu), c => c.charCodeAt(0));
    const adresse = URL.createObjectURL(new Blob([octets], {type}));
    const a = document.createElement("a");
    a.href = adresse;
    a.download = nom;
    a.click();
    setTimeout(() => URL.revokeObjectURL(adresse), 1000);
  }

  function outils(parent, ouvrir) {
    if (EditionV3?.lectureSeule) return;
    const t = TextesV3[LANG].edition;
    const etat = element("p");
    etat.role = "status";
    const aide = element("details");
    aide.append(element("summary", t.aide), element("p", portable || EditionV3?.web ? t.aideWeb : t.aideLocal));
    if (portable) {
      const fichier = document.createElement("input");
      fichier.type = "file";
      fichier.accept = ".json,application/json";
      fichier.hidden = true;
      const garder = () => !brouillon || window.confirm(t.remplacer);
      fichier.onchange = async () => {
        const selection = fichier.files[0];
        fichier.value = "";
        if (!selection || !garder()) return;
        try {
          if (selection.size > 72 * 1024 ** 2) throw new Error("taille");
          const data = await appel("importer", {brut: await selection.text()});
          actif = true;
          ouvrir(data);
        } catch (erreur) {
          etat.textContent = t[erreur.message] ?? t.erreur;
        }
      };
      parent.replaceChildren(bouton(t.creer, async () => {
        if (!garder()) return;
        const data = await appel("creer");
        actif = true;
        ouvrir(data);
      }, etat),
        bouton(t.reouvrir, async () => fichier.click(), etat),
        bouton(t.exporter, async () => {
          telecharger((await appel("export")).contenu, "carnet-v3-fictif.json", "application/json");
        }, etat), fichier, aide, etat);
      return;
    }
    if (EditionV3.web) {
      const lire = () => appel("lecture").then(ouvrir).catch(() => { etat.textContent = t.erreur; });
      // Le relais n'écoute le disque qu'après son chargement : une demande plus tôt serait perdue.
      if (document.readyState === "complete") lire();
      else addEventListener("load", () => setTimeout(lire), {once: true});
      parent.replaceChildren(aide, etat);
    } else parent.replaceChildren(element("p", EditionV3.nom), element("small", EditionV3.dossier ?? ""),
      bouton(t.ouvrir, async () => ouvrir(await appel("lecture")), etat),
      bouton(t.exporter, async () => {
        const {contenu} = await appel("export");
        telecharger(contenu, EditionV3.prive ? "carnet-ancestorscope.json" : "carnet-v3-fictif.json", "application/json");
      }, etat), aide, etat);
    if (EditionV3.prive) {
      parent.append(bouton(t.exporterDossier, async () => {
        const {contenu} = await appel("export_dossier");
        telecharger(contenu, "carnet-ancestorscope.zip", "application/zip");
      }, etat));
      const choixGedcom = document.createElement("input");
      choixGedcom.type = "file";
      choixGedcom.accept = ".ged,.gedcom";
      choixGedcom.hidden = true;
      const apercu = element("div");
      choixGedcom.onchange = () => {
        const f = choixGedcom.files[0];
        choixGedcom.value = "";
        if (!f) return;
        if (f.size > 20_000_000) { etat.textContent = t.taille; return; }
        const lecteur = new FileReader();
        lecteur.onerror = () => { etat.textContent = t.erreur; };
        lecteur.onload = async () => {
          try {
            const p = await appel("apercu_reexport", {contenu: lecteur.result.split(",")[1]});
            const reserve = Object.values(p.reserves).reduce((n, k) => n + k, 0);
            apercu.replaceChildren(element("p", t.proposition.replace("{n}", p.rattaches)
              .replace("{c}", p.centres).replace("{r}", reserve)),
              bouton(t.confirmerImport, async () => {
                const resultat = await appel("confirmer_reexport", {jeton: p.jeton});
                if (/^\?[a-zA-Z0-9_-]+$/.test(resultat.reouvrir)) location.assign(resultat.reouvrir);
              }, etat));
          } catch (erreur) {
            etat.textContent = t[erreur.message] ?? t.erreur;
          }
        };
        lecteur.readAsDataURL(f);
      };
      parent.append(bouton(t.majGedcom, async () => choixGedcom.click(), etat), choixGedcom, apercu);
    }
  }

  async function galerie(parent, personne, references) {
    const t = TextesV3[LANG].edition;
    const etat = element("p");
    etat.role = "status";
    const entree = document.createElement("input");
    entree.type = "file";
    entree.accept = ".jpg,.jpeg,.png,.pdf";
    entree.hidden = true;
    const confirmation = element("div");
    const lectureSeule = EditionV3?.lectureSeule;
    let reference = null;
    // Chaque réponse async ne peut modifier que le rendu qui l'a demandée.
    const zone = element("div");
    parent.replaceChildren(zone);
    zone.append(
      ...(!lectureSeule ? [bouton(t.ajouter, async () => { reference = null; entree.click(); }, etat)] : []),
      ...(portable || EditionV3?.web ? [] : [bouton(t.telecharger, async () => {
        const a = await appel("apercu", {personne});
        confirmation.replaceChildren(element("p",
          t.apercu.replace("{n}", a.urls_distinctes).replace("{k}", a.tailles_inconnues)
            .replace("{o}", a.taille_connue_octets).replace("{m}", a.sans_url_eligible)));
        if (a.fichiers.length) {
          const choix = a.fichiers.map(f => {
            const label = element("label");
            const coche = document.createElement("input");
            coche.type = "checkbox";
            const statut = f.octets == null ? "" : " · " + t.copie_locale;
            label.append(coche, document.createTextNode([f.titre, f.origine].filter(Boolean).join(" · ") + statut));
            confirmation.append(label);
            return coche;
          });
          confirmation.append(bouton(t.confirmer, async () => {
            const fichiers = choix.flatMap((e, i) => e.checked ? [i] : []);
            if (!fichiers.length || fichiers.length > 100) throw new Error("origine_non_autorisee");
            const bilan = await appel("telecharger", {personne, confirme: true, fichiers, consentement: a.consentement});
            await galerie(parent, personne, references);
            const resume = Object.groupBy(bilan.resultats, code => t[code] ?? t.erreur);
            const message = parent.querySelector('[role="status"]');
            message.textContent = Object.entries(resume).map(([libelle, liste]) => liste.length + " · " + libelle).join(" / ");
          }, etat));
        }
      }, etat)]), entree, confirmation, etat);
    if (EditionV3?.web && !lectureSeule) zone.append(element("p", t.mediaWeb));
    entree.onchange = () => {
      const fichier = entree.files[0];
      const choix = reference;
      entree.value = "";
      if (!fichier) return;
      if (fichier.size > 20_000_000) {
        etat.textContent = t.taille;
        return;
      }
      const lire = new FileReader();
      lire.onerror = () => { etat.textContent = t.erreur; };
      lire.onload = async () => {
        try {
          await appel(choix ? "lier_media" : "ajouter", {personne, nom: fichier.name,
            contenu: lire.result.split(",")[1], ...(choix ? {reference: choix} : {})});
          await galerie(parent, personne, references);
        } catch (erreur) {
          etat.textContent = t[erreur.message] ?? t.erreur;
        }
      };
      lire.readAsDataURL(fichier);
    };
    try {
      const resultat = await appel("galerie", {personne});
      const liste = element("ul");
      for (const [id, piece] of Object.entries(resultat.pieces)) {
        const info = piece.origines[0];
        const ligne = element("li");
        const titre = info.titre || info.fichier;
        const vignette = element("div");
        ligne.append(bouton(titre, async () => {
          const media = await appel("piece", {personne, id});
          if (media.mime === "application/pdf") {
            telecharger(media.contenu, piece.fichier, media.mime);
          } else {
            const image = document.createElement("img");
            image.src = "data:" + media.mime + ";base64," + media.contenu;
            image.alt = titre;
            vignette.replaceChildren(image, element("p", info.fichier));
          }
        }, etat));
        if (id === resultat.portrait) ligne.append(element("span", " · " + t.actuel));
        else if (!lectureSeule && /\.(jpg|png)$/.test(piece.fichier)) ligne.append(bouton(t.portrait, async () => {
          await appel("portrait", {personne, id});
          await galerie(parent, personne, references);
        }, etat));
        ligne.append(vignette);
        liste.append(ligne);
      }
      zone.append(liste);
      if (references?.length) InterfaceMedias.afficher(references, zone, (ligne, ref, textes) => {
        const id = resultat.references?.[ref.cle];
        if (id) ligne.append(element("span", textes.associe));
        if (!lectureSeule) ligne.append(bouton(textes.lier, async () => {
          reference = ref.cle;
          entree.click();
        }, etat));
      });
    } catch (erreur) {
      etat.textContent = t[erreur.message] ?? t.erreur;
    }
  }

  async function enqueter(parent, personne, actualiser) {
    if (!EditionV3?.prive) return;
    const t = TextesV3[LANG].edition;
    const etat = element("p");
    etat.role = "status";
    const formulaire = element("div");
    parent.replaceChildren(etat, formulaire);
    try {
      const donnees = await appel("recherche", {personne});
      function editeur(initial = {}) {
        const type = document.createElement("select");
        type.setAttribute("aria-label", t.typeObjet);
        for (const k of ["noteSimple", "enquete", "relation"]) type.add(new Option(t[k], k === "noteSimple" ? "note" : k));
        type.value = initial.type ?? "note";
        type.disabled = Boolean(initial.id);
        const titre = document.createElement("input");
        titre.setAttribute("aria-label", t.titreObjet);
        titre.value = initial.titre ?? "";
        const texte = document.createElement("textarea");
        texte.setAttribute("aria-label", t.note);
        texte.value = initial.texte ?? "";
        const mot = document.createElement("input");
        mot.type = "search";
        mot.setAttribute("aria-label", t.rechercherPersonne);
        const selection = document.createElement("select");
        selection.multiple = true;
        selection.size = 6;
        selection.setAttribute("aria-label", t.personnes);
        const cibles = new Set(initial.sujets ?? [personne]);
        const filtres = v => v.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
        const options = donnees.personnes.map(p => {
          const libelle = [p.nom, p.naissance, p.lieu, p.sosas.length ? "Sosa " + p.sosas.join(", ") : ""].filter(Boolean).join(" · ");
          return new Option(libelle, p.id, false, cibles.has(p.id));
        });
        function filtrer() {
          const recherche = filtres(mot.value.trim());
          selection.replaceChildren(...options.filter(o => cibles.has(o.value) || filtres(o.textContent).includes(recherche)));
        }
        mot.oninput = filtrer;
        selection.onchange = () => {
          for (const o of selection.options) {
            if (o.selected) cibles.add(o.value);
            else cibles.delete(o.value);
          }
          cibles.add(personne);
          for (const o of selection.options) o.selected = cibles.has(o.value);
        };
        filtrer();
        const preview = element("div");
        const champ = (libelle, controle) => {
          const l = element("label", libelle);
          l.append(controle);
          return l;
        };
        // La personne de la fiche est déjà associée : la liste ne s'ouvre que si on la demande.
        const associees = element("details");
        associees.append(element("summary", t.personnes), champ(t.rechercherPersonne, mot), selection);
        associees.open = type.value === "relation";
        type.onchange = () => { associees.open = type.value === "relation"; };
        formulaire.className = "v3-formulaire";
        formulaire.replaceChildren(champ(t.typeObjet, type), champ(t.titreObjet, titre), champ(t.note, texte), associees, bouton(t.previsualiser, async () => {
          const proposition = {id: initial.id, revision: initial.revision, personne, type: type.value,
                               titre: titre.value, texte: texte.value, sujets: [...cibles]};
          preview.replaceChildren(element("p", [proposition.titre,
            ...options.filter(o => cibles.has(o.value)).map(o => o.textContent)].join(" · ")),
            bouton(t.enregistrer, async () => {
              await appel("sauver_recherche", proposition);
              actualiser(await appel("lecture"));
              await enqueter(parent, personne, actualiser);
            }, etat));
        }, etat), preview);
        titre.focus();
      }

      const commandes = element("div");
      commandes.className = "v3-commandes";
      commandes.append(bouton(t.nouvelObjet, async () => editeur(), etat));
      for (const objet of donnees.objets) commandes.append(bouton(objet.titre, async () => editeur(objet), etat));
      const choisirNote = document.createElement("input");
      choisirNote.type = "file";
      choisirNote.accept = ".md,text/markdown";
      choisirNote.hidden = true;
      choisirNote.onchange = () => {
        const fichier = choisirNote.files[0];
        choisirNote.value = "";
        if (!fichier) return;
        if (fichier.size > 300_000) { etat.textContent = t.taille; return; }
        const lecteur = new FileReader();
        lecteur.onerror = () => { etat.textContent = t.erreur; };
        lecteur.onload = async () => {
          try {
            const note = await appel("apercu_note_externe", {personne, contenu: lecteur.result.split(",")[1]});
            const avant = note.avant ? element("p", t.ancienneRevision + " · " + note.avant.revision) : null;
            formulaire.replaceChildren(element("h4", note.titre));
            if (avant) formulaire.append(avant, element("pre", note.avant.texte));
            formulaire.append(element("p", t.nouvelleRevision + " · " + note.revision), element("pre", note.texte));
            if (note.conflit) etat.textContent = t.conflit_revision;
            else formulaire.append(bouton(t.enregistrer, async () => {
              await appel("confirmer_note_externe", {personne, jeton: note.jeton});
              actualiser(await appel("lecture"));
              await enqueter(parent, personne, actualiser);
            }, etat));
          } catch (erreur) {
            etat.textContent = t[erreur.message] ?? t.erreur;
          }
        };
        lecteur.readAsDataURL(fichier);
      };
      commandes.append(bouton(t.noteExterne, async () => choisirNote.click(), etat), choisirNote);
      parent.prepend(commandes);
    } catch (erreur) {
      etat.textContent = t[erreur.message] ?? t.erreur;
    }
  }

  function modifier(parent, id, actualiser) {
    const t = TextesV3[LANG].edition;
    const etat = element("p");
    etat.role = "status";
    parent.append(bouton(t.modifier, async ouvrir => {
      const n = await appel("note", {id});
      const zone = document.createElement("textarea");
      zone.setAttribute("aria-label", t.note);
      zone.value = n.texte;
      const priorite = document.createElement("input");
      priorite.type = "checkbox";
      priorite.checked = n.priorite;
      const libelle = element("label", t.priorite);
      libelle.append(priorite);
      const certitude = document.createElement("select");
      certitude.setAttribute("aria-label", t.certitude);
      for (const v of ["rapportee", "hypothese", "non_evaluee"]) {
        certitude.add(new Option(TextesV3[LANG][v], v, false, v === n.certitude));
      }
      const editeur = element("div");
      editeur.append(zone, libelle, certitude,
        bouton(t.enregistrer, async () => {
          await appel("modifier", {...n, texte: zone.value, priorite: priorite.checked, certitude: certitude.value});
          await actualiser(await appel("lecture"));
          editeur.replaceChildren(element("p", t.enregistre));
        }, etat), etat);
      parent.append(editeur);
      ouvrir.hidden = true;
      zone.focus();
    }, etat), etat);
  }

  return {outils, galerie, modifier, enqueter, actif: () => actif && !EditionV3?.lectureSeule};
})();
