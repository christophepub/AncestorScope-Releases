// Impression et export vectoriel. Une seule composition (mm) sert l'aperçu, l'impression, le SVG et le PDF.
// Tout est calculé dans la page : aucun service, aucune ressource distante.
(()=>{
const FORMATS={A4:[210,297],A3:[297,420],A2:[420,594],A1:[594,841],A0:[841,1189],"100x140":[1000,1400],"120x160":[1200,1600],abribus:[1185,1750]};
const PT=72/25.4,MIN_PT=3,LISIBLE_PT=6,MAX_PAGES=400,MARGE_FEUILLE=10;
const THEMES={
 clair:{fond:"#ffffff",encre:"#101820",doux:"#4a5568",trait:"#4a5568",leger:"#c3c9d2",case:"#ffffff",gris:"#d5d8de",pr:"#b86e00",dk:"#c2185b",vide:"#dbe4f8",choix:"#cfe9f5",implexe:"#7d4fd1",partage:"#ece2ff",centre:"#101820",sosa:"#4a5568",violet:"#7d4fd1",ruban:"#101820"},
 // Nuit : teintes de l'écran (#31). « choix » reprend le cyan translucide de l'écran posé sur le fond.
 nuit:{fond:"#02040c",encre:"#a9bdce",doux:"#8fb4cc",trait:"#5ec1d9",leger:"#1c3157",case:"#0a2440",gris:"#4a4f5a",pr:"#ffab2e",dk:"#ff5fa2",vide:"#2a3a66",choix:"#264e5d",implexe:"#b98cff",partage:"#3a2466",centre:"#b7cad7",sosa:"#bbaad9",violet:"#9d77d9",ruban:"#cbc4d9",date:"#6fe3ff"},
 // Styles au choix (#90), partagés par l'écran et l'export. « accent » et « panneau » ne servent qu'à l'écran.
 parchemin:{fond:"#f3e7cb",encre:"#33240f",doux:"#5c4628",trait:"#8a6a3a",leger:"#d9c69c",case:"#fbf3df",gris:"#d6cbb0",pr:"#9a5200",dk:"#a8104f",vide:"#e3e0c8",choix:"#e9d3a0",implexe:"#6a35b0",partage:"#e7d6e8",centre:"#33240f",sosa:"#5c4628",violet:"#6a35b0",ruban:"#33240f",date:"#6b3f10",accent:"#7a4a12",panneau:"#fbf3df"},
 bleuplan:{fond:"#0e3a66",encre:"#f2f7ff",doux:"#c3d8f2",trait:"#a9cbf0",leger:"#2a5a8c",case:"#114373",gris:"#51657d",pr:"#ffc15e",dk:"#ff9cc4",vide:"#1c4f86",choix:"#23639c",implexe:"#d4b8ff",partage:"#3d3a7a",centre:"#ffffff",sosa:"#e2d4ff",violet:"#c9a8ff",ruban:"#f2f7ff",date:"#cfe4ff",accent:"#bfe0ff",panneau:"#0b2f55"},
 noiror:{fond:"#0d0b08",encre:"#efe2bd",doux:"#bfae84",trait:"#c9a24b",leger:"#4a3c1c",case:"#17130c",gris:"#4a4740",pr:"#ff7a1a",dk:"#ff5fa2",vide:"#2a2616",choix:"#4a3a12",implexe:"#b98cff",partage:"#2f2050",centre:"#f5e7bb",sosa:"#d3bdf5",violet:"#a985e0",ruban:"#efe2bd",date:"#d9b45a",accent:"#d9b45a",panneau:"#16120b"},
 // Une teinte par grand-parent : père du père, mère du père, père de la mère, mère de la mère.
 branches:{fond:"#fdfcf9",encre:"#1c2430",doux:"#4a5568",trait:"#6b7280",leger:"#d5d9e0",case:"#ffffff",gris:"#d5d8de",pr:"#a35f00",dk:"#c2185b",vide:"#e4e9f5",choix:"#ffe68a",implexe:"#6a35b0",partage:"#e6dbfa",centre:"#1c2430",sosa:"#4a5568",violet:"#6a35b0",ruban:"#1c2430",date:"#2f4a6d",accent:"#2f5d8a",panneau:"#ffffff",
  branches:["#d6e8fa","#d9efd6","#fbe6c9","#f6dbe6"]}};
// Les thèmes riches (themes.js) complètent cette table : mêmes clés de couleur, plus décor et polices.
for(const[id,r]of Object.entries(RICHES))THEMES[id]=r.palette;
// Décors fixes sans texte, embarqués dans la page.
const IMAGES=Object.fromEntries(Object.entries(DECORS).map(([n,b])=>{const i=new Image();i.src="data:image/jpeg;base64,"+b;return[n,i]}));
const PRET=Promise.all(Object.values(IMAGES).map(i=>i.decode().catch(()=>{})));
// Un thème décrit des couleurs et un remplissage par secteur. teinteBranche est le seul point qui choisit le
// remplissage d'une case nommée, à l'écran comme à l'export : une matière (image par secteur, avec « case » en
// repli) et un cadre pourront s'y ajouter sans toucher aux noms ni aux contours, qui restent calculés.
// Teinte d'une case nommée : celle de sa branche ; neutre pour les parents et pour une case commune à deux branches.
function teinteBranche(T,sosas,s,defaut){if(!T.branches)return defaut;
 const b=new Set((sosas.length?sosas:[s]).map(q=>{const g=Math.floor(Math.log2(q));return g<2?-1:(q>>(g-2))-4}));
 return b.size===1&&!b.has(-1)?T.branches[[...b][0]]:defaut}
const DEFAUTS={vue:"complete",generations:0,noms:"complets",theme:"clair",masquer:false,marques:true,titre:"",legende:true,texte:"",sousTitreMode:"auto",sousTitre:"",
 cartouche:false,cartouchePersonnes:true,cartoucheGenerations:true,cartouchePeriode:true,cartoucheTexte:false,cartoucheDate:false,
 format:"A4",largeur:500,hauteur:700,orientation:"portrait",haut:10,bas:10,gauche:10,droite:10,echelle:"page",diametre:180,
 mosaique:false,feuille:"A4",sens:"portrait",recouvrement:10,implexes:"ecran"};

// --- Polices : TrueType embarquées (DejaVu Sans, plus celles des thèmes), toutes locales --------
function fonte(b64){
const octets=Uint8Array.from(atob(b64),c=>c.charCodeAt(0)),dv=new DataView(octets.buffer),TABLES={};
for(let i=0;i<dv.getUint16(4);i++){const o=12+16*i;TABLES[String.fromCharCode(...octets.subarray(o,o+4))]=dv.getUint32(o+8)}
const UPM=dv.getUint16(TABLES.head+18),LONG=dv.getInt16(TABLES.head+50),NHM=dv.getUint16(TABLES.hhea+34),CMAP=new Map();
{const t=TABLES.cmap;for(let i=0;i<dv.getUint16(t+2);i++){const s=t+dv.getUint32(t+8+8*i);if(dv.getUint16(s)!==4)continue;
  const n=dv.getUint16(s+6)/2,fin=s+14,deb=fin+2*n+2,delta=deb+2*n,ro=delta+2*n;
  for(let k=0;k<n;k++){const a=dv.getUint16(deb+2*k),b=dv.getUint16(fin+2*k),d=dv.getUint16(delta+2*k),r=dv.getUint16(ro+2*k);
   for(let c=a;c<=b&&c<0xffff;c++){let g=r?dv.getUint16(ro+2*k+r+2*(c-a)):c;if(!r||g)g=(g+d)&0xffff;if(g)CMAP.set(c,g)}}
  break}}
const chasse=g=>dv.getUint16(TABLES.hmtx+4*Math.min(g,NHM-1));
const glyphe=ch=>CMAP.get(ch.codePointAt(0))??CMAP.get(63);
// Contour d'un glyphe en unités de police (y vers le haut), pour le SVG.
const TRACES=new Map();
function contour(g){
 if(TRACES.has(g))return TRACES.get(g);
 const debut=k=>LONG?dv.getUint32(TABLES.loca+4*k):2*dv.getUint16(TABLES.loca+2*k);
 let d="";const o=TABLES.glyf+debut(g);
 if(debut(g+1)>debut(g)){const n=dv.getInt16(o);
  if(n<0){let p=o+10,f;do{f=dv.getUint16(p);const sous=dv.getUint16(p+2);p+=4;let dx=0,dy=0;
     if(f&1){dx=dv.getInt16(p);dy=dv.getInt16(p+2);p+=4}else{dx=dv.getInt8(p);dy=dv.getInt8(p+1);p+=2}
     let m=[1,0,0,1];const f2=()=>{const v=dv.getInt16(p)/16384;p+=2;return v};
     if(f&8){const s=f2();m=[s,0,0,s]}else if(f&64){const a=f2();m=[a,0,0,f2()]}else if(f&128)m=[f2(),f2(),f2(),f2()];
     d+=contour(sous).replace(/(-?[\d.]+) (-?[\d.]+)/g,(_,x,y)=>num(m[0]*x+m[2]*y+dx)+" "+num(m[1]*x+m[3]*y+dy))}while(f&32)}
  else{const fins=[];for(let i=0;i<n;i++)fins.push(dv.getUint16(o+10+2*i));
   const total=fins[n-1]+1;let p=o+10+2*n;p+=2+dv.getUint16(p);const drap=[];
   while(drap.length<total){const f=octets[p++];drap.push(f);if(f&8)for(let r=octets[p++];r>0;r--)drap.push(f)}
   const coord=(court,meme)=>{let v=0;return drap.map(f=>{if(f&court){const u=octets[p++];v+=f&meme?u:-u}else if(!(f&meme)){v+=dv.getInt16(p);p+=2}return v})};
   const xs=coord(2,16),ys=coord(4,32);let i=0;
   for(const f of fins){const pts=[];for(;i<=f;i++)pts.push([xs[i],ys[i],drap[i]&1]);
    const mi=(a,b)=>[(a[0]+b[0])/2,(a[1]+b[1])/2,1];
    let k=pts.findIndex(q=>q[2]);if(k<0){pts.unshift(mi(pts[0],pts[pts.length-1]));k=0}
    const r=[...pts.slice(k),...pts.slice(0,k)];r.push(r[0]);
    d+=`M${r[0][0]} ${r[0][1]}`;
    for(let j=1;j<r.length;j++){const q=r[j];if(q[2]){d+=`L${q[0]} ${q[1]}`;continue}
     const s=r[j+1][2]?r[j+1]:mi(q,r[j+1]);d+=`Q${q[0]} ${q[1]} ${s[0]} ${s[1]}`;if(r[j+1][2])j++}
    d+="Z"}}}
 TRACES.set(g,d);return d}
return{octets,dv,TABLES,UPM,CMAP,chasse,glyphe,contour}}
const FONTES={dejavu:fonte(POLICE)},police=n=>FONTES[n]??=fonte(POLICES_THEMES[n]),CMAP=FONTES.dejavu.CMAP;
let COURANTE="dejavu";
// Un texte dont un caractère manque à la police du thème passe entier en DejaVu : aucun glyphe de remplacement.
const pour=(s,nom=COURANTE)=>nom!=="dejavu"&&[...s].every(ch=>police(nom).CMAP.has(ch.codePointAt(0)))?nom:"dejavu";
const largeur=(s,taille,f)=>{const F=police(pour(s,f));return[...s].reduce((l,ch)=>l+F.chasse(F.glyphe(ch)),0)*taille/F.UPM};

const num=v=>String(Math.round(v*1000)/1000);
const melange=(c,fond,a)=>"#"+[1,3,5].map(i=>Math.round(parseInt(c.substr(i,2),16)*a+parseInt(fond.substr(i,2),16)*(1-a)).toString(16).padStart(2,"0")).join("");

// --- Composition : primitives en millimètres, y vers le bas --------------------
// Arc en courbes de Bézier : net à tout grossissement.
function arc(cmds,cx,cy,r,a,b,premier){const n=Math.max(1,Math.ceil(Math.abs(b-a)/(Math.PI/2)-1e-9)),d=(b-a)/n,h=4/3*Math.tan(d/4)*r;
 const p=t=>[cx+r*Math.cos(t),cy+r*Math.sin(t)];cmds.push([premier?"M":"L",...p(a)]);
 for(let i=0;i<n;i++){const t=a+i*d,u=t+d,[x0,y0]=p(t),[x1,y1]=p(u);cmds.push(["C",x0-h*Math.sin(t),y0+h*Math.cos(t),x1+h*Math.sin(u),y1-h*Math.cos(u),x1,y1])}
 return cmds}
const cercle=(cx,cy,r)=>[...arc([],cx,cy,r,0,2*Math.PI,true),["Z"]];
const quartier=(cx,cy,r0,r1,a,b)=>{const c=arc([],cx,cy,r1,a,b,true);arc(c,cx,cy,r0,b,a,false);c.push(["Z"]);return c};
const rect=(x,y,w,h)=>[["M",x,y],["L",x+w,y],["L",x+w,y+h],["L",x,y+h],["Z"]];
const ligne=(x1,y1,x2,y2)=>[["M",x1,y1],["L",x2,y2]];

function lire(o){const v={...DEFAUTS,...o};
 if(o.texte&&!Object.hasOwn(o,"cartouche"))Object.assign(v,{cartouche:true,cartoucheTexte:true});
 for(const k of ["generations","largeur","hauteur","haut","bas","gauche","droite","diametre","recouvrement"])v[k]=Math.max(0,+v[k]||0);
 for(const k of ["largeur","hauteur"])v[k]=Math.min(5000,Math.max(50,v[k]));
 return v}

function composer(options){
 const o=lire(options);
 // Masquer depuis une page privée : mêmes fiches et filiations que le disque généré sans les vivants.
 const riche=RICHES[o.theme];COURANTE=riche?riche.police.noms:"dejavu";
 try{return o.masquer?enVueMasquee(()=>dessiner(o)):dessiner(o)}finally{COURANTE="dejavu"}}
function dessiner(o){
 const T=THEMES[o.theme]||THEMES.clair,etat=vueExport(o.masquer),riche=RICHES[o.theme]||null;
 const infos={avertissements:[],omis:0,abreges:0,minPt:0,absents:new Set()};
 let [W,H]=FORMATS[o.format]||[o.largeur,o.hauteur];
 if(FORMATS[o.format]&&o.orientation==="paysage")[W,H]=[H,W];
 const prims=[],utile={x:o.gauche,y:o.haut,w:W-o.gauche-o.droite,h:H-o.haut-o.bas};
 if(utile.w<20||utile.h<20)return{erreur:t("x_margins_too_large"),infos};
 // « rs », « tu » : fiche ou fait restreint, gardés à l'écran privé mais jamais dans une sortie masquée.
 const masque=i=>i>=0&&!!(N[i].m||(o.masquer&&(N[i].v||N[i].rs)));
 // INCONNU : case d'un parent attesté inconnu d'après un acte (#29).
 const INCONNU=-1;
 const qui=i=>i===INCONNU?t("attested_unknown"):masque(i)?t("living"):nomDe(N[i]);
 const annees=i=>i===INCONNU||masque(i)||(o.masquer&&N[i].tu)?"":N[i].y||"";
 const abrege=m=>m.length>1?m[0][0]+". "+m.at(-1):m[0];
 // Nom écrit hors des cases (centre, sous-titre) : suit aussi le réglage « Noms ». Vide s'il est masqué.
 const libre=i=>masque(i)?qui(i):o.noms==="masques"?"":o.noms==="abreges"?abrege(qui(i).split(/\s+/)):qui(i);
 const gmaxDispo=Math.max(3,Math.min(GMAX,R.length-1)),G=Math.min(gmaxDispo,o.generations?Math.max(3,o.generations):gmax);

 // Cases retenues selon la vue ; la sélection garde la branche de la case choisie, redressée vers le haut.
 const branche=o.vue==="selection"&&sel>1&&CASE.has(sel)&&prof(sel)<=G?sel:0;
 const dansBranche=s=>{if(!branche)return true;let a=s,b=branche;if(a<b)[a,b]=[b,a];while(a>b)a>>=1;return a===b&&s>=branche};
 let rot=0;if(branche){const[a,b]=angles(branche);rot=-Math.PI/2-(a+b)/2}
 // Vue regroupée des implexes, quand la page la propose : sa disposition est reprise telle quelle, à la profondeur
 // exportée. Une branche sélectionnée reste dessinée en Sosa classique.
 let D=null;
 if(!branche&&o.implexes!=="classique"&&typeof disposition==="function"){const avant=gmax;gmax=G;try{if(groupee())D=disposition()}finally{gmax=avant}}
 let cases;
 if(D)cases=D.cases;
 else{const l=[...CASE.keys()].filter(s=>s>1&&prof(s)<=G&&dansBranche(s));
  for(let s=2;s<2**(G+1);s++)if(!CASE.has(s)&&dansBranche(s))l.push(s);
  cases=l.map(s=>{const[a,b,g]=angles(s);return{s,sosas:CASE.has(s)?[s]:[],i:CASE.get(s),g,a:a+rot,b:b+rot}})}

 // Thème riche, vue complète : un couloir libre en haut reçoit les numéros de génération, qui ne couvrent ainsi
 // aucune case. La vue regroupée des implexes garde sa géométrie (rubans et bus), sans numéros.
 const entier=!branche&&o.vue==="complete",couloir=!!riche&&entier&&!D,demi=Math.max(R[G]*.032,R[0]*.36);
 if(couloir)cases=cases.map(c=>{const e=Math.asin(demi/((R[c.g-1]+R[c.g])/2)),haut=1.5*Math.PI,
   droite=(c.a+c.b)/2>haut,f=u=>droite?haut+e+(u-haut)*(Math.PI-e)/Math.PI:Math.PI/2+(u-Math.PI/2)*(Math.PI-e)/Math.PI;
  return{...c,a:f(c.a),b:f(c.b)}});

 // Parent attesté inconnu : sa case est normale, rien n'est dessiné au-delà. Une sortie masquée ne reprend pas
 // l'attestation portée par un vivant.
 const atteste=s=>etat.atteste(s)&&!(o.masquer&&masque(CASE.get(s>>1)));
 const ferme=s=>{for(let a=s>>1;a>1;a>>=1)if(atteste(a))return true;return false};
 const vides=cases.filter(c=>c.i===undefined&&ferme(c.s));
 const dansVide=(g,a)=>vides.some(c=>c.g===g&&((a-c.a+1e-9)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)<=c.b-c.a+2e-9);

 // Zone à représenter, en unités du disque. La vue cadrée reprend l'écran, sans le panneau latéral.
 let zone;
 if(o.vue==="cadree")zone=[(-innerWidth/2-px)/z,(-innerHeight/2+$("bandeau").offsetHeight-py)/z,(innerWidth/2-($("side").hidden||innerWidth<700?0:340)-px)/z,(innerHeight/2-py)/z];
 else if(branche){const pts=[];const[a,b]=angles(branche),r0=R[prof(branche)-1];
  for(let k=0;k<=24;k++){const u=a+(b-a)*k/24+rot;for(const r of [r0,R[G]])pts.push([r*Math.cos(u),r*Math.sin(u)])}
  zone=[Math.min(...pts.map(p=>p[0])),Math.min(...pts.map(p=>p[1])),Math.max(...pts.map(p=>p[0])),Math.max(...pts.map(p=>p[1]))]}
 else zone=[-R[G],-R[G],R[G],R[G]];
 if(riche&&entier)zone=zone.map(v=>v*riche.cadre);

 // En-tête (titre, contexte) et légende.
 const u=Math.max(.6,Math.min(utile.w/190,utile.h/277)),tTitre=(riche?8:6)*u,tInfo=2.9*u,pTitre=riche?riche.police.titre:"dejavu";
 const titre=o.titre.trim()||t("disk_title",{n:G}).toLocaleUpperCase();
 const centre=libre(CASE.get(1)),nomBranche=branche?libre(CASE.get(branche)):"";
 const vueTexte=o.vue==="cadree"?t("x_view_framed"):!branche?t("x_view_full"):nomBranche?t("x_view_branch",{n:branche,name:nomBranche}):t("x_view_branch_unnamed",{n:branche});
 const contexte=[...(centre?[t("x_center",{name:centre})]:[]),t("x_generations",{n:G}),vueTexte,...(D?[t("x_grouped")]:[])];
 const couper=(s,taille,max,f)=>{const largeur_=v=>largeur(v,taille,f),l=[];let c="";for(const m of s.split(/\s+/)){const e=c?c+" "+m:m;if(c&&largeur_(e)>max){l.push(c);c=m}else c=e}if(c)l.push(c);
  return l.map(v=>{if(largeur_(v)<=max)return v;while(v.length>1&&largeur_(v+"…")>max)v=v.slice(0,-1);return v+"…"})};
 const sousTitre=o.sousTitreMode==="libre"?o.sousTitre.trim():o.sousTitreMode==="aucun"?"":contexte.join(" · ");
 const entete=[...couper(titre,tTitre,utile.w-(riche?6*u:0),pTitre).map(s=>[s,tTitre,T.titre||T.encre,pTitre]),...couper(sousTitre,tInfo,utile.w-4).map(s=>[s,tInfo,T.hors||T.doux])];
 const hEntete=entete.reduce((h,e)=>h+e[1]*1.35,0)+2*u;
 const items=o.legende?[
  [t(o.marques?"x_legend_priority":"legend_priority"),o.marques?T.pr:null,etat.orange],
  [t(o.marques?"x_legend_check":"legend_check"),o.marques?T.dk:null,etat.rose],
  [t("legend_empty"),T.vide,etat.vide],[t("legend_unknown"),T.case,etat.inconnu],
  [t("legend_implex"),T.implexe,!!D&&etat.implexes],
  ...etat.filtresSansStatuts.map(s=>[s,null,true])
 ].filter(e=>e[2]).flatMap(([label,c])=>couper(label,tInfo,utile.w-4).map(s=>[s,c])):[];
 const lignesLegende=[[]];{let l=0;for(const[s,c]of items){const w=(c?tInfo*1.8:0)+largeur(s,tInfo)+tInfo*2;if(l+w>utile.w&&l){lignesLegende.push([]);l=0}lignesLegende.at(-1).push([s,c,w]);l+=w}}
 const hLegende=items.length?lignesLegende.length*tInfo*1.7+2*u:0;

 const lignesCartouche=[];
 if(o.cartouche){
  const individus=new Set(branche?[]:[CASE.get(1)]);
  for(const c of cases)if(c.i!==undefined&&(!etat.actif||c.sosas.some(s=>etat.retenu(s,c.i))))individus.add(c.i);
  if(o.cartouchePersonnes)lignesCartouche.push(t("x_cartouche_people",{n:nombre(individus.size)}));
  if(o.cartoucheGenerations)lignesCartouche.push(t("x_generations",{n:branche?G-prof(branche)+1:G}));
  if(o.cartouchePeriode){
   const valeurs=[],mois="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(" ");
   for(const i of individus)if(!masque(i)&&!(o.masquer&&N[i].tu))for(const d of [N[i].bd,N[i].dd]){
    if(!d)continue;
    const bornes=[...d.toUpperCase().matchAll(/\b(?:(\d{1,2})\s+)?(?:([A-Z]{3})\s+)?(\d{3,4})\b/g)];
    if(!bornes.length)continue;
    const codes=bornes.map(([,jour,nom,an])=>{const m=mois.indexOf(nom)+1;return [+an*512+(m||0)*32+(+jour||0),
      +an*512+(m||12)*32+(+jour||31)]});
    valeurs.push({de:Math.min(...codes.map(c=>c[0])),a:Math.max(...codes.map(c=>c[1])),d});
   }
   if(valeurs.length){
    const de=valeurs.reduce((a,b)=>a.de<=b.de?a:b),a=valeurs.reduce((a,b)=>a.a>=b.a?a:b);
    lignesCartouche.push(t("x_cartouche_period",{from:dateTexte(de.d),to:dateTexte(a.d)}));
   }
  }
  if(o.cartoucheTexte&&o.texte.trim())lignesCartouche.push(o.texte.trim());
  if(o.cartoucheDate)lignesCartouche.push(t("x_cartouche_date",{date:new Intl.DateTimeFormat(I18N[LANG].meta.locale).format(new Date())}));
 }
 const cartouche=lignesCartouche.flatMap(l=>couper(l,tInfo,utile.w-4));
 const hCartouche=cartouche.length?cartouche.length*tInfo*1.45+4*u:0;
 // Bulles du thème Comics : leur bande est réservée sous le disque, jamais dessus.
 const hBulles=riche?.bulles&&entier?Math.min(utile.w*.17,utile.h*.11):0;
 const cadre={x:utile.x,y:utile.y+hEntete,w:utile.w,h:utile.h-hEntete-hLegende-hCartouche-hBulles};
 if(cadre.h<20)return{erreur:t("x_margins_too_large"),infos};
 const zw=zone[2]-zone[0],zh=zone[3]-zone[1];
 const k=o.echelle==="diametre"?o.diametre/(2*R[G]):Math.min(cadre.w/zw,cadre.h/zh);
 if(!(k>0))return{erreur:t("x_margins_too_large"),infos};
 const cx=cadre.x+cadre.w/2-(zone[0]+zone[2])/2*k,cy=cadre.y+cadre.h/2-(zone[1]+zone[3])/2*k;
 const deborde=zw*k>cadre.w+.01||zh*k>cadre.h+.01;
 if(deborde)infos.avertissements.push(t("x_warn_overflow",{w:Math.round(zw*k),h:Math.round(zh*k)}));
 const clip=o.vue==="cadree"||deborde?[Math.max(cadre.x,cx+zone[0]*k),Math.max(cadre.y,cy+zone[1]*k),Math.min(cadre.x+cadre.w,cx+zone[2]*k),Math.min(cadre.y+cadre.h,cy+zone[3]*k)]:null;

 // Les éléments entièrement hors zone ne sont pas écrits dans le fichier.
 const visible=(x0,y0,x1,y1)=>!clip||(x1>=clip[0]&&x0<=clip[2]&&y1>=clip[1]&&y0<=clip[3]);
 const disque=[];
 const forme=(d,fill,stroke,w,tirets)=>{const xs=d.flatMap(c=>c.slice(1).filter((_,i)=>!(i%2))),ys=d.flatMap(c=>c.slice(1).filter((_,i)=>i%2));
  if(visible(Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)))disque.push({d,fill,stroke,w,tirets})};
 const texte=(s,taille,x,y,angle,color,dans=disque)=>{const w=largeur(s,taille);
  for(const ch of s)if(!CMAP.has(ch.codePointAt(0)))infos.absents.add(ch);
  if(dans===disque&&!visible(x-w/2,y-taille,x+w/2,y+taille))return;
  dans.push({t:s,taille,x,y,angle,color,f:pour(s)})};
 const noter=taille=>{const pt=taille*PT;if(!infos.minPt||pt<infos.minPt)infos.minPt=pt};
 // Nom : complet, puis prénom et patronyme, puis initiale ; réduit un peu avant d'être coupé.
 const ajuster=(i,taille,place)=>{const complet=qui(i);if(o.noms==="masques"&&i!==INCONNU&&!masque(i))return null;
  const mots=complet.split(/\s+/),court=mots.length>1&&!masque(i)?[mots[0][0]+". "+mots.at(-1)]:[];
  const essais=o.noms==="abreges"&&court.length?court:[complet,...(mots.length>2&&!masque(i)?[mots[0]+" "+mots.at(-1)]:[]),...court];
  let s=essais.find(e=>largeur(e,taille)<=place);
  if(s===undefined){s=essais.at(-1);const r=place/largeur(s,taille);taille*=Math.max(.75,r);
   if(r<.75){while(s.length>1&&largeur(s+"…",taille)>place)s=s.slice(0,-1);s+="…"}}
  if(s!==complet)infos.abreges++;
  return{s,taille}};
 const minimum=MIN_PT/PT,fin=Math.max(.08,Math.min(.5,k*1.2));
 const couper1=(s,taille,max)=>{if(largeur(s,taille)<=max)return s;while(s.length>1&&largeur(s+"…",taille)>max)s=s.slice(0,-1);return s+"…"};
 // Texte posé lettre à lettre le long d'un arc de rayon r centré sur l'angle m.
 const surArc=(s,taille,r,m,color,place)=>{if(!visible(cx+r*Math.cos(m)-place/2,cy+r*Math.sin(m)-place/2,cx+r*Math.cos(m)+place/2,cy+r*Math.sin(m)+place/2))return;
  const sens=Math.sin(m)>1e-9?-1:1,lettres=[],f=pour(s);let q=m-sens*largeur(s,taille,f)/r/2;
  for(const ch of s){const w=largeur(ch,taille,f),am=q+sens*w/r/2;if(!CMAP.has(ch.codePointAt(0)))infos.absents.add(ch);
   lettres.push({t:ch,x:cx+r*Math.cos(am),y:cy+r*Math.sin(am),angle:am+sens*Math.PI/2});q+=sens*w/r}
  noter(taille);disque.push({t:s,taille,color,lettres,f})};

 // Une case dont un chemin arrive par un ruban porte ses alertes à part, chemin par chemin.
 const aPart=c=>D&&(c.sosas.length>1||etat.arrivant(D).get(c)?.some(l=>!l.commun));
 const arrivantes=D?etat.jonctions(D):new Map(),bus=D?etat.familles(D):null;
 // Flèche de filiation, du parent (rayon r1) vers l'enfant (r0).
 const fleche=(m,r1,r0,coul,gras)=>{const h=r1-r0,u=Math.cos(m),v=Math.sin(m),p=Math.min(h*.4,2.6),haut=r1-h*.12,bas=r0+h*.12;
  const pt=(r,l=0)=>[cx+r*u-l*v,cy+r*v+l*u];
  forme([["M",...pt(haut)],["L",...pt(bas+p*.8)]],null,coul,fin*gras*1.5);
  forme([["M",...pt(bas)],["L",...pt(bas+p,p*.65)],["L",...pt(bas+p,-p*.65)],["Z"]],coul)};
 const peintes=[],retrait=riche?.9:1;
 for(const c of cases){let{s,sosas,i,g,a,b}=c,r0=R[g-1]*k,r1=R[g]*k;
  const prouve=i===undefined&&atteste(s);
  if(i===undefined&&!prouve&&ferme(s))continue;
  const cache=masque(i),suivi=sosas.some(q=>etat.lignes.has(q)),entrees=arrivantes.get(c),base=bus?.bases.has(c)?r0+(r1-r0)*bus.bases.get(c):entrees?r0+(r1-r0)*etat.BANDE:r0;
  // Une personne masquée n'est jamais mise en avant par un filtre : ni sa date ni son statut ne doivent se deviner.
  const vide=i===undefined&&!prouve,surligne=vide&&etat.vide&&etat.retenu(s,i);
  // Parent encore à rechercher : contour habituel, estompé comme une case écartée par un filtre.
  const garde=vide?surligne:!etat.actif||(!cache&&(sosas.length?sosas:[s]).some(q=>etat.retenu(q,i))),att=garde?1:.2;
  const teinte=c=>melange(c,T.fond,att);
  const marque=i!==undefined&&o.marques&&!cache&&!aPart(c)?enquete(s):{};
  let fond=surligne?T.vide:suivi?T.partage:vide||prouve?T.case:teinteBranche(T,sosas,s,T.case);
  if(etat.actif&&garde&&!vide)fond=T.choix;
  // Thème riche : la matière de la case est peinte à part ; seuls les états (filtre, partage, parent absent)
  // la recouvrent, et l'encre suit la matière.
  let encreCase=null;
  if(riche){const mat=riche.matiere(c),signal=surligne||suivi||(etat.actif&&garde&&!vide)?fond:null;
   if(!signal)encreCase=riche.encre(mat);
   peintes.push({s,g,a,b,r0,r1,mat,signal,voile:vide&&!surligne?.72:(1-att)*.9});
   if(suivi)forme(quartier(cx,cy,r0,r1,a,b),null,teinte(T.violet),fin*2.5)}
  else forme(quartier(cx,cy,r0,r1,a,b),teinte(fond),teinte(suivi?T.violet:T.trait),suivi?fin*2.5:fin);
  const encre=encreCase||T.encre,date=encreCase||T.date;
  {const petit=Math.min(r1-r0,(b-a)*r0),l=Math.max(.2,Math.min(2.2*k*4,petit*.07));let j=0;
   for(const[oui,c,pointille]of[[marque.pr&&etat.orange,T.pr,false],[marque.dk&&etat.rose,T.dk,true]]){if(!oui)continue;const d=l*(.8+1.6*j++),da=d/((r0+r1)/2);
    const q=quartier(cx,cy,r0+d,r1-d,a+da,b-da);forme(q,null,teinte(c),l,pointille?[l*3,l*1.5]:undefined)}}
  if(vide)continue;
  if(entrees)for(const l of entrees)if(l.commun&&!l.bus){const violet=l.sosas.some(q=>etat.lignes.has(q));
   if(violet)forme(arc([],cx,cy,r0+fin*2,l.commun[0]+.006,l.commun[1]-.006,true),null,teinte(T.violet),fin*4);
   fleche((l.commun[0]+l.commun[1])/2,base,r0,teinte(violet?T.violet:T.encre),violet?1.8:1)}
  const qc=prouve?INCONNU:i;
  const zone=bus?.textes.get(c);if(zone){a=zone.a??a;b=zone.b??b;r1=zone.haut*k}
  const bas=zone?.bas!==undefined?zone.bas*k:base,m=(a+b)/2,rm=(bas+r1)/2,arcL=rm*(b-a),ep=r1-bas,an=annees(qc);
  if(g<=4){const tp=ep*(zone?zone.bas!==undefined?.31:.24:.19),place=rm*Math.min(b-a,Math.PI*1.8)*.9*retrait;
   const nom=ajuster(qc,tp,place);if(!nom&&!an)continue;
   if(tp<minimum){infos.omis++;continue}
   const sens=Math.sin(m)>1e-9?-1:1,haut=an?sens*tp*.65:0;
   if(nom)surArc(nom.s,nom.taille,rm+haut,m,teinte(encre),place);
   if(an)surArc(an,tp*.85,nom?rm+haut-sens*tp*1.3:rm,m,teinte(date||encre),place);continue}
  const travers=arcL>ep,long=(travers?Math.min(arcL,2*rm*Math.sin(Math.min(b-a,1.6)/2)):ep)*.92*retrait,haut=travers?ep:arcL,taille=Math.min(ep*.17,haut*.62);
  if(o.noms==="masques"&&!prouve&&!masque(i)&&!an)continue;
  if(taille<minimum){infos.omis++;continue}
  const deux=haut>taille*2.3&&!!an,nom=ajuster(qc,taille,long);
  let q=m;if(travers)q+=Math.sin(m)>0?-Math.PI/2:Math.PI/2;else if(Math.cos(m)<0)q+=Math.PI;
  const x=cx+rm*Math.cos(m),y=cy+rm*Math.sin(m),dec=(s,d,tp,c)=>{noter(tp);texte(s,tp,x-Math.sin(q)*d,y+Math.cos(q)*d,q,teinte(c))};
  const lignes=[nom&&[nom.s,nom.taille,encre],an&&(deux||!nom)&&[an,taille,date||T.doux]].filter(Boolean);
  lignes.forEach(([s,tp,c],j)=>dec(s,(j-(lignes.length-1)/2)*1.2*taille,tp,c))}
 // Implexes : les chemins restés éloignés rejoignent la case unique par un ruban (même tracé qu'à l'écran).
 const arrivees=new Map();
 if(D){const traces=etat.routes(D,vides.length&&dansVide,G,1/k),libelles=[];
  for(const c of traces){const{l,ma,mb}=c,{sosas,vers}=l,att=etat.actif&&!sosas.some(q=>etat.retenu(q,vers.i))?.25:1;
   arrivees.set(l,mb);
   const depart=c.depart*k,piste=c.piste*k,fin2=c.fin*k,gros=Math.max(.35,c.hw*2*k);
   const d=arc([["M",cx+depart*Math.cos(ma),cy+depart*Math.sin(ma)]],cx,cy,piste,ma,mb,false);d.push(["L",cx+fin2*Math.cos(mb),cy+fin2*Math.sin(mb)]);
   const suivi=sosas.some(q=>etat.lignes.has(q));
   forme(d,null,melange(suivi?T.implexe:T.trait,T.fond,.55*att),gros);forme(d,null,melange(T.ruban,T.fond,att),Math.min(fin,gros*.35));
   forme(cercle(cx+depart*Math.cos(ma),cy+depart*Math.sin(ma),gros*.6),melange(T.ruban,T.fond,att));
   {const u=Math.cos(mb),v=Math.sin(mb),p=gros*1.7,r=fin2-p*.5,pt=(q,w)=>[cx+q*u-w*v,cy+q*v+w*u];
    forme([["M",...pt(r,0)],["L",...pt(r+p,p*.55)],["L",...pt(r+p,-p*.55)],["Z"]],melange(T.ruban,T.fond,att))}}
  // Libellés posés après tous les rubans, sur un fond qui interrompt leur propre trait.
  for(const c of traces){const txt=t("x_implex"),taille=Math.max(minimum,Math.min(c.hw*2*k*1.2,3.5*u)),long=largeur(txt,taille)+taille*.8,p=c.libelle(long/k,taille*.6/k);
   if(!p){infos.omis++;continue}
   const r=p.r*k,demi=long/r/2;forme(quartier(cx,cy,r-taille*.6,r+taille*.6,p.m-demi,p.m+demi),T.fond);surArc(txt,taille,r,p.m,T.encre,long)}
  }
 // Bus des couples communs, même géométrie qu’à l’écran.
 if(bus)for(const f of bus){
  const pt=(r,a)=>[cx+r*k*Math.cos(a),cy+r*k*Math.sin(a)];
  const force=e=>etat.actif&&!e.liens.some(l=>l.sosas.some(q=>etat.retenu(q,l.vers.i)))?.25:1,suit=e=>e.liens.some(l=>l.sosas.some(q=>etat.lignes.has(q)));
  const w=fin*3,trace=(d,c,fort,a)=>{forme(d,null,melange(c,T.fond,.25*a),w*(fort?4.4:3.6));forme(d,null,melange(c,T.fond,a),w*(fort?2.1:1.4))};
  const rayon=s=>[["M",...pt(s.r0,s.a)],...s.ponts.flatMap(q=>{const h=f.pont,d=1.33*h/q;
    return[["L",...pt(q-h,s.a)],["C",...pt(q-h,s.a+d),...pt(q+h,s.a+d),...pt(q+h,s.a)]]}),["L",...pt(s.r1,s.a)]],courbe=(a,b)=>arc([],cx,cy,f.r*k,a,b,true);
  const noeud=(r,a,c)=>{const d=Math.max(.7,fin*3.2),[X,Y]=pt(r,a),u=Math.cos(a),v=Math.sin(a),q=(i,j)=>[X+i*u-j*v,Y+i*v+j*u];
   forme([["M",...q(-d,-d)],["L",...q(d,-d)],["L",...q(d,d)],["L",...q(-d,d)],["Z"]],T.fond,c,fin*1.5)};
  const fort=Math.max(...f.enfants.map(force)),base=melange(T.trait,T.fond,fort);
  for(const s of f.raccords)trace(rayon(s),T.trait,0,fort);
  trace(courbe(f.lo,f.hi),T.trait,0,fort);
  for(const e of f.enfants){const o=force(e),c=suit(e)?T.violet:T.trait;
   if(suit(e))for(const s of f.raccords){trace(rayon(s),T.violet,1,o);trace(courbe(Math.min(s.a,e.pied),Math.max(s.a,e.pied)),T.violet,1,o)}
   // enfant sur l’anneau du couple : la branche remonte puis redescend sur son nom
   if(e.meme){trace(rayon(e.montee),c,suit(e),o);trace(arc([],cx,cy,e.r*k,Math.min(e.a,e.pied),Math.max(e.a,e.pied),true),c,suit(e),o)}
   trace(rayon(e.seg),c,suit(e),o);
   const p=Math.min(3.7,(e.r-e.bout)*k*.7)/k;
   forme([["M",...pt(e.bout,e.a)],["L",...pt(e.bout+p,e.a+p*.65/e.bout)],["L",...pt(e.bout+p,e.a-p*.65/e.bout)],["Z"]],melange(c,T.fond,o));
   noeud(f.r,e.pied,melange(c,T.fond,o))}
  for(const a of f.montants){noeud(f.r,a,base);noeud(f.haut,a,base)}}
 if(D){
  // Alerte limitée au chemin concerné : numéro(s), ★ prioritaire, ! à vérifier.
  const poses=[],boites=[];
  if(o.marques)for(const c of D.cases){if(!c.sosas.length||!aPart(c)||masque(c.i))continue;
   const entrees=etat.arrivant(D).get(c)||[],libres=c.sosas.filter(q=>!entrees.some(l=>l.sosas.includes(q)));
   for(const l of[...entrees,...libres.map(q=>({sosas:[q]}))]){
    const vus=l.sosas.filter(q=>{const e=enquete(q);return(e.pr||e.dk)&&(!etat.actif||etat.retenu(q,c.i))});if(!vus.length)continue;
    const pr=etat.orange&&vus.some(q=>enquete(q).pr),dk=etat.rose&&vus.some(q=>enquete(q).dk);if(!pr&&!dk)continue;const [a,b]=l.commun||[c.a,c.b],m=arrivees.has(l)?arrivees.get(l):(a+b)/2;
    const r0=R[c.g-1]*k,ep=R[c.g]*k-r0,coul=dk?T.dk:T.pr,txt=(pr?"★":"")+(dk?"!":""),taille=Math.max(minimum,Math.min(ep*.11,3.5*u));
    if(l.commun&&!l.bus)forme(arc([],cx,cy,r0+fin*3,a+.012,b-.012,true),null,coul,fin*4,dk?[fin*12,fin*6]:undefined);
    const p=l.repere,r=p?p.r*k:r0+taille*.85+fin*3,w=(largeur(txt,taille)+taille*.6)/2,h=taille*.75;
    // Sur une jonction directe, l'étiquette se range vers un bord pour laisser lire les numéros de la case.
    const am=p?p.a+p.cote*(w+fin*2)/r:l.commun?Math.min(m,a+(w+fin*4)/r):m,q=am+(Math.sin(am)>1e-9?-1:1)*Math.PI/2,
     rb=etat.ecarte(poses,r,am,2*w+fin*3,2*h+fin*3),x=cx+rb*Math.cos(am),y=cy+rb*Math.sin(am);
    if(rb!==r){const a0=p?p.a:am;forme([["M",cx+r*Math.cos(a0),cy+r*Math.sin(a0)],["L",x,y]],null,coul,fin*2)}
    const coin=(dx,dy)=>[x+dx*Math.cos(q)-dy*Math.sin(q),y+dx*Math.sin(q)+dy*Math.cos(q)];
    boites.push(()=>{forme([["M",...coin(-w,-h)],["L",...coin(w,-h)],["L",...coin(w,h)],["L",...coin(-w,h)],["Z"]],T.fond,coul,fin*3);
     noter(taille);texte(txt,taille,x,y,q,T.encre)})}}
  for(const f of boites)f()}
 // Repères : limites de génération, séparations des quatre grands-parents, numéros, centre.
 // Numéros de génération des thèmes riches : médaillons dans le couloir, hors de toute case.
 if(couloir)["I","II","III","IV","V","VI","VII","VIII","IX","X","XI","XII","XIII","XIV","XV"].slice(0,G).forEach((n,j)=>{
  const g=j+1,rm=(R[g-1]+R[g])/2*k,rayon=Math.min(demi*k*.82,(R[g]-R[g-1])*k*.4),y=cy-rm,f=pTitre,
   taille=Math.min(rayon*1.05,rayon*1.6/largeur(n,1,f));
  if(taille<minimum)return;
  forme(cercle(cx,y,rayon),riche.bulles?"#ffd23c":riche.palette.case,riche.bulles?"#15130f":riche.palette.trait,rayon*.16);
  noter(taille);disque.push({t:n,taille,x:cx,y,angle:0,color:T.centre,f:pour(n,f)})});
 if(!branche&&!riche){for(let g=1;g<=G;g++)for(const[a,b]of etat.hors(vides.filter(c=>c.g===g||c.g===g+1)))
   forme(arc([],cx,cy,R[g]*k,a,b,true),null,T.trait,g%5?fin:fin*2);
  if(!D)for(let q=0;q<4;q++){const a=q*Math.PI/2;for(let g=2;g<=G;g++)if(!dansVide(g,a))forme(ligne(cx+R[g-1]*k*Math.cos(a),cy+R[g-1]*k*Math.sin(a),cx+R[g]*k*Math.cos(a),cy+R[g]*k*Math.sin(a)),null,T.fond,fin*4)}
  for(let g=1;g<=G;g++){const ep=(R[g]-R[g-1])*k,taille=Math.min(ep*.16,5*u);if(taille<minimum||riche)continue;
   // En vue regroupée une case peut occuper le haut : le numéro va sur la séparation la plus proche.
   const haut=-Math.PI/2,ecart=a=>Math.abs(((a-haut)%(2*Math.PI)+3*Math.PI)%(2*Math.PI)-Math.PI);
   let bords=D?D.cases.filter(c=>c.g===g).map(c=>c.a):[];
   if(vides.length&&(bords.length?bords:[haut]).some(a=>dansVide(g,a)))bords=cases.filter(c=>c.g===g).map(c=>c.a).filter(a=>!dansVide(g,a));
   const r=(R[g-1]+R[g])/2*k,w=largeur(String(g),taille)+taille*.5;
   // le numéro ne se pose ni sur un bus ni sur une pointe de flèche
   if(D){const libre=a=>!etat.sousBus(D,g,a,w/2/r,taille*.9/k)&&!dansVide(g,a),dispo=bords.filter(libre);
    bords=dispo.length?dispo:[haut,...cases.filter(c=>c.g===g).map(c=>c.a)].filter(libre);
    // aucune place libre : mieux vaut un numéro en moins qu’une flèche cachée
    if(!bords.length)continue}
   const an=bords.length?bords.reduce((m,a)=>ecart(a)<ecart(m)?a:m):haut;if(dansVide(g,an))continue;
   const x=cx+r*Math.cos(an),y=cy+r*Math.sin(an);
   forme(rect(x-w/2,y-taille*.7,w,taille*1.4),T.fond,T.trait,fin);noter(taille);texte(String(g),taille,x,y,0,T.encre)}}
 if(!branche){const retenu=!etat.actif||(!masque(CASE.get(1))&&etat.retenu(1,CASE.get(1))),teinte=c=>melange(c,T.fond,retenu?1:.2);
  if(!riche)forme(cercle(cx,cy,R[0]*k),teinte(etat.actif&&retenu?T.choix:T.case),teinte(T.trait),fin*2);
  const moi=libre(CASE.get(1)).split(/\s+/).filter(Boolean);
  const rc=R[0]*k*(riche?riche.interieur:1);
  let tc=Math.min(rc*.3,...moi.map(w=>rc*1.7/largeur(w,1)),rc*1.6/(moi.length*1.25||1));
  infos.ptCases=infos.minPt;
  if(moi.length){if(tc<minimum){infos.omis++;infos.centreOmis=true}else{infos.ptCentre=tc*PT;noter(tc);moi.forEach((w,j)=>texte(w,tc,cx,cy+(j-(moi.length-1)/2)*tc*1.25,0,teinte(T.centre)))}}}

 const boiteClip=clip&&[clip[0],clip[1],clip[2]-clip[0],clip[3]-clip[1]],groupe=p=>boiteClip?{clip:boiteClip,prims:p}:{prims:p};
 if(!riche){prims.push({d:rect(0,0,W,H),fill:T.fond});prims.push(groupe(disque))}
 else{
  const decor=entier&&riche.decor?{...riche.decor,image:IMAGES[riche.decor.fichier]}:null;
  // Une branche seule n'a ni plateau ni cercles complets.
  const rond=(x,y,r)=>branche&&r>=R[0]*k*.5?[]:cercle(x,y,r);
  const scene={W,H,cx,cy,R0:R[0]*k,Rm:R[G]*k,rayons:R.slice(0,G+1).map(r=>r*k),cases:peintes,branche,clip:boiteClip,decor,outils:{quartier}};
  // Fond, décor et matières : la seule couche en image. Elle est peinte à la demande, à la définition voulue.
  const pxmm=cap=>Math.min(200/25.4,Math.sqrt(cap/(W*H))),memo={};
  prims.push({x:0,y:0,w:W,h:H,img:apercu=>{const e=pxmm(apercu?2.5e6:16e6);return memo[e]??=peindre(riche,scene,e)}});
  infos.dpiFond=Math.round(pxmm(16e6)*25.4);
  if(decor){infos.dpiDecor=Math.min(infos.dpiFond,Math.round(decor.rayon*25.4/scene.Rm));
   if(infos.dpiDecor<150)infos.avertissements.push(t("x_warn_decor",{dpi:infos.dpiDecor}))}
  if(entier&&riche.page)prims.push(...riche.page(scene));
  prims.push(groupe([...riche.contours(scene,peintes,rond).filter(p=>p.d.length),...disque]))}
 // Les plaques portent titre et légende sur les fonds illustrés : elles restent hors du disque.
 const plaque=(x,y,w,h)=>{const d=rect(x,y,w,h);prims.push({d:d.map(c=>[c[0],...c.slice(1).map((v,i)=>v+u*.8)]),fill:"#14110c"},{d,fill:T.bandeau,stroke:T.bord,w:.35*u})};
 let y=Math.max(utile.y,Math.max(cadre.y,cy+zone[1]*k)-hEntete);
 const milieu=W/2+(o.gauche-o.droite)/2;
 if(T.bandeau&&entete.length){const w=Math.min(utile.w-u,Math.max(...entete.map(e=>largeur(e[0],e[1],e[3])))+8*u);plaque(milieu-w/2,y,w,hEntete-1.4*u);
  // Cartouche d'éditeur inventé de la bande dessinée, seulement s'il reste de la place à gauche du titre.
  const cw=(hEntete-1.4*u)*.9,cx0=milieu-w/2-cw-2*u;
  if(riche?.bulles&&entier&&cx0>=utile.x){const h=hEntete-1.4*u;plaque(cx0,y,cw,h);
   ["SAGA","ARCHIVES","N° "+G].forEach((s,j)=>{const taille=Math.min(h*.24,cw*.86/largeur(s,1,pTitre)),f=pour(s,pTitre);
    prims.push({t:s,taille,x:cx0+cw/2,y:y+h*(.2+j*.3),angle:0,color:j?"#15130f":"#c9302c",f})})}}
 for(const[s,taille,c,f]of entete){y+=taille*1.35;prims.push({t:s,taille,x:milieu,y:y-taille*.68,angle:0,color:c,f:pour(s,f)});for(const ch of s)if(!CMAP.has(ch.codePointAt(0)))infos.absents.add(ch)}
 if(hBulles){
  const personnes=new Set([CASE.get(1),...cases.filter(c=>c.i!==undefined).map(c=>c.i)]).size;
  const textes=[t("x_burst_story"),t("x_burst_count",{n:nombre(personnes)}),centre&&!masque(CASE.get(1))?t("x_burst_name",{name:centre}):t("x_burst_hero")];
  const yb=H-o.bas-hLegende-hCartouche-hBulles/2;
  textes.forEach((txt,j)=>{const bx=utile.x+utile.w*(j*2+1)/6,ry=hBulles*.46,rx=Math.min(utile.w*.158,ry*3),a=germeBulle(j),d=[];
   for(let n=0;n<40;n++){const v=n*Math.PI/20,q=n%2?.86:.96+a()*.04;d.push([n?"L":"M",bx+rx*q*Math.cos(v),yb+ry*q*Math.sin(v)])}
   d.push(["Z"]);prims.push({d:d.map(c=>[c[0],...c.slice(1).map((v,i)=>v+u*.8)]),fill:"#14110c"},{d,fill:"#fff6e0",stroke:"#15130f",w:.4*u});
   const lignes=txt.split("|"),taille=Math.min(ry*1.25/(lignes.length*1.15),...lignes.map(l=>rx*1.45/largeur(l,1)));
   lignes.forEach((l,n)=>texte(l,taille,bx,yb+(n-(lignes.length-1)/2)*taille*1.15,0,"#15130f",prims))})}
 if(T.bandeau&&(items.length||cartouche.length))plaque(utile.x+u,H-o.bas-hLegende-hCartouche,utile.w-2*u,hLegende+hCartouche-u);
 if(cartouche.length){const yc=H-o.bas-hLegende-hCartouche;
  prims.push({d:rect(utile.x,yc,utile.w,hCartouche-u),stroke:T.trait,w:.2});
  for(const [i,s] of cartouche.entries())texte(s,tInfo,utile.x+utile.w/2,yc+2*u+tInfo*(.6+i*1.45),0,T.encre,prims)}
 if(items.length){let yl=H-o.bas-hLegende+2*u+tInfo*.85;
  for(const l of lignesLegende){let x=o.gauche+(utile.w-l.reduce((a,e)=>a+e[2],0))/2;
   for(const[s,c,w]of l){if(c)prims.push({d:rect(x,yl-tInfo*.6,tInfo*1.2,tInfo*1.2),fill:c,stroke:T.trait,w:.15});
    texte(s,tInfo,x+(c?tInfo*1.8:0)+largeur(s,tInfo)/2,yl,0,T.encre,prims);x+=w}
   yl+=tInfo*1.7}}
 if(infos.omis)infos.avertissements.push(t("x_warn_omitted",{n:infos.omis}));
 if(infos.abreges)infos.avertissements.push(t("x_warn_short",{n:infos.abreges}));
 if(infos.minPt&&infos.minPt<LISIBLE_PT)infos.avertissements.push(t("x_warn_small",{size:nombre(Math.round(infos.minPt*10)/10)}));
 if(infos.absents.size)infos.avertissements.push(t("x_warn_glyphs",{list:[...infos.absents].join(" ")}));
 return{W,H,prims,infos,theme:T,o,diametre:2*R[G]*k,generations:G,branche,groupe:!!D}}

const germeBulle=j=>{let g=1009+j*71;return()=>(g=g*16807%2147483647)/2147483647};
function peindre(riche,S,pxmm){
 const c=document.createElement("canvas");c.width=Math.round(S.W*pxmm);c.height=Math.round(S.H*pxmm);
 const k=c.getContext("2d");k.scale(c.width/S.W,c.height/S.H);
 riche.fond(k,S);
 k.save();if(S.clip){k.beginPath();k.rect(...S.clip);k.clip()}
 riche.disque(k,S);
 for(const q of S.cases){const voiler=(couleur,alpha)=>{k.beginPath();k.arc(S.cx,S.cy,q.r1,q.a,q.b);k.arc(S.cx,S.cy,q.r0,q.b,q.a,true);k.closePath();k.globalAlpha=alpha;k.fillStyle=couleur;k.fill();k.globalAlpha=1};
  if(q.signal)voiler(q.signal,.9);if(q.voile>.01)voiler(riche.palette.fond,q.voile)}
 if(!S.branche)riche.centre(k,S);
 k.restore();
 const url=c.toDataURL("image/jpeg",.92);
 if(url.length<100)throw new Error("canvas");
 const r={url,pw:c.width,ph:c.height};c.width=c.height=1;return r}

// Mosaïque : la même page finale, découpée en feuilles avec recouvrement, repères et règle témoin.
function mosaique(page){const o=page.o;let[w,h]=FORMATS[o.feuille]||FORMATS.A4;if(o.sens==="paysage")[w,h]=[h,w];
 const m=MARGE_FEUILLE,bande=14,uw=w-2*m,uh=h-2*m-bande,r=o.recouvrement;
 if(r>=Math.min(uw,uh)/2)return{erreur:t("x_overlap_too_large")};
 const col=Math.max(1,Math.ceil((page.W-r)/(uw-r)-1e-9)),lig=Math.max(1,Math.ceil((page.H-r)/(uh-r)-1e-9));
 if(col*lig>MAX_PAGES)return{erreur:t("x_too_many_pages",{n:col*lig})};
 const pages=[];
 for(let l=0;l<lig;l++)for(let c=0;c<col;c++){
  const x0=c*(uw-r),y0=l*(uh-r),lw=Math.min(uw,page.W-x0),lh=Math.min(uh,page.H-y0),n=l*col+c+1,p=[];
  const trait=(a,b,c2,d,col2="#000000",tirets)=>p.push({d:ligne(a,b,c2,d),stroke:col2,w:.2,tirets});
  // Repères de coupe hors du dessin, aux quatre angles de la partie utile.
  for(const X of [m,m+lw])for(const Y of [m,m+lh]){const sx=X===m?-1:1,sy=Y===m?-1:1;trait(X+sx*2,Y,X+sx*8,Y);trait(X,Y+sy*2,X,Y+sy*8)}
  // Limites du recouvrement avec les feuilles voisines.
  const aff=[];
  if(c>0)aff.push([m+r,m,m+r,m+lh]);if(c<col-1)aff.push([m+uw-r,m,m+uw-r,m+lh]);
  if(l>0)aff.push([m,m+r,m+lw,m+r]);if(l<lig-1)aff.push([m,m+uh-r,m+lw,m+uh-r]);
  // Règle témoin de 100 mm, à mesurer avant d'assembler.
  const yr=h-m-5;trait(m,yr,m+100,yr);for(let k=0;k<=10;k++)trait(m+10*k,yr-(k%5?1.2:2.4),m+10*k,yr);
  const ecrire=(s,x,y,taille)=>p.push({t:s,taille,x:x+largeur(s,taille)/2,y,angle:0,color:"#000000"});
  ecrire(t("x_ruler"),m,yr+3.6,2.3);
  const dispo=w-2*m-106-Math.min(30,col*4)-3;
  [t("x_sheet",{row:l+1,col:c+1,n,total:col*lig}),t("x_print_100"),t("x_assembled",{w:num(page.W),h:num(page.H)})]
   .forEach((s,j)=>ecrire(s,m+106,h-m-bande+4+j*3.6,Math.min(2.6,dispo/largeur(s,1))));
  // Plan d'assemblage : la feuille courante est pleine.
  const cote=Math.min(30/col,13/lig,4),gx=w-m-col*cote,gy=h-m-lig*cote;
  for(let a=0;a<lig;a++)for(let b=0;b<col;b++)p.push({d:rect(gx+b*cote,gy+a*cote,cote,cote),fill:a===l&&b===c?"#000000":"#ffffff",stroke:"#000000",w:.2});
  pages.push({W:w,H:h,prims:p,dessin:{x:m,y:m,w:lw,h:lh,dx:m-x0,dy:m-y0},apres:aff.map(a=>({d:ligne(...a),stroke:"#d0006f",w:.2,tirets:[2,1.5]}))})}
 return{pages,col,lig,w,h}}

// --- SVG ----------------------------------------------------------------------
const chemin=d=>d.map(c=>c[0]+c.slice(1).map(num).join(" ")).join("");
function svg(page,poster,apercu){
 const glyphes=new Map(),clips=[];
 const lettre=(ch,x,y,angle,taille,dx,f)=>{const F=police(f),g=F.glyphe(ch),id=f==="dejavu"?g:g+"-"+f,trace=F.contour(g);if(trace)glyphes.set(id,trace);const e=taille/F.UPM,c=Math.cos(angle),s=Math.sin(angle),by=taille*.36;
  return trace?`<use xlink:href="#g${id}" transform="matrix(${[c*e,s*e,s*e,-c*e].map(v=>+v.toPrecision(6)).join(" ")} ${num(x+c*dx-s*by)} ${num(y+s*dx+c*by)})"/>`:""};
 const ecrire=p=>{let corps="";const f=p.f||"dejavu";
  if(p.lettres)for(const l of p.lettres)corps+=lettre(l.t,l.x,l.y,l.angle,p.taille,-largeur(l.t,p.taille,f)/2,f);
  else{let dx=-largeur(p.t,p.taille,f)/2;for(const ch of p.t){corps+=lettre(ch,p.x,p.y,p.angle,p.taille,dx,f);dx+=largeur(ch,p.taille,f)}}
  return`<g fill="${p.color}">${corps}</g>`};
 const un=p=>{
  if(p.prims){const c=p.prims.map(un).join("");if(!p.clip)return c;const id="c"+clips.length;clips.push(`<clipPath id="${id}"><path d="${chemin(rect(...p.clip))}"/></clipPath>`);return`<g clip-path="url(#${id})">${c}</g>`}
  if(p.t!==undefined)return ecrire(p);
  if(p.img)return`<image x="${num(p.x)}" y="${num(p.y)}" width="${num(p.w)}" height="${num(p.h)}" preserveAspectRatio="none" xlink:href="${p.img(apercu).url}"/>`;
  return`<path d="${chemin(p.d)}" fill="${p.fill||"none"}"${p.stroke?` stroke="${p.stroke}" stroke-width="${num(p.w)}"`:""}${p.tirets?` stroke-dasharray="${p.tirets.map(num).join(" ")}"`:""}/>`};
 let corps="";
 if(poster){const v=page.dessin;clips.push(`<clipPath id="feuille"><path d="${chemin(rect(v.x,v.y,v.w,v.h))}"/></clipPath>`);
  corps=`<path d="${chemin(rect(0,0,page.W,page.H))}" fill="#ffffff"/><g clip-path="url(#feuille)"><g transform="translate(${num(v.dx)} ${num(v.dy)})">${poster.prims.map(un).join("")}</g></g>`+page.apres.map(un).join("")+page.prims.map(un).join("")}
 else corps=page.prims.map(un).join("");
 const defs=[...glyphes].map(([id,d])=>`<path id="g${id}" d="${d}"/>`).join("")+clips.join("");
 return`<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${num(page.W)}mm" height="${num(page.H)}mm" viewBox="0 0 ${num(page.W)} ${num(page.H)}"><defs>${defs}</defs>${corps}</svg>`}

// --- PDF ----------------------------------------------------------------------
function pdf(poster,feuilles){
 const polices=new Map(),images=new Map(),objets=[],nouveau=()=>objets.push(null);
 const employer=f=>{let p=polices.get(f);if(!p)polices.set(f,p={rang:polices.size+1,objet:nouveau(),utilises:new Map()});return p};
 const hex=(s,f)=>{const F=police(f),p=employer(f);return"<"+[...s].map(ch=>{const g=F.glyphe(ch);p.utilises.set(g,F.CMAP.has(ch.codePointAt(0))?ch:"?");return g.toString(16).padStart(4,"0")}).join("")+">"};
 const ressources=(noms,imgs)=>`/Font << ${noms.map(f=>`/F${polices.get(f).rang} ${polices.get(f).objet} 0 R`).join(" ")} >>`+(imgs.length?` /XObject << ${imgs.map(([n,o])=>`/${n} ${o} 0 R`).join(" ")} >>`:"");
 const image=p=>{const r=p.img();let v=images.get(r.url);if(!v){v={nom:"Im"+images.size,objet:nouveau(),r};images.set(r.url,v)}return v};
 const rgb=c=>[1,3,5].map(i=>num(parseInt(c.substr(i,2),16)/255)).join(" ");
 const dessiner=(prims,H)=>{const s=[],pt=(x,y)=>num(x)+" "+num(H-y);
  const trajet=d=>d.map(c=>c[0]==="Z"?"h":c[0]==="C"?`${pt(c[1],c[2])} ${pt(c[3],c[4])} ${pt(c[5],c[6])} c`:pt(c[1],c[2])+(c[0]==="M"?" m":" l")).join(" ");
  const mot=(txt,x,y,angle,taille,dx,f)=>{const c=Math.cos(angle),n=Math.sin(angle),by=taille*.36,code=hex(txt,f);
   s.push(`BT /F${employer(f).rang} ${num(taille)} Tf ${[c,-n,n,c].map(v=>+v.toFixed(6)).join(" ")} ${pt(x+c*dx-n*by,y+n*dx+c*by)} Tm ${code} Tj ET`)};
  const un=p=>{
   if(p.prims){s.push("q");if(p.clip)s.push(trajet(rect(...p.clip))+" W n");p.prims.forEach(un);s.push("Q");return}
   if(p.img){const v=image(p);s.push(`q ${num(p.w)} 0 0 ${num(p.h)} ${num(p.x)} ${num(H-p.y-p.h)} cm /${v.nom} Do Q`);return}
   if(p.t!==undefined){s.push(rgb(p.color)+" rg");const f=p.f||"dejavu";
    if(p.lettres)for(const l of p.lettres)mot(l.t,l.x,l.y,l.angle,p.taille,-largeur(l.t,p.taille,f)/2,f);else mot(p.t,p.x,p.y,p.angle,p.taille,-largeur(p.t,p.taille,f)/2,f);return}
   if(p.fill)s.push(rgb(p.fill)+" rg");if(p.stroke)s.push(`${rgb(p.stroke)} RG ${num(p.w)} w [${(p.tirets||[]).map(num).join(" ")}] 0 d`);
   s.push(trajet(p.d)+(p.fill&&p.stroke?" B":p.fill?" f":" S"))};
  prims.forEach(un);return s.join("\n")};
 const poser=(n,dict,flux)=>objets[n-1]=flux===undefined?[dict]:[`${dict.slice(0,-2)} /Length ${flux.length} >>`,flux];
 const catalogue=nouveau(),arbre=nouveau(),affiche=feuilles?nouveau():0;
 const kids=[],mm=`${PT} 0 0 ${PT} 0 0 cm\n`,boite=(w,h)=>`[0 0 ${num(w*PT)} ${num(h*PT)}]`;
 const page=(w,h,contenu,noms,imgs)=>{const p=nouveau(),f=nouveau();kids.push(p+" 0 R");poser(f,"<< >>",contenu);
  poser(p,`<< /Type /Page /Parent ${arbre} 0 R /MediaBox ${boite(w,h)} /Resources << ${ressources(noms,imgs)} >> /Contents ${f} 0 R >>`)};
 const toutes=()=>[...images.values()].map(v=>[v.nom,v.objet]);
 if(!feuilles){const c=mm+dessiner(poster.prims,poster.H);page(poster.W,poster.H,c,[...polices.keys()],toutes())}
 else{const dessin=dessiner(poster.prims,poster.H);
  poser(affiche,`<< /Type /XObject /Subtype /Form /BBox [0 0 ${num(poster.W)} ${num(poster.H)}] /Resources << ${ressources([...polices.keys()],toutes())} >> >>`,dessin);
  for(const f of feuilles){const v=f.dessin,c=`${mm}q ${num(v.x)} ${num(f.H-v.y-v.h)} ${num(v.w)} ${num(v.h)} re W n 1 0 0 1 ${num(v.dx)} ${num(f.H-v.dy-poster.H)} cm /P Do Q\n`+dessiner([...f.apres,...f.prims],f.H);
   page(f.W,f.H,c,[...polices.keys()],[["P",affiche]])}}
 for(const{r,objet}of images.values()){const flux=atob(r.url.slice(r.url.indexOf(",")+1));
  poser(objet,`<< /Type /XObject /Subtype /Image /Width ${r.pw} /Height ${r.ph} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode >>`,flux)}
 for(const[nomPolice,emploi]of polices){const{octets,dv,TABLES,UPM,chasse}=police(nomPolice),cid=nouveau(),desc=nouveau(),fichier=nouveau(),unicode=nouveau();
 const ech=v=>Math.round(v*1000/UPM),box=[36,38,40,42].map(i=>ech(dv.getInt16(TABLES.head+i)));
 const liste=[...emploi.utilises].sort((a,b)=>a[0]-b[0]),utf16=ch=>[...Array(ch.length)].map((_,i)=>ch.charCodeAt(i).toString(16).padStart(4,"0")).join("");
 let carte="/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /AS-UTF16 def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <ffff>\nendcodespacerange\n";
 for(let i=0;i<liste.length;i+=100){const l=liste.slice(i,i+100);carte+=`${l.length} beginbfchar\n`+l.map(([g,ch])=>`<${g.toString(16).padStart(4,"0")}> <${utf16(ch)}>`).join("\n")+"\nendbfchar\n"}
 carte+="endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend";
 const nom="/ASCOPE+"+(nomPolice==="dejavu"?"DejaVuSans":nomPolice);
 poser(emploi.objet,`<< /Type /Font /Subtype /Type0 /BaseFont ${nom} /Encoding /Identity-H /DescendantFonts [${cid} 0 R] /ToUnicode ${unicode} 0 R >>`);
 poser(cid,`<< /Type /Font /Subtype /CIDFontType2 /BaseFont ${nom} /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor ${desc} 0 R /CIDToGIDMap /Identity /W [${liste.map(([g])=>`${g} [${ech(chasse(g))}]`).join(" ")}] >>`);
 poser(desc,`<< /Type /FontDescriptor /FontName ${nom} /Flags 32 /FontBBox [${box.join(" ")}] /ItalicAngle 0 /Ascent ${box[3]} /Descent ${box[1]} /CapHeight 729 /StemV 80 /FontFile2 ${fichier} 0 R >>`);
 let police8="";for(let i=0;i<octets.length;i+=8192)police8+=String.fromCharCode.apply(null,octets.subarray(i,i+8192));
 poser(fichier,`<< /Length1 ${octets.length} >>`,police8);
 poser(unicode,"<< >>",carte);}
 poser(catalogue,`<< /Type /Catalog /Pages ${arbre} 0 R /ViewerPreferences << /PrintScaling /None >> >>`);
 poser(arbre,`<< /Type /Pages /Count ${kids.length} /Kids [${kids.join(" ")}] >>`);
 // Chaque caractère du document vaut un octet : les positions de la table de références sont exactes.
 let doc="%PDF-1.6\n%\xe2\xe3\xcf\xd3\n";const pos=[];
 objets.forEach(([dict,flux],i)=>{pos.push(doc.length);doc+=`${i+1} 0 obj\n${dict}\n`+(flux===undefined?"":`stream\n${flux}\nendstream\n`)+"endobj\n"});
 const x=doc.length;doc+=`xref\n0 ${objets.length+1}\n0000000000 65535 f \n`+pos.map(p=>String(p).padStart(10,"0")+" 00000 n \n").join("")+`trailer\n<< /Size ${objets.length+1} /Root ${catalogue} 0 R >>\nstartxref\n${x}\n%%EOF\n`;
 return Uint8Array.from(doc,c=>c.charCodeAt(0))}

// Point d'entrée commun à la boîte de dialogue et à outils/exporter.py.
function produire(options){const page=composer(options);if(page.erreur)return page;
 let m=null;if(page.o.mosaique){m=mosaique(page);if(m.erreur)return{erreur:m.erreur,infos:page.infos}}
 return{page,mosaique:m,infos:page.infos,
  svg:()=>svg(page),
  feuilles:apercu=>m?m.pages.map(f=>svg(f,page,apercu)):[svg(page,null,apercu)],
  pdf:()=>pdf(page,m&&m.pages)}}
// Plus grand nombre de couronnes dont le plus petit texte reste lisible sur le support choisi.
function conseiller(options){for(let g=Math.max(3,Math.min(GMAX,R.length-1));g>=3;g--){const p=composer({...options,generations:g});
  if(p.erreur)return null;const pt=p.infos.ptCases??p.infos.minPt;
  // Le nom central, trop petit ou omis, ne disqualifie aucune profondeur : il est signalé à part.
  if(p.infos.omis===(p.infos.centreOmis?1:0)&&(!pt||pt>=LISIBLE_PT))return{generations:g,minPt:pt,centreOmis:!!p.infos.centreOmis,
   centre:p.infos.ptCentre<LISIBLE_PT?p.infos.ptCentre:0}}return null}
window.AncestorExport={produire,conseiller,formats:FORMATS,defauts:DEFAUTS,pret:PRET};

// --- Boîte de dialogue ----------------------------------------------------------
document.head.insertAdjacentHTML("beforeend",`<style>
#exporter{width:min(1100px,96vw);height:92vh;max-height:92vh;padding:0;background:#04102a;color:#eafcff;border:1px solid #6fe3ff88;border-radius:6px}
#exporter[open]{display:flex}#exporter::backdrop{background:#000b}
#x-reglages{width:330px;flex:none;overflow:auto;padding:12px;border-right:1px solid #6fe3ff33;box-sizing:border-box}
#x-reglages label{display:flex;justify-content:space-between;align-items:center;gap:8px;margin:5px 0}
#x-reglages input[type=text],#x-reglages input[type=number],#x-reglages select{width:150px;flex:none;box-sizing:border-box;background:#02040c;color:#eafcff;border:1px solid #6fe3ff55;border-radius:3px;padding:3px 6px;font:inherit}
#x-reglages input[type=checkbox]{width:auto}#x-reglages fieldset{border:1px solid #6fe3ff33;margin:8px 0;padding:4px 8px}
#x-droite{flex:1;display:flex;flex-direction:column;min-width:0;padding:12px;box-sizing:border-box}
#x-apercu{flex:1;min-height:0;display:flex;gap:10px;overflow:auto;align-items:center;justify-content:center;background:#29313d}
#x-apercu img{max-width:100%;max-height:100%;box-shadow:0 0 12px #000;background:#fff}
#x-apercu.grille{flex-wrap:wrap;align-content:flex-start}#x-apercu.grille img{max-height:45%}
#x-infos{margin:8px 0;max-height:120px;overflow:auto}#x-infos .alerte{color:#ffab2e}
@media(max-width:700px){#exporter[open]{flex-direction:column;overflow:auto}#x-reglages{width:100%;overflow:visible}#x-droite{flex:none;height:75vh}}
#impression{display:none}
@media print{body>*{display:none!important}body{background:#fff;overflow:visible;margin:0}body>#impression{display:block!important}#impression svg{display:block;break-after:page}#impression svg:last-child{break-after:auto}}
</style><style id="x-page"></style>`);
const champs=[
 ["vue","x_view",[["complete","x_view_full"],["cadree","x_view_framed"],["selection","x_view_selection"]]],
 ["generations","x_depth","nombre"],["noms","x_names",[["complets","x_names_full"],["abreges","x_names_short"],["masques","x_names_hidden"]]],
 ["theme","x_theme",[["clair","x_theme_light"],["nuit","x_theme_night"],["parchemin","x_style_parchment"],["bleuplan","x_style_blueprint"],["noiror","x_style_gold"],["branches","x_style_branches"],...Object.entries(RICHES).map(([id,r])=>[id,r.nom])]],
 ["implexes","x_implexes",[["ecran","x_grouped"],["classique","x_classic"]]],
 ["masquer","x_hide_living","case"],["marques","x_marks","case"],["legende","x_legend","case"],
 ["titre","x_title","texte"],["sousTitreMode","x_subtitle",[["auto","x_subtitle_auto"],["libre","x_subtitle_custom"],["aucun","x_subtitle_none"]]],
 ["sousTitre","x_subtitle_custom","texte"],["cartouche","x_cartouche","case"],
 ["cartouchePersonnes","x_cartouche_people_option","case"],["cartoucheGenerations","x_depth","case"],
 ["cartouchePeriode","x_cartouche_period_option","case"],["cartoucheTexte","x_note","case"],["cartoucheDate","x_cartouche_date_option","case"],
 ["texte","x_note","texte"],
 ["format","x_format",[...Object.keys(FORMATS).map(f=>[f,f==="abribus"?"x_format_busstop":null]),["perso","x_custom"]]],
 ["largeur","x_width","nombre"],["hauteur","x_height","nombre"],
 ["orientation","x_orientation",[["portrait","x_portrait"],["paysage","x_landscape"]]],
 ["haut","x_margin_top","nombre"],["bas","x_margin_bottom","nombre"],["gauche","x_margin_left","nombre"],["droite","x_margin_right","nombre"],
 ["echelle","x_scale",[["page","x_fit"],["diametre","x_fixed"]]],["diametre","x_diameter","nombre"],
 ["mosaique","x_tiles","case"],["feuille","x_sheet_format",[["A4",null],["A3",null]]],["sens","x_sheet_orientation",[["portrait","x_portrait"],["paysage","x_landscape"]]],["recouvrement","x_overlap","nombre"]];
const champ=([k,cle,type])=>{const v=DEFAUTS[k];const e=type==="case"?`<input type="checkbox" name="${k}"${v?" checked":""}>`:type==="nombre"?`<input type="number" name="${k}" min="0" value="${v}">`:type==="texte"?`<input type="text" name="${k}" maxlength="200">`:
 `<select name="${k}">${type.map(([val,c])=>`<option value="${val}"${c?` data-i18n="${c}"`:""}>${c?"":val.replace("x"," × ")}${/^\d+x\d+$/.test(val)?" cm":""}</option>`).join("")}</select>`;
 return`<label data-champ="${k}"><span data-i18n="${cle}"></span> ${e}</label>`};
document.body.insertAdjacentHTML("beforeend",`<dialog id="exporter" aria-labelledby="x-h"><form id="x-reglages"><h3 id="x-h" data-i18n="x_dialog"></h3>${champs.map(champ).join("")}<p class="d" data-i18n="x_free_text_warning"></p></form>
<div id="x-droite"><div id="x-apercu"></div><div id="x-infos" role="status"></div><div><button id="x-pdf" data-i18n="x_pdf"></button> <button id="x-svg" data-i18n="x_svg"></button> <button id="x-imprimer" data-i18n="x_print"></button> <button id="x-fermer" data-i18n="close"></button></div></div></dialog><div id="impression"></div>`);
document.querySelector("#aide").insertAdjacentHTML("beforebegin",`<button id="x-ouvrir" data-i18n="x_open"></button>`);
const boite=$("exporter"),formulaire=$("x-reglages"),el=k=>formulaire.elements[k];
const reglages=()=>Object.fromEntries(champs.map(([k,,type])=>[k,type==="case"?el(k).checked:el(k).value]));
let courant=null,urls=[],attente=0;
function apercu(){
 const o=reglages();
 for(const k of ["cartouchePersonnes","cartoucheGenerations","cartouchePeriode","cartoucheTexte","cartoucheDate"])
  formulaire.querySelector('[data-champ="'+k+'"]').style.display=o.cartouche?"":"none";
 formulaire.querySelector('[data-champ="sousTitre"]').style.display=o.sousTitreMode==="libre"?"":"none";
 formulaire.querySelector('[data-champ="texte"]').style.display=o.cartouche&&o.cartoucheTexte?"":"none";
 for(const[k,oui]of[["largeur",o.format==="perso"],["hauteur",o.format==="perso"],["orientation",o.format!=="perso"],["diametre",o.echelle==="diametre"],["implexes",typeof disposition==="function"&&groupee()],["feuille",o.mosaique],["sens",o.mosaique],["recouvrement",o.mosaique]])
  formulaire.querySelector(`[data-champ="${k}"]`).style.display=oui?"":"none";
 courant=produire(o);urls.forEach(URL.revokeObjectURL);urls=[];const zone=$("x-apercu"),infos=$("x-infos");zone.innerHTML="";infos.innerHTML="";
 for(const b of ["x-pdf","x-svg","x-imprimer"])$(b).disabled=!!courant.erreur;
 const dire=(s,alerte)=>{const p=document.createElement("div");p.textContent=s;if(alerte)p.className="alerte";infos.append(p)};
 if(courant.erreur)return dire(courant.erreur,true);
 const{page,mosaique:m}=courant;
 zone.className=m?"grille":"";
 // Sur un appareil à court de mémoire, la couche image peut échouer : on le dit au lieu de laisser un aperçu vide.
 try{for(const s of courant.feuilles(true).slice(0,24)){const img=new Image();img.alt=t("x_preview");urls.push(img.src=URL.createObjectURL(new Blob([s],{type:"image/svg+xml"})));zone.append(img)}}
 catch{dire(t("x_image_failed"),true)}
 dire(t("x_dimensions",{w:num(page.W),h:num(page.H),d:Math.round(page.diametre)}));
 if(m)dire(t("x_tiles_summary",{n:m.pages.length,cols:m.col,rows:m.lig,w:num(page.W),h:num(page.H)}));
 if(page.infos.minPt)dire(t("x_smallest",{size:nombre(Math.round(page.infos.minPt*10)/10)}));
 if(o.vue==="selection"&&!page.branche)dire(t("x_no_selection"),true);
 // Couronnes hors centre : la dernière en compte 2 puissance n, soit la génération n + 1 avec la personne centrale.
 dire(t("x_outer_ring",{n:nombre(2**page.generations),g:page.generations+1}));
 const conseil=conseiller(o);
 const pt=v=>nombre(Math.floor(v*10)/10);
 if(!conseil)dire(t("x_advised_none"),true);
 else{dire(t("x_advised",{n:conseil.generations,size:pt(conseil.minPt)}));
  if(conseil.generations!==page.generations){const b=document.createElement("button");b.type="button";b.id="x-conseil";b.textContent=t("x_advised_apply");b.onclick=()=>{el("generations").value=conseil.generations;apercu()};infos.lastChild.append(" ",b)}
  if(conseil.centre)dire(t("x_advised_centre",{size:pt(conseil.centre)}),true);
  if(conseil.centreOmis)dire(t("x_advised_centre_omitted"),true)}
 if(RICHES[o.theme]){if(page.groupe)dire(t("x_rich_implex"));
  dire(t("x_raster",{dpi:page.infos.dpiFond}));if(page.infos.dpiDecor)dire(t("x_raster_decor",{dpi:page.infos.dpiDecor}))}
 for(const a of page.infos.avertissements)dire(a,true);
 if(page.infos.omis||page.infos.minPt&&page.infos.minPt<LISIBLE_PT)dire(t("x_advice"),true)}
const bientot=()=>{clearTimeout(attente);attente=setTimeout(apercu,150)};
function telecharger(donnees,type,nom){const a=document.createElement("a"),u=URL.createObjectURL(new Blob([donnees],{type}));a.href=u;a.download=nom;a.click();setTimeout(()=>URL.revokeObjectURL(u),10000)}
$("x-ouvrir").onclick=()=>{el("generations").value=gmax;
 // Chaque ouverture repart du style affiché ; un autre thème peut être choisi pour cette sortie.
 el("theme").value=STYLE_ID;boite.showModal();apercu()};
$("x-fermer").onclick=()=>boite.close();
formulaire.oninput=bientot;formulaire.onsubmit=e=>e.preventDefault();
const rafraichir=()=>{clearTimeout(attente);apercu()};
const nomFichier=()=>"ancestorscope-"+(FORMATS[courant.page.o.format]?courant.page.o.format:`${num(courant.page.W)}x${num(courant.page.H)}mm`);
// Le fond d'un thème riche se peint à la demande, en grand : si le navigateur n'y parvient pas, aucun fichier
// n'est produit et rien n'est imprimé ; on le dit.
function sortir(action){rafraichir();if(courant.erreur)return;try{action()}catch{const p=document.createElement("div");p.className="alerte";p.setAttribute("role","alert");p.textContent=t("x_image_failed");$("x-infos").prepend(p);$("x-infos").scrollTop=0}}
$("x-pdf").onclick=()=>sortir(()=>telecharger(courant.pdf(),"application/pdf",nomFichier()+(courant.mosaique?"-mosaique":"")+".pdf"));
// Le SVG est toujours le dessin complet au format final ; la mosaïque se télécharge en PDF multipage.
$("x-svg").onclick=()=>sortir(()=>telecharger(courant.svg(),"image/svg+xml",nomFichier()+".svg"));
$("x-imprimer").onclick=()=>sortir(()=>{const p=courant.mosaique?courant.mosaique.pages[0]:courant.page,feuilles=courant.feuilles().join("");
 $("x-page").textContent=`@page{size:${num(p.W)}mm ${num(p.H)}mm;margin:0}`;$("impression").innerHTML=feuilles;boite.close();print()});
addEventListener("afterprint",()=>{$("impression").innerHTML=""});
// --- Style de l'écran (#90) -----------------------------------------------------
// La page est écrite aux couleurs « nuit » : un autre style les traduit, dans les feuilles de style et sur le canevas.
// La géométrie, les textes et le masquage ne changent pas. Seul le nom du style est mémorisé sur l'appareil.
const STYLES=[["nuit","x_theme_night"],["parchemin","x_style_parchment"],["bleuplan","x_style_blueprint"],["noiror","x_style_gold"],["branches","x_style_branches"],...Object.entries(RICHES).map(([id,r])=>[id,r.nom])];
const DE_NUIT={fond:["02040c","101820"],panneau:["04102a","1a232f","29313d"],case:["0a2a4a"],partage:["3a2466"],choix:["254762"],encre:["a9bdce","eafcff","f3f4f6","c0f5ff"],
 centre:["b7cad7"],sosa:["bbaad9"],doux:["8fb4cc","a5adba","9fb4c8"],trait:["5ec1d9","79adbf","8fb0f0","4a5568"],violet:["9d77d9"],implexe:["b98cff","c9a2ff"],accent:["6fe3ff","7cc4ff"],
 pr:["ffab2e"],dk:["ff5fa2","ff6b6b"],ruban:["cbc4d9"],vide:["4a68b0","5b78b8"],leger:["3a4554","0c2450","1b1447","06303f"]};
let couleurs=null;
const traduire_=v=>couleurs&&typeof v==="string"?v.replace(/#([0-9a-f]{6})/gi,(m,h)=>couleurs[h.toLowerCase()]||m):v;
for(const p of ["fillStyle","strokeStyle","shadowColor"]){const d=Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype,p);
 Object.defineProperty(x,p,{configurable:true,get(){return d.get.call(this)},set(v){d.set.call(this,traduire_(v))}})}
// Fonds dessinés par le code : grain du papier, quadrillage du plan, reflet doré.
function peindreFond(id,T,k,W,H){let g=11;const alea=()=>(g=g*16807%2147483647)/2147483647;
 k.fillStyle=T.fond;k.fillRect(0,0,W,H);
 const halo=(c)=>{const d=k.createRadialGradient(W*.4,H*.5,0,W*.4,H*.5,Math.max(W,H)*.7);d.addColorStop(0,c);d.addColorStop(1,c+"00");k.fillStyle=d;k.fillRect(0,0,W,H)};
 if(id==="parchemin"){halo("#fff8e4");for(let i=0;i<W*H/300;i++){k.fillStyle=`rgba(110,80,30,${.03+alea()*.1})`;k.fillRect(alea()*W,alea()*H,alea()<.05?2:1,1)}}
 if(id==="bleuplan"){for(let v=0,n=0;v<Math.max(W,H);v+=24,n++){k.fillStyle=`rgba(200,225,255,${n%5?.06:.14})`;k.fillRect(v,0,1,H);k.fillRect(0,v,W,1)}}
 if(id==="noiror")halo("#2a2112")}
function regles(){return[...document.querySelectorAll("style")].filter(e=>e.id!=="style-choisi")}
function appliquerStyle(id){
 if(!STYLES.some(s=>s[0]===id))id="nuit";
 const T=THEMES[id];STYLE_ID=id;
 couleurs=id==="nuit"?null:Object.fromEntries(Object.entries(DE_NUIT).flatMap(([cle,l])=>l.map(h=>[h,T[cle]])));
 STYLE_FOND=couleurs&&((k,W,H)=>peindreFond(id,T,k,W,H));
 STYLE_CASE=(sosas,s,defaut)=>teinteBranche(T,sosas,s,defaut);
 for(const e of regles()){e._nuit??=e.textContent;const v=traduire_(e._nuit);if(e.textContent!==v)e.textContent=v}
 let sup=$("style-choisi");if(!sup){sup=document.createElement("style");sup.id="style-choisi";document.head.append(sup)}
 // Couleurs posées en ligne (cases à cocher des filtres, statistiques) et contrôles natifs.
 sup.textContent=couleurs?Object.entries(couleurs).map(([h,c])=>`[style*="--c:#${h}"]{--c:${c}!important}`).join("")+
  `#stats b{color:${T.encre}!important}#side{color-scheme:${["parchemin","branches","laiton","vitrail","comics"].includes(id)?"light":"dark"}}`:"";
 $("style").value=id;$("voir-affiche").hidden=!RICHES[id];draw()}
document.querySelector("#lang").closest("label").insertAdjacentHTML("beforebegin",'<label><span data-i18n="x_style"></span> <select id="style"></select></label>');
const listeStyles=()=>{const s=$("style"),v=s.value||STYLE_ID;s.innerHTML=STYLES.map(([id,cle])=>`<option value="${id}">${esc(t(cle))}</option>`).join("");s.value=v;
 s.previousElementSibling.textContent=t("x_style")};
// Dans le cadre isolé du site et du fichier autonome, le disque n'a aucun stockage : il confie le seul nom
// du style à la page hôte, qui le lui rend avec chaque disque. Ouvert seul, il le garde lui-même.
const ENCADRE=location.href==="about:srcdoc"&&parent!==window;
// --- Visualisation artistique (#90) : l'affiche du thème, composée par le même moteur que l'export. Le disque
// de recherche reste intact derrière elle : sélection, filtres, zoom et profondeur sont retrouvés au retour.
document.querySelector("#lang").closest("label").insertAdjacentHTML("beforebegin",'<button id="voir-affiche" data-i18n="x_view_poster" hidden></button>');
document.body.insertAdjacentHTML("beforeend",'<dialog id="affiche" aria-labelledby="affiche-retour"><div id="affiche-barre"><button id="affiche-retour" data-i18n="x_back_search"></button> <select id="affiche-theme"></select> <button id="affiche-zoom" data-i18n="x_poster_zoom"></button> <button id="affiche-imprimer" data-i18n="x_open"></button></div><div id="affiche-vue"><img id="affiche-image" alt=""></div></dialog>');
document.head.insertAdjacentHTML("beforeend",`<style id="style-affiche">#affiche{position:fixed;inset:0;width:100vw;height:100vh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#111;color:#eee}
#affiche[open]{display:flex;flex-direction:column}#affiche-barre{display:flex;gap:8px;flex-wrap:wrap;padding:8px}#affiche-vue{flex:1;min-height:0;overflow:auto;text-align:center}
#affiche-image{width:100%;height:100%;object-fit:contain}#affiche.grand #affiche-image{width:260%;height:auto}</style>`);
const affiche=$("affiche");let urlAffiche="";
function montrerAffiche(){
 const id=RICHES[STYLE_ID]?STYLE_ID:"";if(!id)return;
 $("affiche-theme").innerHTML=Object.entries(RICHES).map(([v,r])=>`<option value="${v}">${esc(t(r.nom))}</option>`).join("");$("affiche-theme").value=id;
 if(!affiche.open)affiche.showModal();
 // Page à la forme de la fenêtre, grand côté d'un A1 : les petits noms restent présents et se lisent en agrandissant.
 const r=Math.max(.5,Math.min(2,innerWidth/Math.max(1,innerHeight-50))),cote=841;
 const p=produire({...DEFAUTS,theme:id,format:"perso",largeur:r<1?cote*r:cote,hauteur:r<1?cote:cote/r,generations:gmax,legende:false});
 if(p.erreur){$("affiche-image").removeAttribute("src");return}
 let svg_;try{svg_=p.feuilles(true)[0]}catch{$("affiche-image").removeAttribute("src");$("affiche-image").alt=t("x_image_failed");return}
 URL.revokeObjectURL(urlAffiche);urlAffiche=URL.createObjectURL(new Blob([svg_],{type:"image/svg+xml"}));
 $("affiche-image").src=urlAffiche;$("affiche-image").alt=t("x_view_poster")}
$("voir-affiche").onclick=()=>PRET.then(montrerAffiche);
$("affiche-retour").onclick=()=>affiche.close();
$("affiche-zoom").onclick=()=>affiche.classList.toggle("grand");
$("affiche-image").onclick=()=>affiche.classList.toggle("grand");
$("affiche-imprimer").onclick=()=>{affiche.close();$("x-ouvrir").click()};
$("affiche-theme").onchange=e=>{choisirStyle(e.target.value);montrerAffiche()};
affiche.addEventListener("close",()=>{affiche.classList.remove("grand");$("affiche-image").removeAttribute("src");URL.revokeObjectURL(urlAffiche)});
const choisirStyle=id=>{appliquerStyle(id);
 if(ENCADRE)parent.postMessage({type:"ancestorscope-style",style:STYLE_ID},"*");
 else try{localStorage.setItem("ancestorscope-style",STYLE_ID)}catch{}};
// Choisir un thème riche ouvre son affiche ; le fermer ramène à la recherche, aux couleurs du même thème.
$("style").onchange=e=>{choisirStyle(e.target.value);if(RICHES[STYLE_ID])PRET.then(montrerAffiche)};
if(ENCADRE)addEventListener("message",e=>{
 if(e.source===parent&&e.origin==="null"&&e.data?.type==="ancestorscope-pilote"&&typeof e.data.style==="string"&&e.data.style!==STYLE_ID)appliquerStyle(e.data.style)});
RENDUS.push(listeStyles);

RENDUS.push(()=>{for(const e of document.querySelectorAll("#exporter [data-i18n],#affiche [data-i18n],#x-ouvrir,#voir-affiche"))e.textContent=t(e.dataset.i18n);if(boite.open)apercu()});
traduire();
// Après le chargement : les panneaux ajoutés par les scripts suivants prennent eux aussi le style.
addEventListener("DOMContentLoaded",()=>{let id="nuit";try{id=localStorage.getItem("ancestorscope-style")||id}catch{}if(id!=="nuit")appliquerStyle(id)});
})();
