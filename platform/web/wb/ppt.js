// PPT — 판정 기준 §2.3.
// 슬라이드를 띄우고(상자 자리 그대로), 슬라이드 옆에 덱 구조(제목 · 이어짐 · 다루는 것 · 공정)를, 쪽 해석의 근거 상자를 슬라이드 위에 그린다.
// 고침은 원본 명령 글 그대로 보낸다 — 덱 「<번호> 제목|이어짐|다루는 것|공정 …」 · 해석 「<쪽> 다시 <말>」 · 「<쪽> 자세히 <상자 id>」.
// 재료: /api/ppt(덱 구조 · 쪽 해석 · 상자 · 청크 · 추출 · 판정 · 노드 — platform/backend/views.ppt_view).
'use strict';
WB.views.ppt=['ppt'];
(()=>{
const VCLS={match:'vm',new:'vn',uncertain:'vu',orphan:'vh',pending:'vh'};
const VWORD={match:'기존 노드와 같음',new:'새 노드',uncertain:'애매',orphan:'보류',pending:'보류'};
const Q=WB.Q={pg:null,ev:[],sel:null,lit:null,key:null};
const fresh=()=>{const k=(WB.ST?.flow||'')+'|'+(WB.ST?.gen??'');if(Q.key!==k)Object.assign(Q,{pg:null,ev:[],sel:null,lit:null,key:k})};
const V=()=>{const v=WB.V.ppt;return v&&!v.none&&!v.error?v:null};
const isK=()=>WB.kind()==='ppt';
const need=()=>WB.openNeed();
const short=s=>String(s??'').split('::').pop();
// 덱 판단 중에는 봉투가 아직 없다 — 그때는 원본이 판단 자리에 실어 보낸 덱 표(재료)를 슬라이드 옆에 쓴다
const matRows=()=>{const n=need();return n?.site==='ingest.deck'&&n.material?.kind==='deck'?n.material.rows||[]:[]};
const slideOf=n=>{const m=matRows().find(r=>r['슬라이드']===n);
 if(m)return {slide:n,title:m['제목'],title_draft:m['초안'],continues:m['이어짐'],subject:m['다루는것'],processes:m['공정']||[],no_entities:m['개체없음'],fixed:(m.by||[]).length?['title','continues','subject','processes'].filter(k=>(m.by||[]).some(b=>String(b).includes(k))):[]};
 return (V()?.deck?.slides||[]).find(s=>s.slide===n)};
const pageOf=n=>(V()?.pages||[]).find(p=>(p.slide??p.page)===n);
const chunksOn=n=>(V()?.chunks||[]).filter(c=>c.slide===n);
const nodeOf=id=>V()?.nodes?.[id];
const send=t=>WB.pick(need()?.site==='ingest.deck'?'fix':'text',{text:t});
const site=()=>need()?.site||'';
const boxChips=(bs,cls='')=>(bs||[]).map(b=>`<a href="#" class="bx ${cls} ${Q.ev.includes(b)?'on':''}" data-box="${esc(b)}">${esc(b)}</a>`).join(' ');
// 답 줄을 사람 말로 — 기록 파일 이름과 내부 필드 이름은 「상세 보기」에만 남긴다
const FW={title:'제목',continues:'이어짐',subject:'다루는 것',processes:'공정',overview:'개요'};
const tidy=t=>{t=String(t).replace(/ · 기록 [^·]*/,'');
 let m=/^슬라이드 (\d+) (\w+)/.exec(t);if(m)return `슬라이드 ${m[1]} ${FW[m[2]]||m[2]}을 고쳤습니다 — 다시 읽었습니다(LLM 0)`;
 m=/^쪽 (\d+) 자세히 (\S+)/.exec(t);if(m)return `쪽 ${m[1]} — ${m[2]}를 자세히 보고 다시 해석했습니다(다른 쪽은 그대로)`;
 m=/^쪽 (\d+) 다시 「(.*)」/.exec(t);if(m)return `쪽 ${m[1]} — 「${m[2]}」대로 다시 해석했습니다(다른 쪽은 그대로)`;
 return t.replace(/ · 다시 파싱한다.*$/,'')};
// 원본이 고침에 단 답 줄(「고침 — 슬라이드 2 title · 기록 …」 · 「덱 글에 없는 표기 — …」)
const replies=()=>{const sc=WB.ST?.screen||[], out=[];
 for(let j=sc.length-1;j>=0&&out.length<3;j--){const l=String(sc[j]);if(/^■ |^\s*해석 끝|^\s*덱 끝/.test(l)&&out.length)break;
  let m=/^ {3}고침 — (.*)$/.exec(l);if(m){out.unshift({ok:true,t:tidy(m[1])});continue}
  m=/^ {3}(덱 글에 없는 표기 — .*)$/.exec(l);if(m)out.unshift({ok:false,t:m[1]})}
 return out};

// ---------------------------------------------------------------- 슬라이드 위 · 옆
WB.slideMarks.push(s=>{if(!isK())return {};fresh();const Vp=V()||{};
 const n=s.index, d=slideOf(n), pg=pageOf(n), shapes={}, cs=chunksOn(n);
 // 근거 상자 — 고른 해석 줄이 가리키는 상자
 for(const b of Q.ev)if(String(b).startsWith(`S${n}-`))shapes[b]={...(shapes[b]||{}),cls:'ev',title:'고른 해석 줄의 근거 상자'};
 // 청크 · 추출 값 · 판정
 for(const c of cs){for(const id of c.own)shapes[id]={...(shapes[id]||{}),cls:(shapes[id]?.cls||'')+' own',title:`따로 선 청크 ${c.loc}`};
  const put=(id,name,cls,t,nid)=>{const x=shapes[id]||{};const ns=new Set(x._n||[]);ns.add(name);shapes[id]={...x,_n:[...ns],cls:`${x.cls||''} ${cls}`,title:t,badge:[...ns].slice(0,3).join(' · ')+(ns.size>3?` 외 ${ns.size-3}`:''),_ids:[...(x._ids||[]),...(nid?[nid]:[])]}};
  if(c.verdicts.length)for(const v of c.verdicts){for(const b of v.boxes.slice(0,1))put(b,v.surface,VCLS[v.verdict]||'',`「${v.surface}」 ${VWORD[v.verdict]||v.verdict}${v.canonical?' → '+short(v.canonical):''}`,v.node_id)}
  else for(const e of c.entities)for(const b of e.boxes.slice(0,1))put(b,e.surface,'xEnt',`추출 「${e.surface}」 ${e.category||''}`)}
 for(const x of Object.values(shapes)){if(x._n){if(Q.lit&&(x._ids||[]).includes(Q.lit))x.cls+=' hl';delete x._n;delete x._ids}}
 // 슬라이드 옆 — 덱 구조 한 줄 + 해석 머리
 let side='';
 if(d){const fx=new Set(d.fixed||[]);const f=k=>fx.has(k)?'<b class="fx">*</b>':'';
  side+=`<dl class="deckrow"><dt>제목</dt><dd>${esc(d.title||'—')}${f('title')}${d.title_draft&&d.title_draft!==d.title?`<br><small>초안 ${esc(d.title_draft)}</small>`:''}</dd>
   ${d.section?`<dt>구획</dt><dd>${esc(d.section)}</dd>`:''}
   <dt>이어짐</dt><dd>${d.continues?`${d.continues}쪽에서`:'아님'}${f('continues')}</dd>
   <dt>다루는 것</dt><dd>${d.no_entities?'<i>개체 없음</i> ':''}${esc(d.subject||'—')}${f('subject')}</dd>
   ${(d.processes||[]).length?`<dt>공정</dt><dd>${d.processes.map(p=>`<span class="pill">${esc(p)}</span>`).join(' ')}${f('processes')}</dd>`:''}</dl>`}
 if(pg){const h=pg.head||{};side+=`<p class="small"><b>해석</b> ${esc(h.role||'')}${h.continues?' · 앞 쪽에 이어짐':''}${(h.inherited||[]).length?` · 물려받음 ${h.inherited.map(x=>esc(x.what)).join(' · ')}`:''}</p>`}
 if(cs.length)side+=`<p class="small">청크 ${cs.map(c=>`<a href="#" data-pchunk="${c.n}">${esc(c.loc)}</a>`).join(' · ')}</p>`;
 const cur=Q.pg===n||(!!Q.ev.length&&Q.ev.some(b=>String(b).startsWith(`S${n}-`)));
 return {shapes,side,cur}});

// ---------------------------------------------------------------- 슬라이드 클릭
const shapeMenu=(slide,id,el)=>{const m=$('menu');if(!m||!el)return;const rc=el.getBoundingClientRect(), sh=(WB.GRID?.slides||[]).find(s=>s.index===slide)?.shapes?.find(p=>p.id===id)||{};
 const pg=pageOf(slide), lines=pg?cites(pg,id):[];
 m.innerHTML=`<div class="sec"><b>${esc(id)}</b> ${esc(sh.kind||'')} — ${esc(String(sh.text||'').slice(0,50))}</div>
  ${lines.length?`<div class="sec">이 상자를 근거로 든 해석 ${lines.length}줄</div>${lines.slice(0,6).map(l=>`<div class="mi">${esc(l.slice(0,90))}</div>`).join('')}`:'<div class="sec">이 상자를 근거로 든 해석 줄이 없습니다</div>'}
  ${site()==='ingest.interpret'&&pg?`<button type="button" data-cmd="${esc(`${pg.page} 자세히 ${id}`)}"><span><b>이 상자를 자세히 보고 다시 해석</b></span></button>`:''}`;
 m.style.left=Math.max(4,Math.min(rc.right+4,innerWidth-340))+'px';m.style.top=Math.max(4,Math.min(rc.top,innerHeight-320))+'px';m.hidden=false;
 m.querySelectorAll('button[data-cmd]').forEach(b=>b.onclick=e=>{e.stopPropagation();m.hidden=true;send(b.dataset.cmd)})};
WB.click.ppt={
 shape(slide,id,el){fresh();Q.pg=slide;Q.ev=[id];
  const c=chunksOn(slide).find(x=>x.own.includes(id))||chunksOn(slide).find(x=>!x.own.length);if(c)Q.sel=c.n;
  const v=(c?.verdicts||[]).find(x=>x.boxes.includes(id));Q.lit=v?.node_id||(c?.own?.includes(id)?c.nodes[0]||null:null);WB.UI.lit=id;
  WB.render();if(V()?.pages?.length){const el2=document.querySelector(`#left [data-shape="${id}"]`)||el;shapeMenu(slide,id,el2)}}};
// 한 쪽에서 상자를 든 줄
function cites(pg,id){const out=[];const add=(t,bs)=>{if((bs||[]).includes(id))out.push(t)};
 for(const d of pg.detail||[])add(d.text,d.boxes);for(const f of pg.figures||[])add('그림 — '+f.what,f.boxes);
 for(const o of pg.objects||[])add('대상 — '+o.name,o.boxes);for(const r of pg.relations||[])add('관계 — '+r.text,r.boxes);
 for(const x of pg.numbers||[])add(`수치 — ${x.item} ${x.value}${x.unit?' '+x.unit:''}`,x.boxes);for(const s of pg.summary||[])add('요약 — '+s.text,s.boxes);return out}

// ---------------------------------------------------------------- 덱 구조
WB.site['ingest.deck']=n=>{fresh();const m=n.material||{}, rows=m.rows||[], Vp=V(), rp=replies();
 const sl=x=>slideOf(x['슬라이드'])||{};
 // 공정 표기가 한 장에도 없으면 공정 칸을 화면에서만 접는다(원본 동작 그대로 — 표기가 없으면 공정 태깅은 LLM 0으로 지나감)
 const noProc=rows.every(r=>!(r['공정']||[]).length), fold=noProc&&!Q.procOpen, pc=fold?'':'<th>공정</th>';
 return {kicker:'덱 구조',title:`슬라이드 ${rows.length}장 — 제목 · 이어짐 · 다루는 것${fold?'':' · 공정'}을 고칩니다`,
  html:`${Vp?.deck?.overview?`<p class="small">덱 개요 — <input id="ovr" value="${esc(Vp.deck.overview)}" style="width:60%"></p>`:''}
   ${rp.length?`<ul class="read">${rp.map(x=>`<li class="${x.ok?'yes':'no'}">${x.ok?'✔':'✗'} ${esc(x.t)}</li>`).join('')}</ul>`:''}
   <table class="lt dk"><tr><th>쪽</th><th>제목</th><th>이어짐</th><th>다루는 것</th>${pc}</tr>${rows.map(r=>{const no=r['번호'], s=sl(r), fx=new Set(s.fixed||[]);
    return `<tr data-no="${no}" class="${Q.pg===r['슬라이드']?'on':''}"><td><a href="#" data-goslide="${r['슬라이드']}">${r['슬라이드']}</a></td>
     <td><input data-f="제목" value="${esc(r['제목']||'')}" class="${fx.has('title')?'fx':''}"></td>
     <td><select data-f="이어짐"><option value="없음">아님</option>${rows.filter(x=>x['슬라이드']<r['슬라이드']).map(x=>`<option value="${x['슬라이드']}" ${r['이어짐']===x['슬라이드']?'selected':''}>${x['슬라이드']}쪽에서</option>`).join('')}</select></td>
     <td><input data-f="다루는 것" value="${esc(r['다루는것']||'')}" placeholder="${r['개체없음']?'개체 없음':'—'}" class="${fx.has('subject')?'fx':''}"></td>
     ${fold?'':`<td><input data-f="공정" value="${esc((r['공정']||[]).join(', '))}" placeholder="없음" class="${fx.has('processes')?'fx':''}"></td>`}</tr>`}).join('')}</table>
   ${noProc?`<p class="small">${fold?'공정 표기가 있는 슬라이드가 없어 공정 칸을 화면에서 접었습니다(원본 동작은 그대로).':'공정 칸을 펼쳤습니다 — 공정을 적으면 그 쪽만 공정 표기가 붙습니다.'} <a href="#" data-procfold>${fold?'펼치기':'접기'}</a></p>`:''}
   <p class="small">칸을 고치고 Enter를 누르면 그 칸만 바로 걸립니다 — 다시 파싱해도 LLM은 부르지 않습니다. 공정은 슬라이드에 적힌 표기 그대로 씁니다. 칸을 누르면 왼쪽이 그 슬라이드로 갑니다.</p>
   ${WB.goStop(n,'이 구조로 계속')}`,
  bind(r){WB.bindGoStop(r);
   const go=sl=>{Q.pg=sl;WB.UI.lit=null;WB.UI.scroll=true;WB.render()};
   r.querySelectorAll('[data-procfold]').forEach(a=>a.onclick=e=>{e.preventDefault();Q.procOpen=!Q.procOpen;WB.render()});
   r.querySelectorAll('[data-goslide]').forEach(a=>a.onclick=e=>{e.preventDefault();go(+a.dataset.goslide)});
   const ov=r.querySelector('#ovr');if(ov){const was=ov.value;ov.onkeydown=e=>{if(e.key==='Enter'&&ov.value.trim()&&ov.value!==was)send('개요 '+ov.value.trim())}}
   r.querySelectorAll('tr[data-no]').forEach(tr=>{const no=tr.dataset.no, row=rows.find(x=>String(x['번호'])===no);
    tr.querySelectorAll('[data-f]').forEach(inp=>{const f=inp.dataset.f, was=inp.value;
     const fire=()=>{const v=inp.value.trim();if(v===was.trim())return;if(f==='제목'&&!v)return;send(`${no} ${f} ${v||'없음'}`)};
     if(inp.tagName==='SELECT')inp.onchange=fire;else inp.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();fire()}};
     inp.onclick=()=>{if(Q.pg!==row['슬라이드']){Q.pg=row['슬라이드'];WB.UI.scroll=true;const L=$('left');if(L)WB.renderSlides(L)}}})})}}};

// ---------------------------------------------------------------- 쪽 해석
function pageHtml(pg){const ln=(t,bs,extra='')=>`<li class="${(bs||[]).length&&(bs||[]).every(b=>Q.ev.includes(b))?'on':''}" data-ev="${esc((bs||[]).join(','))}">${t}${extra} ${boxChips(bs)}</li>`;
 const h=pg.head||{}, bas=b=>b?` <small class="bas ${b==='추론'?'inf':''}">${esc(b)}</small>`:'';
 return `<p class="small">${esc(h.role||'')}${h.continues?' · 앞 쪽에 이어짐':' · 이어짐 아님'}${(h.inherited||[]).length?` · 물려받음 ${h.inherited.map(x=>`${esc(x.what)}(${esc(x.from)})`).join(' · ')}`:''} · 출처 ${esc(pg.source||'')}${pg.reused?' · 재사용':''}</p>
  <ul class="itl">
  ${(pg.detail||[]).map(d=>ln(esc(d.text),d.boxes,bas(d.basis))).join('')}
  ${(pg.figures||[]).map(f=>ln(`${thumbs(f.boxes)}<b>그림</b> ${esc(f.what)}${(f.seen||[]).map(s=>`<br><small>${esc(s.text)}</small>`).join('')}`,f.boxes)).join('')}
  ${(pg.objects||[]).map(o=>ln(`<b>대상</b> ${esc(o.name)}${o.surface&&o.surface!==o.name?` <small>원문 「${esc(o.surface)}」</small>`:''}${(o.belongs||[]).length?` <small>· 소속 ${o.belongs.map(b=>`${esc(b.to)}(${esc(b.clue)})`).join(' · ')}</small>`:''}${o.what?` <small>· ${esc(o.what)}</small>`:''}`,o.boxes)).join('')}
  ${(pg.relations||[]).map(x=>ln(`<b>관계</b> ${esc(x.text)}`,x.boxes,bas(x.basis))).join('')}
  ${(pg.numbers||[]).map(x=>ln(`<b>수치</b> ${esc(x.item)} ${esc(x.value)}${x.unit?' '+esc(x.unit):''} <small>— ${esc(x.target||'')} · ${esc(x.nature||'')}${x.quote?` · 인용 「${esc(x.quote)}」`:''}</small>${(x.marks||[]).map(m=>` <b class="warn">[${esc(m)}]</b>`).join('')}`,x.boxes)).join('')}
  ${(pg.summary||[]).map(s=>ln(`<b>요약</b> ${esc(s.text)}`,s.boxes)).join('')}
  ${(pg.closer||[]).map(c=>ln(`<b>자세히 본 곳</b> ${esc(c.why||'')} → ${esc(c.how||'')}`,c.boxes)).join('')}
  </ul>${(pg.flags||[]).length?`<p class="small warn">${pg.flags.map(esc).join(' · ')}</p>`:''}`}
WB.site['ingest.interpret']=n=>{fresh();const Vp=V(), ps=Vp?.pages||[];if(!ps.length)return WB.genericNeed(n);
 if(Q.pg==null||!ps.some(p=>(p.slide??p.page)===Q.pg))Q.pg=ps[0].slide??ps[0].page;const pg=pageOf(Q.pg), rp=replies();
 return {kicker:'쪽 해석',title:`쪽 ${ps.length} — 해석 줄을 누르면 근거 상자가 슬라이드 위에 뜹니다`,
  html:`${Vp.file?.text?`<p class="small">문서 요약 — ${esc(Vp.file.text)}</p>`:''}
   ${rp.length?`<ul class="read">${rp.map(x=>`<li class="${x.ok?'yes':'no'}">${x.ok?'✔':'✗'} ${esc(x.t)}</li>`).join('')}</ul>`:''}
   <div class="tabs pgtabs">${ps.map(p=>{const k=p.slide??p.page;return `<span data-pg="${k}" class="${k===Q.pg?'on':''}">${k}쪽${(p.flags||[]).length?' !':''}</span>`}).join('')}</div>
   <h4 class="lh">${pg?.slide??pg?.page}쪽 — ${esc(pg?.head?.title||'')}</h4>
   ${pg?pageHtml(pg):''}
   <p class="small">해석이 틀렸으면 이 쪽에 말을 넣어 그 쪽만 다시 해석합니다(다른 쪽은 재사용). 슬라이드의 상자를 누르면 「자세히」로 그 상자를 원본으로 붙여 다시 해석합니다.</p>
   <textarea id="again" class="instr" rows="2" placeholder="예: 꺾은선은 버 높이가 아니라 버 발생률이다"></textarea>
   <div class="acts">${WB.btn('이 쪽 다시 해석','id="ag"')}${WB.btn('이 해석으로 계속','data-go="c"','go')}${WB.has(n,'stop')?WB.btn('여기서 그만두기','data-go="q"'):''}</div>`,
  bind(r){WB.bindGoStop(r);
   r.querySelectorAll('[data-pg]').forEach(t=>t.onclick=()=>{Q.pg=+t.dataset.pg;Q.ev=[];WB.UI.lit=null;WB.UI.scroll=true;WB.render()});
   r.querySelectorAll('li[data-ev]').forEach(li=>li.onclick=e=>{if(e.target.closest('[data-box]'))return;const bs=li.dataset.ev?li.dataset.ev.split(','):[];Q.ev=bs;WB.UI.lit=bs[0]||null;WB.UI.scroll=true;WB.render()});
   r.querySelectorAll('[data-box]').forEach(a=>a.onclick=e=>{e.preventDefault();e.stopPropagation();Q.ev=[a.dataset.box];WB.goShape(a.dataset.box)});
   r.querySelector('#ag').onclick=()=>{const v=r.querySelector('#again').value.trim();if(v&&pg)send(`${pg.page} 다시 ${v}`)}}}};

// ---------------------------------------------------------------- 청크 · 추출 · 판정 · 노드 (산문과 같은 자리를 PPT 재료로)
const chunkList=()=>{const Vp=V();if(!Vp)return '';
 return `<p class="small">청크마다 뽑힌 개체 — 누르면 슬라이드 그 자리</p><ul class="toc">${Vp.chunks.map(c=>`<li><a href="#" class="ck ${Q.sel===c.n?'on':''}" data-pchunk="${c.n}">${c.slide}쪽 ${esc(c.loc)}</a>${c.verdicts.length||c.entities.length?' — '+(c.verdicts.length?c.verdicts:c.entities).map(e=>esc(e.surface)).join(' · '):' <small>없음</small>'}</li>`).join('')}</ul>`};
// 그림 상자의 원본 그림(작은 그림) — 해석 줄 · 청크 옆에 원문 그림을 같이 둔다(그림 ↔ 해석 ↔ 노드)
const imgOf=id=>WB.GRID?.images?.[id];
const thumbs=bs=>(bs||[]).filter(imgOf).map(b=>`<img class="pthumb" src="/api/img/${esc(imgOf(b))}" alt="${esc(b)} 원본 그림" title="${esc(b)} 원본 그림">`).join('');
function chunkPane(c){if(!c)return '';
 const pic=c.own.find(imgOf);
 const val=(s,b,cls='')=>`<button type="button" class="pill ${cls}" ${b?`data-box="${esc(b)}"`:'disabled'}>${esc(s)}</button>`;
 const ns=c.nodes.map(id=>`<button type="button" class="pill ${Q.lit===id?'on':''}" data-node="${esc(id)}">${esc(short(nodeOf(id)?.canonical||id))}<small> ${esc(nodeOf(id)?.category||'')}</small></button>`).join('');
 return `<h4 class="lh">청크 ${esc(c.loc)} — ${c.slide}쪽</h4><p class="small">경로 ${esc(c.path||c.section||'')} · 글자 ${c.chars}</p>
  ${pic?`<img class="pbig" src="/api/img/${esc(imgOf(pic))}" alt="${esc(pic)} 원본 그림"><p class="small">그림 청크 — 이 그림의 요약이 청크 글이 되고, 거기서 추출한 것이 아래 노드입니다.</p>`:''}
  ${V().extracted?(c.extracted?`<p><b>추출한 것</b> — 개체 ${c.entities.length} · 관계 ${c.relations.length}</p><div class="pills">${c.entities.map(e=>val(`${e.surface}${e.category?' · '+e.category:''}`,e.boxes[0])).join('')||'<small>없음</small>'}</div>
   ${c.relations.length?`<ul class="rels">${c.relations.map(r=>`<li>${esc(r.src)} —${esc(r.rel)}→ ${esc(r.dst)}</li>`).join('')}</ul>`:''}`:'<p class="small">이 청크는 추출 대상이 아니었습니다.</p>'):'<p class="small">추출 전입니다.</p>'}
  ${c.verdicts.length?`<p><b>판정</b></p><div class="pills">${c.verdicts.map(v=>val(`${v.surface} → ${short(v.canonical||'?')} · ${VWORD[v.verdict]||v.verdict}`,v.boxes[0],VCLS[v.verdict]||'')).join('')}</div>`:''}
  ${ns?`<p><b>이 청크에서 나온 노드</b></p><div class="pills">${ns}</div>`:''}`}
const bindP=root=>{root.querySelectorAll('[data-pchunk]').forEach(a=>a.onclick=e=>{e.preventDefault();const c=(V()?.chunks||[]).find(x=>x.n===+a.dataset.pchunk);if(!c)return;Q.sel=c.n;Q.pg=c.slide;Q.ev=c.own.slice();WB.UI.lit=c.own[0]||null;WB.UI.scroll=true;WB.render()});
 root.querySelectorAll('button[data-box]').forEach(b=>b.onclick=()=>{Q.ev=[b.dataset.box];WB.goShape(b.dataset.box)});
 root.querySelectorAll('[data-node]').forEach(b=>b.onclick=()=>{Q.lit=b.dataset.node;const n=nodeOf(Q.lit), c=(V()?.chunks||[]).find(x=>n?.chunks?.includes(x.loc));if(c){Q.sel=c.n;Q.pg=c.slide;WB.UI.scroll=true}WB.render()})};
const prev={}; for(const k of ['ingest.human_gate','ingest.go.write_result'])prev[k]=WB.site[k];
WB.site['ingest.human_gate']=n=>{if(!isK())return prev['ingest.human_gate'](n);const m=n.material||{}, rows=m.rows||[];if(m.kind!=='candidates')return WB.genericNeed(n);
 return {kicker:'추출 · 사람 후보',title:rows.length?`이름 없는 대상 ${rows.length} — 노드로 세울지 고릅니다`:'추출을 마쳤습니다 — 사람이 더할 후보는 없습니다',
  html:`${rows.length?`<table class="lt"><tr><th>#</th><th>이름</th><th>소속 · 관계</th><th>청크</th><th></th></tr>${rows.map(x=>`<tr><td>${x.i}</td><td><b>${esc(x.name)}</b>${x.rec?' ✓':''}</td><td>${x.belongs} · ${x.relations}${x.orphans?` · 고아 ${x.orphans}`:''}</td><td>${x.chunks}</td>
     <td>${WB.btn('노드로','data-add="'+x.i+'"','mini')}${WB.btn('같은 것','data-same="'+x.i+'"','mini')}</td></tr>`).join('')}</table>`:''}
   ${(m.records||[]).length?`<p class="small">사람 기록 — ${m.records.map((r,i)=>`${esc(r)} <a href="#" data-drop="${i+1}">지우기</a>`).join('<br>')}</p>`:''}
   ${chunkList()}${WB.goStop(n)}`,
  bind(r){WB.bindGoStop(r);bindP(r);
   r.querySelectorAll('[data-add]').forEach(b=>b.onclick=()=>WB.pick('add',{n:+b.dataset.add}));
   r.querySelectorAll('[data-same]').forEach(b=>b.onclick=()=>WB.pick('same',{n:+b.dataset.same}));
   r.querySelectorAll('[data-drop]').forEach(b=>b.onclick=e=>{e.preventDefault();WB.pick('drop',{n:+b.dataset.drop})})}}};
WB.site['ingest.go.write_result']=n=>{if(!isK())return prev['ingest.go.write_result'](n);const s=(n.material||{}).sum||{}, Vp=V();
 const look=[];for(const c of Vp?.chunks||[])for(const v of c.verdicts)if(['uncertain','new','orphan','pending'].includes(v.verdict))look.push([c,v]);
 return {kicker:'쓰기 전 확인',title:'판정 — 슬라이드 상자마다 판정 색',
  html:`<div class="nums"><div><b>${s.match??0}</b><span>기존 노드와 같음</span></div><div><b>${s.new??0}</b><span>새 노드</span></div><div><b>${s.uncertain??0}</b><span>애매</span></div></div>
   ${look.length?`<p><b>먼저 볼 것</b> — 누르면 슬라이드 그 상자</p><div class="pills">${look.slice(0,20).map(([c,v])=>v.boxes[0]?`<button type="button" class="pill ${VCLS[v.verdict]}" data-box="${esc(v.boxes[0])}">${esc(v.surface)} · ${VWORD[v.verdict]}</button>`:`<a href="#" class="pill ${VCLS[v.verdict]}" data-pchunk="${c.n}">${esc(v.surface)} · ${VWORD[v.verdict]}</a>`).join('')}</div>`:'<p class="small">애매 · 새 노드가 없습니다 — 모두 기존 노드에 붙습니다.</p>'}
   ${chunkList()}${WB.goStop(n,'그래프에 쓰기')}`,
  bind(r){WB.bindGoStop(r);bindP(r)}}};
WB.idle.ppt=()=>{fresh();const S=WB.ST, Vp=V();
 if(!(Vp&&!S.running&&S.rc===0&&/^ingest-file/.test(WB.lastCmd())))return null;
 if(/--split-only/.test(WB.lastCmd()))return null;
 const r=Vp.result||{};
 return {kicker:'결과',title:'인입을 마쳤습니다 — 슬라이드 상자를 누르면 노드',
  html:`<div class="nums"><div><b>${r['값']??'?'}</b><span>값</span></div><div><b>${r['사전 연결']??0}</b><span>기존에 연결</span></div><div><b>${r['새 노드']??0}</b><span>새 노드</span></div><div><b>${Object.values(Vp.nodes||{}).filter(x=>!x.outside).length}</b><span>이 문서가 닿은 노드</span></div></div>
   ${Object.keys(r['보류']||{}).length?`<p class="small warn">보류 — ${Object.entries(r['보류']).map(([k,v])=>`${esc(k)} ${v}`).join(' · ')}</p>`:''}
   ${chunkList()}${WB.thenActs()}`,bind(rt){bindP(rt);WB.bindThen(rt)}}};
WB.auxOf.ppt=()=>{const c=Q.sel!=null?(V()?.chunks||[]).find(x=>x.n===Q.sel):null;const n=Q.lit&&nodeOf(Q.lit);
 return (c?`<div class="pane">${chunkPane(c)}</div>`:'')+(n?`<div class="pane"><h4 class="lh">「${esc(short(n.canonical))}」 — ${esc(n.category||'')}</h4><p class="small">나온 곳 ${n.chunks.map(l=>{const c2=(V().chunks||[]).find(x=>x.loc===l);return c2?`<a href="#" data-pchunk="${c2.n}">${c2.slide}쪽 ${esc(l)}</a>`:esc(l)}).join(' · ')}</p>
  <ul class="rels">${(V().edges||[]).filter(e=>e.src===Q.lit||e.dst===Q.lit).slice(0,12).map(e=>`<li>${esc(short(nodeOf(e.src)?.canonical||e.src))} —${esc(e.rel||'')}→ ${esc(short(nodeOf(e.dst)?.canonical||e.dst))}</li>`).join('')}</ul></div>`:'')};
WB.auxBind.ppt=A=>bindP(A);
})();
