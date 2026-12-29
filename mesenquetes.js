// « Mes enquêtes » : ouvrir, modifier, enregistrer et importer le carnet JSON dans la page (issue #5).
// Rien n'est conservé par le navigateur : ni stockage local, ni accès mémorisé aux fichiers.
(()=>{
const FORMAT="ancestorscope.notebook",STATUTS=["priority","check","waiting","resolved","deadend"],
 CHAMPS=["objective","evidence","question","next_action","checked"],
 REPERES=["name","sex","birth_date","birth_place","death_date","father_name","mother_name"],MAX=20000000;
const A=window.ANCESTRE,CENTRES=A.CENTRES,INITIAL=Object.fromEntries(Object.entries(CENTRES).map(([k,c])=>[k,c.statuts]));
const uid=()=>crypto.randomUUID?crypto.randomUUID():"10000000-1000-4000-8000-100000000000".replace(/[018]/g,c=>(c^crypto.getRandomValues(new Uint8Array(1))[0]&15>>c/4).toString(16));
const copie=o=>JSON.parse(JSON.stringify(o)),egal=(a,b)=>JSON.stringify(trie(a))===JSON.stringify(trie(b));
const trie=o=>Array.isArray(o)?o.map(trie):o&&typeof o==="object"?Object.fromEntries(Object.keys(o).sort().map(k=>[k,trie(o[k])])):o;

// --- Format : mêmes refus que carnet.py --------------------------------------
class Refus extends Error{constructor(cle,v={}){super(cle);this.cle=cle;this.v=v}}
const exiger=(c,ou)=>{if(!c)throw new Refus("nb_invalid",{where:ou})};
const objet=(v,cles,ou)=>{exiger(v&&typeof v==="object"&&!Array.isArray(v),ou);const k=Object.keys(v);exiger(k.length===cles.length&&cles.every(c=>k.includes(c)),ou)};
const chaine=(v,ou,plein)=>exiger(typeof v==="string"&&(!plein||v.trim()),ou);
const liste=(v,ou)=>exiger(Array.isArray(v),ou),textes=(v,ou)=>{liste(v,ou);v.forEach(x=>chaine(x,ou))};
function valider(c){exiger(c&&typeof c==="object"&&c.format===FORMAT,"format");
 if(c.schema_version!==1)throw new Refus("nb_version",{version:c.schema_version});
 objet(c,["format","schema_version","notebook_id","revision","exported_at","trees","investigations"],"$");
 chaine(c.notebook_id,"notebook_id",true);chaine(c.exported_at,"exported_at");exiger(Number.isInteger(c.revision)&&c.revision>=0,"revision");
 liste(c.trees,"trees");liste(c.investigations,"investigations");const arbres=new Map();
 c.trees.forEach((a,n)=>{const ou=`trees[${n}]`;objet(a,["id","people","centres"],ou);chaine(a.id,ou,true);exiger(!arbres.has(a.id),ou);liste(a.people,ou);liste(a.centres,ou);const gens=new Set();
  a.people.forEach((p,k)=>{const op=`${ou}.people[${k}]`;objet(p,["id","xref","gedcom_sha256","gedcom_ids","clues"],op);chaine(p.id,op,true);exiger(!gens.has(p.id),op);gens.add(p.id);
   chaine(p.xref,op);chaine(p.gedcom_sha256,op);textes(p.gedcom_ids,op);objet(p.clues,REPERES,op);REPERES.forEach(r=>chaine(p.clues[r],op))});
  a.centres.forEach(i=>exiger(gens.has(i),ou+".centres"));arbres.set(a.id,{gens,centres:new Set(a.centres)})});
 const vus=new Set(),places=new Set();
 c.investigations.forEach((e,n)=>{const ou=`investigations[${n}]`;objet(e,["id","tree","centre","person","path","statuses","reasons","fields"],ou);
  chaine(e.id,ou,true);exiger(!vus.has(e.id),ou);vus.add(e.id);const a=arbres.get(e.tree);exiger(a&&a.centres.has(e.centre)&&a.gens.has(e.person),ou);
  exiger(typeof e.path==="string"&&/^[01]{0,40}$/.test(e.path)&&(e.path||e.person===e.centre),ou+".path");
  const place=JSON.stringify([e.tree,e.centre,e.person,e.path]);exiger(!places.has(place),ou);places.add(place);
  textes(e.statuses,ou);exiger(e.statuses.every(s=>STATUTS.includes(s))&&new Set(e.statuses).size===e.statuses.length,ou+".statuses");textes(e.reasons,ou);
  exiger(e.fields&&typeof e.fields==="object"&&!Array.isArray(e.fields)&&Object.entries(e.fields).every(([k,v])=>CHAMPS.includes(k)&&typeof v==="string"),ou+".fields")});
 return c}
// JSON.parse garde en silence la dernière de deux clés identiques : on refuse, comme carnet.py.
function sansDoublon(s){const pile=[],re=/"(?:[^"\\]|\\.)*"|[{}\[\]]/g;let m;
 while(m=re.exec(s)){const x=m[0];if(x==="{")pile.push(new Set());else if(x==="[")pile.push(null);else if(x==="}"||x==="]")pile.pop();
  else if(pile.at(-1)&&/^\s*:/.test(s.slice(re.lastIndex))){const k=JSON.parse(x);if(pile.at(-1).has(k))throw new Refus("nb_unreadable");pile.at(-1).add(k)}}}
function decoder(s){let c;s=s.replace(/^\uFEFF/,"");
 try{c=JSON.parse(s,(k,v)=>{if(typeof v==="string"&&/\p{Surrogate}/u.test(v))throw 0;return v});sansDoublon(s)}catch(e){throw e instanceof Refus?e:new Refus("nb_unreadable")}
 return valider(c)}
const encoder=c=>JSON.stringify(c,null,2)+"\n";
async function lireFichier(f){if(f.size>MAX)throw new Refus("nb_too_big");
 try{return new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer())}catch{throw new Refus("nb_unreadable")}}

// --- Identités : mêmes règles que carnet.py ----------------------------------
const net=v=>v.normalize("NFD").replace(/\p{Mn}/gu,"").toLowerCase().split(/\s+/).filter(Boolean).join(" ");
const cle=r=>JSON.stringify(REPERES.filter(k=>k!=="death_date").map(k=>net(r[k])));
const P=CARNET.persons,IDS=Object.keys(P).map(Number),parXref=new Map(IDS.map(i=>[P[i].x,i])),parUid=new Map(IDS.flatMap(i=>P[i].u.map(v=>[v,i])));
function correspondances(arbre){const r=new Map(),empreintes=new Map(),noms=new Map(),ranger=(m,k,i)=>m.has(k)?m.get(k).push(i):m.set(k,[i]);
 for(const i of IDS){ranger(empreintes,cle(P[i].c),i);ranger(noms,net(P[i].c.name),i)}
 for(const p of arbre.people){const c=p.clues,ids=[...new Set(p.gedcom_ids.map(v=>parUid.get(v)).filter(v=>v!==undefined))],exacts=empreintes.get(cle(c))||[],nom=net(c.name),
   assez=nom&&(c.birth_date||(c.father_name&&c.mother_name));
  if(p.gedcom_sha256===CARNET.digest&&parXref.has(p.xref))r.set(p.id,[true,[parXref.get(p.xref)]]);
  else if(ids.length)r.set(p.id,[ids.length===1,ids]);
  else if(exacts.length===1&&P[exacts[0]].k&&assez&&!(p.gedcom_ids.length&&P[exacts[0]].u.length))r.set(p.id,[true,exacts]);
  else r.set(p.id,[false,exacts.length?exacts:(nom&&noms.get(nom))||[]])}
 const pris=[...r.values()].filter(v=>v[0]).map(v=>v[1][0]);
 for(const [k,[sur,l]] of r)r.set(k,[sur&&pris.filter(i=>i===l[0]).length===1,l]);return r}
function arbreDe(c){if(CARNET.tree){const a=c.trees.find(a=>a.id===CARNET.tree);if(a)return a}
 if(c.trees.length===1){const sur=correspondances(c.trees[0]);if(c.trees[0].centres.some(i=>sur.get(i)[0]))return c.trees[0]}return null}

function positions(racine){const cases=new Map([[1,racine]]);for(const [s,i] of cases){if(s>=2**15)continue;for(const q of N[i].par)cases.set(2*s+N[q].x,q)}return cases}
function placer(c,arbre){const sur=correspondances(arbre),trouve=i=>sur.get(i)?.[0]?sur.get(i)[1][0]:undefined,placees=[],attente=[],memo=new Map();
 for(const e of c.investigations.filter(e=>e.tree===arbre.id)){const centre=trouve(e.centre),cible=trouve(e.person);
  if(centre===undefined||cible===undefined){attente.push({e,raison:"person",sur});continue}
  if(!memo.has(centre))memo.set(centre,positions(centre));const sosa=parseInt("1"+e.path,2);
  if(memo.get(centre).get(sosa)===cible)placees.push({e,centre,cible,sosa});
  else attente.push({e,raison:"path",centre,cible,voies:[...memo.get(centre)].filter(([,i])=>i===cible).map(([s])=>s.toString(2).slice(1))})}
 return{placees,attente,sur}}

// --- État ----------------------------------------------------------------------
let carnet=null,arbre=null,poignee=null,surDisque=null,enregistre=null,auto=false,statut="",heure="",nomFichier="",apercu=null,message="",ecriture=null,exporte=null;
const historique=[];
const sale=()=>!!carnet&&encoder(carnet)!==enregistre;
function tableDe(){for(const k of Object.keys(CENTRES))CENTRES[k].statuts=INITIAL[k];
 if(!carnet)return;const inv=new Map();if(arbre)for(const p of placer(carnet,arbre).placees)inv.set(p.centre+":"+p.sosa,p.e);
 for(const [k,c] of Object.entries(CENTRES)){const table={};
  for(const [s,i] of Object.entries(c.cases)){const n=N[i],st=inv.get(k+":"+s)?.statuses||[];let bloque=st.includes("resolved")||st.includes("deadend");
   for(let a=+s>>1;a&&!bloque;a>>=1)bloque=!!inv.get(k+":"+a)?.statuses.includes("deadend");if(bloque)continue;
   const pr=st.includes("priority")&&n.par.length<2,dk=st.includes("check")||n.n.includes("?");
   if(pr||dk)table[s]={pr:+pr,dk:+dk,f:{...(inv.get(k+":"+s)?.fields||{})}}}
  c.statuts=table}}
function actualiser(){tableDe();if(sel)fiche(sel);else draw();rendre()}
function changer(nouveau){valider(nouveau);nouveau.revision=(carnet?.revision??nouveau.revision)+1;nouveau.exported_at=new Date().toISOString().replace(/\.\d+Z$/,"+00:00");
 historique.push(encoder(carnet));carnet=nouveau;arbre=arbre&&carnet.trees.find(a=>a.id===arbre.id)||arbreDe(carnet);statut="unsaved";actualiser();if(auto)enregistrer()}
function charger(c,texte,nom,h){carnet=c;arbre=arbreDe(c);poignee=h||null;surDisque=texte;enregistre=texte===null?null:encoder(c);nomFichier=nom;auto=false;exporte=null;apercu=null;historique.length=0;
 statut=texte===null?"unsaved":"opened";message="";actualiser()}
const confirmerAbandon=()=>!sale()||confirm(t("nb_leave"));
addEventListener("beforeunload",e=>{if(sale()){e.preventDefault();e.returnValue=""}});

// --- Fichiers ------------------------------------------------------------------
const TYPES=[{description:"AncestorScope",accept:{"application/json":[".json"]}}],suggere=()=>CARNET.demo?t("nb_demo_name"):t("nb_file_name");
function choisir(accept){return new Promise(ok=>{const i=document.createElement("input");i.type="file";i.accept=accept;i.id="nb-fichier";i.hidden=true;document.body.append(i);
 i.onchange=()=>{ok(i.files[0]);i.remove()};i.oncancel=()=>{ok(null);i.remove()};i.click()})}
function telecharger(texte,nom){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([texte],{type:"application/octet-stream"}));a.download=nom;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
async function ecrire(h,texte){const w=await h.createWritable();await w.write(texte);await w.close();
 if(await (await h.getFile()).text()!==texte)throw new Refus("nb_write_failed")}
const permis=async h=>!h.queryPermission||await h.queryPermission({mode:"readwrite"})==="granted"||await h.requestPermission({mode:"readwrite"})==="granted";

async function ouvrir(){if(!confirmerAbandon())return;let f,h;
 if(window.showOpenFilePicker){[h]=await showOpenFilePicker({types:TYPES});f=await h.getFile()}else f=await choisir(".json");
 if(!f)return;const texte=await lireFichier(f),c=decoder(texte);
 if(carnet&&c.notebook_id===carnet.notebook_id&&c.revision<carnet.revision&&!confirm(t("nb_older_confirm",{old:c.revision,current:carnet.revision})))return;
 charger(c,texte,f.name,h)}
function creer(){if(!confirmerAbandon())return;if(Object.values(INITIAL).some(s=>Object.values(s).some(v=>v.f&&Object.keys(v.f).length))&&!confirm(t("nb_create_confirm")))return;
 charger({format:FORMAT,schema_version:1,notebook_id:uid(),revision:0,exported_at:"",trees:[{id:uid(),people:[],centres:[]}],investigations:[]},null,suggere(),null);
 arbre=carnet.trees[0];actualiser()}
// L'écriture directe commence par une copie de l'état présent sur le disque, choisie par l'utilisateur.
async function activerAuto(){
 if(!poignee){const h=await showSaveFilePicker({suggestedName:suggere(),types:TYPES,startIn:"documents"});
  // Un carnet existant ne se remplace pas ici : il s'ouvre.
  if((await h.getFile()).size)throw new Refus("nb_exists_open");
  const texte=encoder(carnet);await ecrire(h,texte);poignee=h;nomFichier=h.name;surDisque=texte;enregistre=texte;auto=true;statut="saved";heure=new Date().toLocaleTimeString(I18N[LANG].meta.locale);return rendre()}
 // Le fichier est relu avant le sélecteur : une version modifiée ailleurs n'est ni copiée comme ancienne ni réécrite.
 const lire=async()=>(await poignee.getFile()).text(),frais=await lire();
 if(frais!==surDisque)throw new Refus("nb_changed");
 const b=await showSaveFilePicker({suggestedName:nomFichier.replace(/\.json$/,"")+`.revision-${decoder(surDisque).revision}.json`,types:TYPES,startIn:poignee});
 if(await b.isSameEntry?.(poignee)){
  // Seule réécriture : le sélecteur a vidé le carnet, on lui rend le contenu lu à l'instant.
  if(await lire()===""&&await permis(poignee))await ecrire(poignee,frais);
  throw new Refus("nb_backup_same")}
 if(await lire()!==surDisque)throw new Refus("nb_changed");
 if(!await permis(poignee))throw new Refus("nb_denied");
 await ecrire(b,surDisque);auto=true;if(sale())await enregistrer();else{statut="opened";rendre()}}
function enregistrer(){return ecriture??=(async()=>{try{
  while(auto&&sale()){const texte=encoder(carnet);statut="saving";rendre();
   if(!await permis(poignee))throw new Refus("nb_denied");
   if(await (await poignee.getFile()).text()!==surDisque)throw new Refus("nb_changed");
   await ecrire(poignee,texte);surDisque=texte;enregistre=texte}
  statut="saved";heure=new Date().toLocaleTimeString(I18N[LANG].meta.locale)}
 catch(e){auto=false;statut="unsaved";signaler(e instanceof Refus?e:new Refus("nb_write_failed"))}
 finally{ecriture=null;rendre()}})()}
function exporter(){exporte=encoder(carnet);telecharger(exporte,nomFichier||suggere());statut="export";rendre()}
async function verifier(){const f=await choisir(".json");if(!f)return;const texte=await lireFichier(f);
 if(encoder(decoder(texte))!==encoder(carnet))throw new Refus("nb_verify_differs");
 enregistre=encoder(carnet);statut="saved";heure=new Date().toLocaleTimeString(I18N[LANG].meta.locale);nomFichier=f.name;rendre()}

// --- Markdown : clés indépendantes de la langue ----------------------------------
const MARQUE="<!-- ancestorscope-markdown 1 -->";
function versMarkdown(c){const l=[MARQUE,"","# AncestorScope",""];
 for(const e of c.investigations){const p=c.trees.find(a=>a.id===e.tree).people.find(p=>p.id===e.person);
  l.push("## "+(p.clues.name.replace(/[\r\n]+/g," ")||"?"),"","<!-- enquete "+JSON.stringify({id:e.id,tree:e.tree,centre:e.centre,person:e.person,path:e.path})+" -->");
  const champ=(k,v)=>l.push(`- ${k}: `+v.replace(/\r\n?/g,"\n").split("\n").join("\n  "));
  if(e.statuses.length)champ("statuses",e.statuses.join(", "));e.reasons.forEach(v=>champ("reason",v));CHAMPS.forEach(k=>{if(k in e.fields)champ(k,e.fields[k])});
  l.push("<!-- /enquete -->","")}
 return l.join("\n")}
function depuisMarkdown(s,base){const lignes=s.replace(/^\uFEFF/,"").split(/\r\n?|\n/);if(lignes[0]!==MARQUE)throw new Refus("nb_md_unknown");
 const c={...copie(base),investigations:[]};let e=null,dernier=null,m;
 const poser=()=>{if(!dernier)return;const [k,v]=dernier;dernier=null;
  if(k==="statuses")e.statuses=v.split(",").map(x=>x.trim()).filter(Boolean);else if(k==="reason")e.reasons.push(v);
  else{exiger(CHAMPS.includes(k)&&!(k in e.fields),"markdown "+k);e.fields[k]=v}};
 for(const l of lignes.slice(1)){
  if(!e){if(m=l.match(/^<!-- enquete (\{.*\}) -->$/)){let t0;try{t0=JSON.parse(m[1])}catch{throw new Refus("nb_unreadable")}e={...t0,statuses:[],reasons:[],fields:{}}}continue}
  if(l==="<!-- /enquete -->"){poser();c.investigations.push(e);e=null}
  else if(dernier&&l.startsWith("  "))dernier[1]+="\n"+l.slice(2);
  else if(m=l.match(/^- (\w+): ?(.*)$/)){poser();dernier=[m[1],m[2]]}
  else{exiger(!l.trim(),"markdown: "+l.slice(0,40));poser()}}
 exiger(!e,"markdown");
 const connus=new Set(c.trees.flatMap(a=>a.people.map(p=>JSON.stringify([a.id,p.id]))));
 if(!c.investigations.every(x=>[x.centre,x.person].every(i=>connus.has(JSON.stringify([x.tree,i])))))throw new Refus("nb_md_foreign");
 return valider(c)}

// --- Import avec aperçu --------------------------------------------------------
function fusion(cible,source,remplacer){const r=copie(cible),rapport={added:[],duplicates:0,conflicts:[],trees:0},arbres=new Map(r.trees.map(a=>[a.id,a]));
 for(const a of source.trees){const la=arbres.get(a.id);
  if(!la){const n=copie(a);arbres.set(a.id,n);r.trees.push(n);rapport.trees++;continue}
  const gens=new Map(la.people.map((p,k)=>[p.id,k]));
  for(const p of a.people){if(!gens.has(p.id))la.people.push(copie(p));else if(remplacer)la.people[gens.get(p.id)]=copie(p)}
  la.centres.push(...a.centres.filter(i=>!la.centres.includes(i)))}
 const place=e=>JSON.stringify([e.tree,e.centre,e.person,e.path]),parId=new Map(r.investigations.map((e,k)=>[e.id,k])),parPlace=new Map(r.investigations.map((e,k)=>[place(e),k]));
 for(const e of source.investigations){const k=parId.get(e.id)??parPlace.get(place(e));
  if(k===undefined){rapport.added.push(e);r.investigations.push(copie(e));continue}
  const ici=r.investigations[k];if(egal({...ici,id:""},{...e,id:""})){rapport.duplicates++;continue}
  rapport.conflicts.push([ici,e]);
  if(remplacer){const autre=parPlace.get(place(e));exiger(autre===undefined||autre===k,"investigations "+e.id);r.investigations[k]={...copie(e),id:ici.id}}}
 return{resultat:valider(r),rapport}}
async function importer(){const f=await choisir(".json,.md");if(!f)return;const s=await lireFichier(f),source=/\.md$/i.test(f.name)?depuisMarkdown(s,carnet):decoder(s);
 apercu={source,nom:f.name};rendre()}
function appliquer(remplacer){const{resultat,rapport}=fusion(carnet,apercu.source,remplacer);if(apercu.source.revision>resultat.revision)resultat.revision=apercu.source.revision;
 apercu=null;if(egal(resultat,carnet)){message=t("nb_nothing");return rendre()}
 const base=Math.max(carnet.revision,resultat.revision);valider(resultat);historique.push(encoder(carnet));resultat.revision=base+1;resultat.exported_at=new Date().toISOString().replace(/\.\d+Z$/,"+00:00");
 carnet=resultat;arbre=arbre&&carnet.trees.find(a=>a.id===arbre.id)||arbreDe(carnet);statut="unsaved";message=t("nb_imported");actualiser();if(auto)enregistrer()}

// --- Modifications -----------------------------------------------------------
function personne(c,a,i){const sur=correspondances(a);for(const [id,[ok,l]] of sur)if(ok&&l[0]===i)return id;
 // Une fiche du carnet qui pourrait être cette personne doit d'abord être confirmée.
 if([...sur.values()].some(([ok,l])=>!ok&&l.includes(i)))throw new Refus("nb_confirm_first");
 const id=uid();a.people.push({id,xref:P[i].x,gedcom_sha256:CARNET.digest,gedcom_ids:[...P[i].u],clues:{...P[i].c}});return id}
function dossier(s){const centre=A.contexte(),k=A.CHEMIN.get(s);if(!carnet||!arbre||k===undefined)return null;
 const chemin=k.toString(2).slice(1),p=placer(carnet,arbre).placees.find(p=>p.centre===centre&&p.sosa===k);return{centre,cible:CASE.get(s),sosa:k,chemin,e:p?.e}}
function enregistrerFiche(s,valeurs){const d=dossier(s),c=copie(carnet),a=c.trees.find(x=>x.id===arbre.id),centre=personne(c,a,d.centre),cible=personne(c,a,d.cible);
 if(!a.centres.includes(centre))a.centres.push(centre);
 const k=c.investigations.findIndex(e=>e.tree===a.id&&e.centre===centre&&e.person===cible&&e.path===d.chemin);
 const vide=!valeurs.statuses.length&&!valeurs.reasons.length&&!Object.keys(valeurs.fields).length;
 if(vide){if(k<0)return;c.investigations.splice(k,1)}
 else{const e={id:k<0?uid():c.investigations[k].id,tree:a.id,centre,person:cible,path:d.chemin,...valeurs};
  if(k<0)c.investigations.push(e);else if(egal(c.investigations[k],e))return;else c.investigations[k]=e}
 changer(c)}
function confirmerPersonne(pid,i){const c=copie(carnet),p=c.trees.find(a=>a.id===arbre.id).people.find(p=>p.id===pid);
 Object.assign(p,{xref:P[i].x,gedcom_sha256:CARNET.digest,gedcom_ids:[...P[i].u],clues:{...P[i].c}});changer(c)}
function confirmerChemin(eid,voie){const c=copie(carnet);c.investigations.find(e=>e.id===eid).path=voie;changer(c)}
function supprimerArbre(){if(!confirm(t("nb_delete_confirm",{n:carnet.investigations.filter(e=>e.tree===arbre.id).length})))return;
 if(confirm(t("nb_delete_backup")))telecharger(encoder(carnet),(nomFichier||suggere()).replace(/\.json$/,"")+`.revision-${carnet.revision}.json`);
 const c=copie(carnet);c.investigations=c.investigations.filter(e=>e.tree!==arbre.id);changer(c)}

// --- Interface -------------------------------------------------------------------
// Sections ajoutées au panneau par les scripts facultatifs (dossiernotes.js).
const sections=[];
const style=document.createElement("style");
style.textContent="#nb-panneau{position:fixed;left:12px;bottom:12px;z-index:5;width:340px;max-height:80vh;overflow:auto;display:none}#nb-panneau h2{font-size:15px;margin:0 0 6px}#nb-panneau h3{font-size:13px;margin:10px 0 4px}#nb-panneau button,#nb-form button{margin-right:6px}#nb-etat{color:#ffab2e}#nb-form textarea,#nb-form input[type=text]{box-sizing:border-box;width:100%;background:#04102a;color:#eafcff;border:1px solid #6fe3ff55;font:inherit}#nb-form label{display:block;margin-top:6px}#nb-form input[type=checkbox]{width:auto;margin-right:6px}#nb-panneau li{margin:4px 0}#nb-panneau ul{padding-left:16px}";
document.head.append(style);
const panneau=document.createElement("div");panneau.className="box";panneau.id="nb-panneau";panneau.setAttribute("role","region");document.body.append(panneau);
const ouvreur=document.createElement("button");ouvreur.id="nb-ouvrir";ouvreur.dataset.i18n="nb_title";ouvreur.textContent=t("nb_title");$("aide").before(ouvreur);ouvreur.style.margin="0";
let visible=false;ouvreur.onclick=()=>{visible=!visible;rendre()};
const bouton=(a,cle,x="")=>`<button type="button" data-nb="${a}"${x}>${esc(t(cle))}</button>`;
function signaler(e){if(e?.name==="AbortError")return;const cle=e instanceof Refus?e.cle:e?.name==="NotAllowedError"?"nb_denied":"nb_write_failed";message=t(cle,e?.v||{});visible=true;rendre()}
const nomPersonne=i=>nomDe(N[i]);
function ligne(e){const a=carnet.trees.find(a=>a.id===e.tree),nom=id=>a.people.find(p=>p.id===id).clues.name||t("unnamed");return t("nb_line",{person:nom(e.person),centre:nom(e.centre)})}
// Le panneau se range à droite de la fiche ouverte au lieu de la recouvrir.
function placerPanneau(){panneau.style.left=sel?"360px":"12px"}
function rendre(){placerPanneau();panneau.style.display=visible?"block":"none";ouvreur.setAttribute("aria-expanded",String(visible));if(!visible)return;
 let h=`<h2>${esc(t("nb_title"))}</h2>`;
 // Vivants masqués : la page ne porte aucune identité, rien du carnet n'y est lu.
 if(CARNET.masked){panneau.innerHTML=h+`<p>${esc(t("nb_masked"))}</p>`;return}
 h+=bouton("creer","nb_create")+bouton("ouvrir","nb_open");
 if(carnet){
  h+=`<p>${esc(t("nb_current",{name:nomFichier,revision:carnet.revision}))}</p><p id="nb-etat" role="status">${esc(t("nb_state_"+(sale()&&!["saving","export"].includes(statut)?"unsaved":statut),{name:nomFichier,time:heure}))}</p>`;
  if(window.showSaveFilePicker&&!auto)h+=bouton("auto","nb_auto");
  h+=bouton("exporter","nb_export")+(statut==="export"?bouton("verifier","nb_verify"):"")+bouton("markdown","nb_export_md")+bouton("importer","nb_import")+(historique.length?bouton("precedent","nb_previous"):"");
  if(!window.showSaveFilePicker)h+=`<p class="d">${esc(t("nb_no_direct"))}</p>`;
  if(!arbre){h+=`<p>${esc(t("nb_no_tree"))}</p>`+carnet.trees.map((a,k)=>bouton("arbre","nb_use_tree",` data-v="${k}"`)+` <span class="d">${esc(a.centres.map(i=>a.people.find(p=>p.id===i).clues.name).join(", "))}</span><br>`).join("")+(CARNET.demo?"":bouton("nouvel-arbre","nb_add_tree"))}
  else{const{placees,attente}=placer(carnet,arbre);
   h+=`<h3>${esc(t("nb_list",{n:placees.length}))}</h3><ul>${placees.map(p=>`<li><a data-nb="voir" data-v="${p.centre}:${p.sosa}">S${p.sosa} · ${esc(nomPersonne(p.cible))}</a><span class="d">${esc(t("nb_centre",{name:nomPersonne(p.centre)}))}</span></li>`).join("")}</ul>`;
   if(attente.length)h+=`<h3>${esc(t("nb_pending",{n:attente.length}))}</h3><ul>${attente.map(x=>{const fiche=x.raison==="person"?[x.e.centre,x.e.person].find(i=>!x.sur.get(i)?.[0]):null;
     return`<li>${esc(ligne(x.e))}<br>${x.raison==="person"?x.sur.get(fiche)[1].map(i=>bouton("personne","nb_confirm_person",` data-v="${fiche}:${i}"`).replace("</button>",` : ${esc(nomPersonne(i))} ${esc(N[i].y||"")} (${esc(P[i].x)})</button>`)).join("")||`<span class="d">${esc(t("nb_no_candidate"))}</span>`
      :x.voies.map(v=>bouton("chemin","nb_confirm_path",` data-v="${x.e.id}:${v}"`).replace("</button>",` : S${parseInt("1"+v,2)}</button>`)).join("")||`<span class="d">${esc(t("nb_no_candidate"))}</span>`}</li>`}).join("")}</ul>`;
   if(carnet.investigations.some(e=>e.tree===arbre.id))h+=bouton("supprimer","nb_delete")}
  if(apercu){const{resultat,rapport}=fusion(carnet,apercu.source,false),p=arbre&&placer(resultat,arbre);
   h+=`<h3>${esc(t("nb_preview",{name:apercu.nom}))}</h3><p>${esc(t("nb_source",{revision:apercu.source.revision}))}${apercu.source.notebook_id===carnet.notebook_id&&apercu.source.revision<carnet.revision?" "+esc(t("nb_older")):""}</p><p>${esc(t("nb_summary",{added:rapport.added.length,duplicates:rapport.duplicates,conflicts:rapport.conflicts.length,trees:rapport.trees,pending:p?p.attente.length:0}))}</p><ul>`
    +rapport.added.map(e=>{const a=resultat.trees.find(a=>a.id===e.tree),nom=id=>a.people.find(x=>x.id===id).clues.name;return`<li>+ ${esc(t("nb_line",{person:nom(e.person),centre:nom(e.centre)}))}</li>`}).join("")
    +rapport.conflicts.map(([ici,autre])=>`<li>≠ ${esc(ligne(ici))}<br>`+["statuses","reasons",...CHAMPS].filter(k=>!egal(ici[k]??ici.fields[k]??null,autre[k]??autre.fields[k]??null)).map(k=>`<span class="d">${esc(t("nb_difference",{field:t(k==="statuses"?"field_status":k==="reasons"?"nb_reason":"field_"+k),current:[ici[k]??ici.fields[k]??"—"].flat().join(", "),incoming:[autre[k]??autre.fields[k]??"—"].flat().join(", ")}))}</span><br>`).join("")+"</li>").join("")+"</ul>"
    +(rapport.conflicts.length?bouton("garder","nb_keep")+bouton("remplacer","nb_replace"):bouton("garder","nb_apply"))+bouton("annuler","nb_cancel")}
 }
 if(message)h+=`<p id="nb-message" role="alert">${esc(message)}</p>`;
 panneau.innerHTML=h;sections.forEach(f=>f(panneau))}
const actions={creer,ouvrir,auto:activerAuto,exporter,verifier,importer,supprimer:supprimerArbre,
 markdown:()=>telecharger(versMarkdown(carnet),(nomFichier||suggere()).replace(/\.json$/,"")+".md"),
 precedent:()=>{const s=historique.at(-1);telecharger(s,(nomFichier||suggere()).replace(/\.json$/,"")+`.revision-${JSON.parse(s).revision}.json`)},
 garder:()=>appliquer(false),remplacer:()=>appliquer(true),annuler:()=>{apercu=null;rendre()},
 arbre:v=>{arbre=carnet.trees[+v];actualiser()},
 "nouvel-arbre":()=>{const c=copie(carnet),a={id:uid(),people:[],centres:[]};c.trees.push(a);arbre=a;changer(c)},
 voir:v=>{const [centre,k]=v.split(":").map(Number),chemin=k.toString(2).slice(1);A.centrer(centre);let s=1;for(const b of chemin)s=2*s+ +b;fiche(s)},
 personne:v=>{const [pid,i]=v.split(":");confirmerPersonne(pid,+i)},chemin:v=>{const [e,c]=v.split(":");confirmerChemin(e,c)}};
panneau.onclick=async ev=>{const b=ev.target.closest("[data-nb]");if(!b)return;message="";try{await actions[b.dataset.nb](b.dataset.v);rendre()}catch(e){signaler(e)}
 // Compte les actions terminées (la recette navigateur l’attend).
 panneau.dataset.fait=+(panneau.dataset.fait||0)+1};

// Formulaire dans la fiche du disque.
const ficheDisque=fiche;
fiche=function(s){ficheDisque(s);placerPanneau();if(!s||CARNET.masked||!carnet)return;const n=N[CASE.get(s)],d=!n.m&&dossier(s);if(!d)return;
 const e=d.e,v=k=>esc(e?.fields[k]??""),zone=document.createElement("form");zone.id="nb-form";
 zone.innerHTML=`<h3>${esc(t("nb_edit"))}</h3><p class="d">${esc(t("nb_edit_context",{name:nomPersonne(d.centre),number:d.sosa}))}</p>`
  +STATUTS.map(x=>`<label><input type="checkbox" name="statut" value="${x}"${e?.statuses.includes(x)?" checked":""}> ${esc(t("nb_status_"+x))}</label>`).join("")
  +`<label>${esc(t("nb_reason"))}<textarea name="reasons" rows="2">${esc(e?.reasons.join("\n")??"")}</textarea></label>`
  +CHAMPS.map(k=>`<label>${esc(t("field_"+k))}${k==="checked"?`<input type="text" name="${k}" value="${v(k)}">`:`<textarea name="${k}" rows="2">${v(k)}</textarea>`}</label>`).join("")
  +`<button type="submit">${esc(t("nb_apply_edit"))}</button><p id="nb-retour" role="alert"></p>`;
 zone.onsubmit=ev=>{ev.preventDefault();const f=new FormData(zone),lire=k=>String(f.get(k)??"").replace(/\r\n?/g,"\n"),fields={};
  // Un champ inchangé garde sa valeur exacte ; un champ vidé est retiré.
  for(const k of CHAMPS){const x=lire(k);if(x!=="")fields[k]=x}
  try{enregistrerFiche(s,{statuses:STATUTS.filter(x=>f.getAll("statut").includes(x)),reasons:lire("reasons")===(e?.reasons.join("\n")??"")?[...(e?.reasons??[])]:lire("reasons").split("\n").filter(x=>x.trim()),fields})}
  catch(err){zone.querySelector("#nb-retour").textContent=t(err.cle||"nb_write_failed",err.v)}};
 $("card").append(zone)};
RENDUS.push(()=>{ouvreur.textContent=t("nb_title");message="";rendre();if(sel)fiche(sel)});
window.CARNET_PAGE={decoder,encoder,correspondances,versMarkdown,depuisMarkdown,fusion,etat:()=>({carnet,sale:sale(),statut}),
 ext:{sections,uid,dossier,personne,carnet:()=>carnet,arbre:()=>arbre,rendre:()=>rendre(),proposer:(source,nom)=>{apercu={source,nom};message="";visible=true;rendre()}}};
})();
