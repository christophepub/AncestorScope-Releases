/* Échange local de recette dans le navigateur, conservé en mémoire jusqu'à l'export. */
function ouvrirPortableV3(base, graine) {
  const schema = "ancestorscope.v3.portable-fictif";
  const max = 72 * 1024 ** 2;
  const enc = new TextEncoder();
  const dec = new TextDecoder("utf-8", {fatal: true});
  let donnees = null;
  let details = null;

  function octets(base64) {
    return Uint8Array.from(atob(base64), c => c.charCodeAt(0));
  }

  function b64(binaire) {
    let resultat = "";
    for (let i = 0; i < binaire.length; i += 8192) {
      resultat += String.fromCharCode(...binaire.subarray(i, i + 8192));
    }
    return btoa(resultat);
  }

  async function hash(binaire) {
    const digest = await crypto.subtle.digest("SHA-256", binaire);
    return Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, "0")).join("");
  }

  async function decoder(brut) {
    if (brut.length > max) throw Error("taille");
    const objet = JSON.parse(brut);
    if (objet.schema !== schema || objet.version !== 1) throw Error("echange_incompatible");
    const contenu = octets(objet.contenu);
    if (await hash(contenu) !== objet.sha256) throw Error("echange_altere");
    return JSON.parse(dec.decode(contenu));
  }

  const edition = /^(revision|priorite|certitude): [^\r\n]*\r?$/gm;

  function lireNote(brut, modele) {
    const contenu = dec.decode(brut);
    const note = /^(---\r?\n)([\s\S]*?)(^---\r?\n)([\s\S]*)/m.exec(contenu);
    if (!note || note.index !== 0) throw Error("echange_incompatible");
    const a = Object.fromEntries(Array.from(note[2].matchAll(edition), m => [m[1], m[0].split(": ")[1].trim()]));
    const revision = Number(a.revision);
    if (!Number.isSafeInteger(revision) || revision < 1 || !["true", "false"].includes(a.priorite) ||
        !["rapportee", "hypothese", "non_evaluee"].includes(a.certitude)) throw Error("echange_incompatible");
    if (modele && note[2].replace(edition, "") !== modele[2].replace(edition, "")) throw Error("echange_incompatible");
    return {note, texte: note[4], revision, priorite: a.priorite === "true", certitude: a.certitude};
  }

  async function charger(brut) {
    const courant = await decoder(brut);
    const initial = await decoder(graine);
    if (courant.manifeste !== initial.manifeste || Object.keys(courant.notes).length !== Object.keys(initial.notes).length) {
      throw Error("echange_incompatible");
    }
    const brouillons = new Map();
    for (const [id, origine] of Object.entries(initial.notes)) {
      const note = base.carnet.objets.find(x => x.id === id && x.type === "note");
      const reçu = courant.notes[id];
      if (!note && reçu !== origine) throw Error("echange_incompatible");
      if (note) {
        const valeur = octets(reçu);
        const d = lireNote(valeur, lireNote(octets(origine)).note);
        brouillons.set(id, {...d, empreinte: await hash(valeur), id});
      }
    }
    if (courant.registre || courant.pieces) {
      const r = courant.registre;
      if (r?.version !== 1 || !r.pieces || !r.portraits || !courant.pieces ||
          Object.keys(r.pieces).length !== Object.keys(courant.pieces).length) throw Error("echange_altere");
      for (const [id, p] of Object.entries(r.pieces)) {
        const media = octets(courant.pieces[p.fichier]);
        if (await hash(media) !== id || p.octets !== media.length ||
            p.fichier !== id + formatMedia(media) ||
            !p.origines.every(o => personnes.has(o.personne) && Object.keys(o).length === 6 &&
                                ["fichier", "titre", "objet", "portee"].every(k => typeof o[k] === "string") &&
                                typeof o.portrait_declare === "boolean")) throw Error("echange_altere");
      }
      for (const [id, cle] of Object.entries(r.portraits)) {
        if (!r.pieces[cle]?.origines.some(o => o.personne === id) ||
            !/\.(jpg|png)$/.test(r.pieces[cle].fichier)) throw Error("echange_altere");
      }
    }
    donnees = courant;
    details = brouillons;
  }

  function lecture() {
    const paquet = structuredClone(base);
    for (const o of paquet.carnet.objets) {
      const note = details.get(o.id);
      if (note) Object.assign(o, {texte: note.texte, priorite: note.priorite, certitude: note.certitude});
    }
    return paquet;
  }

  async function modifier(v) {
    const note = details.get(v.id);
    if (!note || note.revision !== v.revision || note.empreinte !== v.empreinte) throw Error("conflit_revision");
    const champs = {revision: v.revision + 1, priorite: v.priorite, certitude: v.certitude};
    if (typeof v.priorite !== "boolean" || !["rapportee", "hypothese", "non_evaluee"].includes(v.certitude) ||
        typeof v.texte !== "string" || enc.encode(v.texte).length > 256_000) throw Error("erreur");
    const [_, ouverture, entete, fermeture] = note.note;
    const contenu = enc.encode(ouverture + entete.replace(edition, (val, k) =>
      k + ": " + champs[k] + (val.endsWith("\r") ? "\r" : "")) + fermeture + v.texte);
    const empreinte = await hash(contenu);
    if (details.get(v.id) !== note) throw Error("conflit_revision");
    donnees.notes[v.id] = b64(contenu);
    details.set(v.id, {...lireNote(contenu), id: v.id, empreinte});
    return {};
  }

  const personnes = new Set(base.carnet.personnes.map(p => p.id));

  function formatMedia(o) {
    if (o.length > 20_000_000) throw Error("taille");
    const formats = [[[255,216,255], ".jpg"], [[137,80,78,71,13,10,26,10], ".png"],
                     [[37,80,68,70,45], ".pdf"]];
    const format = formats.find(([signature]) => signature.every((n, i) => o[i] === n));
    if (!format) throw Error("format_non_pris_en_charge");
    return format[1];
  }

  async function media(action, v) {
    if (!personnes.has(v.personne)) throw Error("erreur");
    const carnet = donnees;
    const registre = carnet.registre ??= {version: 1, pieces: {}, portraits: {}};
    const binaires = carnet.pieces ??= {};
    const poses = Object.fromEntries(Object.entries(registre.pieces).filter(([, m]) =>
      m.origines.some(o => o.personne === v.personne)));
    if (action === "galerie") {
      return {portrait: registre.portraits[v.personne], pieces: Object.fromEntries(Object.entries(poses).map(
        ([k, m]) => [k, {...m, origines: m.origines.filter(o => o.personne === v.personne)}]))};
    }
    if (action === "ajouter") {
      if (typeof v.nom !== "string" || !v.nom || v.nom.length > 255 || /[\/\\]/.test(v.nom)) throw Error("erreur");
      const o = octets(v.contenu);
      const extension = formatMedia(o);
      const cle = await hash(o);
      if (donnees !== carnet) throw Error("conflit_revision");
      const total = Object.values(binaires).reduce((n, x) => n + x.length, 0);
      if (!Object.hasOwn(registre.pieces, cle) && total + v.contenu.length > 34_000_000) throw Error("taille");
      const piece = registre.pieces[cle] ??= {fichier: cle + extension, octets: o.length, origines: []};
      if (!piece.origines.some(r => r.personne === v.personne && r.fichier === v.nom)) {
        piece.origines.push({personne: v.personne, fichier: v.nom, titre: v.nom,
                             objet: "", portee: "fichier_local", portrait_declare: false});
      }
      binaires[piece.fichier] = v.contenu;
      return {id: cle};
    }
    const m = poses[v.id];
    if (!m) throw Error("erreur");
    if (action === "portrait") {
      if (!/\.(jpg|png)$/.test(m.fichier)) throw Error("erreur");
      registre.portraits[v.personne] = v.id;
      return {};
    }
    if (action === "piece") {
      const mime = {jpg: "image/jpeg", png: "image/png", pdf: "application/pdf"}[m.fichier.split(".").pop()];
      return {mime, contenu: binaires[m.fichier]};
    }
    throw Error("erreur");
  }

  async function appel(action, v = {}) {
    if (action === "importer" || action === "creer") {
      await charger(action === "importer" ? v.brut : graine);
      return lecture();
    }
    if (!donnees) throw Error("erreur");
    if (action === "lecture") return lecture();
    if (action === "note") {
      const {note, ...fiche} = details.get(v.id);
      return fiche;
    }
    if (action === "modifier") return modifier(v);
    if (action === "export") {
      const contenu = enc.encode(JSON.stringify(donnees));
      const paquet = JSON.stringify({schema, version: 1, contenu: b64(contenu), sha256: await hash(contenu)});
      if (paquet.length > max) throw Error("taille");
      return {contenu: b64(enc.encode(paquet))};
    }
    return media(action, v);
  }

  return appel;
}
