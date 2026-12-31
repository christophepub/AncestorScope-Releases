"use strict";

const CarnetV3 = (() => {
  const categories = ["preuve", "enquete", "correspondance", "audit", "journal", "methode"];
  const etats = ["ouverte", "en_attente", "terminee"];
  const certitudes = ["rapportee", "hypothese", "non_evaluee"];
  const roles = {
    dossier: {personnes: "personne", citations: "citation", hypotheses: "hypothese", constats: "constat", documents: "document"},
    source: {},
    document: {source: "source"},
    piece: {document: "document"},
    citation: {source: "source", document: "document", piece: "piece"},
    observation: {sujet: "personne", citations: "citation"},
    hypothese: {sujet: "personne", appuis: ["citation", "observation"], objections: ["citation", "observation"]},
    constat: {sujet: "personne", appuis: ["citation", "observation"], objections: ["citation", "observation"]},
    journal: {dossier: "dossier", traces: "citation"},
    note: {dossier: "dossier", sujet: "personne"},
  };

  function jeuFictif() {
    const personnes = [
      {id: "p-iris", nom: "Iris Exemple", faits: [
        {titre: "Naissance déclarée", date: "1840", lieu: "Commune fictive A"},
      ], proches: [{role: "Père déclaré", personne: "p-alban"}, {role: "Mère déclarée", personne: "p-celia"}]},
      {id: "p-alban", nom: "Alban Exemple", faits: [
        {titre: "Naissance déclarée", date: "vers 1808", lieu: "Commune fictive B"},
        {titre: "Décès déclaré", date: "1871", lieu: "Commune fictive B"},
      ], proches: [{role: "Père déclaré", personne: "p-remi"}, {role: "Mère", personne: null}]},
      {id: "p-celia", nom: "Célia Exemple", faits: [
        {titre: "Naissance déclarée", date: "1813", lieu: "Commune fictive C"},
      ], proches: [{role: "Père déclaré", personne: "p-remi"}, {role: "Mère", personne: null}]},
      {id: "p-remi", nom: "Rémi Exemple", faits: [], proches: []},
      {id: "p-luc", nom: "Luc Démonstration", faits: [], proches: [{role: "Père déclaré", personne: "p-alban"}]},
    ];
    const centres = [
      {id: "c-iris", personne: "p-iris", positions: {1: "p-iris", 2: "p-alban", 3: "p-celia", 4: "p-remi", 6: "p-remi"}},
      {id: "c-luc", personne: "p-luc", positions: {1: "p-luc", 2: "p-alban", 4: "p-remi"}},
    ];
    const objets = [
      {id: "d-lecture", type: "dossier", titre: "Identifier la naissance d’Alban",
        texte: "Comparer les lectures du registre avant de conclure.", refs: {
          personnes: ["p-alban"], citations: ["q-bapteme", "q-collat"], hypotheses: ["h-naissance"],
        }},
      {id: "d-branche", type: "dossier", titre: "Documenter une branche collatérale",
        texte: "Le registre est aussi référencé dans le dossier de naissance.", refs: {
          personnes: ["p-alban", "p-celia"], citations: ["q-collat"],
        }},
      {id: "s-registre", type: "source", titre: "Registre fictif des baptêmes",
        texte: "Dépôt de démonstration, cote DÉMO-01. Pièce indisponible dans cet aperçu.", refs: {}},
      {id: "q-bapteme", type: "citation", titre: "Lecture d’un baptême",
        repere: "DÉMO-01 · vue 12", portee: "Le jour de naissance n’est pas indiqué.",
        texte: "Lecture de démonstration : un baptême est mentionné.", refs: {source: ["s-registre"]}},
      {id: "q-collat", type: "citation", titre: "Mention collatérale",
        repere: "DÉMO-01 · vue 18", portee: "Concerne un autre enfant.",
        texte: "Passage de démonstration cité dans deux dossiers.", refs: {source: ["s-registre"]}},
      {id: "h-naissance", type: "hypothese", titre: "Naissance antérieure au baptême",
        texte: "Hypothèse ouverte. La filiation déclarée de la fiche reste celle du disque.",
        refs: {appuis: ["q-bapteme"], objections: ["q-collat"]}},
      {id: "j-acces", type: "journal", titre: "Accès au registre interrompu", date: "2026-01-17",
        resultat: "acces_bloque", texte: "Aucune vue consultée pendant cette tentative.",
        refs: {dossier: ["d-lecture"]}},
      {id: "j-negatif", type: "journal", titre: "Recherche sans résultat", date: "2026-01-18",
        resultat: "negatif_circonscrit", perimetre: "Registre fictif, vues 19 à 22",
        texte: "Aucune mention trouvée dans ces quatre vues.", refs: {dossier: ["d-lecture"], traces: ["q-bapteme"]}},
      {id: "j-lecture", type: "journal", titre: "Lecture consignée", date: "2026-01-19",
        resultat: "lecture", texte: "L’extrait consulté est relié à sa citation.",
        refs: {dossier: ["d-lecture"], traces: ["q-collat"]}},
    ];
    for (let i = 0; i < 360; i++) {
      const n = i + 1;
      objets.push({
        id: `n-${n}`, type: "note", titre: `Note de démonstration ${String(n).padStart(3, "0")}`,
        texte: "Note fictive. Sa catégorie, sa priorité et son état de recherche sont indépendants.",
        categorie: i % 12 === 11 ? null : categories[i % categories.length],
        etat: etats[Math.floor(i / 2) % etats.length],
        priorite: i % 5 === 0,
        certitude: certitudes[Math.floor(i / 4) % certitudes.length],
        extensions: i === 0 ? {repere_externe: "0007", etiquettes: ["essai"]} : {},
        refs: i % 12 === 11 ? {} : {
          dossier: [i % 4 === 1 ? "d-branche" : "d-lecture"],
          sujet: [i % 4 === 1 ? "p-celia" : "p-alban"],
        },
      });
    }
    return {schema: "ancestorscope.v3.lecture", version: 1, provenance: "jeu-fictif-v1", personnes, centres, objets};
  }

  class ErreurLecture extends TypeError {}

  function exiger(test, message) {
    if (!test) throw new ErreurLecture(message);
  }

  function table(elements, nom) {
    const valeurs = new Map();
    exiger(Array.isArray(elements) && elements.length <= 5_000, "Collection absente ou trop volumineuse");
    for (const element of elements) {
      exiger(element && typeof element.id === "string" && element.id && !valeurs.has(element.id), `Identifiant ${nom} invalide ou répété`);
      valeurs.set(element.id, element);
    }
    return valeurs;
  }

  function normaliser(texte) {
    return texte.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("fr");
  }

  function indexer(carnet, prive = false, lectureSansCentre = false) {
    exiger(carnet?.schema === "ancestorscope.v3.lecture" && carnet.version === 1 &&
      (prive ? carnet.provenance === "carnet-local-v3" : ["jeu-fictif-v1", "copie-fictive-v3"].includes(carnet.provenance)), "Format de carnet inconnu");
    exiger(carnet.normalisation === undefined || carnet.normalisation?.version === 1,
      "Version de normalisation inconnue");
    exiger(carnet.reserves === undefined || (Array.isArray(carnet.reserves) && carnet.reserves.length <= 20_000 &&
      carnet.reserves.every(r => typeof r?.id === "string" && typeof r.code === "string")),
      "Réserves de lecture invalides");
    const personnes = table(carnet.personnes, "personne");
    const centres = table(carnet.centres, "centre");
    const objets = table(carnet.objets, "objet");
    const tous = [...personnes.keys(), ...centres.keys(), ...objets.keys()];
    exiger(new Set(tous).size === tous.length, "Identifiant commun à plusieurs types");
    const retour = new Map();
    exiger(centres.size > 0 || (prive && lectureSansCentre && carnet.reserves?.some(r =>
      ["centre_sans_positions", "racine_non_resolue"].includes(r.code))), "Aucun centre disponible");
    for (const centre of centres.values()) {
      exiger(centre.positions && centre.positions[1] === centre.personne &&
        Object.entries(centre.positions).every(([sosa, id]) =>
          /^[1-9]\d*$/.test(sosa) && Number.isSafeInteger(Number(sosa)) && personnes.has(id)), "Position Sosa invalide");
    }
    for (const personne of personnes.values()) {
      exiger(typeof personne.nom === "string" && Array.isArray(personne.faits) &&
        personne.faits.every(f => f && ["titre", "date", "lieu"].every(k => typeof f[k] === "string")) &&
        Array.isArray(personne.proches) && personne.proches.every(p =>
          p && typeof p.role === "string" && (p.personne === null || personnes.has(p.personne))), "Fiche de personne invalide");
    }
    const notes = [];
    for (const objet of objets.values()) {
      exiger(Object.hasOwn(roles, objet.type), "Type documentaire inconnu");
      exiger(typeof objet.titre === "string" && typeof objet.texte === "string" &&
        objet.refs && typeof objet.refs === "object" && !Array.isArray(objet.refs), "Fiche documentaire invalide");
      for (const [role, ids] of Object.entries(objet.refs)) {
        const attendu = roles[objet.type][role];
        exiger(Object.hasOwn(roles[objet.type], role) && Array.isArray(ids) &&
          new Set(ids).size === ids.length, "Rôle invalide");
        for (const id of ids) {
          const genres = Array.isArray(attendu) ? attendu : [attendu];
          const valide = attendu === "personne" ? personnes.has(id) : genres.includes(objets.get(id)?.type);
          exiger(valide, "Référence inconnue ou de type inattendu");
          if (!retour.has(id)) retour.set(id, []);
          retour.get(id).push({id: objet.id, role});
        }
      }
      if (objet.type === "document" || objet.type === "piece") {
        const cle = objet.type === "document" ? "source" : "document";
        exiger(objet.refs[cle]?.length === 1, "Document ou pièce sans rattachement");
      }
      if (objet.type === "citation") {
        exiger((objet.refs.source?.length ?? 0) + (objet.refs.document?.length ?? 0) === 1 &&
          typeof objet.repere === "string" && objet.repere && typeof objet.portee === "string" &&
          (objet.portee || (prive && carnet.reserves?.some(r => r.id === objet.id && r.code === "citation_sans_portee"))),
          "Citation sans source ou repère");
        exiger(!objet.refs.piece || (objet.refs.piece.length === 1 &&
          objets.get(objet.refs.piece[0]).refs?.document?.[0] === objet.refs.document?.[0]), "Pièce hors document");
      }
      if (objet.type === "journal") {
        exiger(objet.refs.dossier?.length === 1 &&
          (["lecture", "acces_bloque", "negatif_circonscrit"].includes(objet.resultat) ||
          (prive && objet.resultat === "" && carnet.reserves?.some(r => r.id === objet.id &&
            r.code === "journal_sans_resultat"))), "Entrée de journal invalide");
        exiger(objet.resultat !== "negatif_circonscrit" || objet.perimetre, "Négatif sans périmètre lu");
        exiger(objet.resultat !== "acces_bloque" || !objet.perimetre, "Un blocage ne correspond pas à un périmètre lu");
      }
      if (objet.type === "note") {
        exiger((objet.categorie === null || (typeof objet.categorie === "string" &&
          objet.categorie.trim() && objet.categorie.length <= 90)) &&
          (etats.includes(objet.etat) || objet.etat === "non_renseigne") &&
          typeof objet.priorite === "boolean" && certitudes.includes(objet.certitude), "Filtres de note invalides");
        notes.push({objet, texte: normaliser(objet.titre + " " + objet.texte)});
      }
    }
    return {personnes, centres, objets, retour, notes};
  }

  function positions(centre, id) {
    return Object.entries(centre.positions).filter(([, personne]) => personne === id).map(([sosa]) => Number(sosa));
  }

  function filtrer(index, filtres = {}) {
    const recherche = normaliser(filtres.recherche ?? "").trim();
    return index.notes.filter(({objet: n, texte}) =>
      (!recherche || texte.includes(recherche)) &&
      (!filtres.categorie || (n.categorie ?? "non_classee") === filtres.categorie) &&
      (!filtres.etat || n.etat === filtres.etat) &&
      (!filtres.priorite || n.priorite) &&
      (!filtres.certitude || n.certitude === filtres.certitude) &&
      (!filtres.sujet || n.refs.sujet?.includes(filtres.sujet))
    ).map(({objet}) => objet);
  }

  return {jeuFictif, indexer, positions, filtrer, ErreurLecture};
})();

if (typeof module !== "undefined") module.exports = CarnetV3;
