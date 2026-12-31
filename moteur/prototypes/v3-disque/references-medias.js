const InterfaceMedias = (() => {
  const element = (tag, valeur) => {
    const n = document.createElement(tag);
    n.textContent = valeur;
    return n;
  };
  function afficher(refs, fiche, actions) {
    if (!refs?.length) return;
    const t = TextesMedias[LANG];
    const section = document.createElement("details");
    section.className = "references-gedcom";
    section.open = Boolean(actions);
    section.append(element("summary", t.titre));
    const liste = document.createElement("ul");
    for (const ref of refs) {
      const ligne = element("li", ref.titre || t.sansTitre);
      ligne.append(element("p", [ref.format, ref.portee, ref.portrait ? t.portrait : "",
        t[ref.etat]].filter(Boolean).join(" · ")));
      if (ref.url) {
        const action = element("button", t.ouvrir);
        action.type = "button";
        action.onclick = () => {
          const source = new URL(ref.url);
          if (source.protocol !== "https:" || source.username || source.password) return;
          const lien = document.createElement("a");
          lien.href = source.href;
          lien.target = "_blank";
          lien.rel = "noopener noreferrer";
          ligne.append(lien);
          lien.click();
          lien.remove();
        };
        ligne.append(action);
      }
      actions?.(ligne, ref, t);
      liste.append(ligne);
    }
    section.append(liste);
    fiche.append(section);
  }

  function panneau(rang, fiche) {
    if (parent === window || (!ReferencesMedias[rang]?.length &&
        !(typeof EditionV3 !== "undefined" && EditionV3?.lectureSeule))) return;
    const action = element("button", TextesMedias[LANG].ouvrirPanneau);
    action.type = "button";
    action.onclick = () => parent.postMessage({type: "ancestorscope-medias", rang}, "*");
    fiche.append(action);
  }

  const precedent = apresFiche;
  apresFiche = (sosa, fiche) => {
    precedent(sosa, fiche);
    const rang = CASE.get(sosa), personne = N[rang];
    if (!personne || personne.m || personne.rs || personne.tu) return;
    afficher(ReferencesMedias[rang], fiche);
    panneau(rang, fiche);
  };
  return {afficher, panneau};
})();
