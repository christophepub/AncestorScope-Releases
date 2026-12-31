export function interfaceMedias(base, langue) {
  const limite = 20_000_000;
  const sha = /^[a-f0-9]{64}$/;
  const formats = {"image/png":"png", "image/jpeg":"jpg", "application/pdf":"pdf"};
  const libelles = {
    fr: ["Médias", "Fermer", "Aperçu distant", "Copier les médias sélectionnés", "Choisir ou rouvrir un dossier", "Confirmer la copie",
      "Les adresses sélectionnées seront contactées directement, sans compte. La taille est inconnue avant la demande.", "Copiés : ", "Échecs : ",
      "La source refuse l’accès.", "Aperçu ou copie impossible. Ouvrez la source ou utilisez son export officiel, puis importez les fichiers locaux dans le carnet.",
      "Pièces du dossier connecté", "Portrait", "Ouvrir la pièce locale", "Télécharger le PDF local", "Pièce ou registre local indisponible ou non conforme.",
      "Le téléchargement distant nécessite un navigateur compatible et la version en ligne.", "Maximum 25 fichiers par lot.", "Aucun média disponible.", "Reprendre"],
    en: ["Media", "Close", "Remote preview", "Copy selected media", "Choose or reopen a folder", "Confirm copy",
      "Selected addresses will be contacted directly, without signing in. Sizes are unknown until requested.", "Copied: ", "Failed: ",
      "The source denied access.", "Could not preview or copy. Open the source or use its official export, then import the local files into the notebook.",
      "Files in the connected folder", "Portrait", "Open local file", "Download local PDF", "Local file or index is unavailable or invalid.",
      "Remote downloads require a compatible browser and the online edition.", "Up to 25 files per batch.", "No media available.", "Resume"],
    de: ["Medien", "Schließen", "Externe Vorschau", "Ausgewählte Medien kopieren", "Ordner wählen oder wieder öffnen", "Kopie bestätigen",
      "Die gewählten Adressen werden direkt und ohne Anmeldung kontaktiert. Die Dateigrößen sind vorher unbekannt.", "Kopiert: ", "Fehler: ",
      "Die Quelle verweigert den Zugriff.", "Vorschau oder Kopie fehlgeschlagen. Öffnen Sie die Quelle oder verwenden Sie ihren offiziellen Export und importieren Sie die lokalen Dateien ins Notizbuch.",
      "Dateien im verbundenen Ordner", "Porträt", "Lokale Datei öffnen", "Lokales PDF herunterladen", "Lokale Datei oder Index fehlt oder ist ungültig.",
      "Externe Downloads erfordern einen kompatiblen Browser und die Online-Version.", "Höchstens 25 Dateien pro Stapel.", "Keine Medien verfügbar.", "Fortsetzen"],
    es: ["Medios", "Cerrar", "Vista previa remota", "Copiar los medios seleccionados", "Elegir o reabrir una carpeta", "Confirmar copia",
      "Las direcciones seleccionadas se consultarán directamente y sin cuenta. El tamaño se desconoce hasta realizar la solicitud.", "Copiados: ", "Errores: ",
      "La fuente denegó el acceso.", "No se pudo previsualizar o copiar. Abre la fuente o usa su exportación oficial e importa los archivos locales en el cuaderno.",
      "Archivos de la carpeta conectada", "Retrato", "Abrir archivo local", "Descargar PDF local", "Archivo o índice local no disponible o no válido.",
      "Las descargas remotas requieren un navegador compatible y la versión en línea.", "Máximo de 25 archivos por lote.", "No hay medios disponibles.", "Reanudar"],
    pt: ["Multimédia", "Fechar", "Pré-visualização remota", "Copiar os ficheiros selecionados", "Escolher ou reabrir uma pasta", "Confirmar cópia",
      "Os endereços selecionados serão contactados diretamente, sem conta. O tamanho é desconhecido até ao pedido.", "Copiados: ", "Falhas: ",
      "A origem recusou o acesso.", "Não foi possível pré-visualizar ou copiar. Abra a origem ou use a exportação oficial e importe os ficheiros locais para o caderno.",
      "Ficheiros da pasta ligada", "Retrato", "Abrir ficheiro local", "Descarregar PDF local", "Ficheiro ou índice local indisponível ou inválido.",
      "As transferências remotas exigem um navegador compatível e a versão em linha.", "Máximo de 25 ficheiros por lote.", "Sem multimédia disponível.", "Retomar"]
  };
  const details = {
  "fr": [
    "La source a renvoyé une page Web, parfois une page de connexion.",
    "La source a renvoyé un fichier vide.",
    "La source peut s’afficher dans son propre onglet tout en bloquant la copie directe.",
    "La copie dans le dossier choisi a été refusée.",
    "Original",
    "Recadrage"
  ],
  "en": [
    "The source returned a web page, which may be a sign-in page.",
    "The source returned an empty file.",
    "The source may open in its own tab while blocking direct copying.",
    "Saving to the selected folder was denied.",
    "Original",
    "Crop"
  ],
  "de": [
    "Die Quelle hat eine Webseite geliefert, eventuell eine Anmeldeseite.",
    "Die Quelle hat eine leere Datei geliefert.",
    "Die Quelle kann im eigenen Tab sichtbar sein und direktes Kopieren blockieren.",
    "Das Speichern im gewählten Ordner wurde verweigert.",
    "Original",
    "Ausschnitt"
  ],
  "es": [
    "La fuente devolvió una página web, posiblemente de inicio de sesión.",
    "La fuente devolvió un archivo vacío.",
    "La fuente puede abrirse en su pestaña y bloquear la copia directa.",
    "Se denegó la copia en la carpeta elegida.",
    "Original",
    "Recorte"
  ],
  "pt": [
    "A origem devolveu uma página Web, possivelmente de início de sessão.",
    "A origem devolveu um ficheiro vazio.",
    "A origem pode abrir no seu próprio separador e bloquear a cópia direta.",
    "A cópia para a pasta escolhida foi recusada.",
    "Original",
    "Recorte"
  ]
};
  const dialogue = document.createElement("dialog");
  dialogue.id = "medias-web";
  dialogue.setAttribute("aria-labelledby", "medias-web-titre");
  document.body.append(dialogue);
  let session = null, apercu;
  const enLigne = location.protocol === "https:" ||
    (location.protocol === "http:" && location.hostname === "127.0.0.1");
  const texte = (type, valeur) => {
    const e = document.createElement(type);
    e.textContent = valeur;
    return e;
  };
  function bouton(libelle, action) {
    const e = texte("button", libelle);
    e.type = "button";
    e.onclick = async () => {
      e.disabled = true;
      try { await action(); } finally { e.disabled = false; }
    };
    return e;
  }

  function fermer() {
    session?.abort();
    session = null;
    if (apercu) URL.revokeObjectURL(apercu);
    apercu = null;
    if (dialogue.open) dialogue.close();
    dialogue.replaceChildren();
  }
  dialogue.addEventListener("cancel", e => { e.preventDefault(); fermer(); });

  async function empreinte(contenu) {
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", contenu));
    return Array.from(digest, b => b.toString(16).padStart(2,"0")).join("");
  }
  async function gonfler(octets, max, garder) {
    const flux = new Blob([octets]).stream().pipeThrough(new DecompressionStream("deflate")).getReader();
    const blocs = [];
    let total = 0;
    while (true) {
      const {value, done} = await flux.read();
      if (done) break;
      total += value.byteLength;
      if (total > max) { await flux.cancel(); throw new Error("format"); }
      if (garder) blocs.push(value);
    }
    return garder ? new Uint8Array(await new Blob(blocs).arrayBuffer()) : total;
  }
  function bornes(w, h) {
    if (!w || !h) throw new Error("format");
    if (w > 16000 || h > 16000 || w*h > 40_000_000) throw new Error("taille");
  }
  // createImageBitmap tolère des images incomplètes : la structure entière est contrôlée avant le décodage.
  async function png(b, v) {
    const table = Uint32Array.from({length:256}, (_, n) => {
      for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1;
      return n >>> 0;
    });
    const idat = [];
    let i = 8, w = 0, h = 0, bits = 0, entrelace = 0, fini = false;
    while (!fini) {
      if (i + 12 > b.length) throw new Error("format");
      const n = v.getUint32(i), type = String.fromCharCode(...b.subarray(i+4, i+8));
      if (i+12+n > b.length) throw new Error("format");
      let crc = ~0;
      for (let j = i+4; j < i+8+n; j++) crc = table[(crc ^ b[j]) & 255] ^ crc >>> 8;
      if (~crc >>> 0 !== v.getUint32(i+8+n) || (i === 8) !== (type === "IHDR")) throw new Error("format");
      if (type === "IHDR") {
        w = v.getUint32(i+8);
        h = v.getUint32(i+12);
        bornes(w, h);
        bits = b[i+16] * ({0:1, 2:3, 3:1, 4:2, 6:4}[b[i+17]] ?? 0);
        entrelace = b[i+20];
        if (n !== 13 || !bits || entrelace > 1) throw new Error("format");
      }
      if (type === "IDAT") idat.push(b.subarray(i+8, i+8+n));
      fini = type === "IEND";
      if (fini && n !== 0) throw new Error("format");
      i += 12 + n;
    }
    if (i !== b.length) throw new Error("format");
    const passes = entrelace ? [[0,0,8,8],[4,0,8,8],[0,4,4,8],[2,0,4,4],[0,2,2,4],[1,0,2,2],[0,1,1,2]] : [[0,0,1,1]];
    const attendu = passes.reduce((somme, [x,y,dx,dy]) => {
      const l = Math.ceil((w-x)/dx), lignes = Math.ceil((h-y)/dy);
      return l > 0 && lignes > 0 ? somme + lignes * (1 + Math.ceil(l*bits/8)) : somme;
    }, 0);
    if (!idat.length || await gonfler(new Blob(idat), attendu, false) !== attendu) throw new Error("format");
  }
  // shortcut: les données entropiques ne sont pas décodées ici ; un JPEG amputé puis refermé par FFD9
  // reste à la charge du décodeur du navigateur, qui le tolère parfois.
  function jpeg(b, v) {
    let i = 2, cadre = false, balayage = false;
    while (true) {
      if (b[i++] !== 255) throw new Error("format");
      while (b[i] === 255) i++;
      const marque = b[i++];
      if (marque === 0xd9) break;
      const taille = v.getUint16(i);
      if (taille < 2 || i+taille > b.length) throw new Error("format");
      if (marque >= 0xc0 && marque <= 0xcf && ![0xc4,0xc8,0xcc].includes(marque)) {
        if (taille < 8) throw new Error("format");
        bornes(v.getUint16(i+5), v.getUint16(i+3));
        cadre = true;
      }
      i += taille;
      if (marque === 0xda) {
        const depart = i;
        while (i < b.length && !(b[i] === 255 && b[i+1] !== 0 && !(b[i+1] >= 0xd0 && b[i+1] <= 0xd7))) i++;
        if (!cadre || i === depart) throw new Error("format");
        balayage = true;
      }
    }
    if (!balayage) throw new Error("format");
  }
  // Sous-ensemble PDF accepté : xref classique, flux xref et flux d'objets (sans filtre ou FlateDecode),
  // mises à jour /Prev, puis catalogue et au moins une page atteignables. Aucune réparation.
  async function pdf(b) {
    const s = new TextDecoder("latin1").decode(b);
    const exiger = ok => { if (!ok) throw new Error("format"); };
    const coller = (motif, i) => { motif.lastIndex = i; const m = motif.exec(s); exiger(m); return [m, motif.lastIndex]; };
    function valeur(texte, i, niveau = 0) {
      const jeton = /(?:[\0\t\n\f\r ]|%[^\r\n]*(?![^\r\n]))*(<<|>>|\[|\]|<[0-9A-Fa-f\s]*>|\(|\/[^\0\t\n\f\r ()<>\[\]{}\/%]*|[^\0\t\n\f\r ()<>\[\]{}\/%]+)/y;
      jeton.lastIndex = i;
      const t = jeton.exec(texte)?.[1];
      let fin = jeton.lastIndex;
      exiger(t && niveau < 32);
      if (t === "<<" || t === "[") {
        const elements = [], ferme = t === "[" ? "]" : ">>";
        while (true) {
          jeton.lastIndex = fin;
          if (jeton.exec(texte)?.[1] === ferme) { fin = jeton.lastIndex; break; }
          let e;
          [e, fin] = valeur(texte, fin, niveau+1);
          elements.push(e);
        }
        if (t === "[") return [elements, fin];
        const dict = Object.create(null);
        exiger(elements.length % 2 === 0);
        for (let k = 0; k < elements.length; k += 2) dict[elements[k]] = elements[k+1];
        return [dict, fin];
      }
      if (t === "(") {
        for (let ouvertes = 1; ouvertes; fin++) {
          exiger(fin < texte.length);
          if (texte[fin] === "\\") fin++;
          else if (texte[fin] === "(") ouvertes++;
          else if (texte[fin] === ")") ouvertes--;
        }
        return [null, fin];
      }
      if (t[0] === "/" || t[0] === "<" || ["true","false","null"].includes(t)) return [t, fin];
      if (/^\d+$/.test(t)) {
        const ref = /\s+\d+\s+R(?![^\s()<>\[\]{}\/%])/y;
        ref.lastIndex = fin;
        if (ref.test(texte)) return [{ref:Number(t)}, ref.lastIndex];
      }
      exiger(/^[+-]?(\d+\.?\d*|\.\d+)$/.test(t));
      return [Number(t), fin];
    }
    const table = new Map();
    let budgetFlux = 2 * limite;
    function indirect(position) {
      exiger(Number.isSafeInteger(position) && position > 0 && position < s.length);
      const [m, i] = coller(/\s*(\d+)\s+\d+\s+obj/y, position);
      const [v, fin] = valeur(s, i);
      const finObjet = /\s*(endobj|stream)(?=[\s%]|$)/y;
      const [suite] = coller(finObjet, fin);
      return {num:Number(m[1]), v, fin, aFlux:suite[1] === "stream"};
    }
    async function flux({v:dict, fin}) {
      const [, debut] = coller(/\s*stream\r?\n/y, fin);
      let n = dict?.["/Length"];
      if (n?.ref !== undefined) n = indirect(table.get(n.ref)?.position).v;
      exiger(Number.isSafeInteger(n) && n >= 0 && debut+n <= b.length);
      coller(/\s*endstream\s+endobj(?=[\s%]|$)/y, debut+n);
      let donnees = b.subarray(debut, debut+n);
      const filtre = [dict["/Filter"] ?? []].flat();
      exiger(filtre.length === 0 || filtre.length === 1 && filtre[0] === "/FlateDecode");
      if (filtre.length) donnees = await gonfler(donnees, Math.min(limite, budgetFlux), true);
      budgetFlux -= donnees.length;
      exiger(budgetFlux >= 0);
      const parametres = [dict["/DecodeParms"]].flat()[0];
      if (!(parametres?.["/Predictor"] > 1)) return donnees;
      const colonnes = parametres["/Columns"] ?? 1;
      exiger(parametres["/Predictor"] >= 10 && Number.isSafeInteger(colonnes) && colonnes > 0 &&
        donnees.length % (colonnes+1) === 0);
      const clair = new Uint8Array(donnees.length / (colonnes+1) * colonnes);
      for (let o = 0; o < clair.length; o++) {
        const ligne = Math.floor(o/colonnes), filtrage = donnees[ligne*(colonnes+1)];
        const a = o % colonnes ? clair[o-1] : 0, h = ligne ? clair[o-colonnes] : 0;
        const c = o % colonnes && ligne ? clair[o-colonnes-1] : 0, p = a+h-c;
        const paeth = Math.abs(p-a) <= Math.abs(p-h) && Math.abs(p-a) <= Math.abs(p-c) ? a
          : Math.abs(p-h) <= Math.abs(p-c) ? h : c;
        exiger(filtrage <= 4);
        clair[o] = donnees[o+ligne+1] + [0, a, h, (a+h) >> 1, paeth][filtrage];
      }
      return clair;
    }

    exiger(/^%PDF-(1\.[0-7]|2\.0)/.test(s));
    const queue = s.slice(-1024).match(/startxref\s+(\d+)\s+%%EOF\s*$/);
    exiger(queue);
    const attente = [Number(queue[1])], vues = new Set();
    let racine;
    // La section la plus récente est lue en premier : la première entrée d'un objet l'emporte.
    const noter = (num, entree) => { if (!table.has(num)) table.set(num, entree); exiger(table.size <= 200_000); };
    while (attente.length) {
      const position = attente.shift();
      if (vues.has(position)) continue;
      vues.add(position);
      exiger(vues.size <= 64 && Number.isSafeInteger(position) && position > 0 && position < s.length);
      let dict;
      if (s.startsWith("xref", position)) {
        let i = position+4, m;
        const section = /\s*(\d+)[ \t]+(\d+)/y;
        while (section.lastIndex = i, m = section.exec(s)) {
          i = section.lastIndex;
          const premier = Number(m[1]), total = Number(m[2]);
          exiger(total <= 200_000);
          for (let k = 0; k < total; k++) {
            const [e, suite] = coller(/\s*(\d{10}) \d{5} ([nf])/y, i);
            i = suite;
            if (e[2] === "n") noter(premier+k, {position:Number(e[1])});
          }
        }
        [, i] = coller(/\s*trailer/y, i);
        [dict] = valeur(s, i);
        if (dict["/XRefStm"] !== undefined) attente.unshift(dict["/XRefStm"]);
      } else {
        const objet = indirect(position);
        dict = objet.v;
        exiger(dict?.["/Type"] === "/XRef");
        const donnees = await flux(objet), largeurs = dict["/W"], index = dict["/Index"] ?? [0, dict["/Size"]];
        exiger(Array.isArray(largeurs) && largeurs.length === 3 &&
          largeurs.every(n => Number.isInteger(n) && n >= 0 && n <= 6) && Array.isArray(index) && index.length % 2 === 0);
        const pas = largeurs[0]+largeurs[1]+largeurs[2];
        let i = 0;
        const champ = n => { let x = 0; while (n--) x = x*256 + donnees[i++]; return x; };
        for (let k = 0; k < index.length; k += 2) {
          for (let j = 0; j < index[k+1]; j++) {
            exiger(pas > 0 && i+pas <= donnees.length);
            const type = largeurs[0] ? champ(largeurs[0]) : 1, x = champ(largeurs[1]), y = champ(largeurs[2]);
            if (type === 1) noter(index[k]+j, {position:x});
            if (type === 2) noter(index[k]+j, {conteneur:x, rang:y});
          }
        }
      }
      racine ??= dict["/Root"];
      if (dict["/Prev"] !== undefined) attente.push(dict["/Prev"]);
    }
    for (const [num, e] of table) {
      if (e.conteneur !== undefined) continue;
      exiger(e.position > 0 && e.position < s.length);
      const [m] = coller(/\s*(\d+)\s+\d+\s+obj/y, e.position);
      exiger(Number(m[1]) === num);
    }
    const conteneurs = new Map();
    async function resoudre(ref) {
      const e = table.get(ref?.ref);
      exiger(e);
      if (e.conteneur === undefined) return indirect(e.position).v;
      if (!conteneurs.has(e.conteneur)) {
        exiger(conteneurs.size < 64);
        const objet = indirect(table.get(e.conteneur)?.position);
        exiger(objet.v?.["/Type"] === "/ObjStm");
        const texte = new TextDecoder("latin1").decode(await flux(objet));
        const premier = objet.v["/First"];
        exiger(Number.isSafeInteger(premier));
        conteneurs.set(e.conteneur, {texte, premier, paires:texte.slice(0, premier).trim().split(/\s+/).map(Number)});
      }
      const {texte, premier, paires} = conteneurs.get(e.conteneur);
      exiger(paires[2*e.rang] === ref.ref);
      return valeur(texte, premier + paires[2*e.rang+1])[0];
    }
    const catalogue = await resoudre(racine);
    exiger(catalogue?.["/Type"] === "/Catalog");
    const pile = [catalogue["/Pages"]], visites = new Set(), fluxVerifies = new Set();
    let pages = 0;
    while (pile.length) {
      const ref = pile.pop();
      if (visites.has(ref?.ref)) continue;
      visites.add(ref?.ref);
      exiger(visites.size <= 1000);
      const noeud = await resoudre(ref);
      if (noeud?.["/Type"] === "/Page" && visites.size > 1) {
        pages++;
        const contenu = noeud["/Contents"];
        if (contenu === undefined) continue;
        const entree = table.get(contenu?.ref);
        const objet = entree?.position === undefined ? null : indirect(entree.position);
        const refs = Array.isArray(contenu) ? contenu
          : objet?.aFlux ? [contenu] : await resoudre(contenu);
        exiger(Array.isArray(refs) && refs.length <= 1000);
        for (const r of refs) {
          if (fluxVerifies.has(r?.ref)) continue;
          const fluxPage = indirect(table.get(r?.ref)?.position);
          exiger(fluxPage.aFlux);
          await flux(fluxPage);
          fluxVerifies.add(r.ref);
        }
        continue;
      }
      exiger(noeud?.["/Type"] === "/Pages" && Array.isArray(noeud["/Kids"]));
      exiger(noeud["/Kids"].length <= 1000 && pile.length + noeud["/Kids"].length <= 1000);
      pile.push(...noeud["/Kids"].slice().reverse());
    }
    exiger(pages > 0);
  }
  async function verifier(contenu, mime) {
    if (!formats[mime] || !contenu.byteLength || contenu.byteLength > limite) throw new Error("format");
    const b = new Uint8Array(contenu);
    const debuts = {"image/png":[137,80,78,71,13,10,26,10], "image/jpeg":[255,216,255],
                    "application/pdf":[37,80,68,70,45]};
    if (!debuts[mime].every((octet,i) => b[i] === octet)) throw new Error("format");
    const fichier = new Blob([contenu], {type:mime});
    try {
      if (mime === "application/pdf") await pdf(b);
      else {
        await (mime === "image/png" ? png : jpeg)(b, new DataView(contenu));
        (await createImageBitmap(fichier)).close();
      }
    } catch (e) { throw new Error(e.message === "taille" ? "taille" : "format"); }
    return fichier;
  }
  function montrer(cadre, fichier, titre, l) {
    if (apercu) URL.revokeObjectURL(apercu);
    apercu = URL.createObjectURL(fichier);
    if (fichier.type === "application/pdf") {
      const lien = texte("a", l.pdf);
      lien.href = apercu;
      lien.download = "document.pdf";
      cadre.replaceChildren(lien);
    } else {
      const image = document.createElement("img");
      image.src = apercu;
      image.alt = titre;
      cadre.replaceChildren(image);
    }
  }

  async function recuperer(url, signal) {
    if (!enLigne || !("targetAddressSpace" in Request.prototype)) throw new Error("navigateur");
    signal.throwIfAborted();
    const cadre = document.createElement("iframe");
    cadre.hidden = true;
    cadre.title = "Media";
    cadre.sandbox = "allow-scripts";
    cadre.allow = "local-network-access 'none'; local-network 'none'; loopback-network 'none'";
    cadre.src = new URL("medias-reseau.html", base);
    try {
      return await new Promise((ok, ko) => {
        const stop = () => finir(ko, new Error("annule"));
        const recevoir = e => {
          if (e.source !== cadre.contentWindow || e.origin !== "null") return;
          if (e.data?.code) finir(ko, new Error(e.data.code));
          else if (e.data?.fichier instanceof ArrayBuffer) {
            removeEventListener("message", recevoir);
            verifier(e.data.fichier, e.data.mime).then(f => finir(ok, f), erreur => finir(ko, erreur));
          }
        };
        const timer = setTimeout(() => finir(ko, new Error("cors")), 16000);
        function finir(f, valeur) {
          clearTimeout(timer);
          signal.removeEventListener("abort", stop);
          removeEventListener("message", recevoir);
          f(valeur);
        }
        signal.addEventListener("abort", stop, {once:true});
        addEventListener("message", recevoir);
        cadre.addEventListener("load", () => cadre.contentWindow.postMessage({type:"ancestorscope-media-fetch",url}, "*"), {once:true});
        document.body.append(cadre);
      });
    } finally { cadre.remove(); }
  }

  async function ouvrirFichier(dossier, chemin) {
    const segments = chemin.split("/");
    if (!segments.length || segments.length > 24 || segments.some(s =>
        !s || s === "." || s === ".." || /[\\:\x00-\x1f\x7f]/.test(s))) throw new Error("local");
    const nom = segments.pop();
    for (const segment of segments) dossier = await dossier.getDirectoryHandle(segment);
    return (await dossier.getFileHandle(nom)).getFile();
  }
  async function lireJson(dossier, chemin, max) {
    const fichier = await ouvrirFichier(dossier, chemin);
    if (fichier.size > max) throw new Error("local");
    return JSON.parse(await fichier.text());
  }
  async function registreLocal(registre) {
    const index = await lireJson(registre.dossier, "Medias-lecture.json", 4_000_000);
    if (index?.version !== 1 || index.gedcom !== registre.gedcom || !Array.isArray(index.pieces)
        || index.pieces.length > 20000) throw new Error("local");
    return index.pieces.filter(p => {
      if (!p || typeof p !== "object") return false;
      if (Object.hasOwn(p, "associations")) return Array.isArray(p.associations) && p.associations.some(a => a?.sujet === registre.personne &&
        a.exacte === true && ["personne","evenement","citation"].includes(a.portee) &&
        (a.portee === "personne" || typeof a.id === "string" && a.id.length > 0));
      return Array.isArray(p?.sujets) && p.sujets.includes(registre.personne);
    }).slice(0,100);
  }
  async function pieceLocale(dossier, piece) {
    if (typeof piece.chemin !== "string" || !sha.test(piece.sha256) || !formats[piece.mime] ||
        !Number.isSafeInteger(piece.octets) || piece.octets <= 0 || piece.octets > limite) throw new Error("local");
    const fichier = await ouvrirFichier(dossier, piece.chemin);
    if (fichier.size !== piece.octets) throw new Error("local");
    const binaire = await fichier.arrayBuffer();
    if (await empreinte(binaire) !== piece.sha256) throw new Error("local");
    return verifier(binaire, piece.mime);
  }
  async function ecrire(dossier, nom, fichier) {
    const handle = await dossier.getFileHandle(nom, {create:true});
    const sortie = await handle.createWritable({mode:"exclusive"});
    try {
      await sortie.write(fichier);
      await sortie.close();
    } catch (e) {
      await sortie.abort().catch(() => {});
      throw e;
    }
  }
  async function copier(dossier, ref, signal) {
    const journal = "reprise-" + await empreinte(new TextEncoder().encode(ref.url)) + ".json";
    let ancien;
    try { ancien = await lireJson(dossier, journal, 2000); }
    catch (e) { if (e.name !== "NotFoundError") throw e; }
    if (ancien) {
      if (!sha.test(ancien.sha256) || ancien.chemin !== ancien.sha256 + "." + formats[ancien.mime])
        throw new Error("local");
      try { await pieceLocale(dossier, ancien); return; }
      catch (e) { if (e.name !== "NotFoundError") throw e; }
    }
    const fichier = await recuperer(ref.url, signal);
    signal.throwIfAborted();
    const h = await empreinte(await fichier.arrayBuffer());
    const piece = {sha256:h, chemin:h+"."+formats[fichier.type], mime:fichier.type, octets:fichier.size};
    try { await pieceLocale(dossier, piece); }
    catch (e) {
      if (e.name !== "NotFoundError") throw e;
      signal.throwIfAborted();
      await ecrire(dossier, piece.chemin, fichier);
      await pieceLocale(dossier, piece);
    }
    signal.throwIfAborted();
    await ecrire(dossier, journal, JSON.stringify(piece));
  }

  async function ouvrir(refs, registre) {
    fermer();
    const courant = session = new AbortController();
    const [html, vide, copieSource, dossierRefuse, original, recadrage] = details[langue()] ?? details.fr;
    const noms = ["titre", "fermer", "apercu", "copier", "choisir", "confirmer", "consentement", "copies", "echecs", "protege", "repli", "dossier", "portrait", "ouvrirLocal", "pdf", "local", "navigateur", "max", "aucun", "reprendre"];
    const l = Object.fromEntries((libelles[langue()] ?? libelles.fr).map((valeur,i)=>[noms[i],valeur]));
    const titre = texte("h2", l.titre);
    titre.id = "medias-web-titre";
    const etat = texte("p", "");
    etat.setAttribute("role","status");
    const scene = document.createElement("div");
    scene.className = "medias-apercu";
    const confirmation = document.createElement("div");
    const liste = document.createElement("ul");
    const dossierUI = document.createElement("div");
    dialogue.append(titre, bouton(l.fermer, fermer), etat, liste, confirmation, scene, dossierUI);
    dialogue.showModal();

    const raison = e => {
      const message = {protege:l.protege, html, vide, navigateur:l.navigateur, cors:copieSource}[e.message];
      if (["NotAllowedError","NoModificationAllowedError","QuotaExceededError"].includes(e.name)) return dossierRefuse;
      if (e.message === "local") return l.local;
      return [message,l.repli].filter(Boolean).join(" ");
    };
    const refus = e => { if (!courant.signal.aborted) etat.textContent = raison(e); };
    let operation = false;
    const uneOperation = async f => {
      if (operation || courant.signal.aborted) return;
      operation = true;
      try { await f(); } finally { operation = false; }
    };
    const cases = [];
    for (const ref of refs.filter(ref => ref.url).slice(0,250)) {
      const ligne = document.createElement("li");
      const hote = new URL(ref.url).hostname;
      const nom = ref.titre ? ref.titre + " · " + hote : hote;
      const selection = document.createElement("input");
      selection.type = "checkbox";
      selection.disabled = !enLigne || typeof showDirectoryPicker !== "function";
      const etiquette = texte("label", nom);
      etiquette.prepend(selection);
      cases.push([selection,ref]);
      ligne.append(etiquette);
      if (enLigne) ligne.append(bouton(l.apercu, () => uneOperation(async () => {
        etat.textContent = "";
        scene.replaceChildren();
        if (apercu) URL.revokeObjectURL(apercu);
        apercu = null;
        try {
          const copie = await recuperer(ref.url, courant.signal);
          if (!courant.signal.aborted) montrer(scene,copie,nom,l);
        } catch (e) { refus(e); }
      })));
      liste.append(ligne);
    }
    if (cases.length && enLigne && typeof showDirectoryPicker === "function") {
      dialogue.insertBefore(bouton(l.copier, () => {
        const refsChoisies = [...new Map(cases.filter(([c])=>c.checked).map(([,r])=>[r.url,r])).values()];
        if (!refsChoisies.length || refsChoisies.length > 25) { etat.textContent = l.max; return; }
        const origines = [...new Set(refsChoisies.map(r=>new URL(r.url).origin))];
        confirmation.replaceChildren(texte("p", l.consentement+" "+origines.join(" · ")));
        confirmation.append(bouton(l.choisir, async () => {
          try {
            const dossier = await showDirectoryPicker({mode:"readwrite"});
            if (courant.signal.aborted) return;
            const nom = texte("p", dossier.name);
            const confirmer = bouton(l.confirmer, () => uneOperation(async () => {
              let ok=0, echoues=0;
              const motifs = new Set();
              for (const ref of refsChoisies) {
                if (courant.signal.aborted) break;
                try { await copier(dossier,ref,courant.signal); ok++; }
                catch (e) { echoues++; motifs.add(raison(e)); }
                if (!courant.signal.aborted) etat.textContent =
                  [l.copies+ok+" · "+l.echecs+echoues, ...motifs].join(" · ");
              }
              confirmer.textContent = l.reprendre;
            }));
            confirmation.replaceChildren(nom, texte("p",l.consentement+" "+origines.join(" · ")), confirmer);
          } catch (e) { if (e.name !== "AbortError") refus(e); }
        }));
      }), confirmation);
    } else if (cases.length) etat.textContent = l.navigateur+" "+l.repli;
    if (registre) {
      dossierUI.append(texte("h3",l.dossier));
      try {
        const pieces = await registreLocal(registre);
        if (courant.signal.aborted) return;
        if (!pieces.length) dossierUI.append(texte("p",l.aucun));
        for (const piece of pieces) {
          const nom = typeof piece.titre === "string" ? piece.titre : "";
          const nature = piece.nature === "original" ? original : piece.nature === "recadrage" ? recadrage : "";
          dossierUI.append(bouton([piece.portrait === true ? l.portrait : "", nature, nom || l.ouvrirLocal].filter(Boolean).join(" · "), () => uneOperation(async () => {
            etat.textContent = "";
            scene.replaceChildren();
            if (apercu) URL.revokeObjectURL(apercu);
            apercu = null;
            try {
              const fichier = await pieceLocale(registre.dossier,piece);
              if (!courant.signal.aborted) montrer(scene,fichier,nom,l);
            } catch { if (!courant.signal.aborted) etat.textContent=l.local; }
          })));
        }
      } catch { if (!courant.signal.aborted) dossierUI.append(texte("p",l.local)); }
    } else if (!cases.length) etat.textContent=l.aucun;
  }
  return {ouvrir, fermer};
}
