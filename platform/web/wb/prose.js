// 엑셀 산문 — 판정 기준 §2.2.
// 원문 격자 위에: 시트 역할(탭) · 구조(머리 · 무시 · 제목 · 청크 경계) · 청크별 추출 값의 원문 칸 · 판정 색 · 노드.
// 고침은 원본 명령 글(「R3 머리」 · 「R1~R2 무시」 · 「R7 부모 R5」 · 「R5 제목 아님」 · 「R5 역할 묶음」 …) 그대로 보낸다 — 판단은 모두 원본이 한다.
// 재료: /api/prose(파싱 계약 · 추출 체크포인트 · 인입 대장 · 그래프 — platform/backend/views.prose_view) + 지금 물음의 시스템 줄.
'use strict';
WB.views.prose=['prose'];
(()=>{
const ROLEW={read:'읽음',ref:'참고',skip:'건너뜀'};
const ROLEH={read:'본문으로 읽고 추출합니다',ref:'통째 한 청크로 싣고 추출하지 않습니다',skip:'읽지 않습니다'};
const VCLS={match:'vm',new:'vn',uncertain:'vu',orphan:'vh',pending:'vh'};
const VWORD={match:'기존 노드와 같음',new:'새 노드',uncertain:'애매',orphan:'보류',pending:'보류'};
const BANDS=['#2f6fe4','#00a862','#e07a1f','#7c4ddb','#0e93b0','#c2389b','#8a8f00','#d94848'];
const P=WB.P={sel:null,lit:null,cand:null,parent:null,last:'',key:null};
const fresh=()=>{const k=(WB.ST?.flow||'')+'|'+(WB.ST?.gen??'');if(P.key!==k)Object.assign(P,{sel:null,lit:null,cand:null,parent:null,last:'',key:k})};
const ok=v=>v&&!v.none&&!v.error;
const V=()=>ok(WB.V.prose)&&WB.V.prose.chunks?WB.V.prose:null;
const isP=()=>WB.kind()==='prose';
const need=()=>WB.openNeed();
const blk=n=>(n?.block||[]).map(String);
// 지금 구조를 묻는 시트(물음 줄 「── 구조 확인 — 시트 '사양'」)
// (힌트가 번진 뒤에는 원본이 머리 줄 없이 같은 시트를 다시 묻는다 — 그때는 화면 줄에서 마지막 머리 줄)
const structSheet=()=>{const n=need();if(n?.site!=='ingest.structure.sheet')return null;
 for(const l of [...(WB.ST?.screen||[]).slice(-400),...blk(n)].reverse()){const m=/구조 확인 — 시트 '([^']+)'/.exec(l);if(m)return m[1]}return null};
const structOn=()=>isP()&&!!structSheet()&&structSheet()===WB.sheetNow()?.name&&!!V()?.units?.[structSheet()];
const chunksOf=name=>(V()?.chunks||[]).filter(c=>c.sheet===name);
const chunkAt=(name,r)=>chunksOf(name).find(c=>c.r1<=r&&r<=c.r2);
const kOf=c=>chunksOf(c.sheet).indexOf(c)+1;
const byN=n=>(V()?.chunks||[]).find(c=>c.n===n);
const short=s=>String(s??'').split('::').pop();
const nodeOf=id=>V()?.nodes?.[id];
const rowsTxt=c=>c.r1===c.r2?`${c.r1}행`:`${c.r1}~${c.r2}행`;
const inIgn=(u,r)=>(u?.ignore||[]).some(([a,b])=>a<=r&&r<=b);
const send=t=>{P.last=t;WB.pick('text',{text:t})};
// 원본이 명령에 단 답 줄(「R2~R3 무시 — 적용 · 목차 줄 0 바뀜 · 청크 2 → 2」 · 「— 바뀐 것 없음 …」 · 「— 버림: …」)
const replies=()=>{const sc=WB.ST?.screen||[], out=[], cur=structSheet();
 for(let j=sc.length-1;j>=0&&out.length<4;j--){const l=String(sc[j]);if(/^\s*확정 — 시트/.test(l))break;const g=/구조 확인 — 시트 '([^']+)'/.exec(l);if(g&&g[1]!==cur)break;
  const m=/^ {3}(\S.*?) — (적용.*|바뀐 것 없음.*|버림: .*)$/.exec(l);if(m&&/R\d/.test(m[1]))out.unshift({cmd:m[1],res:m[2]});
  const h=/^ {3}힌트 (\d+) — (.*)$/.exec(l);if(h)out.unshift({cmd:`말 힌트 ${h[1]}개로 다시 판단`,res:'적용 · '+h[2]})}
 return out};
// 원본 명령 글을 사람 말로(받음 줄 표시용 — 보내는 글은 그대로)
const human=c=>{let m;c=String(c);
 if(m=/^R(\d+)~R(\d+) (붙임|무시|나눔)$/.exec(c))return `${m[1]}~${m[2]}행 ${m[3]==='붙임'?'한 청크로 붙임':m[3]==='나눔'?'나눔':'무시'}`;
 if(m=/^R(\d+) 머리$/.exec(c))return `${m[1]}행을 머리로`;
 if(m=/^R(\d+) 제목 아님$/.exec(c))return `${m[1]}행은 제목 아님`;
 if(m=/^R(\d+) 제목$/.exec(c))return `${m[1]}행을 제목으로`;
 if(m=/^R(\d+) 부모 R(\d+)$/.exec(c))return `${m[1]}행을 ${m[2]}행 아래로`;
 if(m=/^R(\d+) 역할 (\S+)$/.exec(c))return `${m[1]}행 역할 ${m[2]}`;
 if(m=/^R(\d+) 대상 ?(.*)$/.exec(c))return `${m[1]}행 대상 ${m[2]||'없음'}`;
 return c};
// 이 물음 줄에서 경고 줄(약한 구조 · 처분 갈림)
// 힌트가 번질 시트(물음 「같은 줄이 있는 시트 1개(사양(2))도 …」)
const spreadOf=n=>{const l=blk(n).concat([n?.prompt||'']).find(x=>/같은 줄이 있는 시트/.test(x))||'';const m=/시트 (\d+)개\((.*)\)도/.exec(l);return m?{k:+m[1],names:m[2].split(/\s*[,·]\s*/)}:{k:0,names:[]}};
const warns=n=>blk(n).filter(l=>/\[(약한 구조|처분 갈림)\]/.test(l)).map(l=>{l=l.trim();let m;
 if(m=/^\[약한 구조\] 시트 '([^']+)' — (.*)$/.exec(l))return `시트 「${m[1]}」은 구조가 약합니다 — ${m[2]}`;
 if(m=/^\[처분 갈림\] R(\d+) (「[^」]*」) — 시트 사이 처분 갈림\((.*)\)$/.exec(l))return `${m[1]}행 ${m[2].replace(/\s+」$/,'」')} — 같은 줄이 시트마다 다르게 처리됐습니다(${m[3]})`;
 return l.replace(/^\[[^\]]+\]\s*/,'')});

// ---------------------------------------------------------------- 원문 위 표시
WB.sheetTag=(s)=>{if(!isP())return '';const n=need(), m=['ingest.sheet_roles','register.sheet_roles'].includes(n?.site)&&n.material?.kind==='roles'?n.material:null;
 const R=WB.V.reg&&!WB.V.reg.none?WB.V.reg:null;
 const r=m?(m.sheets||[]).find(x=>x.name===s.name):null, role=r?(r.role||r.suggest):(V()?.sheet_roles?.[s.name]||R?.sheet_roles?.[s.name]);
 const sp=n?.site==='ingest.structure.spread'&&spreadOf(n).names.includes(s.name);
 return `${role?` <i class="srole ${esc(role)}" title="${esc(ROLEH[role]||'')}">${esc(ROLEW[role]||role)}${r&&!r.role?' (제안)':''}</i>`:''}${sp?' <i class="srole spread">다시 볼까</i>':''}`};
WB.marks.push(sh=>{if(!isP())return {};fresh();const Vp=V();if(!Vp)return {};
 const rows={}, cells={}, u=Vp.units?.[sh.name], cs=chunksOf(sh.name), role=Vp.sheet_roles?.[sh.name], on=structOn();
 const hum=P.cand?new Set(P.cand.chunks||[]):null;
 cs.forEach((c,i)=>{const band=BANDS[i%BANDS.length];
  for(let r=c.r1;r<=c.r2;r++)rows[r]={band,title:`청크 ${kOf(c)} · ${rowsTxt(c)} — ${c.path||c.section||''}`,cls:`pChunk ${P.sel===c.n?'pSel':''} ${hum&&hum.has(c.n)?'pHum':''}`};
  rows[c.r1]={...rows[c.r1],tag:`✂${kOf(c)}`};
  // 규칙 나눔 — 청크 바로 위 줄이 그 청크 경로의 끝 제목이면 제목으로 표시
  if(!u&&c.r1>1&&!rows[c.r1-1]){const t=String(Object.entries(sh.cells||{}).find(([A])=>WB.addr(A)?.r===c.r1-1)?.[1]||'').trim(), last=String(c.path||c.section||'').split('›').pop().trim();
   if(t&&last&&(t===last||last.endsWith(t)||t.endsWith(last)))rows[c.r1-1]={cls:'pTit',tag:'제목',title:`제목 「${t}」 — 청크 ${kOf(c)}의 경로`}}});
 if(u){if(u.head!=null)rows[u.head]={...(rows[u.head]||{}),cls:(rows[u.head]?.cls||'')+' pHead',tag:'머리',title:'시트 머리 — 청크 경로의 맨 위'};
  for(const [a,b,by] of u.ignore)for(let r=a;r<=b;r++)rows[r]={...(rows[r]||{}),cls:(rows[r]?.cls||'').replace(/pChunk/,'')+' pIgn',tag:r===a?`무시${by==='사람'?'*':''}`:'',title:`무시 ${a}~${b}행${by==='사람'?' — 사람 고침':''}`};
  const ol=Vp.outline?.[sh.name]||{};
  for(const h of u.headings){const o=ol[String(h.row)], par=h.parent!=null?` · 부모 ${h.parent}행`:'';
   rows[h.row]={...(rows[h.row]||{}),cls:(rows[h.row]?.cls||'')+` pTit ${P.parent===h.row?'pPar':''}`,
    tag:`${h.role||'제목'}${h.by==='사람'?'*':''}${o?.target?' → '+o.target:''}`,title:`제목 「${h.text||''}」 — 역할 ${h.role||'없음'}${h.name?' · 이름 '+h.name:''}${par}${h.cut?' · 청크 경계':''}`};
   for(const [A] of Object.entries(sh.cells||{}).filter(([A])=>WB.addr(A)?.r===h.row).slice(0,1))
    cells[A]={...(cells[A]||{}),style:`padding-left:${6+14*(h.depth||0)}px;font-weight:700`,html:h.parent!=null?`<span class="ppar">↳ ${h.parent}행</span>`:''}}}
 // 추출 값 · 판정 — 값이 적힌 원문 칸에
 let nv=0;const tally={};
 for(const c of cs){const put=(A,name,cls,title,nid)=>{const x=cells[A]||{};const names=new Set(x._n||[]);names.add(name);
   cells[A]={...x,_n:[...names],cls:`${x.cls||''} ${cls}`,title,badge:[...names].slice(0,3).join(' · ')+(names.size>3?` 외 ${names.size-3}`:''),node:nid||x.node}};
  if(c.verdicts.length)for(const v of c.verdicts){tally[v.verdict]=(tally[v.verdict]||0)+1;for(const A of v.cells.slice(0,1)){nv++;put(A,v.surface,VCLS[v.verdict]||'',`「${v.surface}」 ${VWORD[v.verdict]||v.verdict}${v.canonical?' → '+v.canonical:''}`,v.node_id)}}
  else for(const e of c.entities)for(const A of e.cells.slice(0,1)){nv++;put(A,e.surface,'pEnt',`추출 「${e.surface}」 ${e.category||''}`)}}
 for(const x of Object.values(cells)){if(x._n){if(P.lit&&x.node===P.lit)x.cls+=' hlc';delete x._n;delete x.node}}
 // 범례 · 안내
 const leg=[];if(cs.length)leg.push(`<span class="sw pb"></span>청크 ${cs.length}`);if(u?.head!=null)leg.push('<span class="sw ph"></span>머리');if(u?.ignore?.length)leg.push('<span class="sw pi"></span>무시');if(u?.headings?.length)leg.push(`<span class="sw pt"></span>제목 ${u.headings.length}`);
 if(Object.keys(tally).length)leg.push(...Object.entries(tally).map(([k,v])=>`<span class="sw ${VCLS[k]||''}"></span>${VWORD[k]||k} ${v}`));else if(nv)leg.push(`<span class="sw pe"></span>추출 값 ${nv}`);
 let note='';
 if(role==='ref')note='이 시트는 「참고」 — 통째 한 청크로 싣고 추출하지 않습니다.';
 else if(role==='skip')note='이 시트는 「건너뜀」 — 읽지 않습니다.';
 else if(on)note=P.parent?`${P.parent}행의 새 부모를 고르는 중 — 부모가 될 제목 행 번호를 누릅니다(다른 행을 누르면 취소).`:'행 번호를 누르면 그 행에서 고칠 것이 나옵니다(머리 · 제목 · 역할 · 부모 · 무시). 행 번호를 끌어 여러 행을 고르면 무시 · 붙임 · 나눔.';
 else if(cs.length&&!u)note='이 시트의 청크는 규칙 나눔(번호 붙은 제목 줄)으로 섰습니다 — 구조 판단을 묻는 자리는 실호출 경로에서만 섭니다.';
 return {rows,cells,legend:leg.join(' '),note}});

// ---------------------------------------------------------------- 원문 클릭
const menuAt=(el,html,bind)=>{const m=$('menu');if(!m||!el)return;const rc=el.getBoundingClientRect();m.innerHTML=html;
 m.style.left=Math.max(4,Math.min(rc.right+4,innerWidth-330))+'px';m.style.top=Math.max(4,Math.min(rc.top,innerHeight-380))+'px';m.hidden=false;
 m.querySelectorAll('button[data-cmd]').forEach(b=>b.onclick=e=>{e.stopPropagation();m.hidden=true;send(b.dataset.cmd)});if(bind)bind(m)};
const cmdBtn=(cmd,what,why='')=>`<button type="button" data-cmd="${esc(cmd)}" title="${esc(why)}"><span><b>${esc(what)}</b></span></button>`;
function rowMenu(r,el){const sh=WB.sheetNow(), u=V().units[sh.name], h=u.headings.find(x=>x.row===r), txt=Object.entries(sh.cells||{}).find(([A])=>WB.addr(A)?.r===r)?.[1]||'';
 const ign=inIgn(u,r);
 menuAt(el,`<div class="sec"><b>${r}행</b> 「${esc(String(txt).slice(0,40))}」 — ${h?`제목 · ${esc(h.role||'역할 없음')}${h.parent!=null?' · 부모 '+h.parent+'행':''}`:u.head===r?'머리':ign?'무시':'본문'}</div>`+
  (u.head!==r?cmdBtn(`R${r} 머리`,'이 행을 시트 머리로','머리 아래 줄들이 이 행을 경로 맨 위로 갖습니다'):'')+
  (h?cmdBtn(`R${r} 제목 아님`,'제목에서 빼기','이 행은 본문 — 청크 경계가 아닙니다'):cmdBtn(`R${r} 제목`,'제목으로','이 행에서 청크가 나뉩니다'))+
  (h?`<div class="sec">역할</div>${['묶음','주제'].filter(x=>x!==h.role).map(x=>cmdBtn(`R${r} 역할 ${x}`,`역할 → ${x}`)).join('')}
   <div class="row" style="padding:4px 6px;display:flex;gap:4px"><input id="tg" placeholder="대상 이름(그 줄 글자 안의 말)" style="flex:1"><button type="button" id="tgo">대상으로</button></div>
   <button type="button" id="par"><span><b>부모 바꾸기</b> <small>다음에 누르는 제목 행이 부모</small></span></button>`:'')+
  `<div class="sec">행 범위</div>${ign?'':cmdBtn(`R${r}~R${r} 무시`,'이 행 무시','청크에서 뺍니다 · 여러 행은 행 번호를 끌어 고릅니다')}`,
  m=>{const t=m.querySelector('#tgo');if(t){m.querySelector('#tg').onclick=e=>e.stopPropagation();t.onclick=e=>{e.stopPropagation();const v=m.querySelector('#tg').value.trim();m.hidden=true;send(`R${r} 대상${v?' '+v:''}`)}}
   const p=m.querySelector('#par');if(p)p.onclick=e=>{e.stopPropagation();m.hidden=true;P.parent=r;WB.render()}})}
WB.click.prose={
 rowOn:()=>structOn(),
 row(r,el){const sh=WB.sheetNow(), u=V().units[sh.name];
  if(P.parent){const c=P.parent;P.parent=null;if(r!==c&&u.headings.some(h=>h.row===r))return send(`R${c} 부모 R${r}`);WB.render();return}
  rowMenu(r,document.querySelector(`#left td[data-row="${r}"]`)||el)},
 rowRange(a,b,el){if(a===b)return;const x=Math.min(a,b), y=Math.max(a,b);
  menuAt(document.querySelector(`#left td[data-row="${x}"]`)||el,`<div class="sec"><b>${x}~${y}행</b> — ${y-x+1}줄</div>`+
   cmdBtn(`R${x}~R${y} 무시`,'이 범위 무시','청크에서 뺍니다')+cmdBtn(`R${x}~R${y} 붙임`,'한 청크로 붙임','사이 제목을 넘어 한 덩어리로')+cmdBtn(`R${x}~R${y} 나눔`,'이 범위를 따로 나눔','범위 앞뒤로 청크를 끊습니다'))},
 cellOn:()=>isP()&&!!V()?.chunks?.length,
 cell(A){const sh=WB.sheetNow(), r=WB.addr(A)?.r, c=chunkAt(sh.name,r);if(!c)return;P.sel=c.n;
  const v=c.verdicts.find(x=>x.cells.includes(A));
  P.lit=v?.node_id||c.nodes.find(id=>[nodeOf(id)?.canonical,...(nodeOf(id)?.aliases||[])].some(s=>s&&String(sh.cells?.[A]||'').includes(s)))||null;WB.UI.lit=A;WB.render()},
};

// ---------------------------------------------------------------- 청크 한 개 — 경로 · 추출 · 판정 · 노드
function chunkPane(c){if(!c)return '';const Vp=V();
 const val=(s,A,cls='',t='')=>`<button type="button" class="pill ${cls}" ${A?`data-at="${esc(c.sheet)}!${esc(A)}"`:'disabled'} title="${esc(t||(A?`원문 ${c.sheet}!${A}`:'원문 칸에서 그대로 찾지 못한 이름'))}">${esc(s)}</button>`;
 const ents=c.entities.map(e=>val(`${e.surface}${e.category?' · '+e.category:''}`,e.cells[0])).join('');
 const rels=c.relations.map(r=>`<li>${esc(r.src)} —${esc(r.rel)}→ ${esc(r.dst)}${r.cells[0]?` <a href="#" data-at="${esc(c.sheet)}!${esc(r.cells[0])}">원문</a>`:''}</li>`).join('');
 const vs=c.verdicts.map(v=>val(`${v.surface} → ${short(v.canonical||'?')} · ${VWORD[v.verdict]||v.verdict}`,v.cells[0],VCLS[v.verdict]||'')).join('');
 const ns=c.nodes.map(id=>`<button type="button" class="pill ${P.lit===id?'on':''}" data-node="${esc(id)}">${esc(short(nodeOf(id)?.canonical||id))}<small> ${esc(nodeOf(id)?.category||'')}</small></button>`).join('');
 return `<h4 class="lh">청크 ${kOf(c)} — ${esc(c.sheet)} ${rowsTxt(c)}</h4>
  <p class="small">경로 ${esc(c.path||c.section||'')} · 글자 ${c.chars}${c.role?` · 시트 ${esc(ROLEW[c.role]||c.role)}`:''}${c.unresolved?` · ${esc(c.unresolved)}`:''}</p>
  ${c.role==='ref'?'<p>참고 시트라 추출하지 않았습니다.</p>':Vp.extracted?(c.extracted?`<p><b>추출한 것</b> — 개체 ${c.entities.length} · 관계 ${c.relations.length}${c.attach.length?` · 붙임 ${c.attach.length}`:''} <small>(누르면 원문 칸)</small></p>
   ${ents?`<div class="pills">${ents}</div>`:'<p class="small">이 청크에서 뽑힌 개체가 없습니다.</p>'}${rels?`<ul class="rels">${rels}</ul>`:''}`:'<p class="small">이 청크는 추출 대상이 아니었습니다.</p>'):'<p class="small">추출 전입니다.</p>'}
  ${vs?`<p><b>판정</b></p><div class="pills">${vs}</div>`:''}
  ${ns?`<p><b>이 청크에서 나온 노드</b> — 누르면 그 노드가 나온 청크</p><div class="pills">${ns}</div>`:''}`}
const bindChunk=root=>{root.querySelectorAll('[data-at]').forEach(b=>b.onclick=e=>{e.preventDefault();const [s,a]=b.dataset.at.split('!');const c=chunkAt(s,WB.addr(a)?.r);if(c)P.sel=c.n;WB.goCell(s,a)});
 root.querySelectorAll('[data-node]').forEach(b=>b.onclick=()=>{P.lit=b.dataset.node;const n=nodeOf(P.lit), c=(V().chunks||[]).find(x=>n?.chunks?.includes(x.loc));if(c){P.sel=c.n;WB.goRow(c.sheet,c.r1)}else WB.render()});
 root.querySelectorAll('[data-chunk]').forEach(b=>b.onclick=e=>{e.preventDefault();const c=byN(+b.dataset.chunk);if(!c)return;P.sel=c.n;WB.goRow(c.sheet,c.r1)})};
// 그래프 — 고른 노드 주변(관계)
function graphHtml(){const id=P.lit, Vp=V();if(!id||!Vp?.nodes?.[id])return '';const n=Vp.nodes[id];
 return `<div class="pane"><h4 class="lh">「${esc(short(n.canonical))}」 — ${esc(n.category||'')} · 나온 청크 ${n.chunks.length}</h4><svg id="pg" role="img" aria-label="고른 노드 주변 그래프" style="width:100%;height:230px"></svg>
  <p class="small">${n.chunks.map(l=>{const c=(Vp.chunks||[]).find(x=>x.loc===l);return c?`<a href="#" data-chunk="${c.n}">${esc(c.sheet)} 청크 ${kOf(c)}(${rowsTxt(c)})</a>`:esc(l)}).join(' · ')}${Vp.written?'':' — 쓰기 전'}</p></div>`}
function drawGraph(A){const svg=A.querySelector('#pg'), Vp=V(), id=P.lit;if(!svg||!Vp)return;const nb=[];
 for(const e of Vp.edges||[]){if(e.src===id)nb.push([e.dst,e.rel,'→']);else if(e.dst===id)nb.push([e.src,e.rel,'←'])}
 const U=[...new Map(nb.map(x=>[x[0]+'|'+x[1],x])).values()].slice(0,14), W=svg.clientWidth||420, H=230, cx=W/2, cy=H/2, R=Math.min(W,H)/2-34;
 const nm=x=>short(Vp.nodes?.[x]?.canonical||x), col=x=>{const c=Vp.nodes?.[x]?.category;return c==='Process'?'var(--anchor)':c==='Property'||c==='Spec'?'var(--attr)':'var(--entity)'};
 const pos=U.map((x,i)=>{const a=-Math.PI/2+i*2*Math.PI/Math.max(U.length,1);return [cx+Math.cos(a)*Math.min(R*1.6,W/2-50),cy+Math.sin(a)*R]});
 let s='';U.forEach((x,i)=>{const [px,py]=pos[i];s+=`<line x1="${cx}" y1="${cy}" x2="${px}" y2="${py}" stroke="var(--line)" stroke-width="1.5"/><text x="${(cx+px)/2}" y="${(cy+py)/2-3}" text-anchor="middle" style="font-size:10px;fill:var(--sub)">${esc(x[2]+' '+(x[1]||''))}</text>`});
 U.forEach((x,i)=>{const [px,py]=pos[i];s+=`<g class="nd" data-n="${esc(x[0])}" tabindex="0" role="button" style="cursor:pointer"><circle cx="${px}" cy="${py}" r="9" fill="${col(x[0])}"/><text x="${px}" y="${py+22}" text-anchor="middle" style="font-size:11px;fill:var(--ink)">${esc(nm(x[0]))}</text></g>`});
 s+=`<circle cx="${cx}" cy="${cy}" r="14" fill="${col(id)}" stroke="var(--ink)" stroke-width="2"/><text x="${cx}" y="${cy-20}" text-anchor="middle" style="font-weight:700;font-size:12px;fill:var(--ink)">${esc(nm(id))}</text>`;
 if(!U.length)s+=`<text x="${cx}" y="${cy+36}" text-anchor="middle" style="font-size:11px;fill:var(--sub)">이 노드에 이어진 관계가 없습니다</text>`;
 svg.innerHTML=s;svg.querySelectorAll('.nd').forEach(g=>{const f=()=>{P.lit=g.dataset.n;const n=Vp.nodes?.[P.lit], c=(Vp.chunks||[]).find(x=>n?.chunks?.includes(x.loc));if(c){P.sel=c.n;WB.goRow(c.sheet,c.r1)}else WB.render()};g.onclick=f;g.onkeydown=e=>{if(e.key==='Enter')f()}})}

// ---------------------------------------------------------------- 판단 자리
// 시트 역할 — 시트마다 역할 · 고르면 「번호:역할」
WB.site['ingest.sheet_roles']=n=>{const m=n.material||{}, ss=m.sheets||[];
 if(m.kind!=='roles')return WB.genericNeed(n);
 return {kicker:'읽기 · 시트 역할',title:`시트 ${ss.length}장 — 어떻게 읽을지 고릅니다`,
  html:`<p class="small">시트 이름을 누르면 왼쪽 원문이 그 시트로 갑니다. 역할 단추를 누르면 그 시트만 바로 보냅니다(원본 「번호:역할」).</p>
   <table class="lt sr"><tr><th>시트</th><th>크기</th><th>앞부분</th><th>역할</th></tr>${ss.map(s=>{const cur=s.role||s.suggest;
    return `<tr class="${WB.sheetNow()?.name===s.name?'on':''}"><td><a href="#" data-sh="${esc(s.name)}"><b>${esc(s.name)}</b></a>${s.state&&s.state!=='visible'?` <small>${esc(s.state)}</small>`:''}</td><td>${s.rows}×${s.cols}</td><td class="small">${esc(String(s.head||'').slice(0,36))}</td>
    <td>${(m.roles||['read','ref','skip']).map(r=>`<button type="button" class="mini ${cur===r?'on':''}" data-set="${s.no}:${r}" title="${esc(ROLEH[r]||'')}">${esc(ROLEW[r]||r)}</button>`).join('')}${s.role?'':' <small>제안</small>'}</td></tr>`}).join('')}</table>
   <p class="small">읽음 — ${ROLEH.read} · 참고 — ${ROLEH.ref} · 건너뜀 — ${ROLEH.skip}</p>
   <div class="acts">${WB.btn('이 역할로 계속','data-enter="1"','go')}${WB.has(n,'stop')?WB.btn('여기서 그만두기','data-q="1"'):''}</div>`,
  bind(r){r.querySelectorAll('[data-sh]').forEach(a=>a.onclick=e=>{e.preventDefault();const i=WB.GRID.sheets.findIndex(s=>s.name===a.dataset.sh);if(i>=0){WB.UI.sheet=i;WB.render()}});
   r.querySelectorAll('[data-set]').forEach(b=>b.onclick=()=>WB.pick('set',{text:b.dataset.set}));
   const e=r.querySelector('[data-enter]');if(e)e.onclick=()=>WB.pick('enter');const q=r.querySelector('[data-q]');if(q)q.onclick=()=>WB.pick('stop')}}};

// 구조 확인 — 시트 하나
WB.site['ingest.structure.sheet']=n=>{fresh();const name=structSheet(), Vp=V(), u=Vp?.units?.[name], cs=chunksOf(name), rp=replies(), w=warns(n);
 if(name&&WB.sheetNow()?.name!==name&&WB.GRID?.sheets&&P.auto!==WB.key(n)){P.auto=WB.key(n);const i=WB.GRID.sheets.findIndex(s=>s.name===name);if(i>=0){WB.UI.sheet=i;setTimeout(WB.render,0)}}
 const ign=(u?.ignore||[]).map(([a,b])=>a===b?`${a}행`:`${a}~${b}행`).join(' · ');
 const tree=[...(u?.headings||[])].sort((a,b)=>a.row-b.row);
 const depth=h=>{let k=0,p=h.parent;while(p!=null&&k<6){k++;p=tree.find(x=>x.row===p)?.parent}return k};
 const after=h=>cs.find(c=>c.r1>h.row&&!tree.some(t=>t.row>h.row&&t.row<c.r1)&&c.r1<=(tree.find(t=>t.row>h.row)?.row??1e9));
 const used=new Set();
 return {kicker:'구조',title:`시트 「${name||'?'}」 — 제목 · 청크를 원문 위에서 고칩니다`,
  html:`<div class="nums"><div><b>${u?.head!=null?'R'+u.head:'없음'}</b><span>머리</span></div><div><b>${tree.length}</b><span>제목</span></div><div><b>${cs.length}</b><span>청크</span></div><div><b>${esc(ign||'없음')}</b><span>무시</span></div></div>
   ${rp.length?`<ul class="read">${rp.map(x=>`<li class="${/^적용/.test(x.res)?'yes':'no'}">${/^적용/.test(x.res)?'✔':'✗'} ${esc(human(x.cmd))} — ${esc(x.res.replace(/ · 기록 [^·]*/,''))}</li>`).join('')}</ul>`:''}
   <p class="small">목차 — 줄을 누르면 원문 그 행, 청크를 누르면 그 범위</p>
   <ul class="toc">${tree.map(h=>{const c=after(h);if(c)used.add(c.n);
    return `<li style="padding-left:${depth(h)*16}px"><a href="#" data-row="${h.row}">${h.row}행 ${esc(h.text||'')}</a> <small>${esc(h.role||'역할 없음')}${h.name&&!String(h.text||'').includes(h.name)?' · '+esc(h.name):''}${h.by==='사람'?' · 사람 고침':''}</small>${c?`<br><a href="#" class="ck" data-chunk="${c.n}" style="margin-left:${depth(h)*16+12}px">✂ 청크 ${kOf(c)} · ${rowsTxt(c)}</a>`:''}</li>`}).join('')}
    ${cs.filter(c=>!used.has(c.n)).map(c=>`<li><a href="#" class="ck" data-chunk="${c.n}">✂ 청크 ${kOf(c)} · ${rowsTxt(c)} — ${esc(c.path||'')}</a></li>`).join('')}</ul>
   ${w.length?`<p class="small warn">${w.map(esc).join('<br>')}</p>`:''}
   <p class="small">행 번호를 누르거나 끌어서 고르면 그 자리에 바로 걸립니다. 말로 고치려면 아래에 적습니다 — 이 시트만 다시 판단합니다.</p>
   <textarea id="hint" class="instr" rows="2" placeholder="예: 개요 본문 1~2는 무시"></textarea>
   <div class="acts">${WB.btn('말로 다시 판단','id="hs"')}${WB.btn('이 시트 확정','data-go="c"','go')}${WB.has(n,'stop')?WB.btn('여기서 그만두기','data-go="q"'):''}</div>`,
  bind(r){r.querySelectorAll('a[data-row]').forEach(a=>a.onclick=e=>{e.preventDefault();WB.goRow(name,+a.dataset.row)});bindChunk(r);WB.bindGoStop(r);
   r.querySelector('#hs').onclick=()=>{const v=r.querySelector('#hint').value.trim();if(v)send(v)}}}};

// 힌트가 다른 시트로 번질지
WB.site['ingest.structure.spread']=n=>{const sp=spreadOf(n);
 return {kicker:'구조',title:`같은 줄이 있는 시트 ${sp.k||''}개도 이 판단으로 다시 볼까요`,
  html:`<p>${sp.names.map(x=>`「${esc(x)}」`).join(' · ')}에 방금 고친 줄과 같은 글이 있습니다. 시트 탭에 「다시 볼까」로 표시했습니다.</p>
   <div class="acts">${WB.btn('같이 다시 보기','data-y="y"','go')}${WB.btn('이 시트만','data-y="n"')}</div>`,
  bind(r){r.querySelectorAll('[data-y]').forEach(b=>b.onclick=()=>WB.pick(b.dataset.y==='y'?'yes':'no'))}}};

// 청크 목록 — 청크마다 뽑힌 개체(누르면 원문 그 청크)
const chunkList=()=>{const Vp=V();if(!Vp)return '';const cs=Vp.chunks.filter(c=>c.role!=='ref'&&c.role!=='skip');
 return `<p class="small">청크마다 뽑힌 개체 — 청크를 누르면 원문 그 범위와 값 칸${Vp.ref_skipped?` · 참고 시트 ${Vp.ref_skipped}장은 추출하지 않음`:''}</p>
  <ul class="toc">${cs.map(c=>`<li><a href="#" class="ck ${P.sel===c.n?'on':''}" data-chunk="${c.n}">${esc(c.sheet)} 청크 ${kOf(c)} · ${rowsTxt(c)}</a> <small>${esc(c.path||'')}</small> — ${c.entities.length?c.entities.map(e=>esc(e.surface)).join(' · '):'<small>없음</small>'}</li>`).join('')}</ul>`};

// 사람 후보 — 이름 없는 대상(추출이 쓴 소속 · 관계 이름이 그래프에 없는 것)
WB.site['ingest.human_gate']=n=>{const m=n.material||{};
 if(m.kind!=='candidates')return WB.genericNeed(n);
 const rows=m.rows||[];
 return {kicker:'추출 · 사람 후보',title:rows.length?`이름 없는 대상 ${rows.length} — 노드로 세울지 고릅니다`:'추출을 마쳤습니다 — 사람이 더할 후보는 없습니다',
  html:`${rows.length?`<table class="lt"><tr><th>#</th><th>이름</th><th>소속 · 관계</th><th>청크</th><th></th></tr>${rows.map(x=>`<tr><td>${x.i}</td><td><b>${esc(x.name)}</b>${x.rec?' ✓':''}</td><td>${x.belongs} · ${x.relations}${x.orphans?` · 고아 ${x.orphans}`:''}</td><td>${x.chunks}</td>
     <td>${WB.btn('노드로','data-add="'+x.i+'"','mini')}${WB.btn('같은 것','data-same="'+x.i+'"','mini')}</td></tr>`).join('')}</table>`:''}
   ${(m.records||[]).length?`<p class="small">사람 기록 — ${m.records.map((r,i)=>`${esc(r)} <a href="#" data-drop="${i+1}">지우기</a>`).join('<br>')}</p>`:''}
   ${chunkList()}
   ${WB.goStop(n)}`,
  bind(r){WB.bindGoStop(r);bindChunk(r);
   r.querySelectorAll('[data-add]').forEach(b=>b.onclick=()=>WB.pick('add',{n:+b.dataset.add}));
   r.querySelectorAll('[data-same]').forEach(b=>b.onclick=()=>WB.pick('same',{n:+b.dataset.same}));
   r.querySelectorAll('[data-drop]').forEach(b=>b.onclick=e=>{e.preventDefault();WB.pick('drop',{n:+b.dataset.drop})})}}};

// 쓰기 전 판정
WB.site['ingest.go.write_result']=n=>{if(!isP())return WB.genericNeed(n);const m=n.material||{}, s=m.sum||{}, Vp=V();
 const look=[];for(const c of Vp?.chunks||[])for(const v of c.verdicts)if(['uncertain','new','orphan','pending'].includes(v.verdict))look.push([c,v]);
 return {kicker:'쓰기 전 확인',title:'판정 — 원문 값 칸마다 판정 색',
  html:`<div class="nums"><div><b>${s.match??0}</b><span>기존 노드와 같음</span></div><div><b>${s.new??0}</b><span>새 노드</span></div><div><b>${s.uncertain??0}</b><span>애매</span></div></div>
   ${look.length?`<p><b>먼저 볼 것</b> — 누르면 원문 칸</p><div class="pills">${look.slice(0,20).map(([c,v])=>`<button type="button" class="pill ${VCLS[v.verdict]}" ${v.cells[0]?`data-at="${esc(c.sheet)}!${esc(v.cells[0])}"`:`data-chunk="${c.n}"`}>${esc(v.surface)} · ${VWORD[v.verdict]}</button>`).join('')}</div>`:'<p class="small">애매 · 새 노드가 없습니다 — 모두 기존 노드에 붙습니다.</p>'}
   ${chunkList()}
   ${WB.goStop(n,'그래프에 쓰기')}`,
  bind(r){WB.bindGoStop(r);bindChunk(r)}}};

// ---------------------------------------------------------------- 물음 없을 때 · 아래 칸
function resultPane(){const Vp=V(), r=Vp.result||{};
 return {kicker:'결과',title:'인입을 마쳤습니다 — 원문 값 칸을 누르면 노드',
  html:`<div class="nums"><div><b>${r['값']??'?'}</b><span>값</span></div><div><b>${r['사전 연결']??0}</b><span>기존에 연결</span></div><div><b>${r['새 노드']??0}</b><span>새 노드</span></div><div><b>${Object.values(Vp.nodes||{}).filter(x=>!x.outside).length}</b><span>이 문서가 닿은 노드</span></div></div>
   ${Object.keys(r['보류']||{}).length?`<p class="small warn">보류 — ${Object.entries(r['보류']).map(([k,v])=>`${esc(k)} ${v}`).join(' · ')}</p>`:''}
   ${chunkList()}${WB.thenActs()}`,bind(rt){bindChunk(rt);WB.bindThen(rt)}}}
WB.idle.prose=()=>{fresh();const S=WB.ST, Vp=V();
 if(Vp&&!S.running&&S.rc===0&&/^ingest-file/.test(WB.lastCmd())&&!/--split-only/.test(WB.lastCmd())&&Object.keys(Vp.result||{}).length)return resultPane();
 return null};
WB.auxOf.prose=()=>{const c=P.sel!=null?byN(P.sel):null;return (c?`<div class="pane">${chunkPane(c)}</div>`:'')+graphHtml()};
WB.auxBind.prose=A=>{bindChunk(A);drawGraph(A)};
})();
