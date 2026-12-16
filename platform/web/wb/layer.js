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
WB.bootRead=lines=>{const R={change:[],newcat:[],old:[],warn:[],stop:[],layers:[],recheck:[],impact:[],hold:[],other:[],flows:[],sum:null};let cur=null,fl=null;
 for(const raw of lines){const l=raw.replace(/\s+$/,'');if(!l.trim())continue;let m;
  // 골격 파생 대표 흐름(n10) — 골격을 바꾸면 여기서 사람이 대조한다
  if((m=/^\[n10\] (\w+) — (.*)$/.exec(l))){fl={layer:m[1],rows:[],notes:[]};R.flows.push(fl);cur=null;continue}
  if(fl&&(m=/^\s{2}\[([^\]]+)\]\s+(.*)$/.exec(l))){fl.rows.push({at:m[1],seq:m[2]});continue}
  if(fl&&(m=/^\s{2}⚠ (.*)$/.exec(l))){R.warn.push(`${fl.layer} — ${m[1]}`);continue}
  if(fl&&(m=/^\s{2}\((.*)\)$/.exec(l))){fl.notes.push(m[1]);continue}
  fl=null;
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
     <td>${sk?.category===c?'':`<button class="mini" data-rm="${esc(c)}" ${dis} title="이 층 선언에서 뺍니다">빼기</button>`}</td></tr>`}).join('')}
   ${`<tr class="add"><td><input data-nn placeholder="새 카테고리(영문)" ${dis}></td><td><input data-nd placeholder="정의문 — 무엇이 이 카테고리인가 · 무엇은 아닌가" ${dis}></td><td colspan="2"><button class="mini" data-add ${dis}>더하기</button></td></tr>`}
   </tbody></table>
   <div class="uses"><span class="t">다른 층에서 가져다 쓰는 카테고리</span>${others.map(c=>`<label><input type="checkbox" data-use="${esc(c)}" ${x.uses.includes(c)?'checked':''} ${busy?'disabled':''}> ${esc(c)}<small>${C[c]?.home?' · '+esc(C[c].home):''}</small></label>`).join('')||'<span class="small">없음</span>'}</div>
   <div class="skel"><span class="t">골격</span>${sk&&sk.type!=='flat'?`<span>${esc(sk.category)} · ${esc(sk.type)} 파일(${esc(sk.source||'')}) — 파일 골격은 아래 「골격 초안 올리기」로 바꿉니다</span>`:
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
  WB.bindThen(r);WB.bindKeep(r)};
 if(st==='edit'||!b)return {kicker:'고치기',title:st==='edit'?'층 선언을 고쳤습니다 — 아직 판정 전':'층 선언',html:`<p>왼쪽에서 층 · 카테고리 · home · 골격을 고친 뒤 미리 보기로 원본 판정을 봅니다.</p>${WB.skelPendingHtml?WB.skelPendingHtml()+WB.skelPendingWarn():''}${acts}`,bind};
 const V=WB.V.layers||{layers:{}}, usesOf=ly=>V.layers[ly]?.uses||[];
 const sec=(t,h)=>h?`<h4 class="lh">${esc(t)}</h4>${h}`:'';
 const fix=(label,ops)=>`<button class="mini" data-fix='${esc(JSON.stringify(ops))}'>${esc(label)}</button>`;
 const fixOld=R.old.map(o=>`<li>층 <b>${esc(o.layer)}</b>이 <b>${esc(o.name)}</b>를 정의하지만 이 카테고리의 home은 <b>${esc(o.home)}</b>입니다. 정의문은 home 한 곳에만 둡니다.
   ${fix(`${o.layer}에서 정의 빼고 가져다 쓰기`,[{op:'remove',layer:o.layer,name:o.name},{op:'uses',layer:o.layer,uses:[...new Set([...usesOf(o.layer),o.name])]}])}</li>`).join('');
 const newc=R.newcat.map(n=>`<li><b>${esc(n.name)}</b>(${esc(n.layer)})는 새 카테고리입니다. 같은 뜻의 기존 카테고리가 있으면 그 이름을 써야 노드가 하나로 모입니다.
   <ul class="cands">${n.cands.map(c=>`<li><b>${esc(c.name)}</b> · ${esc(c.home)} — ${esc(c.def)}… ${fix(`${n.name} 대신 ${c.name} 쓰기`,[{op:'remove',layer:n.layer,name:n.name},{op:'uses',layer:n.layer,uses:[...new Set([...usesOf(n.layer),c.name])]}])}</li>`).join('')}</ul>
   ${n.rule?`<p class="small">${esc(n.rule)}</p>`:''}</li>`).join('');
 const recheck=R.recheck.length?`<table class="lt"><tbody>${R.recheck.map(x=>`<tr><td><b>${esc(x.dt)}</b></td><td class="${x.ok?'ok':'bad'}">${x.ok?'통과':'다시 등록 필요'}</td><td class="def">${esc(x.text)}</td></tr>`).join('')}</tbody></table>`:'';
 const sk=b.dry&&WB.skelPending?WB.skelPending():[];
 const skt=sk.map(([ly,c])=>`${ly} 골격 ${c.before}→${c.after}개`).join(' · ');
 const title=b.dry?(sk.length?`미리 보기 — 골격이 바뀝니다(${skt}) · 멈출 것 ${((R.sum||'').match(/멈출 것 (\d+)/)||[0,stops])[1]}건`:(R.sum?`미리 보기 — ${R.sum.replace('쓰기 0 · ','')}`:'미리 보기')):(b.rc===0?'적용했습니다':'적용이 멈췄습니다');
 return {kicker:b.dry?'미리 보기(쓰기 0)':'적용',title,cls:(stops||b.rc)?'hold':'now',
  html:`${sec('멈출 것',R.stop.length||R.old.length?`<ul>${R.stop.map(x=>`<li>${esc(x)}</li>`).join('')}${fixOld}</ul>`:'')}
   ${sec('바뀔 것(공통 config)',R.change.length?`<ul>${R.change.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'')}
   ${sec('새 카테고리 확인',newc?`<ul>${newc}</ul>`:'')}
   ${sec('경고',R.warn.length?`<ul>${R.warn.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'')}
   ${sec('골격에서 나온 대표 흐름 — 골격 선언과 대조',R.flows.length?R.flows.map(f=>`<p class="small"><b>${esc(f.layer)}</b></p><table class="lt"><tbody>${f.rows.map(x=>`<tr><td><b>${esc(x.at)}</b></td><td class="def">${esc(x.seq)}</td></tr>`).join('')}</tbody></table>${f.notes.map(n=>`<p class="small">${esc(n)}</p>`).join('')}`).join(''):'')}
   ${sec('층 그래프',R.layers.length?`<ul>${R.layers.map(x=>`<li><b>${esc(x.layer)}</b> — ${esc(x.text)}</li>`).join('')}</ul>`:'')}
   ${sec('등록 스키마에 주는 영향 — 형식마다 다시 대조',recheck)}
   ${sec('지난 인입과 비교',R.impact.length||R.hold.length?`<ul>${R.impact.map(x=>`<li>${esc(x)}</li>`).join('')}${R.hold.map(x=>`<li>보류 ${esc(x)}</li>`).join('')}</ul>`:'')}
   ${sec('그 밖의 줄',R.other.length?`<ul>${R.other.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'')}
   ${WB.skelPendingHtml?WB.skelPendingHtml():''}
   ${b.dry&&!stops&&!R.change.length&&!R.newcat.length&&!(WB.skelPending&&WB.skelPending().length)?'<p>지금 선언으로는 바뀔 것이 없습니다.</p>':''}
   ${b.dry&&WB.skelPendingWarn?WB.skelPendingWarn():''}${acts}${!b.dry&&b.rc===0?WB.keepActs()+WB.thenActs(['ingest']):''}`,bind}};

// ---------------------------------------------------------------- 정보층 → 등록 · 인입 잇기
// 같은 작업 세계를 이어 받는다(/api/flow keep) — 정보층에서 고치고 적용한 layers · 그래프 · 등록부가 그대로 다음 흐름에 남는다.
WB.openKeep=async flow=>{WB.UI={...WB.UI,screen:'work',sheet:0,sel:null,lit:null,err:''};WB.V={};WB.vFor={};WB.LD=null;
 const r=await WB.api('/api/flow',{flow,keep:true});if(r.ok===false){WB.UI.err=r.why;WB.render();return}
 await WB.api('/api/gates',{auto:true,hold:false});await WB.api('/api/start',{});location.hash=flow};
WB.keepTargets=()=>(WB.FLOWS||[]).filter(f=>f.stage==='reg'&&f.id!=='wb_any'&&!f.id.startsWith('reg_')&&(WB.DOCS||[]).some(d=>d.flow===f.id));
WB.keepActs=()=>{const T=WB.keepTargets();if(!T.length||!WB.ST?.keep_ok)return '';
 return `<h4 class="lh">이 정보층으로 이어서 등록</h4><p class="small">지금 세계(고친 층 · 다시 세운 그래프)를 그대로 넘깁니다. 등록 화면 옆 패널에 바뀐 것과 그 영향이 나옵니다.</p>
  <div class="acts">${T.map(f=>`<button type="button" class="mini" data-keep="${esc(f.id)}">${esc((WB.DOCS||[]).find(d=>d.flow===f.id)?.name||f.id)}</button>`).join('')}</div>`};
WB.bindKeep=r=>r.querySelectorAll('[data-keep]').forEach(b=>b.onclick=()=>WB.openKeep(b.dataset.keep));

// 등록 화면 옆 패널 — 정보층에서 바꾼 것만, 그리고 그것이 이 등록 · 인입에 주는 것(기존 층 나열이 아니다)
WB.LD=null;
WB.layChange=()=>{const S=WB.ST, sig=S.flow+'|'+S.gen;if(!WB.LD||WB.LD.sig!==sig){WB.LD={sig,d:null};WB.api('/api/layers_diff').then(d=>{if(WB.LD.sig===sig){WB.LD.d=d;WB.render()}});return ''}
 const d=WB.LD.d;if(!d)return '';const c=d.carried, lay=d.flow_layer, dt=d.reg_type;
 const head='<h4 class="lh">정보층에서 바꾼 것 — 이 등록에 주는 영향</h4>';
 if(!c)return `<div class="pane lay">${head}<p class="small">이 세계는 정보층 흐름을 거치지 않아 바꾼 것이 없습니다(기본 층 그대로). 층을 바꿔 등록하려면 「정보층」에서 적용한 뒤 「이어서 등록」으로 옵니다.</p></div>`;
 const warn=c.dirty||c.dry||c.rc!==0?`<p class="bad small">정보층에서 고친 것이 ${c.dirty?'적용 뒤에 또 바뀌어 ':''}적용(bootstrap)되지 않았습니다${c.rc&&!c.dry?' — 적용이 멈췄습니다':''}. 층 파일은 바뀌었지만 공통 config · 그래프는 앞 상태입니다.</p>`:'';
 if(!d.any&&!d.home.length)return `<div class="pane lay">${head}<p class="small">정보층 흐름에서 이어 왔지만 바꾼 것이 없습니다.</p>${warn}</div>`;
 const L=d.layers, mine=L[lay]||{}, li=(x)=>`<li>${x}</li>`, nm=a=>a.map(x=>`<b>${esc(x)}</b>`).join(', ');
 const eff=[];
 if(mine.cat_add?.length)eff.push(li(`${nm(mine.cat_add)} 더함 — 이 형식의 필드를 이 카테고리로 맞출 수 있고(등록 관문 G4C가 층 「${esc(lay)}」의 카테고리와 uses를 봅니다), 인입 추출도 이 카테고리 개체를 세울 수 있습니다.${mine.cat_add.map(x=>mine.defs[x]?`<br><small>${esc(x)}: ${esc(mine.defs[x])}</small>`:'').join('')}`));
 if(mine.cat_del?.length)eff.push(li(`${nm(mine.cat_del)} 뺌 — 이 형식이 이 카테고리를 쓰면 등록 관문 G4C에서 멈춥니다. 이미 등록된 형식은 아래 재대조에서 「다시 등록 필요」가 됩니다.`));
 if(mine.cat_def?.length)eff.push(li(`${nm(mine.cat_def)} 정의문 바뀜 — 등록 생성(LLM)과 인입 추출이 읽는 정의가 바뀝니다. 기본 어댑터 등록(LLM 0)의 나눔은 그대로입니다.`));
 if(mine.use_add?.length)eff.push(li(`${nm(mine.use_add)} 빌려 씀 — 다른 층의 카테고리를 이 층 필드에 쓸 수 있습니다(G4C 통과).`));
 if(mine.use_del?.length)eff.push(li(`${nm(mine.use_del)} 빌림 뺌 — 이 카테고리를 쓰는 필드는 G4C에서 멈춥니다.`));
 if(mine.skel_add?.length||mine.skel_del?.length)eff.push(li(`골격 이름 ${mine.skel_add.length?'+'+nm(mine.skel_add):''} ${mine.skel_del.length?'−'+nm(mine.skel_del):''} — 인입 때 청크를 이 이름에 맞춰 좌표를 붙이고, 등록 관문은 이 목록을 닫힌 목록으로 받습니다.`));
 if(mine.alias_add?.length||mine.alias_del?.length)eff.push(li(`동의어 ${[...mine.alias_add.map(x=>'+'+esc(x)),...mine.alias_del.map(x=>'−'+esc(x))].join(', ')} — 인입 때 이 표기가 그 골격 이름으로 붙습니다.`));
 const others=Object.entries(L).filter(([k,v])=>k!==lay&&v.any).map(([k,v])=>li(`층 <b>${esc(k)}</b> ${v.new?'새로 만듦':''} ${v.cat_add.length?'+'+nm(v.cat_add):''} ${v.cat_del.length?'−'+nm(v.cat_del):''} ${v.skel_add.length||v.skel_del.length?'골격 바뀜':''} — 이 등록(층 ${esc(lay)})의 관문에는 들지 않습니다. 이 층을 쓰는 형식만 재대조에 걸립니다.`));
 const homes=d.home.map(h=>li(`공통 config home — <b>${esc(h.name)}</b>: ${esc(h.was||'없음')} → ${esc(h.now||'없음')}`));
 const rc=[];for(const l of c.lines||[]){const m=/^\s{2}(\S+)\s+(PASS|FAIL)\b\s*—?\s*(.*)$/.exec(l);if(m)rc.push(m)}
 const rtab=rc.length?`<table class="lt"><tbody>${rc.map(m=>`<tr${m[1]===dt?' class="me"':''}><td><b>${esc(m[1])}</b>${m[1]===dt?' <small>이 형식</small>':''}</td><td class="${m[2]==='PASS'?'ok':'bad'}">${m[2]==='PASS'?'통과':'다시 등록 필요'}</td><td class="def">${esc(m[3])}</td></tr>`).join('')}</tbody></table>
   ${rc.some(m=>m[1]===dt)?'':`<p class="small">이 형식(${esc(dt||'')})은 적용 때 아직 등록 전이라 재대조 줄이 없습니다. 확정하면 다음 bootstrap부터 재대조에 듭니다.</p>`}`:'';
 return `<div class="pane lay">${head}<p class="small">정보층 흐름에서 적용한 세계를 이어 받았습니다(${esc(c.boot||'적용 전')}).</p>${warn}
  ${eff.length?`<p class="small">이 형식이 들어갈 층 「${esc(lay)}」</p><ul>${eff.join('')}</ul>`:`<p class="small">이 형식이 들어갈 층 「${esc(lay)}」은 바뀌지 않았습니다.</p>`}
  ${others.length||homes.length?`<ul>${others.join('')}${homes.join('')}</ul>`:''}
  ${rtab?`<h4 class="lh">적용 때 원본이 낸 등록 스키마 재대조</h4>${rtab}`:''}</div>`};
