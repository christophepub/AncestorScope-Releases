// « Dossier de notes » facultatif (issue #3) : comparer les notes Obsidian avec le carnet, les y reprendre,
// ou écrire une enquête dans les notes après copie de l'original. Le carnet JSON reste la référence.
// Rien n'est ouvert sans un clic, rien n'est mémorisé, aucun dossier n'est parcouru : seuls les noms
// calculés par disque.py (NOTES) sont demandés au dossier choisi.
(()=>{
const X=window.CARNET_PAGE.ext,STATUTS=["priority","check","waiting","resolved","deadend"],
 CHAMPS=["objective","evidence","question","next_action","checked"],SAUVEGARDES="Sauvegardes AncestorScope",LIMITE=2000,MAX=2000000;
class Refus extends Error{constructor(code,v={}){super(code);this.cle="dn_"+code;this.v=v}}

// --- Format des notes : mêmes lignes reconnues et mêmes écritures que notes_obsidian.py (compagnon) ---
const nfc=s=>s.normalize("NFC");
const decouper=s=>s.match(/[^\n\r\v\f\x1c-\x1e\x85\u2028\u2029]*(?:\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029])|[^\n\r\v\f\x1c-\x1e\x85\u2028\u2029]+$/g)||[];
const sansFin=l=>l.replace(/(?:\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029])$/,"");
const corps=l=>sansFin(l||"").replace(/^\uFEFF+/,"");
const alias=groupe=>new Map(Object.values(NOTES.langues).flatMap(l=>Object.entries(l[groupe]).flatMap(([code,noms])=>noms.map(n=>[nfc(n).toLowerCase(),code]))));
function horsCode(lignes){const r=new Map();let bloc=null;lignes.forEach((l,k)=>{const texte=nfc(corps(l)),m=texte.trimStart().slice(0,3);
 if((m==="```"||m==="~~~")&&(!bloc||m===bloc))bloc=bloc?null:m;else if(!bloc)r.set(k,texte)});return r}
function lignesStatuts(lignes,connus){const r=[];for(const [k,texte] of horsCode(lignes)){const m=texte.match(/^\|\s*S?(\d+)\s*\|\s*([^|]*?)\s*\|(.*)$/);
 if(m)r.push({k,sosa:+m[1],code:connus.get(m[2].toLowerCase()),motif:m[3].trim().replace(/\|$/,"").trim()})}return r}
function analyserFiches(lignes,champs){const motif=new RegExp("^- ("+[...champs.keys()].map(c=>c.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("|")+") ?: (.+)$","i"),fiches=new Map();let cur=null;
 for(const [k,texte] of horsCode(lignes)){let m=texte.match(/^## S(\d+)\s*$/);
  if(m){cur=fiches.get(+m[1]);if(!cur)fiches.set(+m[1],cur={titres:[],champs:new Map()});cur.titres.push(k)}
  else if(/^#{1,2}(\s|$)/.test(texte))cur=null;
  else if(cur&&(m=texte.match(motif))){const code=champs.get(m[1].toLowerCase());cur.champs.set(code,[...(cur.champs.get(code)||[]),k])}}
 return fiches}
const valeurDe=l=>{const t=nfc(corps(l));return t.slice(t.indexOf(":")+1).trim()};
const continuee=(lignes,k)=>{const s=corps(lignes[k+1]);return !!s.trim()&&(s[0]===" "||s[0]==="\t")};
function finDeLigne(lignes){const n=new Map();for(const l of lignes){const f=l.slice(sansFin(l).length);if(f)n.set(f,(n.get(f)||0)+1)}
 return [...n].sort((a,b)=>b[1]-a[1])[0]?.[0]||"\n"}
function inserer(lignes,position,nouvelles){const fin=finDeLigne(lignes),dernier=lignes.at(-1);
 if(position===lignes.length&&dernier&&corps(dernier)===dernier.replace(/^\uFEFF+/,""))lignes[position-1]+=fin;
 lignes.splice(position,0,...nouvelles.map(n=>n+fin))}
function langueDuFichier(lignes,modele){const p=lignes.length?nfc(corps(lignes[0])):"";
 return Object.keys(NOTES.langues).find(c=>nfc(NOTES.langues[c][modele])===p)||(NOTES.langues[LANG]?LANG:Object.keys(NOTES.langues)[0])}
function positionTableau(lignes,reconnues){const vues=horsCode(lignes);
 for(let [k,texte] of vues)if(/^\|\s*sosa\s*\|/i.test(texte)&&/^\|[\s:|-]+$/.test(vues.get(k+1)||"")){k+=2;while((vues.get(k)||"").startsWith("|"))k++;return k}
 if(reconnues.length)return reconnues.at(-1)+1;
 throw new Refus("structure")}
function lire(statuts,fiches,sosa){const s=decouper(statuts),f=decouper(fiches),mes=lignesStatuts(s,alias("statuses")).filter(x=>x.sosa===sosa&&x.code),
  fiche=analyserFiches(f,alias("fields")).get(sosa),champs={};let bloques=[];
 for(const [code,l] of fiche?.champs||[]){champs[code]=valeurDe(f[l.at(-1)]);if(l.length>1||continuee(f,l[0]))bloques.push(code)}
 if(fiche?.titres.length>1)bloques=[...CHAMPS];
 return{statuses:STATUTS.filter(c=>mes.some(x=>x.code===c)),reasons:mes.map(x=>x.motif).filter(Boolean),fields:champs,bloques}}
const memesStatuts=(lignes,sosa,connus,voulus)=>{const e=new Set(lignesStatuts(lignes,connus).filter(x=>x.sosa===sosa&&x.code).map(x=>x.code));return e.size===voulus.length&&voulus.every(c=>e.has(c))};
function modifierStatuts(texte,sosa,demandes){const lignes=decouper(texte),connus=alias("statuses"),
  miennes=lignesStatuts(lignes,connus).filter(x=>x.sosa===sosa&&x.code),voulus=STATUTS.filter(c=>demandes.includes(c));
 if(memesStatuts(lignes,sosa,connus,voulus))return texte;
 const langue=langueDuFichier(lignes,"status_title"),libelle=c=>NOTES.langues[langue].statuses[c][0],
  manquants=voulus.filter(c=>!miennes.some(x=>x.code===c)),surplus=miennes.filter(x=>!voulus.includes(x.code)).map(x=>x.k),n=Math.min(surplus.length,manquants.length);
 // Un motif écrit à la main ne disparaît pas avec sa ligne et ne passe pas à un autre statut : refus.
 // Seul cas conservé : l'unique ligne de statut change, et garde son motif (comme le compagnon).
 const seule=miennes.length===1&&surplus.length===1&&manquants.length===1;
 if(!seule&&miennes.some(x=>x.motif.replace(/[|\s]/g,"")&&surplus.includes(x.k)))throw new Refus("reason_lost");
 // Remplacer le seul statut conserve le motif écrit sur la ligne.
 for(let j=0;j<n;j++){const k=surplus[j],ligne=sansFin(lignes[k]),m=ligne.match(/^(\uFEFF?\|\s*S?\d+\s*\|[ \t]*)([^|]*?)([ \t]*\|.*)$/);
  if(!m)throw new Refus("structure");lignes[k]=m[1]+libelle(manquants[j])+m[3]+lignes[k].slice(ligne.length)}
 for(const k of surplus.slice(n).reverse())lignes.splice(k,1);
 if(manquants.length>n)inserer(lignes,positionTableau(lignes,lignesStatuts(lignes,connus).filter(x=>x.code).map(x=>x.k)),manquants.slice(n).map(c=>`| ${sosa} | ${libelle(c)} | |`));
 // Relire ce qui va être écrit : ne jamais annoncer un enregistrement que la lecture ignorerait.
 if(!memesStatuts(lignes,sosa,connus,voulus))throw new Refus("structure");
 return lignes.join("")}
function modifierFiche(texte,sosa,valeurs){const lignes=decouper(texte),connus=alias("fields"),
  fiche=analyserFiches(lignes,connus).get(sosa)||{titres:[],champs:new Map()},changes=new Map();
 for(const [code,v] of Object.entries(valeurs)){const l=fiche.champs.get(code)||[];
  if(nfc(v)!==(l.length?valeurDe(lignes[l.at(-1)]):"")){
   if(fiche.titres.length>1||l.length>1||(l.length&&continuee(lignes,l[0])))throw new Refus("ambiguous",{field:t("field_"+code)});changes.set(code,v)}}
 if(!changes.size)return texte;
 const langue=langueDuFichier(lignes,"cards_title"),libelle=c=>NOTES.langues[langue].fields[c][0],
  ajouts=CHAMPS.filter(c=>changes.get(c)&&!fiche.champs.has(c)).map(c=>`- ${libelle(c)}: ${changes.get(c)}`);
 for(const [code,v] of changes){const l=fiche.champs.get(code);if(!l)continue;const ligne=sansFin(lignes[l[0]]),m=ligne.match(/^(\uFEFF?- [^:]*:[ \t]*)/);
  if(!m)throw new Refus("structure");lignes[l[0]]=m[1]+v+lignes[l[0]].slice(ligne.length)}
 // Les ajouts suivent le dernier champ connu (ou le titre), avant le texte libre éventuel.
 if(ajouts.length){if(fiche.titres.length){let k=Math.max(fiche.titres[0],...[...fiche.champs.values()].flat());while(k!==fiche.titres[0]&&continuee(lignes,k))k++;inserer(lignes,k+1,ajouts)}
  else inserer(lignes,lignes.length,[...(!lignes.length||!corps(lignes.at(-1)).trim()?[]:[""]),"## S"+sosa,...ajouts])}
 const relue=analyserFiches(lignes,connus).get(sosa)?.champs||new Map();
 for(const [c,v] of changes)if((relue.has(c)?valeurDe(lignes[relue.get(c).at(-1)]):"")!==v)throw new Refus("structure");
 return lignes.join("")}
// Une valeur tient sur une ligne ; rien n'est retiré des notes pour un champ absent du carnet.
function valider(fields,anciens){const r={};for(const c of CHAMPS){let v=nfc(fields[c]??"").trim();if(!v)continue;
  if(v.length>LIMITE||/[\p{Cc}\p{Cs}\p{Zl}\p{Zp}]/u.test(v))throw new Refus("value",{field:t("field_"+c)});
  if(v===(anciens[c]??""))continue;
  if(c==="checked"){const d=new Date(v+"T00:00:00Z");if(!/^\d{4}-\d{2}-\d{2}$/.test(v)||isNaN(d)||d.toISOString().slice(0,10)!==v)throw new Refus("date")}
  r[c]=v}return r}

// --- Fichiers : uniquement les noms attendus, jamais d'énumération ---
const absent=e=>e?.name==="NotFoundError"||e?.name==="TypeMismatchError";
async function enfant(dossier,genre,nom){try{return await dossier[genre](nom)}catch(e){if(absent(e))return null;throw e}}
async function unSeul(dossier,genre,cle){const trouves=[];
 for(const nom of new Set(Object.values(NOTES.langues).map(l=>l[cle]))){const h=await enfant(dossier,genre,nom);if(h)trouves.push(h)}
 if(trouves.length>1)throw new Refus("ambiguous_target",{names:trouves.map(h=>h.name).join(", ")});
 return trouves[0]||null}
// Dossier choisi : le coffre (le dossier des enquêtes y est cherché par son nom) ou ce dossier lui-même.
async function base(choisi){const noms=Object.values(NOTES.langues).map(l=>l.folder.toLowerCase());
 if(noms.includes(choisi.name.toLowerCase()))return{h:choisi,chemin:choisi.name};
 const h=await unSeul(choisi,"getDirectoryHandle","folder");if(!h)throw new Refus("no_folder");
 return{h,chemin:choisi.name+"/"+h.name}}
async function contenu(h){const f=await h.getFile();if(f.size>MAX)throw new Refus("too_big",{file:h.name});
 try{return new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer())}catch(e){if(e instanceof TypeError)throw new Refus("encoding",{file:h.name});throw e}}
// Les deux notes d'un centre, ou null si elles n'existent pas.
async function notesDe(centre){if(!(centre in NOTES.centres))return null;const b=await base(racine),sous=NOTES.centres[centre];
 const d=sous===null?b.h:await enfant(b.h,"getDirectoryHandle",sous);if(!d)return null;
 const statuts=await unSeul(d,"getFileHandle","status_file"),fiches=await unSeul(d,"getFileHandle","cards_file");if(!statuts||!fiches)return null;
 const chemin=b.chemin+(sous===null?"":"/"+sous);
 return{dossier:d,fichiers:[statuts,fiches].map(h=>({h,chemin:chemin+"/"+h.name}))}}
const octets=s=>new TextEncoder().encode(s);
async function ecrire(h,texte,attendu){const w=await h.createWritable();
 try{await w.write(octets(texte));
  // Dernière relecture avant remplacement : Obsidian ou un autre onglet a pu écrire entre-temps.
  if(attendu!==undefined&&await contenu(h)!==attendu)throw new Refus("conflict")}
 catch(e){await w.abort?.().catch(()=>{});throw e}
 await w.close();
 if(await contenu(h)!==texte)throw new Refus("write_failed")}
async function sauvegarder(dossier,nom,texte){try{const d=await dossier.getDirectoryHandle(SAUVEGARDES,{create:true}),
   date=new Date().toISOString().replace(/\D/g,"").slice(0,17),copie=`${nom.replace(/\.md$/i,"")}.${date}.md.bak`;
  if(await enfant(d,"getFileHandle",copie))throw new Refus("backup_failed");
  const h=await d.getFileHandle(copie,{create:true});await ecrire(h,texte);return SAUVEGARDES+"/"+copie}
 catch(e){throw e?.name==="NotAllowedError"?new Refus("denied"):new Refus("backup_failed")}}
// Tout est sauvegardé et vérifié avant la première écriture ; un échec rétablit ce qui a été écrit.
async function enregistrer(dossier,changements){const copies=[],faits=[];
 for(const c of changements){if(await contenu(c.h)!==c.avant)throw new Refus("conflict");copies.push(await sauvegarder(dossier,c.h.name,c.avant))}
 try{for(const c of changements){await ecrire(c.h,c.apres,c.avant);faits.push(c)}}
 catch(e){for(const c of faits)try{await ecrire(c.h,c.avant,c.apres)}catch{throw new Refus("partial",{copies:copies.join(", ")})}
  throw e instanceof Refus?e:new Refus(e?.name==="NotAllowedError"?"denied":"write_failed")}
 return copies}

// --- État : en mémoire seulement ---
let racine=null,ecriture=false,message="",occupe=false;
const sig=()=>window.CARNET_PAGE.encoder(X.carnet());
const erreur=e=>e?.name==="AbortError"?"":e?.cle?t(e.cle,e.v):t(e?.name==="NotAllowedError"?"dn_denied":"dn_unreadable");
const bouton=(a,cle)=>`<button type="button" data-dn="${a}">${esc(t(cle))}</button>`;
async function choisir(){const h=await showDirectoryPicker({mode:"read"});await base(h);racine=h;ecriture=false}
function deconnecter(){racine=null;ecriture=false;message=t("dn_disconnected")}

// Reprise des notes dans le carnet : même aperçu, mêmes choix et même annulation que tout import.
async function importer(){const carnet=X.carnet(),arbre=X.arbre();if(!carnet||!arbre)throw new Refus("need_notebook");
 const depart=sig(),c=JSON.parse(JSON.stringify(carnet)),a=c.trees.find(x=>x.id===arbre.id),trouvees=[];let lus=0,ignorees=0;
 for(const k of Object.keys(NOTES.centres)){const n=await notesDe(k);if(!n)continue;lus++;
  const [s,f]=[await contenu(n.fichiers[0].h),await contenu(n.fichiers[1].h)];
  const sosas=new Set([...lignesStatuts(decouper(s),alias("statuses")).map(x=>x.sosa),...analyserFiches(decouper(f),alias("fields")).keys()]);
  for(const sosa of [...sosas].sort((x,y)=>x-y)){const v=lire(s,f,sosa);if(!v.statuses.length&&!v.reasons.length&&!Object.keys(v.fields).length)continue;
   const i=ANCESTRE.CENTRES[k].cases[sosa];if(i===undefined){ignorees++;continue}
   const centre=X.personne(c,a,+k),cible=X.personne(c,a,i),path=sosa.toString(2).slice(1);
   if(!a.centres.includes(centre))a.centres.push(centre);
   const e=c.investigations.find(e=>e.tree===a.id&&e.centre===centre&&e.person===cible&&e.path===path);
   trouvees.push({id:e?.id??X.uid(),tree:a.id,centre,person:cible,path,statuses:v.statuses,reasons:v.reasons,fields:v.fields})}}
 if(!lus)throw new Refus("absent");
 if(sig()!==depart)throw new Refus("notebook_changed");
 message=ignorees?t("dn_ignored",{n:ignorees}):"";
 if(!trouvees.length){message=(message+" "+t("dn_empty")).trim();return}
 c.investigations=trouvees;X.proposer(c,racine.name)}

// --- Comparaison puis écriture d'une enquête ---
function differences(avant,apres){const l=s=>s.replace(/^\uFEFF/,"").split(/\r\n|\n|\r/),a=l(avant),b=l(apres);let d=0,fa=a.length,fb=b.length;
 while(d<fa&&d<fb&&a[d]===b[d])d++;while(fa>d&&fb>d&&a[fa-1]===b[fb-1]){fa--;fb--}
 const x=a.slice(d,fa),y=b.slice(d,fb),r=a.slice(Math.max(0,d-2),d).map(v=>"  "+v);
 if(x.length*y.length>1e6)r.push(...x.map(v=>"- "+v),...y.map(v=>"+ "+v));
 else{const m=Array.from({length:x.length+1},()=>new Array(y.length+1).fill(0));
  for(let i=x.length-1;i>=0;i--)for(let j=y.length-1;j>=0;j--)m[i][j]=x[i]===y[j]?m[i+1][j+1]+1:Math.max(m[i+1][j],m[i][j+1]);
  let i=0,j=0;while(i<x.length||j<y.length)if(i<x.length&&j<y.length&&x[i]===y[j]){r.push("  "+x[i]);i++;j++}
   else if(i<x.length&&(j===y.length||m[i+1][j]>=m[i][j+1]))r.push("- "+x[i++]);else r.push("+ "+y[j++])}
 r.push(...a.slice(fa,fa+2).map(v=>"  "+v));return r.join("\n")}
async function preparer(s){const d=X.dossier(s);if(!d?.e)throw new Refus("no_investigation");
 const n=await notesDe(d.centre);if(!n)throw new Refus("absent");
 const [fs,ff]=n.fichiers,a=await contenu(fs.h),b=await contenu(ff.h),note=lire(a,b,d.sosa),voulus=valider(d.e.fields,note.fields);
 // Sans statut dans le carnet, les lignes de statut des notes restent telles quelles.
 const statuts=d.e.statuses.length?modifierStatuts(a,d.sosa,d.e.statuses):a,fiches=modifierFiche(b,d.sosa,voulus);
 return{s,sosa:d.sosa,centre:d.centre,cible:d.cible,depart:sig(),dossier:n.dossier,
  changements:[{...fs,avant:a,apres:statuts},{...ff,avant:b,apres:fiches}].filter(c=>c.avant!==c.apres)}}
async function confirmer(plan){
 // La permission d'écrire n'est demandée qu'ici, pour la modification affichée.
 const h=racine;if(await h.requestPermission({mode:"readwrite"})!=="granted")throw new Refus("denied");
 ecriture=true;if(racine!==h||sig()!==plan.depart)throw new Refus("notebook_changed");
 return enregistrer(plan.dossier,plan.changements)}

// --- Interface ---
const style=document.createElement("style");
style.textContent="#dn-panneau button,#dn-fiche button{margin-right:6px}#dn-fiche pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#04102a;border:1px solid #6fe3ff55;padding:6px;max-height:30vh;overflow:auto}";
document.head.append(style);
function etat(){return`<p>${esc(t("dn_current",{name:racine.name,access:t(ecriture?"dn_access_write":"dn_access_read")}))}</p>`}
X.sections.push(panneau=>{if(!window.showDirectoryPicker)return;const zone=document.createElement("div");zone.id="dn-panneau";
 let h=`<h3>${esc(t("dn_title"))}</h3>`;
 if(!racine)h+=`<p class="d">${esc(t("dn_intro"))}</p>`+bouton("choisir","dn_choose");
 else h+=etat()+(X.carnet()&&X.arbre()?bouton("importer","dn_import"):`<p class="d">${esc(t("dn_need_notebook"))}</p>`)+bouton("deconnecter","dn_disconnect")+`<p class="d">${esc(t("dn_revoke"))}</p>`;
 if(message)h+=`<p id="dn-message" role="alert">${esc(message)}</p>`;
 zone.innerHTML=h;
 zone.onclick=async ev=>{const b=ev.target.closest("[data-dn]");if(!b||occupe)return;occupe=true;message="";
  try{await{choisir,deconnecter,importer}[b.dataset.dn]()}catch(e){message=erreur(e)}
  occupe=false;X.rendre();if(sel)fiche(sel);panneau.dataset.dn=+(panneau.dataset.dn||0)+1};
 panneau.append(zone)});

const ficheCarnet=fiche;
fiche=function(s){ficheCarnet(s);if(!s||CARNET.masked||!racine||!X.carnet())return;const d=!N[CASE.get(s)].m&&X.dossier(s);if(!d)return;
 const zone=document.createElement("div");zone.id="dn-fiche";let plan=null;
 const tete=`<h3>${esc(t("dn_title"))}</h3>`;
 const montrer=(corpsHtml,retour="")=>{zone.innerHTML=tete+etat()+corpsHtml+`<p id="dn-retour" role="alert">${esc(retour)}</p>`;zone.dataset.fait=+(zone.dataset.fait||0)+1};
 const depart=d.e?bouton("comparer","dn_compare"):`<p class="d">${esc(t("dn_no_investigation"))}</p>`;
 zone.onclick=async ev=>{const b=ev.target.closest("[data-dn]");if(!b||occupe)return;occupe=true;const h=racine;
  try{if(b.dataset.dn==="comparer"){plan=await preparer(s);
     if(!plan.changements.length)montrer(depart,t("dn_same"));
     else montrer(`<p>${esc(t("dn_context",{tree:nomDe(N[NOTES.principal]),centre:nomDe(N[plan.centre]),person:nomDe(N[plan.cible]),number:plan.sosa}))}</p>`
       +plan.changements.map(c=>`<p>${esc(c.chemin)}</p><pre>${esc(differences(c.avant,c.apres))}</pre>`).join("")
       +`<p class="d">${esc(t("dn_write_note"))}</p>`+bouton("confirmer","dn_confirm")+bouton("annuler","dn_cancel"))}
   else if(b.dataset.dn==="confirmer"){const copies=await confirmer(plan);plan=null;montrer(depart,t("dn_written",{copies:copies.join(", ")}));X.rendre()}
   else{plan=null;montrer(depart)}}
  catch(e){plan=null;if(racine===h&&h)montrer(depart,erreur(e))}
  occupe=false};
 montrer(depart);$("card").append(zone)};
window.DOSSIER_NOTES={lire,modifierStatuts,modifierFiche};
})();
