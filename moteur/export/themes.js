// Thèmes riches (#90) : des « recettes » posées sur le moteur commun d'export.js. Le moteur calcule seul la
// géométrie, les noms et les contours (vectoriels). Une recette ne fournit que des couleurs, des polices
// locales, des matières peintes par le code et, pour certains, un décor fixe sans texte (decor-*.jpg).
// Aucun appel réseau ni IA : le fichier reste autonome. Contrat des décors : docs/THEMES-ASSETS.md.
// Polices embarquées, sous licence SIL Open Font License 1.1 (https://openfontlicense.org) :
// Copyright 2011 The Alegreya Project Authors ; 2020 The Anton Project Authors ; 2017 The Barlow Project Authors ;
// 2020 The Cinzel Project Authors ; 2019 The Grenze Project Authors ; 2020 The Grenze Gotisch Project Authors ;
// 2021 The Shippori Mincho Project Authors.
const RICHES=(()=>{
const TAU=Math.PI*2;
// Aléa reproductible : la même case donne la même matière et le même joint à chaque sortie.
const germe=n=>{let g=(Math.abs(Math.round(n))%2147483646)+1;return()=>(g=g*16807%2147483647)/2147483647};
const toile=(w,h,f)=>{const c=document.createElement("canvas");c.width=w;c.height=h;f(c.getContext("2d"),w,h);return c};
const memo=f=>{let v;return()=>v??(v=f())};
const grain=memo(()=>toile(512,512,k=>{const a=germe(11),d=k.createImageData(512,512);for(let i=0;i<512*512;i++){const v=128+(a()-.5)*150;d.data.set([v,v,v,255],4*i)}k.putImageData(d,0,0)}));
const marbre=memo(()=>toile(1024,1024,k=>{const a=germe(23);k.fillStyle="#808080";k.fillRect(0,0,1024,1024);
 for(const[p,al]of[[8,.6],[24,.45],[80,.3],[300,.2]]){k.globalAlpha=al;k.drawImage(toile(p,p,q=>{const d=q.createImageData(p,p);for(let i=0;i<p*p;i++){const v=a()*255;d.data.set([v,v,v,255],4*i)}q.putImageData(d,0,0)}),0,0,1024,1024)}}));
// Relief du verre : hauteur aléatoire lissée, éclairée d'en haut à gauche.
const ondes=memo(()=>toile(1024,1024,k=>{const a0=germe(37),N=1024,H=new Float32Array(N*N),f=t=>t*t*t*(t*(t*6-15)+10);
 for(const[pas,amp]of[[90,10],[42,4.5],[17,.9]]){const n=Math.ceil(N/pas)+2,G=Float32Array.from({length:n*n},a0);
  for(let j=0;j<N;j++){const y=j/pas,b=y|0,v=f(y-b);for(let i=0;i<N;i++){const z=i/pas,a=z|0,u=f(z-a),o=b*n+a;H[j*N+i]+=amp*((G[o]*(1-u)+G[o+1]*u)*(1-v)+(G[o+n]*(1-u)+G[o+n+1]*u)*v)}}}
 const out=k.createImageData(N,N);for(let j=0;j<N;j++)for(let i=0;i<N;i++){const o=j*N+i,l=-((H[o]-H[j*N+Math.max(0,i-4)])+(H[o]-H[Math.max(0,j-4)*N+i])),e=128+l*75+(l>.5?(l-.5)*150:0);
  out.data.set([e,e,e,255].map(q=>Math.max(0,Math.min(255,q))),4*o)}k.putImageData(out,0,0)}));
const essences={};
const essence=nom=>essences[nom]??(essences[nom]=(([fond,veine,n,onde,epais])=>toile(600,600,k=>{const a=germe(nom.length*977+n);k.fillStyle=fond;k.fillRect(0,0,600,600);
 for(let i=0;i<n;i++){const y=a()*600,ph=a()*9,am=a()*onde;k.beginPath();for(let u=0;u<=600;u+=12){const v=y+Math.sin(u/90+ph)*am+Math.sin(u/31+ph)*am*.3;u?k.lineTo(u,v):k.moveTo(u,v)}
  k.strokeStyle=veine;k.globalAlpha=.08+a()*.34;k.lineWidth=.6+a()*a()*epais;k.stroke()}
 k.globalAlpha=.22;k.globalCompositeOperation="overlay";k.drawImage(grain(),0,0,600,600)}))({noyer:["#76503a","#2e170b",420,14,7],chene:["#b98d5c","#6f4520",380,8,5],erable:["#d9bb8c","#a3763f",300,6,3],
  cuivre:["#c98b68","#f4c6a4",800,1,1.4],ivoire:["#ece3d0","#c3b193",190,10,2]}[nom]));

// --- Outils de peinture (unités : millimètres de la page) ----------------------
const secteur=(k,S,r0,r1,a,b)=>{k.beginPath();k.arc(S.cx,S.cy,r1,a,b);k.arc(S.cx,S.cy,r0,b,a,true);k.closePath()};
const rond=(k,x,y,r)=>{k.beginPath();k.arc(x,y,r,0,TAU)};
const voile=(k,W,H,tuile,mode,alpha,pas)=>{k.save();k.globalCompositeOperation=mode;k.globalAlpha=alpha;for(let x=0;x<W;x+=pas)for(let y=0;y<H;y+=pas)k.drawImage(tuile,x,y,pas,pas);k.restore()};
const degrade=(k,x0,y0,x1,y1,teintes)=>{const d=k.createLinearGradient(x0,y0,x1,y1);teintes.forEach((c,i)=>d.addColorStop(i/(teintes.length-1),c));return d};
const halo=(k,x,y,r,dedans,dehors)=>{const d=k.createRadialGradient(x,y,0,x,y,r);d.addColorStop(0,dedans);d.addColorStop(1,dehors);return d};
const ombre=(k,flou,dy,alpha,f)=>{k.save();const e=k.getTransform().a;k.shadowColor=`rgba(0,0,0,${alpha})`;k.shadowBlur=flou*e;k.shadowOffsetY=dy*e;f();k.restore()};
// Matière d'une case : texture orientée selon la case, limitée à son secteur.
function dansCase(k,S,c,peindre){const m=(c.a+c.b)/2,large=c.b-c.a>1,r=large?0:(c.r0+c.r1)/2,t=(large?c.r1*1.05:Math.max(c.r1-c.r0,c.r1*(c.b-c.a))*.75);
 k.save();secteur(k,S,c.r0,c.r1,c.a,c.b);k.clip();k.translate(S.cx+r*Math.cos(m),S.cy+r*Math.sin(m));k.rotate(m);peindre(t,germe(c.s*7919+c.g));k.restore()}
const tuile=(k,a,t,image,mode,alpha,part=.6)=>{const u=image.width*part;k.save();k.globalCompositeOperation=mode;k.globalAlpha=alpha;k.drawImage(image,a()*(image.width-u),a()*(image.height-u),u,u,-t,-t,2*t,2*t);k.restore()};
// Décor fixe : placé à l'échelle du disque, sans déformation (même facteur en largeur et en hauteur).
const poserDecor=(k,S,d,clipR)=>{const e=S.Rm/d.rayon;k.save();if(clipR){rond(k,S.cx,S.cy,clipR*e);k.clip()}k.drawImage(d.image,S.cx-d.cx*e,S.cy-d.cy*e,d.largeur*e,d.hauteur*e);k.restore()};
const plateau=(k,S,couleur,marge,ombreAlpha=.55)=>S.branche||ombre(k,S.Rm*.07,S.Rm*.035,ombreAlpha,()=>{k.fillStyle=couleur;rond(k,S.cx,S.cy,S.Rm*marge);k.fill()});

// --- Contours vectoriels --------------------------------------------------------
// Chaque recette renvoie des tracés {d,stroke,fill,w}, en millimètres, calculés à partir des seules cases.
const pt=(S,r,a)=>[S.cx+r*Math.cos(a),S.cy+r*Math.sin(a)];
const epaisseur=(S,c,part)=>Math.min(S.Rm*part,(c.r1-c.r0)*.07,(c.b-c.a)*(c.r0+c.r1)/2*.07);
const decale=(d,dx,dy)=>d.map(c=>[c[0],...c.slice(1).map((v,i)=>v+(i%2?dy:dx))]);
const filets=(S,cases,cercle,ombreTeinte,corps,eclat,part)=>{const a=[],b=[],c=[];
 for(const q of cases){const d=S.outils.quartier(S.cx,S.cy,q.r0,q.r1,q.a,q.b),w=epaisseur(S,q,part);
  a.push({d:decale(d,w*.18,w*.3),stroke:ombreTeinte,w});b.push({d,stroke:corps,w});if(eclat)c.push({d:decale(d,-w*.14,-w*.2),stroke:eclat,w:w*.22})}
 const bord=[{d:cercle(S.cx,S.cy,S.Rm),stroke:ombreTeinte,w:S.Rm*.02},{d:cercle(S.cx,S.cy,S.Rm),stroke:corps,w:S.Rm*.014},{d:cercle(S.cx,S.cy,S.R0),stroke:corps,w:S.Rm*.012}];
 return[...a,...b,...c,...bord]};
// Joints d'or irréguliers : un tracé par bord, le même pour les deux cases qui le partagent.
function fissures(S,cases){const vus=new Set(),halos=[],traits=[],reflets=[];
 const joint=(cle,graine,long,w,point)=>{if(vus.has(cle))return;vus.add(cle);const a=germe(graine),n=Math.max(3,Math.ceil(long/(S.Rm*.014))),pts=[];let e=0;
  for(let i=0;i<=n;i++){const q=i/n,[x,y,nx,ny]=point(q),bord=Math.min(1,Math.min(i,n-i)/2);e=e*.5+(a()-.5)*w*1.3;pts.push([x+nx*e*bord,y+ny*e*bord])}
  for(let i=0;i<n;i+=3){const d=[["M",...pts[i]]];for(let j=i+1;j<=Math.min(n,i+3);j++)d.push(["L",...pts[j]]);const gras=w*(.6+a()*.8);
   halos.push({d:decale(d,w*.25,w*.4),stroke:"#0a0908",w:gras*1.2});traits.push({d,stroke:"#c99a45",w:gras});reflets.push({d:decale(d,-w*.12,-w*.18),stroke:"#f4dc9a",w:gras*.3})}};
 const arc=(r,a,b,w)=>joint(`c${r.toFixed(2)}_${a.toFixed(4)}_${b.toFixed(4)}`,r*131+a*10007+b*313,r*(b-a),w,q=>{const u=a+(b-a)*q,[x,y]=pt(S,r,u);return[x,y,Math.cos(u),Math.sin(u)]});
 const rayon=(r0,r1,u,w)=>joint(`r${r0.toFixed(2)}_${u.toFixed(4)}`,r0*977+u*30011,r1-r0,w,q=>{const[x,y]=pt(S,r0+(r1-r0)*q,u);return[x,y,-Math.sin(u),Math.cos(u)]});
 for(const c of cases){const w=epaisseur(S,c,.0042);arc(c.r0,c.a,c.b,w);arc(c.r1,c.a,c.b,w);rayon(c.r0,c.r1,c.a,w);rayon(c.r0,c.r1,c.b,w)}
 return[...halos,...traits,...reflets]}

// --- Les quatre recettes --------------------------------------------------------
const index=c=>Math.abs(c.s-2**c.g),paire=c=>{const i=index(c);return c.g<5?i:(i>>1)+(i>>4)},choix=(table,c,i=paire(c))=>{const l=table[Math.min(c.g,table.length-1)];return l[i%l.length]};
const BOIS=[null,["cuivre"],["cuivre","chene"],["ivoire"],["erable","chene"],["cuivre","erable","chene"],["ivoire","erable","noyer"],["erable","chene","ivoire"],["chene","noyer","erable","chene"]];
const JOYAUX={rubis:"#a5202a",cobalt:"#1d4f9e",emeraude:"#1d7a66",ambre:"#e3a63a",pourpre:"#6d4a8e",ciel:"#9fd0dc",creme:"#f1e3bb",rose:"#e08a7c"};
const VERRES=[null,["rubis","ambre"],["cobalt","emeraude"],["rubis","cobalt","creme","cobalt"],["creme","ambre","ciel","creme","rose"],["rose","creme","ciel","pourpre","ambre"],["ciel","creme","creme","rose"],["creme","creme","ciel"],["creme","ciel","creme","creme","cobalt"]];
const BD={rouge:"#e8332a",bleu:"#1f6fd6",jaune:"#ffd21f",ciel:"#6fd3f2",orange:"#ff8a1e",violet:"#7b4bb7",blanc:"#fff6e0"};
const CASES_BD=[null,["rouge","bleu"],["jaune","ciel"],["rouge","orange","bleu","violet"],["jaune","ciel","blanc","orange"],["ciel","jaune","blanc","rouge","blanc"],["blanc","jaune","ciel","blanc","orange"],["blanc","blanc","jaune","ciel"],["blanc","jaune","blanc","ciel"]];
const EMAIL=["#2a2a2b","#32302d","#25282c","#2e2b27"];

const laiton={
 nom:"x_style_marquetry",interieur:.86,police:{titre:"titre-laiton",noms:"noms-laiton"},cadre:1.07,
 palette:{fond:"#d8c9a8",encre:"#22150a",doux:"#53412d",trait:"#6d5328",leger:"#c9b98f",case:"#e4d2ac",gris:"#b9ac93",pr:"#b86e00",dk:"#a8104f",vide:"#cdbd9a",choix:"#f0d27a",implexe:"#6a35b0",partage:"#d9c4e0",centre:"#2c1d0b",sosa:"#53412d",violet:"#6a35b0",ruban:"#3a2408",date:"#22150a",accent:"#8a6c38",panneau:"#f1e8d4",
  titre:"#4f3c2a",hors:"#53412d"},
 matiere:c=>choix(BOIS,c,c.g<3?index(c):(index(c)>>1)+(index(c)>>3)),
 encre:m=>m==="noyer"?"#fbedd0":"#22150a",
 fond(k,S){k.fillStyle=halo(k,S.W*.35,S.H*.3,Math.max(S.W,S.H),"#f6f2e9","#cfc8b9");k.fillRect(0,0,S.W,S.H);voile(k,S.W,S.H,grain(),"overlay",.16,S.Rm*.55)},
 disque(k,S){plateau(k,S,"#a98b4e",1.035);plateau(k,S,"#4b3722",1.018,0);
  for(const c of S.cases)dansCase(k,S,c,(t,a)=>{const m=c.mat,e=essence(m);if(m==="cuivre")k.rotate(Math.PI/2);tuile(k,a,t,e,"source-over",1,.7);
   k.fillStyle=a()<.5?`rgba(255,240,200,${a()*.13})`:`rgba(60,30,5,${a()*.14})`;k.fillRect(-t,-t,2*t,2*t)})},
 centre(k,S){for(const[r,c]of[[1,"#8a6c38"],[.9,"#4b3722"],[.84,"#c9ab6b"]]){rond(k,S.cx,S.cy,S.R0*r);k.fillStyle=degrade(k,S.cx-S.R0,S.cy-S.R0,S.cx+S.R0,S.cy+S.R0,["#f6e7b4",c,"#e9d39a",c]);k.fill()}},
 // Filets biseautés et rivets aux limites de génération (jamais sur le couloir du haut ni dans une case).
 contours(S,cases,cercle){const p=filets(S,cases,cercle,"#3a2408","#b99a5a","#f7e8b2",.0062);
  // Une branche ou un arbre incomplet n'a pas toutes les intersections : un rivet ne flotte jamais seul.
  const meme=(a,b)=>Math.abs(Math.atan2(Math.sin(a-b),Math.cos(a-b)))<1e-6;
  const coin=(r,a)=>cases.some(c=>(Math.abs(c.r0-r)<1e-6||Math.abs(c.r1-r)<1e-6)&&(meme(c.a,a)||meme(c.b,a)));
  S.rayons.slice(1).forEach((r,i)=>{const t=Math.min(S.Rm*.0085,(r-S.rayons[i])*.09);for(const a of[0,Math.PI/2,Math.PI].filter(a=>coin(r,a))){const[x,y]=pt(S,r,a);
    p.push({d:cercle(x,y,t),fill:"#a98b4e",stroke:"#3a2408",w:t*.25},{d:cercle(x-t*.3,y-t*.3,t*.35),fill:"#fff4c8"})}});
  return p},
 // Coins de laiton dans les marges.
 page(S){const p=[],u=Math.min(S.W,S.H);for(const[x0,y0,sx,sy]of[[0,0,1,1],[S.W,0,-1,1],[0,S.H,1,-1],[S.W,S.H,-1,-1]]){const L=(a,b)=>[x0+sx*a*u,y0+sy*b*u],l=(pts,w)=>{const d=pts.map((q,i)=>[i?"L":"M",...L(...q)]);p.push({d:decale(d,w*.2,w*.3),stroke:"#5c431c",w},{d,stroke:"#b99a5a",w},{d:decale(d,-w*.12,-w*.2),stroke:"#f7e8b2",w:w*.25})};
   l([[.018,.15],[.018,.018],[.15,.018]],u*.005);l([[.028,.11],[.028,.028],[.11,.028]],u*.0028)}return p}};

const vitrail={
 nom:"x_style_stained",interieur:.76,police:{titre:"titre-vitrail",noms:"noms-vitrail"},cadre:1.3,
 decor:{fichier:"vitrail",cx:1024,cy:1025,rayon:791,largeur:2048,hauteur:2048},
 palette:{fond:"#b9ad93",encre:"#22150a",doux:"#3d3022",trait:"#1c1812",leger:"#b7a98b",case:"#f1e3bb",gris:"#b3aa98",pr:"#b86e00",dk:"#a8104f",vide:"#cfc3a4",choix:"#f3cd62",implexe:"#6a35b0",partage:"#d9c4e0",centre:"#2c1d0b",sosa:"#3d3022",violet:"#6a35b0",ruban:"#1c1812",date:"#22150a",accent:"#8a3b22",panneau:"#efe6cf",
  titre:"#33230e",hors:"#3d3022",bandeau:"#efdfb4",bord:"#5c4522"},
 matiere:c=>choix(VERRES,c),
 encre:m=>["rubis","cobalt","emeraude","pourpre"].includes(m)?"#fbedd0":"#22150a",
 fond(k,S){k.fillStyle=degrade(k,0,0,S.W,S.H,["#d3c5a8","#ad9d7c"]);k.fillRect(0,0,S.W,S.H);voile(k,S.W,S.H,marbre(),"overlay",.55,Math.max(S.W,S.H))},
 disque(k,S){if(S.decor?.image.complete){const e=S.Rm/S.decor.rayon,d=S.decor;ombre(k,S.Rm*.09,S.Rm*.03,.5,()=>{k.fillStyle="#8a7a5e";k.fillRect(S.cx-d.cx*e,S.cy-d.cy*e,d.largeur*e,d.hauteur*e)});poserDecor(k,S,d)}else plateau(k,S,"#8a795b",1.08);plateau(k,S,"#1c1812",1.004,0);
  for(const c of S.cases)dansCase(k,S,c,(t,a)=>{k.fillStyle=JOYAUX[c.mat];k.fillRect(-t,-t,2*t,2*t);tuile(k,a,t,marbre(),"overlay",.75);tuile(k,a,t,ondes(),"hard-light",.5,Math.min(.6,.2+t/S.Rm))})},
 centre(k,S){const verre=(nom,f)=>{k.save();f();k.clip();k.fillStyle=JOYAUX[nom];k.fillRect(S.cx-S.R0,S.cy-S.R0,2*S.R0,2*S.R0);k.globalCompositeOperation="hard-light";k.globalAlpha=.45;k.drawImage(ondes(),0,0,400,400,S.cx-S.R0,S.cy-S.R0,2*S.R0,2*S.R0);k.restore();f();k.strokeStyle="#1c1812";k.lineWidth=S.R0*.03;k.stroke()};
  verre("ambre",()=>rond(k,S.cx,S.cy,S.R0));
  for(let i=0;i<16;i++){const a=i*TAU/16;verre(i%2?"rubis":"emeraude",()=>{const[ex,ey]=pt(S,S.R0*.99,a),[mx,my]=pt(S,S.R0*.82,a),nx=-Math.sin(a)*S.R0*.17,ny=Math.cos(a)*S.R0*.17,[ox,oy]=pt(S,S.R0*.7,a);k.beginPath();k.moveTo(ox,oy);k.quadraticCurveTo(mx+nx,my+ny,ex,ey);k.quadraticCurveTo(mx-nx,my-ny,ox,oy)})}
  verre("creme",()=>rond(k,S.cx,S.cy,S.R0*.76))},
 contours(S,cases,cercle){const p=[],soud=[];for(const q of cases){const d=S.outils.quartier(S.cx,S.cy,q.r0,q.r1,q.a,q.b),w=epaisseur(S,q,.0055);p.push({d,stroke:"#1c1812",w},{d:decale(d,-w*.18,-w*.24),stroke:"#8d877a",w:w*.16});
   for(const r of[q.r0,q.r1])for(const a of[q.a,q.b]){const[x,y]=pt(S,r,a);soud.push({d:cercle(x,y,w*.75),fill:"#57524a",stroke:"#1c1812",w:w*.2},{d:cercle(x-w*.22,y-w*.22,w*.22),fill:"#b9b4a8"})}}
  return[...p,...(cases.length<600?soud:[]),{d:cercle(S.cx,S.cy,S.Rm),stroke:"#1c1812",w:S.Rm*.012},{d:cercle(S.cx,S.cy,S.R0),stroke:"#1c1812",w:S.Rm*.01}]}};

const kintsugi={
 nom:"x_style_kintsugi",interieur:.86,police:{titre:"kintsugi",noms:"kintsugi"},cadre:1.14,
 decor:{fichier:"kintsugi",cx:1024,cy:1025,rayon:797,largeur:2048,hauteur:2048,coupe:897},
 palette:{fond:"#1f1e1d",encre:"#f3e2b8",doux:"#d9c9a0",trait:"#c99a45",leger:"#4a4438",case:"#2b2a29",gris:"#55524c",pr:"#ff9d3c",dk:"#ff7ab6",vide:"#2f3340",choix:"#5a4a1e",implexe:"#c9a8ff",partage:"#3a2d55",centre:"#f3e2b8",sosa:"#d3bdf5",violet:"#a985e0",ruban:"#f3e2b8",date:"#e8cf95",accent:"#d9b45a",panneau:"#1a1918",
  titre:"#dfb866",hors:"#d9c9a0"},
 matiere:c=>(index(c)*7+c.g*3>>1)%4,
 encre:()=>"#f3e2b8",
 fond(k,S){k.fillStyle="#2b2c2e";k.fillRect(0,0,S.W,S.H);voile(k,S.W,S.H,marbre(),"overlay",.75,Math.max(S.W,S.H));voile(k,S.W,S.H,grain(),"overlay",.3,S.Rm*.4);k.fillStyle=halo(k,S.W*.4,S.H*.35,Math.max(S.W,S.H)*.85,"rgba(255,255,255,.06)","rgba(0,0,0,.45)");k.fillRect(0,0,S.W,S.H)},
 disque(k,S){plateau(k,S,"#181716",1.1,.75);if(S.decor?.image.complete)poserDecor(k,S,S.decor,S.decor.coupe);plateau(k,S,"#1f1e1d",1.002,0);
  for(const c of S.cases)dansCase(k,S,c,(t,a)=>{k.fillStyle=EMAIL[c.mat];k.fillRect(-t,-t,2*t,2*t);tuile(k,a,t,marbre(),"overlay",.7,.5);tuile(k,a,t,grain(),"overlay",.35,.9)})},
 centre(k,S){rond(k,S.cx,S.cy,S.R0);k.fillStyle="#32302d";k.fill();k.save();k.clip();k.globalCompositeOperation="overlay";k.globalAlpha=.6;k.drawImage(marbre(),S.cx-S.R0,S.cy-S.R0,2*S.R0,2*S.R0);k.restore()},
 contours(S,cases,cercle){return[...fissures(S,cases),{d:cercle(S.cx,S.cy,S.R0),stroke:"#c99a45",w:S.Rm*.006},{d:cercle(S.cx,S.cy,S.R0*.8),stroke:"#c99a45",w:S.Rm*.0025}]}};

const comics={
 nom:"x_style_comics",interieur:1,police:{titre:"titre-comics",noms:"noms-comics"},cadre:1.07,majuscules:true,bulles:true,
 palette:{fond:"#fff6e0",encre:"#101014",doux:"#2b2b33",trait:"#101014",leger:"#d9cfb4",case:"#fff6e0",gris:"#bdb6a4",pr:"#b85c00",dk:"#b3005c",vide:"#cfd6e6",choix:"#fff08a",implexe:"#6a35b0",partage:"#ded0f5",centre:"#15130f",sosa:"#2b2b33",violet:"#6a35b0",ruban:"#15130f",date:"#101014",accent:"#c9302c",panneau:"#fff2d0",
  titre:"#c9302c",hors:"#15130f",bandeau:"#fbcb45",bord:"#15130f"},
 matiere:c=>choix(CASES_BD,c),
 encre:m=>["rouge","bleu","violet"].includes(m)?"#ffffff":"#101014",
 fond(k,S){const{W,H,cx,cy,Rm}=S,loin=Math.hypot(W,H),a=germe(97);k.fillStyle=halo(k,cx,cy,loin*.7,"#6fb2b8","#1d5272");k.fillRect(0,0,W,H);
  const poly=(pts,c,w)=>{k.beginPath();pts.forEach((q,i)=>i?k.lineTo(...q):k.moveTo(...q));k.closePath();k.fillStyle=c;k.fill();if(w){k.strokeStyle="#15130f";k.lineWidth=w;k.stroke()}};
  for(let i=0;i<220;i++){const u=a()*TAU,r=Rm*(1.05+a()*.3),e=.002+a()*.005;poly([pt(S,r,u),pt(S,loin,u-e),pt(S,loin,u+e)],`rgba(15,30,45,${.3+a()*.45})`)}
  for(const[u,l]of[[-2.42,.13],[-2.86,.06],[-.72,.12],[-.28,.06],[.16,.08],[.74,.13],[2.38,.12],[2.96,.07]])for(const[f,c]of[[1,"#c22d22"],[.66,"#ef7a1f"],[.36,"#ffd23c"],[.13,"#fff4c0"]]){const pts=[pt(S,Rm*1.02,u-l*f*.25)];for(let j=0;j<=6;j++)pts.push(pt(S,Rm*(1.04+j*.15),u-l*f*(.3+j*.12)-(j%2)*.012*f));for(let j=6;j>=0;j--)pts.push(pt(S,Rm*(1.04+j*.15),u+l*f*(.3+j*.12)+(j%2)*.012*f));poly(pts,c,f===1?Rm*.006:0)}
  const points=toile(16,16,q=>{q.fillStyle="#0b2233";q.beginPath();q.arc(8,8,3,0,TAU);q.fill()});voile(k,W,H,points,"source-over",.16,Rm*.017)},
 disque(k,S){plateau(k,S,"#101014",1.045);plateau(k,S,"#fff6e0",1.022,0);
  for(const c of S.cases)dansCase(k,S,c,t=>{k.fillStyle=BD[c.mat];k.fillRect(-t,-t,2*t,2*t)})},
 centre(k,S){rond(k,S.cx,S.cy,S.R0);k.fillStyle=halo(k,S.cx,S.cy,S.R0,"#fff6b8","#ef7a1f");k.fill();k.save();k.clip();const a=germe(5);
  for(let i=0;i<72;i++){const u=a()*TAU,e=.006+a()*.016;k.beginPath();k.moveTo(...pt(S,S.R0*(.72+a()*.15),u));k.lineTo(...pt(S,S.R0*1.1,u-e));k.lineTo(...pt(S,S.R0*1.1,u+e));k.fillStyle=i%3?"rgba(150,30,15,.75)":"rgba(255,240,170,.85)";k.fill()}k.restore()},
 contours(S,cases,cercle){const p=cases.map(q=>({d:S.outils.quartier(S.cx,S.cy,q.r0,q.r1,q.a,q.b),stroke:"#101014",w:epaisseur(S,q,.0042)}));
  const teintes=["#2d6f95","#2d6f95","#e8b42a","#e8b42a","#d23a2a","#e8842a","#d23a2a","#f2c230","#d23a2a","#2d6f95"];
  for(const[i,r]of S.rayons.slice(1).entries()){const w=Math.min(S.Rm*.012,(r-S.rayons[i])*.09);p.push({d:cercle(S.cx,S.cy,r),stroke:"#15130f",w},{d:cercle(S.cx,S.cy,r),stroke:teintes[i%10],w:w*.55})}
  p.push({d:cercle(S.cx,S.cy,S.R0),stroke:"#15130f",w:S.Rm*.012});return p}};

return{laiton,vitrail,kintsugi,comics}})();
