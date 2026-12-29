// Contrôles de cohérence et doublons potentiels (#36) : bouton, tableau, fiche et repères sur le disque.
// CONSTATS vient de coherence.py ; rien n'est corrigé ici.
(()=>{
const TEINTES={error:"#ff6b6b",improbable:"#ffab2e",unknown:"#9fb4c8",duplicate:"#c9a2ff"};
const DETAILLEES=["event_order","age_parent","parent_birth","parent_death","two_parents","unknown_named"];
// Faute de pouvoir trancher, le titre reste une question.
const titre=c=>(c.l==="unknown"&&c.r!=="unreadable_date"?t("coh_perhaps")+" ":"")+t("coh_"+c.r+(DETAILLEES.includes(c.r)&&c.q?"_"+c.q:""))+(["dates_differ","unreadable_date"].includes(c.r)?" · "+t("fact_"+c.q):"");
const gravite=c=>`<span style="color:${TEINTES[c.l]}">${c.l==="error"?"✖":c.l==="duplicate"?"⧉":c.l==="unknown"?"?":"⚠"} ${esc(t("coh_level_"+c.l))}</span>`;
const des=i=>CONSTATS.filter(c=>c.p.includes(i));
const faits=c=>c.f.map(([i,e,d])=>`<div class="d">${esc(nomDe(N[i])+" · "+t("fact_"+e)+" : "+dateTexte(d))}</div>`).join("")+
 (c.c.length?`<div class="d">${esc(t("coh_clues"))} ${esc(c.c.map(i=>t("coh_clue_"+i)).join(", "))}</div>`:"");
const notes=c=>(c.s==="open"?"":`<div>${esc(t("coh_state_"+c.s))}</div>`)+c.j.map(n=>`<div class="d">${esc(n.date.slice(0,10)+" · "+n.text)}</div>`).join("");
const sources=i=>(N[i].pv||[]).reduce((n,f)=>n+f.citations.length,0);
const personne=i=>`<div><a data-fiche="${i}">${esc(nomDe(N[i]))}</a> <span class="d">${esc([N[i].y,t("coh_sources",{n:sources(i)})].filter(Boolean).join(" · "))}</span></div>`;
// Un bouton dans le tableau ; un lien dans la fiche, pour ne pas déplacer les boutons de l'atelier.
const justifier=(c,balise="button")=>window.JUSTIFIER?`<${balise} data-justifier="${c.k}">${esc(t("coh_justify"))}</${balise}>`:"";
const panneau=document.createElement("div");panneau.id="constats";panneau.className="box";panneau.hidden=true;panneau.setAttribute("role","dialog");
const style=document.createElement("style");
style.textContent="#constats{left:50%;top:50%;transform:translate(-50%,-50%);width:min(960px,94vw);max-height:88vh;overflow:auto;z-index:8;box-sizing:border-box;box-shadow:0 0 40px #000}#constats[hidden]{display:none}#constats table{width:100%;border-collapse:collapse;margin-top:8px}#constats th,#constats td{text-align:left;vertical-align:top;padding:6px;border-top:1px solid #6fe3ff33}#constats a{display:inline}@media(max-width:700px){#constats tr,#constats td{display:block}#constats thead{display:none}}";
document.head.append(style);document.body.append(panneau);
const bouton=document.createElement("button");bouton.id="voir-constats";$("reset").before(bouton," ");
function rendu(){const ouverts=CONSTATS.filter(c=>c.s!=="justified").length;
 bouton.textContent=t("coh_button",{n:ouverts});
 panneau.innerHTML=`<button data-fermer-constats>${esc(t("coh_close"))}</button> <b>${esc(t("coh_title"))}</b><div class="d">${esc(t("coh_note"))}${CARNET_MASQUE?" "+esc(t("coh_masked")):""}</div>`+
  (CONSTATS.length?`<table><thead><tr><th>${esc(t("coh_column_level"))}</th><th>${esc(t("coh_column_finding"))}</th><th>${esc(t("coh_column_people"))}</th></tr></thead><tbody>`+
   CONSTATS.map(c=>`<tr data-constat="${c.k}"><td>${gravite(c)}</td><td><div>${esc(titre(c))}</div>${faits(c)}${notes(c)}${justifier(c)}</td><td>${c.p.map(personne).join("")}</td></tr>`).join("")+`</tbody></table>`
   :`<p>${esc(t("coh_none"))}</p>`)}
// Une page masquée n'a ni justification ni constat touchant un vivant : elle le dit.
const CARNET_MASQUE=N.some(n=>n.m);
// Le tableau est recomposé à l'ouverture : l'atelier, chargé après, a pu ajouter « Justifier ».
bouton.onclick=()=>{panneau.hidden=!panneau.hidden;if(!panneau.hidden)rendu();if(!panneau.hidden)panneau.querySelector("button").focus()};
addEventListener("keydown",e=>{if(e.key==="Escape")panneau.hidden=true});
// La fiche s'ouvre sans changer de centre quand la personne est déjà sur le disque.
function ouvrir(i){panneau.hidden=true;let s=[...CASE].find(([,j])=>j===i)?.[0];
 if(s===undefined){ANCESTRE.centrer(i);s=1}else if(Math.floor(Math.log2(s))>gmax)setGen(Math.floor(Math.log2(s)));
 fiche(s)}
panneau.onclick=e=>{const d=e.target.dataset;if(d.fiche!==undefined)ouvrir(+d.fiche);
 if(d.justifier!==undefined){panneau.hidden=true;window.JUSTIFIER(CONSTATS.find(c=>c.k===d.justifier))}
 if(d.fermerConstats!==undefined)panneau.hidden=true};
const fichePrecedente=fiche;
fiche=function(s){fichePrecedente(s);if(!s)return;const i=CASE.get(s),liste=des(i);if(!liste.length)return;
 const bloc=document.createElement("div");bloc.className="constats-fiche";
 bloc.innerHTML=`<p class="d">${esc(t("coh_title"))}</p>`+liste.map(c=>`<div class="pv">${gravite(c)} ${esc(titre(c))}${faits(c)}`+
  c.p.filter(j=>j!==i).map(j=>`<a data-fiche="${j}">${esc(nomDe(N[j]))}</a>`).join("")+notes(c)+justifier(c,"a")+`</div>`).join("");
 bloc.onclick=e=>{const d=e.target.dataset;if(d.fiche!==undefined){e.stopPropagation();ouvrir(+d.fiche)}
  if(d.justifier!==undefined)window.JUSTIFIER(CONSTATS.find(c=>c.k===d.justifier))};
 $("card").append(bloc)};
// Un point sur chaque case qui porte un constat non justifié, de la couleur du plus grave.
// CONSTATS est déjà trié du plus grave au moins grave : le premier trouvé par personne l'emporte.
const PIRE=new Map();
for(const c of CONSTATS)if(c.s!=="justified")for(const i of c.p)if(!PIRE.has(i))PIRE.set(i,c);
const dessinPrecedent=draw;
draw=function(){dessinPrecedent();const r=devicePixelRatio||1;x.save();x.setTransform(r*z,0,0,r*z,r*(W/2+px),r*(H/2+py));x.globalAlpha=1;
 // Les repères suivent les cases dessinées : en vue regroupée, une personne n'a qu'une case.
 for(const {i,g,a,b} of [{i:CASE.get(1),g:0},...disposition().cases]){const c=i===undefined?undefined:PIRE.get(i);if(!c)continue;
  let X=0,Y=-R[0]*.7,l=R[0];
  if(g){const m=(a+b)/2,u=R[g]-Math.min(9,(R[g]-R[g-1])*.14);X=u*Math.cos(m);Y=u*Math.sin(m);l=Math.min(R[g]-R[g-1],(b-a)*R[g])}
  const rayon=Math.min(5/z,l*.16);if(rayon*z<1)continue;x.beginPath();x.arc(X,Y,rayon,0,2*Math.PI);x.fillStyle=TEINTES[c.l];x.fill();x.lineWidth=1/z;x.strokeStyle="#02040c";x.stroke()}
 x.restore()};
window.COHERENCE={constats:CONSTATS};
RENDUS.push(rendu);rendu();if(sel)fiche(sel);else draw();
})();
