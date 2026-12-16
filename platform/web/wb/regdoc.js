// 산문 · PPT 등록 — 판정 기준 §2.2 · §2.3의 「등록」 자리.
// 원문(격자 또는 슬라이드)을 띄우고, 시스템이 먼저 내는 판단(시트 역할 제안 · 형태 판정 · 고정 어댑터 권유)을 원문과 같은 화면에 둔다.
// 사람이 답하면(원본 그대로 — 시트 역할 「번호:역할」 · 고정 어댑터 [Y/n] · 형태 table/prose) 원본이 원문을 나눈 결과를
// 원문 위에 그린다 — 엑셀은 청크 행 범위 · 제목 줄 · 평면 폴백 시트, PPT는 슬라이드 본문 청크 · 상자 청크(표 · 차트 · 그림).
// 재료: /api/reg(검수 자리 view.json · state.json — platform/backend/views.register_view) · 물음의 시스템 줄 · /api/layers(정보층 선언).
'use strict';
WB.views.prose.push('reg');WB.views.ppt.push('reg');
(()=>{
const RG=WB.RG={sel:null,key:null,openProc:false};
const fresh=()=>{const k=(WB.ST?.flow||'')+'|'+(WB.ST?.gen??'');if(RG.key!==k)Object.assign(RG,{sel:null,key:k})};
const R=()=>{const v=WB.V.reg;return v&&!v.none&&!v.error?v:null};
const isK=()=>['prose','ppt'].includes(WB.kind());
const need=()=>WB.openNeed();
const cmdNow=()=>{const S=WB.ST, st=S?.steps||[];if(!st.length)return '';const i=S.at<0?st.length-1:Math.min(S.at,st.length-1);return (st[i]?.cmd||[]).join(' ')};
// 등록 단계인가(등록 명령이 지금 줄 · 마지막 줄) — 인입이 시작되면 인입 화면이 원문 위를 맡는다
const regStage=()=>isK()&&/^register /.test(cmdNow());
// 고정 어댑터가 나눈 결과가 원문 위에 그려질 때(생성이 끝났거나 확정까지)
const regRes=()=>{fresh();const r=R();return regStage()&&!!r?.drafted&&!!r.use_basic&&!!r.chunks?.length&&!need()};
const chunks=()=>R()?.chunks||[];
const bySheet=name=>chunks().filter(c=>c.sheet===name);
const bySlide=n=>chunks().filter(c=>c.slide===n);
const kIn=c=>c.sheet!=null?bySheet(c.sheet).indexOf(c)+1:bySlide(c.slide).indexOf(c)+1;
const rows=c=>c.r1===c.r2?`${c.r1}행`:`${c.r1}~${c.r2}행`;
const KIND={table:'표',chart:'차트',picture:'그림',smartart:'스마트아트'};
const where=c=>c.sheet!=null?`${c.sheet} ${rows(c)}`:c.own?.length?`${c.slide}쪽 ${KIND[c.kind]||c.kind||'상자'} ${c.own[0]}`:`${c.slide}쪽 본문`;
const BANDS=['#2f6fe4','#00a862','#e07a1f','#7c4ddb','#0e93b0','#c2389b','#8a8f00','#d94848'];
const ROLEW={read:'읽음',ref:'참고',skip:'건너뜀'};

// ---------------------------------------------------------------- 시스템 줄에서 형태 판정 읽기(■ 형태 판정 — 파일 · 판정 시트 · 신호 · 투표)
const SIG={column_count:'내용 열 수',min_unique_ratio:'값이 겹치지 않는 비율(가장 낮은 열)',max_text_share:'글자 칸 비율(가장 높은 열)',indent_share:'들여쓰기 줄 비율',numbered_rows:'번호 붙은 줄'};
const VOTE={p:['산문 쪽','yes'],t:['표 쪽','no'],a:['기권','']};
const formOf=n=>{const b=(n?.block||[]).map(String), out=[];let cur=null;
 for(const l of b){let m;
  if(m=/■ 형태 판정 — (.*)$/.exec(l)){cur={doc:m[1].trim(),sheets:[],byRole:false,sig:[],why:'',undecided:false};out.push(cur);continue}
  if(!cur)continue;
  if(m=/판정 시트 (\d+)장(\(역할 prose\)|\(통합문서 전체\))?(?::\s*(.*))?$/.exec(l)){cur.byRole=/역할/.test(m[2]||'');cur.sheets=(m[3]||'').split(' · ').map(x=>x.trim()).filter(Boolean);continue}
  if(m=/^\s*신호: (.*)$/.exec(l)){cur.sig=m[1].split(' · ').map(x=>{const q=/^(\w+)=([^[]+)\[(\w)\]$/.exec(x.trim());return q?{k:q[1],v:q[2],vote:q[3]}:null}).filter(Boolean);continue}
  if(m=/^\s*투표: (.*)$/.exec(l)){cur.why=m[1].replace(/\s*→\s*자동 판정 불가.*$/,'');cur.undecided=/자동 판정 불가/.test(m[1])}}
 return out};
const whyKo=w=>String(w||'').replace(/\*\*/g,'').replace(/^자동 조건\(찬성 ≥2 · 반대 0\) 미충족 — /,'').replace(/\.\s*사람이 정한다\s*$/,'').replace(/prose/g,'산문').replace(/table/g,'표').replace(/찬성 (\d+)\(([^)]*)\)/g,(a,k,xs)=>`찬성 ${k}(${xs.split(', ').map(x=>SIG[x]||x).join(' · ')})`);
const sigTable=f=>`<table class="lt sig"><tr><th>신호</th><th>값</th><th>가리키는 쪽</th></tr>${f.sig.map(s=>`<tr><td>${esc(SIG[s.k]||s.k)}</td><td>${esc(s.v)}</td><td class="${VOTE[s.vote]?.[1]||''}">${esc(VOTE[s.vote]?.[0]||s.vote)}</td></tr>`).join('')}</table>`;
const sheetLinks=names=>names.map(x=>`<a href="#" data-rgsheet="${esc(x)}">${esc(x)}</a>`).join(' · ');
// 형태 물음이 뜨면 원문을 판정한 첫 시트로 한 번 옮긴다
const autoSheet=(n,f)=>{if(!f?.sheets?.length||RG.auto===WB.key(n))return;RG.auto=WB.key(n);if(!f.sheets.includes(WB.sheetNow()?.name))setTimeout(()=>goSheet(f.sheets[0]),0)};
const goSheet=name=>{const i=(WB.GRID?.sheets||[]).findIndex(s=>s.name===name);if(i>=0){WB.UI.sheet=i;WB.UI.lit=null;WB.render()}};

// ---------------------------------------------------------------- 판단 자리
// 시트 역할(등록) — 인입의 시트 역할과 같은 재료 · 같은 화면(prose.js)
WB.site['register.sheet_roles']=n=>{const b=WB.site['ingest.sheet_roles'](n);return {...b,kicker:'등록 · 시트 역할',
 html:`<p class="small">등록은 시트 역할부터 정합니다 — 「읽음」 시트만 형태 판정과 나눔에 들어갑니다. 시트 탭에도 제안 역할이 붙어 있습니다.</p>${b.html}`}};
// 고정 어댑터로 갈까 — 형태 판정(엑셀) · 권유 이유 · 표/산문 두 길
WB.site['register.basic']=n=>{fresh();const m=n.material||{}, F=formOf(n), ppt=WB.kind()==='ppt';
 const f=F[F.length-1];autoSheet(n,f);
 const choose=`<div class="choice2">
   <div class="opt on"><b>${ppt?'고정 어댑터':'산문 — 고정 어댑터'}</b><p class="small">${ppt?'슬라이드 본문을 한 청크로, 표 · 차트 · 그림은 상자마다 따로 청크로 나눕니다.':'번호 · 굵게 · 들여쓰기 · 가로병합으로 제목을 잡아 청크를 나눕니다.'} LLM 호출 0 · 생성 관문을 그냥 지납니다. 나눈 결과를 ${ppt?'슬라이드':'원문 격자'} 위에 그립니다.</p>${WB.btn(ppt?'고정 어댑터로 — LLM 0':'산문으로 — 고정 어댑터','data-rg="yes"','go')}</div>
   <div class="opt"><b>${ppt?'LLM 생성':'표 — LLM 생성'}</b><p class="small">${ppt?'어댑터 초안을 LLM이 만들고 관문 · 검수를 거칩니다.':'열 판정과 어댑터 초안을 LLM이 만들고 관문 · 검수를 거칩니다(행마다 같은 열이 반복되는 표일 때).'}</p>${WB.btn(ppt?'LLM 생성으로':'표로 — LLM 생성','data-rg="no"')}</div></div>
   ${ppt?'<p class="small">왼쪽 슬라이드에 나눔 근거를 그렸습니다 — 파란 상자는 슬라이드 본문(한 청크), 주황 상자는 따로 설 청크(표 · 차트 · 그림)입니다.</p>':'<p class="small">왼쪽 원문에 판정 근거를 그렸습니다 — 「번호」 줄이 번호 붙은 줄 신호이고, 나눌 때 제목 후보가 됩니다.</p>'}`;
 return {kicker:'등록 · 형태 판정',title:ppt?'PPT — 슬라이드가 청크입니다. 고정 어댑터로 나눌까요':(f?.undecided?'형태가 갈립니다 — 표인가 산문인가':'이 문서는 산문입니다 — 고정 어댑터로 나눌까요'),
  html:`${f?`<p>판정한 시트 ${f.sheets.length}장 — ${sheetLinks(f.sheets)}${f.byRole?' <small>(시트 역할 「읽음」만)</small>':''}</p>${sigTable(f)}<p class="small">투표 — ${esc(whyKo(f.why))}</p>`:''}
   <p class="small">시스템 권유 — ${esc((m.lines||[])[0]||m.title||'')}</p>${choose}`,
  bind(r){r.querySelectorAll('[data-rg]').forEach(b=>b.onclick=()=>WB.pick(b.dataset.rg));r.querySelectorAll('[data-rgsheet]').forEach(a=>a.onclick=e=>{e.preventDefault();goSheet(a.dataset.rgsheet)})}}};
// 표인가 산문인가(판정이 서지 않음 — 원본이 사람에게 묻는다)
WB.site['register.form']=n=>{fresh();const F=formOf(n), f=F[F.length-1];autoSheet(n,f);
 return {kicker:'등록 · 형태',title:'표인가 산문인가 — 시스템이 정하지 못했습니다',
  html:`${f?`<p>판정한 시트 ${f.sheets.length}장 — ${sheetLinks(f.sheets)}</p>${sigTable(f)}<p class="small">투표 — ${esc(whyKo(f.why))} · 찬성 2 이상에 반대 0이어야 시스템이 정합니다.</p>`:''}
   <p class="small">왼쪽 원문을 보고 고릅니다. 산문이면 고정 어댑터(LLM 0)로 나눈 결과가 원문 위에 그려지고, 표면 LLM 생성으로 갑니다.</p>
   <div class="choice2"><div class="opt"><b>산문</b><p class="small">글로 된 시트 — 제목으로 청크를 나눕니다.</p>${WB.btn('산문으로 — 고정 어댑터','data-rg="prose"','go')}</div>
    <div class="opt"><b>표</b><p class="small">행마다 같은 열이 반복됩니다.</p>${WB.btn('표로 — LLM 생성','data-rg="table"')}</div></div>`,
  bind(r){r.querySelectorAll('[data-rg]').forEach(b=>b.onclick=()=>WB.pick(b.dataset.rg));r.querySelectorAll('[data-rgsheet]').forEach(a=>a.onclick=e=>{e.preventDefault();goSheet(a.dataset.rgsheet)})}}};

// ---------------------------------------------------------------- 원문 위 — 엑셀(물음 중: 판정 시트 · 표/산문 바꾸기 / 결과: 청크)
WB.marks.push(sh=>{if(!isK()||WB.kind()!=='prose'||!regStage())return {};fresh();const n=need();
 // 형태 물음 중 — 판정에 들어간 시트를 표시하고 원문에서 바로 표/산문을 고른다
 if(n&&['register.basic','register.form'].includes(n.site)){const F=formOf(n), f=F[F.length-1], inJ=f?.sheets?.includes(sh.name);
  const a=n.site==='register.form'?['prose','table']:['yes','no'], out={};let k=0;
  if(inJ)for(const [A,v] of Object.entries(sh.cells||{})){const q=WB.addr(A);if(q&&/^\s*\d+(\.\d+)*\.?\s+\S/.test(String(v))&&!out[q.r]){out[q.r]={cls:'pTit',tag:'번호',title:'번호 붙은 줄 — 형태 판정 신호(번호 붙은 줄), 나눌 때 제목 후보'};k++}}
  return {note:`<span class="rgsw">${inJ?`<b>「${esc(sh.name)}」 — 형태 판정에 들어간 시트</b>`:`「${esc(sh.name)}」 — 형태 판정에 넣지 않은 시트(역할이 「읽음」이 아님)`} · 이 문서를
   <button type="button" class="mini on" data-rgpick="${a[0]}">산문으로(고정 어댑터)</button><button type="button" class="mini" data-rgpick="${a[1]}">표로(LLM 생성)</button></span>`,rows:out,legend:k?`<span class="sw pt"></span>번호 붙은 줄 ${k}`:''}}
 if(!regRes())return {};
 const cs=bySheet(sh.name), out={}, cells={}, r=R();
 cs.forEach((c,i)=>{const band=c.flat?'#9aa3ad':BANDS[i%BANDS.length];
  for(let x=c.r1;x<=c.r2;x++)out[x]={band,cls:`pChunk ${c.flat?'rgFlat':''} ${RG.sel===c.n?'pSel':''}`,title:`청크 ${i+1} · ${rows(c)} — ${c.path||c.section||''}${c.flat?' · 평면 폴백':''}`};
  out[c.r1]={...out[c.r1],tag:c.flat?'평면':`✂${i+1}`};
  if(c.split==='heading'&&c.r1>1&&!out[c.r1-1]){const t=String(Object.entries(sh.cells||{}).find(([A])=>WB.addr(A)?.r===c.r1-1)?.[1]||'').trim();
   if(t&&String(c.section||'').trim()&&(t===String(c.section).trim()||t.startsWith(String(c.section).trim())))out[c.r1-1]={cls:'pTit',tag:'제목',title:`제목 「${t}」 — 청크 ${i+1}의 경로`}}});
 const sp=(r.split||[]).find(x=>x.frame===sh.name), role=r.sheet_roles?.[sh.name]||cs[0]?.role;
 const leg=[];if(cs.filter(c=>!c.flat).length)leg.push(`<span class="sw pb"></span>청크 ${cs.filter(c=>!c.flat).length}`);if(cs.some(c=>c.flat))leg.push('<span class="sw rgf"></span>평면 폴백');
 if(Object.values(out).some(x=>/pTit/.test(x.cls||'')))leg.push('<span class="sw pt"></span>제목');
 let note='';
 if(role==='skip')note='이 시트는 「건너뜀」 — 등록 · 인입에서 읽지 않습니다.';
 else if(cs.some(c=>c.flat))note=`${role==='ref'?'이 시트는 「참고」 — ':''}계층 신호가 없어 시트를 통째로 한 청크로 실었습니다(평면 폴백).`;
 else if(sp)note=`레벨 ${esc(sp.level)}로 나눔 — ${esc(String(sp.basis||'').replace(/^어댑터 신호: /,'신호 '))}${sp.out_of_band?` · 청크 평균 행 수가 목표 ${esc((r.target_band||[]).join('~'))}행 밖이라 가장 가까운 레벨을 썼습니다(바꾸려면 사람이 정함)`:''}`;
 if(note)note+=' 행 번호나 칸을 누르면 그 청크가 옆에 뜹니다.';
 return {rows:out,cells,legend:leg.join(' '),note}});

// ---------------------------------------------------------------- 슬라이드 위 — PPT(결과: 본문 청크 · 상자 청크)
WB.slideMarks.push(s=>{if(WB.kind()!=='ppt'||!regStage())return {};const n=need();
 if(n?.site==='register.basic'){const shapes={}, own=(s.shapes||[]).filter(p=>KIND[p.kind]);
  for(const p of s.shapes||[])shapes[p.id]=KIND[p.kind]?{cls:'rgOwn',badge:`따로 청크 · ${KIND[p.kind]}`,title:`${p.id} — 고정 어댑터가 따로 청크로 세움`}:{cls:'rgBody',title:'슬라이드 본문 — 한 청크'};
  return {shapes,side:s.hidden?'<p class="small">숨김 쪽 — 청크가 아닙니다</p>':`<p class="small">본문 1청크${own.length?` + 따로 ${own.length}(${own.map(p=>KIND[p.kind]+' '+p.id).join(' · ')})`:''}</p>`}}
 if(!regRes())return {};const cs=bySlide(s.index), shapes={};
 const body=cs.find(c=>!c.own?.length), boxes=cs.filter(c=>c.own?.length), mine=new Set(boxes.flatMap(c=>c.own));
 for(const p of s.shapes||[]){if(mine.has(p.id)){const c=boxes.find(x=>x.own.includes(p.id));shapes[p.id]={cls:`own rgOwn ${RG.sel===c.n?'rgSel':''}`,badge:`청크 · ${KIND[c.kind]||c.kind||'상자'}`,title:`따로 선 청크 ${p.id} — ${KIND[c.kind]||c.kind||''}`}}
  else if(body)shapes[p.id]={cls:`rgBody ${RG.sel===body.n?'rgSel':''}`,title:`슬라이드 ${s.index} 본문 청크`}}
 const side=cs.length?`<p class="small"><b>청크 ${cs.length}</b> — ${cs.map(c=>`<a href="#" data-rgchunk="${c.n}">${c.own?.length?`${esc(KIND[c.kind]||c.kind||'상자')} ${esc(c.own[0])}`:'본문'}</a>`).join(' · ')}</p>`:'<p class="small">청크 없음(숨김 쪽은 청크가 아닙니다)</p>';
 return {shapes,side,cur:!!cs.find(c=>c.n===RG.sel)}});

// ---------------------------------------------------------------- 원문 클릭 — 결과 중에는 누른 자리의 청크
const pick=c=>{if(!c)return;RG.sel=c.n;WB.render()};
const pc=WB.click.prose;
WB.click.prose={...pc,
 rowOn:()=>regRes()||pc.rowOn(), cellOn:()=>regRes()||pc.cellOn(),
 row(r,el,e){if(regRes())return pick(bySheet(WB.sheetNow()?.name).find(c=>c.r1<=r&&r<=c.r2));return pc.row(r,el,e)},
 cell(A,el,e){if(regRes())return pick(bySheet(WB.sheetNow()?.name).find(c=>c.r1<=WB.addr(A)?.r&&WB.addr(A)?.r<=c.r2));return pc.cell(A,el,e)},
 rowRange(a,b,el){if(regRes())return;return pc.rowRange(a,b,el)}};
const pp=WB.click.ppt;
WB.click.ppt={...pp,shape(slide,id,el,e){if(regRes()){const cs=bySlide(slide);WB.UI.lit=id;return pick(cs.find(c=>c.own?.includes(id))||cs.find(c=>!c.own?.length))}return pp.shape(slide,id,el,e)}};
const goChunk=c=>{if(!c)return;RG.sel=c.n;if(c.sheet!=null){WB.goRow(c.sheet,c.r1)}else{WB.UI.lit=c.own?.[0]||null;WB.UI.scroll=true;if(!c.own?.length){WB.UI.lit=null;setTimeout(()=>document.getElementById('sl'+c.slide)?.scrollIntoView({block:'center'}),0)}WB.render()}};
// 원문 위 글(시트 위 안내 줄 · 슬라이드 옆)의 단추는 그리기마다 바뀌어서 한 곳에서 받는다
document.addEventListener('click',e=>{const p=e.target.closest('[data-rgpick]');if(p){e.preventDefault();WB.pick(p.dataset.rgpick);return}
 const c=e.target.closest('[data-rgchunk]');if(c){e.preventDefault();goChunk(chunks().find(x=>x.n===+c.dataset.rgchunk));return}
 const t=e.target.closest('[data-proc]');if(t){e.preventDefault();RG.openProc=!RG.openProc;WB.render()}});

// ---------------------------------------------------------------- 결과(등록 초안) — 판단 칸
const listHtml=()=>{const cs=chunks();const g={};for(const c of cs){const k=c.sheet??`${c.slide}쪽`;(g[k]=g[k]||[]).push(c)}
 return `<ul class="toc">${Object.entries(g).map(([k,xs])=>`<li><b>${esc(k)}</b> — ${xs.map(c=>`<a href="#" class="ck ${RG.sel===c.n?'on':''}" data-rgchunk="${c.n}">${c.flat?'평면 ':c.own?.length?esc(KIND[c.kind]||'상자')+' ':'✂'}${c.sheet!=null?(c.flat?rows(c):kIn(c)):(c.own?.[0]||'본문')}</a>`).join(' · ')}</li>`).join('')}</ul>`};
const resultBox=()=>{const r=R(), cs=chunks(), ppt=WB.kind()==='ppt', last=cmdNow(), done=/^register confirm/.test(last);
 const flat=cs.filter(c=>c.flat), oob=(r.split||[]).filter(x=>x.out_of_band), box=cs.filter(c=>c.own?.length), cnt=k=>box.filter(c=>c.kind===k).length;
 const fail=(r.anomalies||[]).filter(a=>a.kind==='failure'), warn=(r.anomalies||[]).filter(a=>a.kind==='warning');
 const nums=ppt?`<div><b>${cs.length}</b><span>청크</span></div><div><b>${new Set(cs.map(c=>c.slide)).size}</b><span>슬라이드</span></div><div><b>${box.length}</b><span>상자 청크(표 ${cnt('table')} · 차트 ${cnt('chart')} · 그림 ${cnt('picture')})</span></div>`
  :`<div><b>${cs.length}</b><span>청크</span></div><div><b>${(r.split||[]).length}</b><span>제목으로 나눈 시트</span></div><div><b>${flat.length}</b><span>평면 폴백</span></div><div><b>${oob.length}</b><span>레벨 목표 밖</span></div>`;
 return {kicker:done?'등록 확정':'등록 · 결과',title:done?`형식 ${r.doc_type} 등록을 확정했습니다`:`고정 어댑터가 원문을 청크 ${cs.length}개로 나눴습니다 — ${ppt?'슬라이드':'원문'} 위에 그렸습니다`,
  html:`<div class="nums">${nums}</div>
   ${ppt?'':(r.split||[]).map(x=>`<p class="small"><a href="#" data-rgsheet="${esc(x.frame)}"><b>${esc(x.frame)}</b></a> — 레벨 ${esc(x.level)} · ${esc(String(x.basis||'').replace(/^어댑터 신호: /,''))}${x.out_of_band?' · <span class="warn">목표 행 수 밖</span>':''}</p>`).join('')}
   ${fail.map(a=>`<p class="small warn">${esc(String(a.message).replace(/\*\*/g,''))}${flat.length?` — ${sheetLinks([...new Set(flat.map(c=>c.sheet).filter(Boolean))])}`:''}</p>`).join('')}
   ${warn.map(a=>`<p class="small">${esc(String(a.message).replace(/\*\*/g,''))}</p>`).join('')}
   <p class="small">청크를 누르면 ${ppt?'슬라이드':'원문'} 그 자리 · 옆 패널에 그 청크</p>${listHtml()}
   ${done?'':'<p class="small">나눈 결과가 맞으면 등록을 확정합니다. 확정 뒤에 인입이 이 형식으로 이 나눔을 씁니다.</p>'}${WB.thenActs()}`,
  bind(rt){WB.bindThen(rt);rt.querySelectorAll('[data-rgsheet]').forEach(a=>a.onclick=e=>{e.preventDefault();goSheet(a.dataset.rgsheet)})}}};
for(const k of ['prose','ppt']){const was=WB.idle[k];WB.idle[k]=()=>regRes()?resultBox():(was?was():null)}

// ---------------------------------------------------------------- 옆 패널 — 고른 청크 · 정보층 선언이 이 등록에 주는 것
WB.LAY=null;
const layPane=()=>{const lay=WB.flow().layer||R()?.layer;if(!lay)return '';if(!WB.LAY){WB.LAY={};WB.api('/api/layers').then(x=>{WB.LAY=x;WB.render()});return ''}
 const L=WB.LAY.layers?.[lay];if(!L)return '';const cats=Object.entries(L.categories||{}), uses=L.uses||[], usedBy=Object.entries(WB.LAY.layers||{}).filter(([k,v])=>k!==lay&&(v.uses||[]).some(c=>c in (L.categories||{}))).map(([k])=>k);
 const sk=L.skel||{};
 return `<div class="pane lay"><h4 class="lh">정보층 「${esc(lay)}」 — 이 형식이 들어갈 층(정보층 선언)</h4>
  <p class="small">인입 때 추출은 이 층의 카테고리 안에서만 개체를 세우고, 관계도 이 층의 것만 씁니다.</p>
  <div class="pills">${cats.map(([c,d])=>`<span class="pill" title="${esc(d)}">${esc(c)}</span>`).join('')}${uses.map(c=>`<span class="pill dim" title="다른 층의 카테고리를 빌려 씀">${esc(c)} <small>빌림</small></span>`).join('')}</div>
  <p class="small">관계 — ${(L.relations||[]).map(esc).join(' · ')||'없음'}</p>
  <p class="small">골격 — ${esc(L.skeleton||'')}${sk.type?` (${esc(String(sk.type).startsWith('tree')?'나무':sk.type==='flat'?'목록':sk.type)})`:''}${L.skeleton==='Process'?' · 인입 때 청크의 공정 표기를 이 골격에 맞춰 붙입니다. 공정 표기가 없는 문서는 이 자리를 LLM 0으로 지나갑니다.':''}</p>
  ${usedBy.length?`<p class="small">이 층의 카테고리를 함께 쓰는 층 — ${usedBy.map(esc).join(' · ')}</p>`:''}</div>`};
const chunkPane=c=>{if(!c)return '';const img=c.kind==='picture'&&WB.GRID?.images?.[c.own?.[0]];
 return `<div class="pane"><h4 class="lh">청크 — ${esc(where(c))}</h4>
  <p class="small">경로 ${esc(c.path||c.section||'')} · 나눈 방법 ${c.flat?'평면 폴백(시트 통째)':c.split==='heading'?'제목으로 나눔':c.split==='slide'?'슬라이드 본문':c.split==='shape'?'상자 따로':esc(c.split||'')} · 글자 ${c.chars}${c.unresolved?` · ${esc(c.unresolved)}`:''}</p>
  ${img?`<img class="pbig" src="/api/img/${esc(img)}" alt="${esc(c.own[0])} 원본 그림"><p class="small">그림 청크 — 인입 때 이 그림의 요약이 청크 글이 됩니다(지금 글: ${esc(c.text)})</p>`:`<pre class="ctext">${esc(c.text)}</pre>`}</div>`};
for(const k of ['prose','ppt']){const was=WB.auxOf[k], wb=WB.auxBind[k];
 WB.auxOf[k]=()=>{if(regStage()){const c=RG.sel!=null?chunks().find(x=>x.n===RG.sel):null;return chunkPane(c)+layPane()}return was?was():''};
 WB.auxBind[k]=A=>{if(regStage())return;if(wb)wb(A)}}
// 공정 표기 없는 문서 — 인입 「좌표」 묻는 자리도 접힌 말로(원본 동작·버튼은 그대로)
{const g=WB.genericNeed;WB.genericNeed=n=>{const m=n.material||{}, st=m.step||n.stage?.['단계']||'';
 if(n.site==='ingest.go.step'&&st==='좌표'){const t=WB.gateText(n);if(/^공정 표기 없음/.test(t))return g({...n,material:{...m,detail:'이 문서에는 공정 표기가 없어 공정 좌표 맞추기를 건너뜁니다(LLM 0). 원본 동작은 그대로이고 화면에서만 접었습니다.'}})}
 return g(n)}}
})();
