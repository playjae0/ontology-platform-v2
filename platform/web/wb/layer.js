// 정보층 — 층 · 카테고리 · home · 골격 선언(bootstrap)과 그 층이 등록에 주는 영향.
// 고치기는 작업 세계의 층 config · 공통 config 한 곳(/api/layers) · 판정은 원본 `run.py bootstrap --dry-run` · `bootstrap`이 낸 줄.
'use strict';
WB.views.layer=['layers'];
WB.L={edited:false};
WB.layerEdit=async body=>{WB.UI.err='';const r=await WB.api('/api/layers',body);if(!r.ok){WB.UI.err=r.why||'고치지 못했습니다'}else{WB.L.edited=true}
 WB.V.layers=await WB.api('/api/layers');WB.render();return r.ok};
WB.layerRun=async kind=>{WB.L.edited=false;await WB.more(kind,'')};
// 마지막 bootstrap 명령과 그 줄
WB.bootLast=()=>{const S=WB.ST, sc=S?.screen||[];let i=-1;for(let j=sc.length-1;j>=0;j--)if(/^\$ python run\.py bootstrap/.test(sc[j])){i=j;break}
 if(i<0)return null;return {dry:/--dry-run/.test(sc[i]),lines:sc.slice(i+1),rc:S.rc}};
WB.layerStage=()=>{const b=WB.bootLast();if(WB.L.edited)return 'edit';if(!b)return 'list';return b.dry?'preview':'apply'};

// bootstrap 줄 → 화면 묶음
WB.bootRead=lines=>{const R={change:[],newcat:[],old:[],warn:[],stop:[],layers:[],recheck:[],impact:[],hold:[],other:[],sum:null};let cur=null;
 for(const raw of lines){const l=raw.replace(/\s+$/,'');if(!l.trim())continue;let m;
  if((m=/^\[bootstrap\] --dry-run — (.*)$/.exec(l))){R.sum=m[1];cur=null;continue}
  if((m=/^\[bootstrap\] 공통 config (.*)$/.exec(l))){R.change.push(m[1]);cur=null;continue}
  if((m=/^\[bootstrap\] 새 카테고리 '(\w+)'\((\w+)\)/.exec(l))){cur={name:m[1],layer:m[2],cands:[],rule:''};R.newcat.push(cur);continue}
  if(cur&&(m=/^\s+'(\w+)' home (\w+) · used_by \[([^\]]*)\] — (\w+): (.*)$/.exec(l))){cur.cands.push({name:m[1],home:m[2],def:m[5]});continue}
  if(cur&&(m=/^\s+이름 규칙: (.*)$/.exec(l))){cur.rule=m[1];continue}
  cur=null;
  if((m=/^\[bootstrap\] 옛 모양 config — (.*)$/.exec(l))){R.stop.push('층 선언이 새 모양과 다릅니다 — '+m[1].split(' · ')[0]);continue}
  if((m=/^\s+· 층 (\w+)가 home\((\w+)\)이 아닌 카테고리 '(\w+)'를 정의한다/.exec(l))){R.old.push({layer:m[1],home:m[2],name:m[3]});continue}
  if((m=/^\[bootstrap\] ⚠ (.*)$/.exec(l))){R.warn.push(m[1]);continue}
  if((m=/^\[bootstrap\] (\w+): 노드 ([\d,]+) · 엣지 ([\d,]+)/.exec(l))){R.layers.push({layer:m[1],text:`노드 ${m[2]} · 엣지 ${m[3]}`});continue}
  if((m=/^\[bootstrap\] (\w+): 골격 선언 없음/.exec(l))){R.layers.push({layer:m[1],text:'골격 없음 — 문서 인입으로만 노드가 생깁니다'});continue}
  if((m=/^\[bootstrap\] (\w+): \[상태\] (.*)$/.exec(l))){R.stop.push(`층 ${m[1]} 골격 — ${m[2]}`);continue}
  if(/^\[bootstrap\] 등록 스키마 재대조/.test(l))continue;
  if((m=/^\s{2}(\S+)\s+(PASS|FAIL)\b\s*—?\s*(.*)$/.exec(l))){R.recheck.push({dt:m[1],ok:m[2]==='PASS',text:m[3]});continue}
  if((m=/^\[bootstrap\] config 영향 — (.*)$/.exec(l))){R.impact.push(m[1]);continue}
  if((m=/^\[bootstrap\] 보류 (.*)$/.exec(l))){R.hold.push(m[1].replace(/ · 지금 붙이려면.*$/,''));continue}
  if(/▶ 다음 줄/.test(l))continue;
  if(/^\[n10\]|^\s{2}\[|^\s+계기판|^\s+\(짧은 이름|^\[bootstrap\] 골격 '|^\[bootstrap\] 동의어/.test(l))continue;
  if(/^\[bootstrap\]|^\s*[ⓐ-ⓩ]/.test(l))R.other.push(l.replace(/^\[bootstrap\]\s*/,''))}
 return R};

// ---------------------------------------------------------------- 왼쪽: 층 목록(선언)
WB.leftOf.layer=L=>{const V=WB.V.layers;
 if(!V){L.innerHTML='<div class="pane">층을 읽는 중…</div>';return}
 if(V.none){L.innerHTML='<div class="pane">이 작업 세계에 층 폴더가 없습니다. 시작을 누르면 세계를 세웁니다.</div>';return}
 const C=V.common||{}, names=Object.keys(V.layers), allCats=[...new Set([...Object.keys(C),...names.flatMap(l=>Object.keys(V.layers[l].categories))])].sort();
 const busy=!!WB.ST?.running, dis=busy?'disabled':'';
 const block=ly=>{const x=V.layers[ly], cats=x.categories, sk=x.skel, own=Object.keys(cats), bi=x.registration==='builtin';
  const others=allCats.filter(c=>!own.includes(c));
  return `<div class="layer" data-ly="${esc(ly)}"><h3>${esc(ly)} <small>${bi?'내장 층':own.length||x.uses.length?'층':'새 층 — 카테고리를 더합니다'}</small></h3>
   <table class="lt"><thead><tr><th>카테고리</th><th>정의문</th><th>home</th><th></th></tr></thead><tbody>
   ${own.map(c=>{const h=C[c]?.home, u=C[c]?.used_by||[];return `<tr><td><b>${esc(c)}</b>${sk?.category===c?' <span class="pill">골격</span>':''}</td><td class="def">${esc(cats[c])}</td>
     <td>${u.length>1||(h&&h!==ly)?`<select data-home="${esc(c)}" ${dis}>${[...new Set([...u,ly])].map(l=>`<option ${l===h?'selected':''}>${esc(l)}</option>`).join('')}</select>`:esc(h||'(적용 전)')}</td>
     <td>${bi?'':`<button class="mini" data-rm="${esc(c)}" ${dis} title="이 층 선언에서 뺍니다">빼기</button>`}</td></tr>`}).join('')}
   ${bi?'':`<tr class="add"><td><input data-nn placeholder="새 카테고리(영문)" ${dis}></td><td><input data-nd placeholder="정의문 — 무엇이 이 카테고리인가 · 무엇은 아닌가" ${dis}></td><td colspan="2"><button class="mini" data-add ${dis}>더하기</button></td></tr>`}
   </tbody></table>
   <div class="uses"><span class="t">다른 층에서 가져다 쓰는 카테고리</span>${others.map(c=>`<label><input type="checkbox" data-use="${esc(c)}" ${x.uses.includes(c)?'checked':''} ${busy||bi?'disabled':''}> ${esc(c)}<small>${C[c]?.home?' · '+esc(C[c].home):''}</small></label>`).join('')||'<span class="small">없음</span>'}</div>
   <div class="skel"><span class="t">골격</span>${sk&&sk.type!=='flat'?`<span>${esc(sk.category)} · ${esc(sk.type)} 파일(${esc(sk.source||'')}) — 파일 골격은 여기서 고치지 않습니다</span>`:
     `<select data-skc ${dis}><option value="">골격 없음</option>${own.map(c=>`<option ${sk?.category===c?'selected':''}>${esc(c)}</option>`).join('')}</select>
      <input data-skd placeholder="골격 이름 목록 — 쉼표로(예: 단락, 화재)" value="${esc((sk?.data||[]).join(', '))}" ${dis}><button class="mini" data-sk ${dis}>골격 정하기</button>`}</div></div>`};
 L.innerHTML=`<div class="filebar"><b>정보층 선언</b><span class="small">작업 세계의 layers/ — 고친 뒤 「미리 보기」로 원본 판정을 봅니다</span></div>
  <div class="pane layers">${names.map(block).join('')}
  <div class="layer newl"><div class="row"><input id="nl" placeholder="새 층 이름(영문 소문자 — 예: equip)" ${dis}><button class="mini" id="nlgo" ${dis}>새 층 만들기</button></div></div></div>`;
 const q=(s,r=L)=>r.querySelector(s);
 L.querySelectorAll('.layer[data-ly]').forEach(b=>{const ly=b.dataset.ly;
  b.querySelectorAll('[data-rm]').forEach(x=>x.onclick=()=>WB.layerEdit({op:'remove',layer:ly,name:x.dataset.rm}));
  b.querySelectorAll('[data-home]').forEach(x=>x.onchange=()=>WB.layerEdit({op:'home',layer:x.value,name:x.dataset.home}));
  const add=q('[data-add]',b);if(add)add.onclick=()=>WB.layerEdit({op:'add',layer:ly,name:q('[data-nn]',b).value.trim(),text:q('[data-nd]',b).value});
  b.querySelectorAll('[data-use]').forEach(x=>x.onchange=()=>WB.layerEdit({op:'uses',layer:ly,uses:[...b.querySelectorAll('[data-use]:checked')].map(y=>y.dataset.use)}));
  const sk=q('[data-sk]',b);if(sk)sk.onclick=()=>WB.layerEdit({op:'skeleton',layer:ly,name:q('[data-skc]',b).value,data:q('[data-skd]',b).value.split(/[,，]/)})});
 q('#nlgo').onclick=()=>WB.layerEdit({op:'new_layer',name:q('#nl').value.trim()})};

// ---------------------------------------------------------------- 오른쪽: 미리 보기 · 적용 · 영향
WB.idle.layer=()=>{const S=WB.ST, b=WB.bootLast(), st=WB.layerStage();
 if(!S.cmd)return null;
 if(S.running)return {kicker:'처리 중',title:b&&!b.dry?'층을 세우는 중입니다':'원본이 층 선언을 판정하는 중입니다'};
 const R=b?WB.bootRead(b.lines):null, stops=R?(R.stop.length+R.old.length+(/멈출 것 [1-9]/.test(R.sum||'')?1:0)):0;
 const canApply=st==='preview'&&b.rc===0&&!stops;
 const acts=`<div class="acts">${WB.btn('미리 보기','id="lpre"',st!=='preview'?'go':'')}${WB.btn('적용','id="lapp"',canApply?'go':'')}</div>
  <p class="small">미리 보기는 쓰기 0(bootstrap --dry-run) · 적용은 공통 config를 맞추고 층 그래프를 다시 세웁니다(bootstrap).</p>`;
 const bind=r=>{r.querySelector('#lpre').onclick=()=>WB.layerRun('boot_dry');r.querySelector('#lapp').onclick=()=>WB.layerRun('boot');
  r.querySelectorAll('[data-fix]').forEach(x=>x.onclick=async()=>{for(const op of JSON.parse(x.dataset.fix))if(!await WB.layerEdit(op))return;WB.layerRun('boot_dry')});
  WB.bindThen(r)};
 if(st==='edit'||!b)return {kicker:'고치기',title:st==='edit'?'층 선언을 고쳤습니다 — 아직 판정 전':'층 선언',html:`<p>왼쪽에서 층 · 카테고리 · home · 골격을 고친 뒤 미리 보기로 원본 판정을 봅니다.</p>${acts}`,bind};
 const V=WB.V.layers||{layers:{}}, usesOf=ly=>V.layers[ly]?.uses||[];
 const sec=(t,h)=>h?`<h4 class="lh">${esc(t)}</h4>${h}`:'';
 const fix=(label,ops)=>`<button class="mini" data-fix='${esc(JSON.stringify(ops))}'>${esc(label)}</button>`;
 const fixOld=R.old.map(o=>`<li>층 <b>${esc(o.layer)}</b>이 <b>${esc(o.name)}</b>를 정의하지만 이 카테고리의 home은 <b>${esc(o.home)}</b>입니다. 정의문은 home 한 곳에만 둡니다.
   ${fix(`${o.layer}에서 정의 빼고 가져다 쓰기`,[{op:'remove',layer:o.layer,name:o.name},{op:'uses',layer:o.layer,uses:[...new Set([...usesOf(o.layer),o.name])]}])}</li>`).join('');
 const newc=R.newcat.map(n=>`<li><b>${esc(n.name)}</b>(${esc(n.layer)})는 새 카테고리입니다. 같은 뜻의 기존 카테고리가 있으면 그 이름을 써야 노드가 하나로 모입니다.
   <ul class="cands">${n.cands.map(c=>`<li><b>${esc(c.name)}</b> · ${esc(c.home)} — ${esc(c.def)}… ${fix(`${n.name} 대신 ${c.name} 쓰기`,[{op:'remove',layer:n.layer,name:n.name},{op:'uses',layer:n.layer,uses:[...new Set([...usesOf(n.layer),c.name])]}])}</li>`).join('')}</ul>
   ${n.rule?`<p class="small">${esc(n.rule)}</p>`:''}</li>`).join('');
 const recheck=R.recheck.length?`<table class="lt"><tbody>${R.recheck.map(x=>`<tr><td><b>${esc(x.dt)}</b></td><td class="${x.ok?'ok':'bad'}">${x.ok?'통과':'다시 등록 필요'}</td><td class="def">${esc(x.text)}</td></tr>`).join('')}</tbody></table>`:'';
 const title=b.dry?(R.sum?`미리 보기 — ${R.sum.replace('쓰기 0 · ','')}`:'미리 보기'):(b.rc===0?'적용했습니다':'적용이 멈췄습니다');
 return {kicker:b.dry?'미리 보기(쓰기 0)':'적용',title,cls:(stops||b.rc)?'hold':'now',
  html:`${sec('멈출 것',R.stop.length||R.old.length?`<ul>${R.stop.map(x=>`<li>${esc(x)}</li>`).join('')}${fixOld}</ul>`:'')}
   ${sec('바뀔 것(공통 config)',R.change.length?`<ul>${R.change.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'')}
   ${sec('새 카테고리 확인',newc?`<ul>${newc}</ul>`:'')}
   ${sec('경고',R.warn.length?`<ul>${R.warn.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'')}
   ${sec('층 그래프',R.layers.length?`<ul>${R.layers.map(x=>`<li><b>${esc(x.layer)}</b> — ${esc(x.text)}</li>`).join('')}</ul>`:'')}
   ${sec('등록 스키마에 주는 영향 — 형식마다 다시 대조',recheck)}
   ${sec('지난 인입과 비교',R.impact.length||R.hold.length?`<ul>${R.impact.map(x=>`<li>${esc(x)}</li>`).join('')}${R.hold.map(x=>`<li>보류 ${esc(x)}</li>`).join('')}</ul>`:'')}
   ${sec('그 밖의 줄',R.other.length?`<ul>${R.other.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'')}
   ${b.dry&&!stops&&!R.change.length&&!R.newcat.length?'<p>지금 선언으로는 바뀔 것이 없습니다.</p>':''}
   ${acts}${!b.dry&&b.rc===0?WB.thenActs(['ingest']):''}`,bind}};
