// 노코드 작업대 — 공통 틀(문서함 · 단계 막대 · 원문 · 판단 칸 · 관문 자동과 멈춤 · 상세 보기).
// 화면은 서버(system_server.py)의 /api만 읽고 쓴다 — 시스템 판단은 모두 run.py(원본 CLI)가 하고, 화면은 그 재료를 원문 위에 그린다.
// 판정 기준: platform/docs/00_판정기준.md (§2 문서 종류별 화면 흐름 · §3 화면 조건 · §4.1 단계 관문 자동).
'use strict';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const WB={
 ST:null, DOCS:[], FLOWS:[], GRID:null, gridFor:null, V:{}, vFor:{}, UI:{screen:'shelf',sheet:0,detail:false,err:'',busy:false,sel:null,lit:null},
 site:{},          // 판단 자리 그리기 — site 이름 → (n) => {title, kicker, html, bind?, aux?}
 marks:[],         // 원문 격자 위 표시 — (sheet) => {rows:{r:{cls,tag,title}}, cells:{addr:{cls,badge,tag,title}}, cols:{C:{tag,cls,color,title}}}
 slideMarks:[],    // 슬라이드 위 표시 — (slide) => {shapes:{id:{cls,badge,title}}, side:html, cur:bool}
 idle:{},          // 물음 없을 때(돌기 전 · 끝난 뒤) 판단 칸 — 종류 → () => html|null
 auxOf:{},         // 아래 칸 — 종류 → () => html|null
 // 원문 위 클릭은 grid.js의 WB.click[종류] — 종류 모듈이 정한다
 views:{},         // 종류별로 읽는 시스템 산출물 — 종류 → ['cells','parsed',...]
};
WB.key=n=>`${n.step}:${n.id}`;
WB.has=(n,v)=>(n.options||[]).some(o=>o.verb===v);
WB.opt=(n,v)=>(n.options||[]).find(o=>o.verb===v);
WB.api=async(path,body)=>{const r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});return r.json()};
WB.flow=()=>WB.FLOWS.find(f=>f.id===WB.ST?.flow)||{};
WB.doc=()=>WB.DOCS.find(d=>d.flow===WB.ST?.flow)||(WB.flow().any?{flow:'wb_any',kind:WB.anyKind(),name:WB.ST?.custom?.file||'내 파일',real:true}:null);
WB.anyKind=()=>{const f=String(WB.ST?.custom?.file||WB.ST?.doc||'').toLowerCase();if(f.endsWith('.pptx'))return 'ppt';
 const g=WB.GRID;if(g?.sheets?.length){const s=g.sheets.filter(x=>x.max_col<=2&&x.max_row>3);if(s.length&&s.length>=g.sheets.length/2)return 'prose'}return 'table'};
WB.kind=()=>WB.doc()?.kind||'table';

// ---------------------------------------------------------------- 물음 · 답
WB.openNeed=()=>{const S=WB.ST;if(!S||!S.running||!S.needs.length)return null;const n=S.needs[S.needs.length-1];
 return (WB.key(n) in S.answers||n.auto||n.step!==S.at)?null:n};
WB.send=async ans=>{const n=WB.openNeed();if(!n||WB.UI.busy)return;WB.UI.busy=true;WB.UI.err='';
 const r=await WB.api('/api/answer',{need:n.id,step:n.step,...ans});WB.UI.busy=false;if(!r.ok){WB.UI.err=r.why||'보내지 못했습니다';WB.render()}};
WB.say=s=>WB.send({say:s});
WB.pick=(verb,args={})=>WB.send({pick:{verb,...args}});
WB.more=async(kind,text)=>{WB.UI.err='';const r=await WB.api('/api/more',{kind,text});if(!r.ok){WB.UI.err=r.why||'시작하지 못했습니다';WB.render()}return r};
WB.isGate=n=>n&&WB.GATES.has(n.site);
WB.GATES=new Set(['ingest.go.step','ingest.go.judge_preview','ingest.go.process_group','ingest.go.judge_mid','ingest.go.lens_preview','ingest.go.outline_nodes','ingest.go.extract']);

// ---------------------------------------------------------------- 단계 막대 — 문서 종류마다(판정 기준 §2)
WB.STAGES={
 table:[['up','올리기'],['reg','등록 · 열 연결'],['confirm','등록 확정'],['coord','문서 좌표'],['read','읽기'],['skel','골격 칸'],['judge','판정'],['check','쓰기 전 확인'],['result','결과']],
 prose:[['up','올리기'],['reg','등록'],['read','시트 역할 · 읽기'],['struct','구조'],['extract','추출'],['check','쓰기 전 확인'],['result','결과']],
 ppt:[['up','올리기'],['reg','등록'],['deck','덱 구조'],['interp','쪽 해석'],['extract','추출'],['check','쓰기 전 확인'],['result','결과']],
 layer:[['list','층 보기'],['edit','고치기'],['preview','미리 보기'],['apply','적용']],
};
WB.stageList=()=>{const k=WB.kind(), f=WB.flow(), L=WB.STAGES[k]||WB.STAGES.table;
 const hasReg=(f.steps||[]).some(s=>/^register (generate|review)/.test(s.cmd))||(f.then||[]).includes('confirm');
 const sites=f.sites||[];
 return L.filter(([key])=>key==='reg'||key==='confirm'?hasReg:key==='coord'?sites.includes('ingest.doc_coord'):true)};
// 물음 하나가 어느 단계인가
WB.stageOfNeed=n=>{const s=n.site||'', st=n.material?.step||'';
 if(s.startsWith('register.'))return 'reg';
 if(s==='ingest.doc_coord')return 'coord';
 if(s==='ingest.sheet_roles')return 'read';
 if(s.startsWith('ingest.structure')||s==='ingest.go.outline_nodes')return 'struct';
 if(s==='ingest.deck')return 'deck';
 if(s==='ingest.interpret'||s==='ingest.reading')return 'interp';
 if(s==='ingest.gate_table')return 'skel';
 if(['ingest.go.judge_preview','ingest.go.process_group','ingest.go.judge_mid','ingest.go.lens_preview'].includes(s))return 'judge';
 if(s==='ingest.go.extract'||s==='ingest.human_gate')return 'extract';
 if(s==='ingest.go.write_result')return 'check';
 if(s==='ingest.go.step'){if(['선택','파싱','좌표'].includes(st))return 'read';if(/판정/.test(st)&&!/추출/.test(st))return 'judge';if(/추출/.test(st))return 'extract';return 'result'}
 return null};
WB.stageNow=()=>{const S=WB.ST, list=WB.stageList().map(x=>x[0]);
 if(WB.kind()==='layer')return WB.layerStage?WB.layerStage():'list';
 if(!S?.cmd)return 'up';
 const near=k=>{if(list.includes(k))return k;const fb={confirm:'reg',coord:'read',read:list.includes('deck')?'deck':'struct',struct:'read',skel:'judge',judge:'extract',interp:'deck'};
  let x=fb[k];for(let i=0;i<3&&x&&!list.includes(x);i++)x=fb[x];return list.includes(x)?x:list[1]};
 let cur='up';
 // 지금 돈 줄 · 도는 줄의 명령
 const steps=S.steps||[], at=Math.min(S.at<0?0:S.at,steps.length-1), cmd=(steps[at]?.cmd||[]).join(' ');
 if(/^register (generate|review)/.test(cmd))cur='reg';else if(/^register confirm/.test(cmd))cur='confirm';else if(/^ingest-file/.test(cmd))cur='read';else if(/^bootstrap/.test(cmd))cur='reg';
 // 그 줄에서 나온 마지막 물음
 for(const n of S.needs)if(n.step===at){const k=WB.stageOfNeed(n);if(k)cur=k}
 if(!S.running&&S.rc===0&&/^ingest-file/.test(cmd)&&!/--split-only/.test(cmd))cur='result';
 return near(cur)};
WB.renderSteps=()=>{const L=WB.stageList(), now=WB.stageNow(), i=L.findIndex(x=>x[0]===now), done=WB.ST?.rc===0&&!WB.ST?.running&&now==='result';
 $('steps').innerHTML=WB.UI.screen==='shelf'?'':L.map(([k,t],j)=>`<span class="${j<i||(done&&j===i)?'done':''} ${j===i&&!done?'on':''}">${esc(t)}</span>`).join('')};

// ---------------------------------------------------------------- 관문 기록 · 멈춤
WB.gateText=n=>{const m=n.material||{}, d=String(m.detail||''), st=m.step||n.stage?.['단계']||'';
 const g=(re)=>{const x=re.exec(d);return x?x[1]:null};
 if(n.site==='ingest.go.process_group')return `${m.group} — 값 ${m.sum?.['값']??'?'} · 붙음 ${m.outcome?.['붙음']??0} · 새로 ${m.outcome?.['새로']??0}`;
 if(n.site==='ingest.go.outline_nodes'){const x=(n.screen||[]).find(l=>/목차 노드화 예고/.test(l))||'';return '목차 노드화 — '+(/제목 (\d+)/.exec(x)?.[1]??'?')+'개 제목'}
 if(st==='선택'){const t=n.stage?.doc_type||g(/→ (\S+) ·/)||'';const f=/형태 판정: (\S+)/.exec(d);return `형식 ${t}로 읽기${f?' · '+(f[1]==='prose'?'산문':f[1]==='table'?'표':f[1]):''}`}
 if(st==='파싱')return `조각 ${g(/조각 (\d+)건/)??'?'}개로 읽음`;
 if(st==='좌표'){const x=g(/정확 일치 (\d+)/), y=g(/잠정 (\d+)종/);return x==='0'&&(y==null||y==='0')?'공정 표기 없음 — 공정 좌표 자리 접음(LLM 0)':`공정 좌표 정확 일치 ${x??'?'}`}
 if(/판정 예고/.test(st))return `판정 예고 — 값 ${g(/값 (\d+)건/)??'?'} · LLM ≤ ${g(/LLM ≤ (\d+)회/)??'?'}회`;
 if(/추출 예고/.test(st))return `추출 예고 — 부를 청크 ${g(/부를 (\d+)/)??'?'} · LLM ≤ ${g(/LLM ≤ (\d+)회/)??'?'}회`;
 if(/추출 결과/.test(st))return `추출 결과 — ${d.split('\n')[0].slice(0,60)}`;
 if(st==='판정')return `판정 — ${d.split('\n')[0].slice(0,60)}`;
 if(st==='부착·엣지')return `관계 ${g(/엣지 \+(\d+)/)??'?'}개 이음`;
 if(st==='큐·요약')return `나중에 볼 것 — ${d.replace(/\b(\w+) (\d+)종\((\d+)행\)/g,(a,k,x,y)=>`${({auto_node:'자동 노드',coord_mismatch:'공정 짝 어긋남',spec_conflict:'규격 다름',hierarchy_unresolved:'계층 미정',orphan_anchor:'소속 없는 공정'})[k]||k} ${x}`).slice(0,70)}`;
 if(n.site.startsWith('register.'))return (n.stage?.['단계']||'')+' — 기본값으로';
 return (st||n.stage?.['단계']||n.site)+(d?' — '+d.split('\n')[0].slice(0,60):'')};
WB.gateLog=()=>(WB.ST?.needs||[]).filter(n=>WB.ST.answers[WB.key(n)]?.gate);
WB.renderBar=()=>{const S=WB.ST, doc=WB.doc();
 if(WB.UI.screen==='shelf'||!S){$('bar').innerHTML=`<span class="now">문서를 고르거나 올립니다</span><span class="ev"></span>${S?WB.modeChip():''}`;return}
 const log=WB.gateLog().slice(-6), run=S.running, now=WB.stageList().find(x=>x[0]===WB.stageNow())?.[1]||'';
 const status=!S.cmd?'시작 전':run?(WB.openNeed()?`${now} — 판단을 기다립니다`:`${now} — 시스템이 처리하는 중`):S.rc===0?`${now} — 끝`:`멈춤 (시스템 rc ${S.rc})`;
 $('bar').innerHTML=`<span class="now">${esc(status)}</span><span class="ev">${log.map(n=>`<span class="chip pass" title="계속할지 묻는 단계라 자동으로 넘겼습니다">${esc(WB.gateText(n))}</span>`).join('')}</span>${doc&&!doc.real?'<span class="chip fail" title="이 문서의 판단 자리는 실호출 경로에서만 섭니다 — 답은 가짜(녹화 뒤 진짜 답으로 다시 확인)">실호출 경로 · 가짜 답</span>':''}${WB.modeChip()}`};
WB.modeChip=()=>{const m=WB.ST?.mode;return `<span class="chip mode" title="${m==='live'?'사내 LLM으로 실제 호출':'mock — 실제 LLM 호출 없음'}">${m==='live'?'실호출':m==='probe'?'탐침':'mock'}</span>`};
WB.renderHold=()=>{const S=WB.ST, b=$('hold'), on=!!S?.gate?.hold;
 b.hidden=!(WB.UI.screen==='work'&&S?.running&&S?.gate?.auto);
 b.classList.toggle('on',on);b.textContent=on?'멈춤 켜짐 — 다음 단계에서 섭니다':'멈춤';
 b.title=on?'눌러서 풀면 멈춘 단계에서 이어 갑니다':'계속할지 묻는 단계에서 서게 합니다(지금까지 한 것은 그대로)'};

// ---------------------------------------------------------------- 판단 칸
WB.box=({kicker,title,html='',cls='now'})=>`<div class="need ${cls}"><div class="k">${esc(kicker||'')}</div><h3>${esc(title||'')}</h3>${html}${WB.UI.err?`<p class="err">${esc(WB.UI.err)}</p>`:''}</div>`;
WB.rejected=n=>{const r=WB.ST?.rejected?.[WB.key(n)];return r?`<p class="err">시스템이 앞 답을 받지 않았습니다 — ${esc(r.why)}</p>`:''};
WB.btn=(label,attrs='',cls='')=>`<button type="button" class="${cls}" ${attrs}>${esc(label)}</button>`;
WB.genericNeed=n=>{const m=n.material||{}, lines=[...(m.title?[m.title]:[]),...(m.lines||[])];
 const opts=(n.options||[]).filter(o=>!Object.values(o).includes('text')&&!Object.values(o).includes('int'));
 const txt=(n.options||[]).find(o=>Object.values(o).includes('text'));
 return {kicker:`${n.stage?.['구간']||''} · ${n.stage?.['단계']||''}`,title:m.title||n.stage?.['단계']||'판단',
  html:`${lines.length>1?`<ul>${lines.slice(1).map(l=>`<li>${esc(l)}</li>`).join('')}</ul>`:''}${m.detail?`<p>${esc(String(m.detail).split('\n')[0])}</p>`:''}
   <div class="acts">${opts.map((o,i)=>WB.btn(o.label||o.verb,`data-say="${esc(o.say??'')}" data-verb="${esc(o.verb)}"`,i===0?'go':'')).join('')}</div>
   ${txt?`<div class="row"><input id="saytxt" placeholder="${esc(txt.label||'글로 답')}"><button type="button" id="saygo">보내기</button></div>`:''}`,
  bind(root){root.querySelectorAll('[data-verb]').forEach(b=>b.onclick=()=>{const s=b.dataset.say;s&&!s.includes('{')?WB.say(s):WB.pick(b.dataset.verb)});
   const g=root.querySelector('#saygo');if(g)g.onclick=()=>{const v=root.querySelector('#saytxt').value.trim();if(v)WB.say(v)}}}};
WB.holdNeed=n=>({kicker:'멈춤',title:`「${WB.stageList().find(x=>x[0]===WB.stageOfNeed(n))?.[1]||n.stage?.['단계']||''}」 단계 앞에서 멈췄습니다`,cls:'hold',
 html:`<p>${esc(WB.gateText(n))}</p>${n.material?.why?`<p class="small">${esc(n.material.why.replace(/\*\*/g,''))}</p>`:''}
  <div class="acts">${WB.btn('이어서','id="hgo"','go')}${WB.btn('여기서 그만두기','id="hq"')}</div>
  <p class="small">그만두면 지금까지 쓴 것은 남고, 이 단계부터는 하지 않습니다.</p>`,
 bind(root){root.querySelector('#hgo').onclick=()=>WB.api('/api/gates',{hold:false});root.querySelector('#hq').onclick=()=>WB.say('q')}});
WB.renderPanel=()=>{const S=WB.ST, n=WB.openNeed(), k=WB.kind();let box;
 if(n&&S.gate?.hold&&(WB.GATES.has(n.site)))box=WB.holdNeed(n);
 else if(n)box=(WB.site[n.site]||WB.genericNeed)(n);
 else box=(WB.idle[k]&&WB.idle[k]())||WB.idleBox();
 if(typeof box==='string')box={html:box,raw:true};
 const P=$('panel');P.innerHTML=box.raw?box.html:WB.box(box)+(n?WB.rejected(n):'');
 if(box.bind)box.bind(P);
 const A=(box.aux!==undefined?box.aux:(WB.auxOf[k]&&WB.auxOf[k]()))||'';
 $('aux').innerHTML=A;$('right').classList.toggle('one',!A);
 if(box.bindAux)box.bindAux($('aux'));else if(WB.auxBind[k])WB.auxBind[k]($('aux'))};
WB.auxBind={};
WB.idleBox=()=>{const S=WB.ST, f=WB.flow();
 if(!S.cmd)return {kicker:'시작 전',title:'이 문서로 시작합니다',html:`<p>${esc(WB.doc()?.task||'')}</p><div class="acts">${WB.btn('시작','id="go"','go')}</div>`,bind(r){r.querySelector('#go').onclick=WB.start}};
 if(S.running)return {kicker:'처리 중',title:'시스템이 처리하는 중입니다',html:WB.logHtml()};
 if(S.rc!==0)return {kicker:'멈춤',title:'시스템이 멈췄습니다',html:`<p>마지막 명령이 끝 코드 ${esc(S.rc)}로 멈췄습니다. 까닭은 「상세 보기」의 시스템 줄에 있습니다.</p>${WB.thenActs()}`,bind:WB.bindThen};
 return {kicker:'끝',title:'이 단계까지 끝났습니다',html:`${WB.logHtml()}${WB.thenActs()}`,bind:WB.bindThen}};
// 흐름 뒤 이어 할 일(같은 문서 · 같은 세계) — 등록 확정 · 인입
WB.THEN={confirm:'등록 확정',interpret:'덱 구조 · 쪽 해석',ingest:'인입 시작(추출 · 쓰기)'};
WB.lastCmd=()=>{const s=WB.ST?.steps||[];return (s[s.length-1]?.cmd||[]).join(' ')};
WB.thenActs=(only)=>{const f=WB.flow(), S=WB.ST, last=WB.lastCmd();if(S.running)return '';
 const can=(f.then||[]).filter(k=>WB.THEN[k]&&(!only||only.includes(k))).filter(k=>k==='confirm'?/^register (generate|review)/.test(last)&&S.rc===0:k==='interpret'?(S.rc===0&&/^register confirm/.test(last)):k==='ingest'?(S.rc===0&&(/^register confirm/.test(last)||/--split-only/.test(last)||/^bootstrap$/.test(last))):true);
 return can.length?`<div class="acts">${can.map((k,i)=>WB.btn(WB.THEN[k],`data-then="${k}"`,i===0?'go':'')).join('')}</div>`:''};
WB.bindThen=root=>root.querySelectorAll('[data-then]').forEach(b=>b.onclick=()=>WB.more(b.dataset.then,''));
WB.logHtml=()=>{const L=WB.gateLog();return L.length?`<ul class="log">${L.map(n=>`<li><span class="t">${esc(WB.stageList().find(x=>x[0]===WB.stageOfNeed(n))?.[1]||'')}</span><span>${esc(WB.gateText(n))}</span></li>`).join('')}</ul>`:''};

// ---------------------------------------------------------------- 원문(왼쪽)
WB.leftOf={};
WB.renderLeft=()=>{const G=WB.GRID, L=$('left');if(WB.leftOf[WB.kind()])return WB.leftOf[WB.kind()](L);
 if(!G){L.innerHTML='<div class="pane">원문을 읽는 중…</div>';return}
 if(G.none||G.error){L.innerHTML=`<div class="pane"><b>원문 없음</b><p class="small">${esc(G.note||G.error||'')}</p></div>`;return}
 if(G.slides)return WB.renderSlides(L);
 if(G.sheets)return WB.renderSheets(L);
 L.innerHTML='<div class="pane">이 꼴의 원문은 아직 화면에 없습니다.</div>'};
WB.fileBar=extra=>{const G=WB.GRID, name=(G?.path||WB.ST?.doc||'').split('/').pop();return `<div class="filebar"><b>${esc(name)}</b>${extra||''}</div>`};

// ---------------------------------------------------------------- 상세 보기(원시 · 명령 줄 — 개발용)
WB.renderDetail=()=>{const D=$('detail');D.hidden=!WB.UI.detail;if(!WB.UI.detail)return;const S=WB.ST||{}, n=WB.openNeed()||S.needs?.[S.needs.length-1];
 D.innerHTML=`<button class="x mini" type="button" id="dx">닫기</button>
  <div class="col"><h2>지금 물음 — 시스템이 낸 줄 그대로${n?` · 자리 ${esc(n.site)}`:''}</h2><pre>${esc(n?[...(n.block||[]),n.prompt||''].join('\n'):'물음 없음')}</pre>
   <h2 style="margin-top:12px">명령 줄</h2><pre>${esc((S.steps||[]).map((s,i)=>`${i===S.at&&S.running?'▶':' '} python run.py ${s.cmd.join(' ')}${s.rc!=null?'  → rc '+s.rc:''}${s.ask?'':'  (준비 · 기본 답)'}`).join('\n'))}</pre></div>
  <div class="col"><h2>시스템 화면 줄(마지막 200)</h2><pre>${esc((S.screen||[]).slice(-200).join('\n'))}</pre></div>`;
 $('dx').onclick=()=>{WB.UI.detail=false;WB.render()}};

// ---------------------------------------------------------------- 문서함(첫 화면)
WB.KINDS=[['table','엑셀 표','행마다 같은 열이 반복되는 표 — 헤더와 열 ↔ 필드를 격자에서 정합니다'],['prose','엑셀 산문','글로 된 시트 — 제목 · 청크 구조를 원문 위에서 보고 고칩니다'],['ppt','PPT','슬라이드 — 쪽마다 공정 · 해석 근거를 슬라이드 위에서 봅니다'],['layer','정보층','층 · 카테고리 · home을 선언합니다(bootstrap)']];
WB.renderShelf=()=>{const S=WB.ST, up=S?.uploads||[];
 $('shelf').innerHTML=`<div class="drop" id="drop"><b>문서를 여기에 끌어 놓거나 고릅니다</b><p>xlsx · pptx · docx — 올린 문서는 이 컴퓨터의 작업 자리에만 둡니다</p>
  <input type="file" id="file" accept=".xlsx,.xlsm,.pptx,.docx" style="max-width:320px">
  ${up.length?`<div id="upform" style="margin-top:14px;text-align:left;max-width:520px;margin-inline:auto">${WB.uploadForm(up)}</div>`:''}</div>
  <div class="kinds">${WB.KINDS.map(([k,t,w])=>`<div class="kind"><h2>${esc(t)}</h2><p class="what">${esc(w)}</p>${WB.DOCS.filter(d=>d.kind===k).map(d=>`<button type="button" data-flow="${esc(d.flow)}"><b>${esc(d.name)}</b><span>${esc(d.task)}</span>${d.real?'':'<br><em>실호출 경로 · 가짜 답으로 보이는 자리가 있음</em>'}</button>`).join('')}</div>`).join('')}</div>
  <p class="small" style="margin-top:18px">표본 문서는 레포의 시험 표본입니다. 지금은 ${S?.mode==='live'?'사내 LLM 실호출':'mock(실제 LLM 호출 없음)'}으로 돕니다.</p>`;
 $('shelf').querySelectorAll('[data-flow]').forEach(b=>b.onclick=()=>WB.open(b.dataset.flow));
 const drop=$('drop'), file=$('file');
 drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};drop.ondragleave=()=>drop.classList.remove('over');
 drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');if(e.dataTransfer.files[0])WB.upload(e.dataTransfer.files[0])};
 file.onchange=()=>{if(file.files[0])WB.upload(file.files[0])};
 const u=$('upform');if(u)WB.bindUpload(u)};
WB.uploadForm=up=>{const T=WB.TYPES||{types:[],layers:[]};
 return `<label class="small">올린 문서</label><select id="uf">${up.map(f=>`<option ${f===WB.UP?.file?'selected':''}>${esc(f)}</option>`).join('')}</select>
  <p class="small" style="margin:10px 0 4px">이 문서로 할 일</p>
  <label><input type="radio" name="uh" value="gen" ${WB.UP?.how!=='ingest'?'checked':''} style="width:auto"> 새 형식으로 등록하고 인입</label><br>
  <label><input type="radio" name="uh" value="ingest" ${WB.UP?.how==='ingest'?'checked':''} style="width:auto"> 등록된 형식으로 바로 인입</label>
  <div id="ugen" style="margin-top:8px"><div class="row" style="display:flex;gap:8px"><input id="ut" placeholder="새 형식 이름(영문 · 예: myform)" value="${esc(WB.UP?.type||'')}"><select id="ul">${(T.layers||[]).map(l=>`<option>${esc(l)}</option>`).join('')}</select></div></div>
  <div id="uing" style="margin-top:8px" hidden><select id="ud"><option value="">형식을 시스템이 고름(지문)</option>${(T.types||[]).map(t=>`<option value="${esc(t.doc_type)}">${esc(t.doc_type)} · ${esc(t.status)}</option>`).join('')}</select></div>
  <div class="acts" style="margin-top:10px"><button type="button" class="go" id="ugo">이 문서로 시작</button></div><p class="err" id="uerr"></p>`};
WB.bindUpload=root=>{const sync=()=>{const how=root.querySelector('[name=uh]:checked').value;root.querySelector('#ugen').hidden=how!=='gen';root.querySelector('#uing').hidden=how!=='ingest'};
 root.querySelectorAll('[name=uh]').forEach(r=>r.onchange=sync);sync();
 root.querySelector('#ugo').onclick=async()=>{const how=root.querySelector('[name=uh]:checked').value, file=root.querySelector('#uf').value;
  const body=how==='gen'?{file,reg_type:root.querySelector('#ut').value.trim(),layer:root.querySelector('#ul').value,start:'gen'}:{file,reg_type:root.querySelector('#ud').value,layer:'',start:'ingest'};
  WB.UP={file,how,type:body.reg_type};
  const r=await WB.api('/api/custom',body);if(!r.ok){root.querySelector('#uerr').textContent=r.why;return}
  await WB.api('/api/gates',{auto:true,hold:false});WB.UI.screen='work';await WB.api('/api/start',{})}};
WB.upload=async f=>{const data=await new Promise(res=>{const r=new FileReader();r.onload=()=>res(String(r.result).split(',')[1]);r.readAsDataURL(f)});
 const r=await WB.api('/api/upload',{name:f.name,data});if(!r.ok){alert(r.why);return}
 WB.UP={file:f.name,how:'gen'};WB.TYPES=await WB.api('/api/types');WB.ST=await WB.api('/api/state');WB.render()};

// ---------------------------------------------------------------- 문서 열기 · 시작
WB.open=async flow=>{WB.UI={...WB.UI,screen:'work',sheet:0,sel:null,lit:null,err:''};WB.V={};WB.vFor={};
 await WB.api('/api/flow',{flow});await WB.api('/api/gates',{auto:true,hold:false});
 await WB.api('/api/start',{});
 location.hash=flow};
WB.start=async()=>{await WB.api('/api/gates',{auto:true,hold:false});const r=await WB.api('/api/start',{});if(!r.ok){WB.UI.err=r.why;WB.render()}};

// ---------------------------------------------------------------- 시스템 산출물 읽기
WB.syncGrid=async()=>{const S=WB.ST;if(!S)return;const k=S.flow+'|'+S.gen+'|'+S.doc+'|'+(S.custom?.file||'');if(WB.gridFor===k)return;WB.gridFor=k;WB.GRID=null;WB.UI.sheet=0;WB.GRID=await WB.api('/api/grid')};
WB.need=(what)=>WB.V[what];
WB.syncViews=async()=>{const S=WB.ST;if(!S||WB.UI.screen!=='work')return;const want=WB.views[WB.kind()]||[];
 for(const w of want){const sig=[S.flow,S.gen,S.steps?.length,S.rc,S.running?S.needs.length:'end',S.at].join('|');if(WB.vFor[w]===sig)continue;WB.vFor[w]=sig;
  try{WB.V[w]=await WB.api('/api/'+w)}catch(e){WB.V[w]={none:true}}}};

// ---------------------------------------------------------------- 그리기 · 돌기
WB.render=()=>{const sc=WB.UI.screen;$('shelf').hidden=sc!=='shelf';$('work').hidden=sc!=='work';
 const d=WB.doc();$('docname').textContent=sc==='work'&&d?`${d.name}`:'';
 WB.renderSteps();WB.renderBar();WB.renderHold();
 if(sc==='shelf')WB.renderShelf();else{WB.renderLeft();WB.renderPanel()}
 WB.renderDetail()};
WB.poll=async()=>{for(;;){try{const s=await WB.api(`/api/state?since=${WB.ST?WB.ST.ver:0}&wait=20`);
  if(!WB.ST||s.ver!==WB.ST.ver){WB.ST=s;await WB.syncGrid();await WB.syncViews();WB.render()}}catch(e){await new Promise(r=>setTimeout(r,1500))}}};
WB.boot=async()=>{const [d,f]=await Promise.all([WB.api('/api/docs'),WB.api('/api/flows')]);WB.DOCS=d.docs;WB.FLOWS=f.flows;
 WB.TYPES=await WB.api('/api/types');WB.ST=await WB.api('/api/state');
 const h=location.hash.slice(1);if(h&&h===WB.ST.flow&&(WB.ST.cmd||WB.kind()==='layer'))WB.UI.screen='work';
 await WB.syncGrid();await WB.syncViews();WB.render();
 $('home').onclick=()=>{WB.UI.screen='shelf';location.hash='';WB.render()};
 $('detailb').onclick=()=>{WB.UI.detail=!WB.UI.detail;WB.render()};
 $('hold').onclick=()=>WB.api('/api/gates',{hold:!WB.ST?.gate?.hold});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){$('menu').hidden=true}});
 document.addEventListener('click',e=>{const m=$('menu');if(!m.hidden&&!m.contains(e.target)&&!e.target.closest('[data-col],[data-row],[data-shape]'))m.hidden=true});
 WB.poll()};
