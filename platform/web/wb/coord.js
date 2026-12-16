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
 if(!isApply())return {kicker:'재연결 계획',title:`문서 좌표 「${R.coord}」 — 재연결 대기 ${R.holds}항목이 다시 섭니다`,
  html:`<p>${esc(R.rec)}</p><p>${esc(R.plan)}</p><p class="small">계획만 보았습니다 — 그래프에 쓴 것은 없습니다.</p>
   <div class="acts">${WB.btn('적용 — 문서 좌표 기록 + 재연결','id="capply"','go')}${WB.btn('다른 골격 고르기','id="cback"')}</div>`,
  bind(rt){rt.querySelector('#capply').onclick=()=>WB.more('relink',t);rt.querySelector('#cback').onclick=()=>{WB.CO.back=true;WB.render()}}};
 const bad=R.stop||(R.left>0);
 return {kicker:'재연결 결과',cls:bad?'hold':'now',title:R.stop?'사전 점검에서 멈췄습니다 — 그래프 쓰기 0':bad?`문서 좌표를 정한 뒤에도 ${R.left}항목이 남았습니다`:`재연결 대기 ${R.joined}항목을 모두 이었습니다`,
  html:`<p>${esc(R.rec)}</p><p>${esc(R.fin||R.stop||'')}</p>
   ${bad&&!R.stop?`<p class="warn">허브 기준으로는 문서 좌표를 정한 뒤에도 남는 보류는 결함입니다. 원본 결함 후보로 올립니다 — 문서 ${esc(R.doc)} · 좌표 ${esc(R.coord)} · 남음 ${R.left}.</p>`:''}
   ${R.stop?'':`<p class="small">재연결 대기는 항목으로 셉니다. 인입 결과의 보류는 행으로 셉니다 — 행이 다 섰는지는 판정 대장으로 봅니다.</p><div class="acts">${WB.btn('남은 보류 확인 — 판정 대장','id="crep"','go')}</div>`}
   ${WB.thenActs()}`,bind(rt){const b=rt.querySelector('#crep');if(b)b.onclick=()=>WB.more('doc_report',R.doc);WB.bindThen(rt)}}};
// 판정 대장(show report <doc> --rows) — 문서 좌표를 정한 뒤 남은 보류 행
const repRead=()=>{const L=scr();let i=-1;L.forEach((l,k)=>{if(/^■ \S+ 판정 대장 — /.test(l))i=k});if(i<0)return null;const T=L.slice(i);
 const vals=(T.find(l=>/^\s*값 \d+ · /.test(l))||'').trim(), co=(T.find(l=>/문서 좌표 — /.test(l))||'').trim();
 const n=+((vals.match(/보류 (\d+)/)||[])[1]||0), rows=T.filter(l=>/\spending\s*$/.test(l)).map(l=>l.trim().replace(/\s{2,}/g,' · '));
 return {head:T[0].replace(/^■\s*/,''),vals,co,n,rows,doc:(T[0].match(/^■ (\S+) 판정/)||[])[1]}};
const repBox=()=>{const S=WB.ST, R=repRead();if(!R||S.running||S.rc!==0)return null;const set=!/없음/.test(R.co);
 return {kicker:'판정 대장',cls:R.n&&set?'hold':'now',title:R.n?(set?`문서 좌표를 정한 뒤에도 보류 ${R.n}행이 남았습니다`:`보류 ${R.n}행 — 문서 좌표가 아직 없습니다`):'보류 행이 없습니다',
  html:`<p>${esc(R.head)}</p><p class="small">${esc(R.vals)}<br>${esc(R.co)}</p>
   ${R.rows.length?`<ul class="small">${R.rows.slice(0,12).map(r=>`<li>${esc(r)}</li>`).join('')}</ul>`:''}
   ${R.n&&set?`<p class="warn">문서 좌표를 정한 뒤에도 남은 보류라 원본 결함 후보로 올립니다 — 문서 ${esc(R.doc)} · 보류 ${R.n}행.${R.rows.some(r=>/process_ref/.test(r))?' 남은 행은 좌표 행(process_ref)입니다. 원본 주석은 큐가 없는 좌표 행 보류를 재연결이 다시 보지 않는다고 적어 두었습니다. 결함인지 원본 한계인지는 허브가 판정합니다.':''}</p>`:''}
   ${WB.thenActs()}`,bind:WB.bindThen}};
for(const k of ['ppt','prose','table']){const was=WB.idle[k];
 WB.idle[k]=()=>{if(isRep())return repBox();if(!isRelink())WB.CO.back=false;if(isRelink()&&!WB.CO.back)return relinkBox();
  const m=(!WB.ST?.running&&WB.ST?.rc===0)?WB.coordMiss():null;let b=was?was():null;
  if(!m)return b;
  if(!b)b={kicker:'결과',title:'인입을 마쳤습니다',html:WB.thenActs(),bind:WB.bindThen};
  if(typeof b==='string')return b;
  const bind0=b.bind;return {...b,html:b.html+section(m),bind(rt){bind0&&bind0(rt);bindPick(rt,m.doc)}}}}
})();
