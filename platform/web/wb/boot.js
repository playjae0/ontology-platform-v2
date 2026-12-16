// 정보층 초안 — 층마다 두 자리(층 config · 골격 seed)에 외부 초안을 올리고 → 양식 맞춤 → 원본 판정 → 보정 제안(전/후) → 다시 판정 → 적용.
// 판정은 원본 `run.py skeleton-status` · `bootstrap --dry-run`(임시 세계) · 제안은 플랫폼 LLM(mock이면 규칙) · 적용은 사람(판정 통과한 글만).
'use strict';
WB.views.layer=[...new Set([...(WB.views.layer||[]),'boot'])];
WB.BD=null;   // 열린 초안 {layer, kind, step, raw, text, fit, check, prop, applied}
WB.BD_KIND={config:'층 config',skeleton:'골격 seed'};
WB.BD_STEPS=[['up','초안 올리기'],['fit','양식 맞춤'],['check','원본 판정'],['prop','보정 제안'],['recheck','다시 판정'],['apply','적용']];

// seed → 나무(서버 boot_draft.tree와 같은 꼴) — 초안 미리 보기용
WB.seedTree=seed=>{const al=seed?.ALIASES||{}, M=['@unordered','@noflow'];
 const node=(name,parent,kids,mark)=>{const key=parent&&al[`${parent}::${name}`]?`${parent}::${name}`:name;return {name,mark:mark||null,key,aliases:al[key]||[],kids}};
 const walk=(items,parent)=>{const out=[];for(const it of Array.isArray(items)?items:[items]){
  if(typeof it==='string')out.push(M.includes(it)?{name:it,mark:'marker',key:it,aliases:[],kids:[]}:node(it,parent,[]));
  else if(it&&typeof it==='object')for(const [k,v] of Object.entries(it)){if(k.startsWith('@')&&M.includes(k)){for(const x of walk(v,parent)){x.mark=k;out.push(x)}}else out.push(node(k,parent,walk(v,k)))}}
  return out};
 return walk(seed?.TREE||[],null)};
WB.treeHtml=(nodes,hot=new Set(),depth=0)=>`<ul class="btree${depth?'':' top'}">${nodes.map(n=>{const h=hot.has(n.name);
 return `<li class="${n.mark==='marker'?'mk':''}${h?' hot':''}"><span class="nm">${esc(n.name)}</span>${n.mark&&n.mark!=='marker'?` <span class="pill">${esc(n.mark==='@unordered'?'순서 없음':n.mark)}</span>`:''}${n.aliases.length?` <small>${esc(n.aliases.join(', '))}</small>`:''}${n.kids.length?WB.treeHtml(n.kids,hot,depth+1):''}</li>`}).join('')}</ul>`;
WB.diffHtml=d=>d?.length?`<pre class="bdiff">${d.map(x=>`<span class="${x.op==='+'?'add':x.op==='-'?'del':x.op==='…'?'gap':''}">${esc(x.op==='…'?'…':x.op+' '+x.text)}</span>`).join('\n')}</pre>`:'<p class="small">바뀐 줄이 없습니다.</p>';

// ---------------------------------------------------------------- 왼쪽: 층마다 골격 나무 · 초안 올리기
WB.bootLeft=WB.leftOf.layer;
WB.leftOf.layer=L=>{WB.bootLeft(L);const B=WB.V.boot;if(!B||B.none)return;const busy=!!WB.ST?.running;
 L.querySelectorAll('.layer[data-ly]').forEach(b=>{const ly=b.dataset.ly, x=B.layers?.[ly];if(!x)return;
  const box=document.createElement('div');box.className='bslots';
  const open=WB.BD&&WB.BD.layer===ly;
  box.innerHTML=`<div class="row"><span class="t">외부 초안</span>
    <button class="mini" data-bd="config" ${busy?'disabled':''}>층 config 초안 올리기</button>
    <button class="mini" data-bd="skeleton" ${busy||!x.file_seed?'disabled':''} title="${x.file_seed?'':'이 층 config가 파일 골격(skeleton.source)을 가리킬 때 씁니다 — config 초안으로 먼저 선언합니다'}">골격 초안 올리기</button>
    ${open?`<span class="pill">${esc(WB.BD_KIND[WB.BD.kind])} 초안 작업 중</span>`:''}</div>
   ${x.file_seed?`<details class="bskel" ${x.count<=40?'open':''}><summary>골격 나무 — ${esc(x.skel.category)} ${x.count}개 · ${esc(x.skel.source)}</summary>${x.tree.length?WB.treeHtml(x.tree):'<p class="small">골격 파일을 읽지 못했습니다.</p>'}</details>`:''}`;
  b.appendChild(box);
  box.querySelectorAll('[data-bd]').forEach(btn=>btn.onclick=()=>{WB.BD={layer:ly,kind:btn.dataset.bd,step:'up',raw:'',text:''};WB.UI.err='';WB.render()})})};

// ---------------------------------------------------------------- 오른쪽: 초안 차례
WB.bdApi=async body=>{WB.UI.err='';WB.UI.busy=true;WB.render();const r=await WB.api('/api/boot',{layer:WB.BD.layer,kind:WB.BD.kind,...body});WB.UI.busy=false;if(r.ok===false&&r.why)WB.UI.err=r.why;return r};
WB.bdFit=async raw=>{const r=await WB.bdApi({op:'fit',text:raw});if(r.ok===false)return WB.render();Object.assign(WB.BD,{raw,text:r.text,fit:r,step:'fit',check:null,prop:null});WB.render()};
WB.bdCheck=async(again)=>{const r=await WB.bdApi({op:'check',text:WB.BD.text});if(r.ok===false&&!r.runs)return WB.render();
 Object.assign(WB.BD,{check:r,step:again?'recheck':'check'});if(!again)WB.BD.prop=null;WB.render()};
WB.bdPropose=async()=>{const r=await WB.bdApi({op:'propose',text:WB.BD.text,problems:WB.BD.check?.problems||[]});if(r.ok===false)return WB.render();WB.BD.prop=r;WB.BD.step='prop';WB.render()};
WB.bdTake=async()=>{WB.BD.before=WB.BD.text;WB.BD.text=WB.BD.prop.after;await WB.bdCheck(true)};
WB.bdApply=async()=>{const r=await WB.bdApi({op:'apply',text:WB.BD.text});if(r.ok===false)return WB.render();
 WB.BD.applied=true;WB.BD.step='apply';WB.L.edited=true;WB.vFor={};await WB.syncViews();WB.V.layers=await WB.api('/api/layers');WB.render()};
WB.bdHot=()=>{const s=new Set();for(const p of WB.BD?.check?.problems||[]){const m=/'([^']+)'/.exec(p.detail||'');if(m)s.add(m[1])}return s};

WB.bdPanel=()=>{const D=WB.BD, kind=WB.BD_KIND[D.kind], st=WB.BD_STEPS.findIndex(x=>x[0]===D.step);
 const steps=`<div class="bdsteps">${WB.BD_STEPS.map(([k,t],i)=>`<span class="${i<st?'done':i===st?'on':''}">${esc(t)}</span>`).join('')}</div>`;
 const busy=WB.UI.busy?'disabled':'';
 const close=WB.btn('초안 닫기','id="bdx"');
 let body='';
 if(D.step==='up'){
  body=`<p>외부에서 만든 ${esc(kind)} 초안을 붙여 넣거나 파일로 올립니다. JSON이 아니어도 됩니다 — ${D.kind==='skeleton'?'들여쓴 목록(- 이름 (별칭: a, b))도 seed 나무로 맞춥니다':'코드 울타리 · 끝 쉼표 같은 흠은 맞춥니다'}.</p>
   <textarea id="bdraw" rows="12" placeholder="${D.kind==='skeleton'?'- 조립 (별칭: assembly)\n  - 노칭\n    - 노칭 타발':'{ "layer": "...", "categories": { ... } }'}">${esc(D.raw)}</textarea>
   <div class="row"><input type="file" id="bdfile" accept=".json,.md,.txt"></div>
   <div class="acts">${WB.btn('양식 맞추기','id="bdfit" '+busy,'go')}${close}</div>`}
 else{
  const F=D.fit||{}, C=D.check, P=D.prop;
  let seed=null;try{seed=JSON.parse(D.text)}catch(e){}
  const tree=D.kind==='skeleton'&&seed?`<details open class="bskel"><summary>초안 나무${C&&!C.ok?' — 원본이 걸린 이름은 붉게':''}</summary>${WB.treeHtml(WB.seedTree(seed),WB.bdHot())}</details>`:'';
  const fitSec=`<h4 class="lh">양식 맞춤 <small>${esc(F.by||'')}</small></h4>${F.notes?.length?`<ul>${F.notes.map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:'<p class="small">맞출 것이 없었습니다(이미 원본 양식).</p>'}${F.error?`<p class="err">${esc(F.error)}</p>`:''}`;
  const chk=C?`<h4 class="lh">${D.step==='recheck'||D.step==='apply'?'다시 판정':'원본 판정'} — ${C.ok?'<span class="ok">통과</span>':'<span class="bad">걸림</span>'}</h4>
    ${C.note?`<p class="bad small">${esc(C.note)}</p>`:''}
    <ul class="bruns">${C.runs.map(r=>`<li><code>${esc(r.cmd)}</code> → rc ${esc(r.rc)}</li>`).join('')}</ul>
    ${C.problems.length?`<ul>${C.problems.map(p=>`<li><b>${esc(p.tag)}</b> ${esc(p.label)} — ${esc(p.detail)}${p.lines?.length?` <small>(${p.lines.map(n=>n+'행').join(' · ')})</small>`:''}</li>`).join('')}</ul>`:''}
    <details><summary>지금 세계의 파일과 비교(전/후)</summary>${WB.diffHtml(C.diff)}</details>`:'';
  const prop=P&&D.step==='prop'?`<h4 class="lh">보정 제안 <small>${esc(P.by)}${P.by==='mock 규칙'?' — 실호출이면 플랫폼 LLM이 냅니다':''}</small></h4>
    ${P.error?`<p class="err">${esc(P.error)}</p>`:''}
    ${P.changes.length?`<ol class="bchg">${P.changes.map(c=>`<li><b>${esc(c.what)}</b><br><span class="small">${esc(c.why)}</span>${c.evidence?`<blockquote>원본 판정: ${esc(c.evidence)}</blockquote>`:''}</li>`).join('')}</ol>`:'<p class="small">규칙으로 고칠 것을 찾지 못했습니다.</p>'}
    ${P.ask?.length?`<p class="small">사람이 정할 것</p><ul>${P.ask.map(a=>`<li>${esc(a)}</li>`).join('')}</ul>`:''}
    <details open><summary>제안 전/후</summary>${WB.diffHtml(P.diff)}</details>`:'';
  let acts='';
  if(D.step==='fit')acts=WB.btn('원본 판정','id="bdchk" '+busy,'go');
  else if((D.step==='check'||D.step==='recheck')&&C&&!C.ok)acts=WB.btn('보정 제안 받기','id="bdprop" '+busy,'go')+WB.btn('내가 고치기','id="bdedit"');
  else if(D.step==='prop')acts=(P.changes.length?WB.btn('제안 받아들이고 다시 판정','id="bdtake" '+busy,'go'):'')+WB.btn('내가 고치기','id="bdedit"');
  else if((D.step==='check'||D.step==='recheck')&&C?.ok)acts=WB.btn('적용(작업 세계의 '+(D.kind==='config'?'config.json':'골격 파일')+')','id="bdapp" '+busy,'go')+WB.btn('내가 고치기','id="bdedit"');
  else if(D.step==='apply')acts=WB.btn('미리 보기(bootstrap --dry-run)','id="bdpre"',D.kind==='config'?'go':'')+WB.btn('적용 — 층 그래프 다시 세우기(bootstrap)','id="bdrun"',D.kind==='skeleton'?'go':'');
  const done=D.step==='apply'?`<p class="ok"><b>적용했습니다.</b> 작업 세계의 ${esc(D.layer)} ${esc(kind)}를 바꿨습니다(이전 판은 보관). ${D.kind==='skeleton'?'층 그래프는 아직 앞 골격입니다. 원본 미리 보기(--dry-run)는 공통 config만 판정해 골격 변화를 보이지 않습니다 — 골격 변화(대표 흐름 · 옛 노드 잔존 · 걷은 별칭)는 적용(bootstrap) 줄에 나옵니다.':'이제 원본 미리 보기로 공통 config 영향 · 새 카테고리를 봅니다.'}</p>`:'';
  body=`${done}${D.step!=='apply'?fitSec:''}${tree}${chk}${prop}<div class="acts">${acts}${close}</div>`}
 return {kicker:`정보층 초안 · ${D.layer}`,title:`${kind} 초안`,cls:D.check&&!D.check.ok&&D.step!=='prop'?'hold':'now',html:steps+body,
  aux:D.check?`<div class="pane"><h4 class="lh">원본이 낸 줄 그대로</h4>${D.check.runs.map(r=>`<p class="small"><code>${esc(r.cmd)}</code> → rc ${esc(r.rc)}</p><pre class="bdiff">${esc(r.lines.join('\n'))}</pre>`).join('')}</div>`:'',
  bind(r){const q=s=>r.querySelector(s);
   q('#bdx').onclick=()=>{WB.BD=null;WB.UI.err='';WB.render()};
   const f=q('#bdfile');if(f)f.onchange=()=>{const x=f.files[0];if(!x)return;const rd=new FileReader();rd.onload=()=>{q('#bdraw').value=String(rd.result);WB.BD.raw=String(rd.result)};rd.readAsText(x,'utf-8')};
   const rw=q('#bdraw');if(rw)rw.oninput=()=>{WB.BD.raw=rw.value};
   const g=q('#bdfit');if(g)g.onclick=()=>WB.bdFit(q('#bdraw').value);
   const c=q('#bdchk');if(c)c.onclick=()=>WB.bdCheck(false);
   const p=q('#bdprop');if(p)p.onclick=WB.bdPropose;
   const t=q('#bdtake');if(t)t.onclick=WB.bdTake;
   const e=q('#bdedit');if(e)e.onclick=()=>{WB.BD.raw=WB.BD.text;WB.BD.step='up';WB.render()};
   const a=q('#bdapp');if(a)a.onclick=WB.bdApply;
   const pv=q('#bdpre');if(pv)pv.onclick=()=>{WB.BD=null;WB.layerRun('boot_dry')};
   const rn=q('#bdrun');if(rn)rn.onclick=()=>{WB.BD=null;WB.layerRun('boot')}}}};
WB.bootIdle=WB.idle.layer;
WB.idle.layer=()=>WB.BD&&!WB.ST?.running?WB.bdPanel():WB.bootIdle();
