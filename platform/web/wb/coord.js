// 좌표 미해소 안내 — 인입 결과 화면에 「문서 좌표가 없어 생긴 보류」를 설명하고, 골격 이름을 골라
// 원본 처방 줄(python run.py ops relink all --doc <id> --coord <골격> --actor <이름> [--apply])을 그대로 돌린다.
// 판정 · 쓰기는 원본(cli/ops.py _relink)이 한다. 문서 좌표를 정한 뒤에도 남으면 원본 결함 후보로 표시한다.
(()=>{
'use strict';
WB.CO={pick:null,tree:null,layer:null,open:false};
const scr=()=>WB.ST?.screen||[];
const isRelink=()=>/(^|\s)ops relink all/.test(WB.lastCmd());
const isApply=()=>isRelink()&&/--apply/.test(WB.lastCmd());
const isRep=()=>/(^|\s)show report \S+ --rows/.test(WB.lastCmd());
// 마지막 인입의 좌표 미해소 — [투입] 줄 뒤만 본다
WB.coordMiss=()=>{const L=scr();let i=-1;L.forEach((l,k)=>{if(/\[투입\].*→ doc_id /.test(l))i=k});if(i<0)return null;
 const T=L.slice(i), doc=(T[0].match(/→ doc_id (\S+)/)||[])[1];
 const sum=T.find(l=>/^\s*결과 — 값/.test(l))||T.find(l=>/^\s*요약 — /.test(l))||'';
 const n=+((sum.match(/좌표 미해소로 스코프 노드 미생성 (\d+)/)||[])[1]||0);
 const br=T.find(l=>/보류\(행\) \d+ = /.test(l))||'', co=+((br.match(/좌표 행 (\d+)/)||[])[1]||0), en=+((br.match(/개체 행 (\d+)/)||[])[1]||0);
 const none=T.some(l=>/문서 좌표 — 없음/.test(l));
 const scope=T.find(l=>/문서 좌표 없음 — 범위로 푸는 표기/.test(l));
 if(!doc||!(n||scope)||!none)return null;
 return {doc,n,co,en,scope:scope?scope.trim().replace(/\s*▶.*$/,''):'',sum:sum.trim()}};
const loadTree=async()=>{const lay=WB.flow().layer||'process';if(WB.CO.tree&&WB.CO.layer===lay)return;
 const r=await WB.api('/api/boot');WB.CO.layer=lay;WB.CO.tree=(r.layers?.[lay]?.tree)||[];WB.render()};
const nodes=(ns,d=0)=>ns.filter(n=>n.mark!=='marker').map(n=>`<li${n.kids?.filter(x=>x.mark!=='marker').length?' class="has"':''}><button type="button" class="cnode${WB.CO.pick===n.key?' on':''}" data-coord="${esc(n.key)}">${esc(n.name)}</button>${n.kids?.length?`<ul>${nodes(n.kids,d+1)}</ul>`:''}</li>`).join('');
const picker=m=>{if(!WB.CO.tree){loadTree();return '<p class="small">골격을 읽는 중…</p>'}
 return `<details class="ctree" ${WB.CO.open||!WB.CO.pick?'open':''}><summary>골격 나무(${esc(WB.CO.layer)}) — 이 문서가 속한 공정을 하나 누릅니다</summary><ul class="ctop">${nodes(WB.CO.tree)}</ul></details>
  <p class="small">고른 골격: <b>${esc(WB.CO.pick||'아직 없음')}</b></p>
  <div class="acts">${WB.btn('계획 보기(쓰기 0)',`id="cplan" ${WB.CO.pick?'':'disabled'}`,'go')}${WB.btn('바로 적용',`id="capply" ${WB.CO.pick?'':'disabled'}`)}</div>
  <p class="small">원본에 보낼 줄: <code>python run.py ops relink all --doc ${esc(m.doc)} --coord ${esc(WB.CO.pick||'<골격>')} --actor &lt;이름&gt;</code> (적용이면 끝에 --apply)</p>`};
const bindPick=(rt,doc)=>{rt.querySelectorAll('[data-coord]').forEach(b=>b.onclick=()=>{WB.CO.pick=b.dataset.coord;WB.CO.open=true;WB.render()});
 const d=rt.querySelector('details.ctree');if(d)d.ontoggle=()=>{WB.CO.open=d.open};
 const t=`${doc}|${WB.CO.pick}`;const p=rt.querySelector('#cplan'), a=rt.querySelector('#capply');
 if(p)p.onclick=()=>WB.more('relink_plan',t);if(a)a.onclick=()=>WB.more('relink',t)};
const section=m=>`<div class="coordbox"><h4>좌표 미해소 ${m.n?`${m.n}행`:''}${m.co||m.en?`(좌표 행 ${m.co} · 개체 행 ${m.en})`:''} — 문서 좌표가 없어 생긴 보류입니다</h4>
 <p class="small">원본은 문서 좌표(이 문서가 어느 공정 이야기인지)가 없으면 범위로 풀어야 하는 행을 노드로 세우지 않고 보류합니다. 의도된 동작입니다. 문서 전체가 한 공정이면 골격 이름 하나를 문서 좌표로 적고, 다시 인입하지 않고 이어 붙입니다.</p>
 <p class="small">여러 공정을 다루는 문서면 상위 공정(예: 조립)을 고릅니다 — 하위 공정을 고르면 다른 공정 표기가 「문서 좌표 ↛ 하위」로 어긋납니다(원본 안내).</p>
 ${m.scope?`<p class="small">원본 줄: ${esc(m.scope)}</p>`:''}${picker(m)}</div>`;
// 재연결을 돈 뒤 — 원본 줄을 읽어 보인다
const relinkRead=()=>{const L=scr();let i=-1;L.forEach((l,k)=>{if(/■ 문서 좌표 기록 — /.test(l))i=k});if(i<0)return null;const T=L.slice(i);
 const rec=T[0].trim().replace(/^■\s*/,''), plan=(T.find(l=>/■ 재연결 계획 — /.test(l))||'').trim().replace(/^■\s*/,'');
 const fin=T.find(l=>/^\s*재연결 — 바퀴/.test(l))||'', stop=T.find(l=>/■ 재연결 멈춤/.test(l));
 const left=fin?+((fin.match(/남음 (\d+)/)||[])[1]||0):null, joined=fin?+((fin.match(/이어짐 (\d+)/)||[])[1]||0):null;
 const holds=+((rec.match(/보류 (\d+)항목/)||[])[1]||0), doc=(rec.match(/기록 — (\S+) →/)||[])[1], coord=(rec.match(/→ (.+?) \(출처/)||[])[1];
 return {rec,plan,fin:fin.trim(),stop:stop&&stop.trim(),left,joined,holds,doc,coord}};
const relinkBox=()=>{const S=WB.ST, R=relinkRead();if(!R||S.running||S.rc!==0)return null;const t=`${R.doc}|${R.coord}`;
 if(!isApply())return {kicker:'문서 좌표 — 계획(쓰기 0)',title:`문서 좌표를 「${R.coord}」로 정하면 기다리던 묶음 ${R.holds}개를 다시 판정합니다`,
  html:`<p>원본이 이 문서를 「${esc(R.coord)}」 공정 이야기로 보고, 좌표가 없어 세우지 못했던 행들을 그 아래에서 다시 판정합니다. 지금은 계획만 보았고 그래프에 쓴 것은 없습니다.</p>
   <details class="small"><summary>원본이 낸 줄 그대로 — 누르면 열립니다</summary><p>${esc(R.rec)}</p><p>${esc(R.plan)}</p></details>
   <div class="acts">${WB.btn('적용 — 문서 좌표 기록 + 다시 잇기','id="capply"','go')}${WB.btn('다른 골격 고르기','id="cback"')}</div>`,
  bind(rt){rt.querySelector('#capply').onclick=()=>WB.more('relink',t);rt.querySelector('#cback').onclick=()=>{WB.CO.back=true;WB.render()}}};
 const bad=R.stop||(R.left>0);
 // 적용이 통과하면 판정 대장(읽기만)을 이어 돌려, 어느 쪽 · 상자가 풀렸고 무엇이 남았는지 덱 위에 표시한다
 const key=(WB.ST.steps||[]).length;if(!bad&&WB.CO.autoRep!==key){WB.CO.autoRep=key;setTimeout(()=>WB.more('doc_report',R.doc),0)}
 return {kicker:'문서 좌표 적용',cls:bad?'hold':'now',title:R.stop?'사전 점검에서 멈췄습니다 — 그래프에 쓴 것은 없습니다':bad?`문서 좌표를 「${R.coord}」로 적었지만 기다리던 묶음 ${R.left}개가 아직 남았습니다`:`문서 좌표를 「${R.coord}」로 적고, 기다리던 묶음 ${R.joined}개를 다시 이었습니다`,
  html:`<p>${R.stop?esc(R.stop):bad?'남은 묶음은 원본 결함 후보입니다(허브 기준 — 문서 좌표를 정한 뒤에도 남으면 결함).':'어느 쪽 · 상자의 행이 섰고 무엇이 남았는지 판정 대장을 읽어 왼쪽 덱 위에 표시합니다.'}</p>
   <details class="small"><summary>원본이 낸 줄 그대로 — 누르면 열립니다</summary><p>${esc(R.rec)}</p><p>${esc(R.fin||'')}</p></details>
   ${R.stop?'':`<div class="acts">${WB.btn('덱 위에 다시 표시 — 판정 대장','id="crep"','go')}</div>`}
   ${WB.thenActs()}`,bind(rt){const b=rt.querySelector('#crep');if(b)b.onclick=()=>WB.more('doc_report',R.doc);WB.bindThen(rt)}}};
// 판정 대장(show report <doc> --rows) — 대장 행을 쪽 · 상자 단위로 읽는다
const repRead=()=>{const L=scr();let i=-1;L.forEach((l,k)=>{if(/^■ \S+ 판정 대장 — /.test(l))i=k});if(i<0)return null;const T=L.slice(i);
 const vals=(T.find(l=>/^\s*값 \d+ · /.test(l))||'').trim(), co=(T.find(l=>/문서 좌표 — /.test(l))||'').trim();
 const coord=(co.match(/문서 좌표 — (.+?) \(/)||[])[1]||'';
 const n=+((vals.match(/보류 (\d+)/)||[])[1]||0);
 const row=l=>{const m=l.match(/^\s{2}(슬라이드 \d+|S\d+-[A-Z]+\d+)\s{2,}(\S+)\s+(.+?)\s→\s(.+?)\s{2,}(\S+)\s+(\S+)\s*(.*)$/);if(!m)return null;
  const [,at,cat,src,dst,how,res,note]=m, sl=+((at.match(/^슬라이드 (\d+)/)||at.match(/^S(\d+)-/))[1]);
  return {at,box:/^S\d+-/.test(at)?at:null,slide:sl,cat,src:src.trim(),dst:dst.trim().replace(/\s*\([0-9A-Z]{4,}\)$/,''),res,note:note.trim(),raw:l.trim().replace(/\s{2,}/g,' · ')}};
 const all=T.map(row).filter(Boolean), rows=all.filter(r=>r.res==='pending').map(r=>r.raw);
 const fixed=coord?all.filter(r=>r.res!=='pending'&&r.dst.startsWith(coord+'::')):[], left=all.filter(r=>r.res==='pending');
 const fixN=+(((T.find(l=>/인입 뒤 재연결이 고친 행 \d+/.test(l))||'').match(/고친 행 (\d+)/)||[])[1]||0);
 return {head:T[0].replace(/^■\s*/,''),vals,co,coord,n,rows,fixed,left,fixN,doc:(T[0].match(/^■ (\S+) 판정/)||[])[1]}};
const afterRelink=()=>{const s=WB.ST?.steps||[];return /ops relink all .*--apply/.test((s[s.length-2]?.cmd||[]).join(' '))};
const CAT={process_ref:'쪽 · 상자의 공정 좌표',Process:'공정',Unit:'설비',Property:'관리 항목'};
const where=r=>r.box?`${r.slide}쪽 ${r.box} 상자`:`${r.slide}쪽 전체`;
const go=r=>r.box?`data-box="${esc(r.box)}"`:`data-goslide="${r.slide}"`;
const repBox=()=>{const S=WB.ST, R=repRead();if(!R||S.running||S.rc!==0)return null;const set=!/없음/.test(R.co);
 const fx=R.fixed.map(r=>`<li><button type="button" class="pill add" ${go(r)}>${esc(where(r))}</button> ${esc(r.src)}(${esc(CAT[r.cat]||r.cat)}) → <b>${esc(r.dst)}</b> 새 노드로 섰습니다</li>`).join('');
 const lf=R.left.map(r=>`<li><button type="button" class="pill del" ${go(r)}>${esc(where(r))}</button> ${r.cat==='process_ref'?`이 쪽에서 공정 이름을 찾지 못해 쪽의 공정 좌표가 비어 있습니다`:`${esc(r.src)}(${esc(CAT[r.cat]||r.cat)})의 자리를 아직 못 정했습니다`}</li>`).join('');
 const ttl=!R.n?(R.fixed.length?`문서 좌표 「${R.coord}」로 ${R.fixed.length}행이 섰고, 남은 보류는 없습니다`:'보류 행이 없습니다')
  :set?(R.fixed.length?`문서 좌표 「${R.coord}」로 ${R.fixed.length}행이 섰고, ${R.n}행이 남았습니다`:`문서 좌표를 정한 뒤에도 보류 ${R.n}행이 남았습니다`):`보류 ${R.n}행 — 문서 좌표가 아직 없습니다`;
 return {kicker:afterRelink()?'문서 좌표 적용 결과':'판정 대장',cls:R.n&&set?'hold':'now',title:ttl,
  html:`${fx?`<h4 class="lh">선 행 — 왼쪽 덱에 초록으로 표시</h4><ul class="small cofx">${fx}</ul>`:''}
   ${lf?`<h4 class="lh">남은 행 — 왼쪽 덱에 빨강으로 표시</h4><ul class="small cofx">${lf}</ul>`:''}
   ${R.n&&set&&R.left.some(r=>r.cat==='process_ref')?`<p class="warn">남은 행은 쪽 전체의 공정 좌표 행입니다. 문서 좌표를 정한 뒤에도 남았으니 원본 결함 후보로 올립니다. 원본 주석에는 「큐가 없는 좌표 행 보류는 재연결이 다시 보지 않는다」고 적혀 있어, 결함인지 원본 한계인지는 허브가 판정합니다.</p>`:R.n&&set?`<p class="warn">문서 좌표를 정한 뒤에도 남은 보류라 원본 결함 후보로 올립니다 — 문서 ${esc(R.doc)} · 보류 ${R.n}행.</p>`:''}
   <details class="small"><summary>원본이 낸 줄 그대로 — 누르면 열립니다</summary><p>${esc(R.head)}<br>${esc(R.vals)}<br>${esc(R.co)}</p>${R.rows.length?`<ul>${R.rows.slice(0,12).map(r=>`<li>${esc(r)}</li>`).join('')}</ul>`:''}</details>
   ${WB.thenActs()}`,bind(rt){rt.querySelectorAll('[data-box]').forEach(b=>b.onclick=()=>WB.goShape(b.dataset.box));
    rt.querySelectorAll('[data-goslide]').forEach(b=>b.onclick=()=>{WB.UI.lit=null;const el=document.getElementById('sl'+b.dataset.goslide);if(el)el.scrollIntoView({block:'start'})});WB.bindThen(rt)}}};
// 덱 위 표시 — 판정 대장을 읽은 뒤 선 행(초록) · 남은 행(빨강)
WB.slideMarks.push(s=>{if(!isRep())return {};const R=repRead();if(!R)return {};
 const mine=[...R.fixed.map(r=>({...r,ok:1})),...R.left.map(r=>({...r,ok:0}))].filter(r=>r.slide===s.index);if(!mine.length)return {};
 const shapes={};let side='';
 for(const r of mine){const tag=r.ok?'섰음':'남음';
  if(r.box)shapes[r.box]={cls:r.ok?'cofix':'cowait',badge:`${tag} · ${r.src}`,title:`${r.src} → ${r.dst}`};
  side+=`<p class="small ${r.ok?'ok':'bad'}"><b>${tag}</b> — ${r.box?esc(r.box)+' ':'쪽 전체 '}${r.cat==='process_ref'?'공정 좌표':esc(r.src)}${r.ok?` → ${esc(r.dst)}`:''}</p>`}
 return {shapes,side,cls:mine.some(r=>!r.ok&&!r.box)?'cowait':mine.some(r=>r.ok&&!r.box)?'cofix':''}});
for(const k of ['ppt','prose','table']){const was=WB.idle[k];
 WB.idle[k]=()=>{if(isRep())return repBox();if(!isRelink())WB.CO.back=false;if(isRelink()&&!WB.CO.back)return relinkBox();
  const m=(!WB.ST?.running&&WB.ST?.rc===0)?WB.coordMiss():null;let b=was?was():null;
  if(!m)return b;
  if(!b)b={kicker:'결과',title:'인입을 마쳤습니다',html:WB.thenActs(),bind:WB.bindThen};
  if(typeof b==='string')return b;
  const bind0=b.bind;return {...b,html:b.html+section(m),bind(rt){bind0&&bind0(rt);bindPick(rt,m.doc)}}}}
})();
