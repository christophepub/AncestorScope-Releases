from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import sys,math

projection=r'''(c, strict) => {
 const ctx=c.getContext('2d'), original=ctx.fillText;
 const capture=[]; const tests=[];
 ctx.fillText=function(t,x,y,...a){const g=Number(t);if(/^\d{1,2}$/.test(String(t))&&g>=1&&g<=gmax){
 const rr=(R[g-1]+R[g])/2*z;
 if(Math.abs(Math.hypot(x,y-.5)-rr)<1.5)capture.push([g,Math.atan2(y-.5,x)]);
 }return original.call(this,t,x,y,...a)};
 try {
  const max=+document.querySelector("#gen").max;
  document.querySelector("#gen").value=Math.min(15,max);
  document.querySelector("#gen").dispatchEvent(new Event('input',{bubbles:true}));
  // Pointeurs à plusieurs endroits du plan, avec zoom avant suivi d'un déplacement virtuel.
  for(const [u,v] of [[.62,.26],[.71,.48],[.35,.27],[.18,.78],[.52,.62]]){
   reset();
   for(let j=0;j<5;j++)c.dispatchEvent(new WheelEvent("wheel",{deltaY:-165,
    clientX:c.clientWidth*u,clientY:c.clientHeight*v,bubbles:true,cancelable:true}));
   capture.length=0;draw();
   const spread=capture.length?Math.max(...capture.map(([,a])=>Math.abs(Math.atan2(Math.sin(a-capture[0][1]),Math.cos(a-capture[0][1]))))):0;
   tests.push({g:capture.map(([g])=>g),ecart:Math.round(spread*180/Math.PI*100)/100});
  }
  if(strict){
   if(tests.some(t=>t.ecart>.08))throw Error("Graduations non alignées");
   if(!tests.some(t=>t.g.some(g=>g>9)))throw Error("Aucun numéro au-delà de 9");
  }
  return {max,tests};
 } finally {ctx.fillText=original}
}'''

def arbre():
    # 4095 places ordinaires, un parent commun à deux branches, et une dernière paire profonde.
    lines=['0 HEAD','1 CHAR UTF-8']
    for i in range(1,4098):
        if i==101:continue
        lines+= [f'0 @I{i}@ INDI',f'1 NAME Temoin /Exemple{i}/','1 DEAT Y']
        if i>1:lines.append(f'1 FAMS @F{i//2}@')
        if i==103:lines.append('1 FAMS @F50@')
        if i*2<4098:lines.append(f'1 FAMC @F{i}@')
    for i in range(1,2049):
        if i==101:continue
        lines += [f'0 @F{i}@ FAM',f'1 HUSB @I{2*i}@']
        if i*2+1<4098:lines.append(f'1 WIFE @I{103 if i==50 else 2*i+1}@')
        lines.append(f'1 CHIL @I{i}@')
    return ('\n'.join(lines+['0 TRLR'])+'\n').encode()

def jouer(p,mode,strict):
    p.locator('#ouvrir-fichier:enabled').wait_for(timeout=40000)
    p.locator('#fichier').set_input_files({'name':'test-fictif.ged','mimeType':'text/plain','buffer':arbre()})
    p.locator('#recherche').fill('Temoin Exemple1')
    p.locator('#resultats button').first.click()
    f=p.frame_locator('#vue').frame_locator('#disque')
    expect(f.locator('canvas#c')).to_be_visible(timeout=20000)
    assert f.locator('#vue').is_visible(), 'témoin implexe manquant'
    for vue in ('regroupee','classique'):
        f.locator('#vue').select_option(vue)
        print(mode,vue,f.locator('canvas#c').evaluate(projection,strict),flush=True)

with sync_playwright() as pw:
    b=pw.chromium.launch()
    print('Chromium',b.version)
    mode=sys.argv[1]
    ctx=b.new_context(locale='fr-FR',offline=mode in ('personnel','hors-ligne'),viewport={'width':1360,'height':820})
    p=ctx.new_page()
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    if mode=='personnel':
        ctx.route('**/*',lambda r:r.abort() if r.request.url.startswith(('http://','https://')) else r.continue_())
        p.goto(Path(sys.argv[2]).resolve().as_uri())
        print(mode,p.locator('canvas#c').evaluate(projection,'--strict' in sys.argv),flush=True)
    else:
        p.goto(Path(sys.argv[2]).resolve().as_uri() if mode=='hors-ligne' else sys.argv[2])
        jouer(p,mode,'--strict' in sys.argv)
    assert not errors,errors
    ctx.close()
