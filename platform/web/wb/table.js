// 엑셀 표 — 판정 기준 §2.1. 헤더 범위 · 열 ↔ 필드(격자 클릭) · 문서 좌표 · 구조 겹침 · 골격 칸 처분 · 쓰기 전 확인 · 칸 ↔ 노드.
// 시스템 판단은 모두 run.py가 한다. 화면은 산출물(/api/ledger · schema · parsed · cells)과 물음 재료를 원문 격자 위에 그리고,
// 사람의 클릭을 원본이 받는 말(지시 글 「헤더는 3~5행」 · 「필드는 D열」, 물음 답 「m 3」 · 「k 1」)로 바꿔 보낸다.
'use strict';
WB.views.table=['ledger','schema','parsed','cells'];
(()=>{
const ROLE={anchor:['공정 좌표','var(--anchor)','공정 골격에 잇는 열'],entity:['개체','var(--entity)','노드가 되는 열'],attribute:['값','var(--attr)','개체에 값으로 붙는 열'],
 content:['글','var(--content)','개체에 글로 붙는 열'],meta:['그래프 밖','var(--meta)','기록만 하고 그래프에는 넣지 않는 열'],unmappable:['안 읽음','#9aa0a6','읽지 않는 열']};
const VCLS={match:'vm',new:'vn',uncertain:'vu',orphan:'vh',pending:'vh',anchor:'va',attached:'vt'};
const VWORD={match:'기존 노드와 같음',new:'새 노드',uncertain:'애매',orphan:'보류',pending:'보류',anchor:'골격 공정',attached:'값으로 붙음'};
const BANDS=['#2f6fe4','#00a862','#e07a1f','#7c4ddb','#0e93b0','#c2389b','#8a8f00','#d94848'];
const STRUCT=['구조 필드','대장에만'];
const P0=()=>({hdr:null,hdrEnd:false,data:null,fields:{},roles:{}});
const T=WB.T={pend:P0(),draft:{auto:'',text:''},hl:null,sel:null,lit:null,key:null};
// 다른 문서 · 다시 시작이면 고른 것을 비운다
const fresh=()=>{const k=(WB.ST?.flow||'')+'|'+(WB.ST?.gen??'');if(T.key!==k){Object.assign(T,{pend:P0(),draft:{auto:'',text:''},hl:null,sel:null,lit:null,key:k})}};
const ok=v=>v&&!v.none&&!v.error;
const L=()=>ok(WB.V.ledger)&&WB.V.ledger.columns?WB.V.ledger:null, S=()=>ok(WB.V.schema)&&WB.V.schema.fields?WB.V.schema:null;
const PA=()=>ok(WB.V.parsed)&&WB.V.parsed.rows?WB.V.parsed:null, C=()=>ok(WB.V.cells)&&WB.V.cells.cells?WB.V.cells:null;
const isT=()=>WB.kind()==='table';
const curCmd=()=>{const s=WB.ST?.steps||[], i=Math.max(0,Math.min(WB.ST?.at??0,s.length-1));return (s[i]?.cmd||[]).join(' ')};
// 등록 화면 — 등록 산출물(열 판정 대장)이 있고 지금 명령이 인입이 아닐 때
const regOn=()=>isT()&&!!L()&&!/^ingest-file/.test(curCmd());
const regEdit=()=>regOn()&&!L().approved&&!WB.ST?.running;
const ingOn=()=>isT()&&/^ingest-file/.test(curCmd())&&(!!PA()||!!C());
const span=v=>Array.isArray(v)?[+v[0],+v[v.length-1]]:v!=null?[+v,+v]:null;
const josa=w=>{const c=w.charCodeAt(w.length-1);if(c>=0xAC00&&c<=0xD7A3)return (c-0xAC00)%28?'은':'는';return /[bcdfgjklmnpqrstvxz]$/i.test(w)?'은':'는'};
const SAYABLE=n=>/^[A-Za-z_가-힣]+$/.test(n||'');      // mock 지시 해석(cli/register/variant.mock_told)이 「<필드>는 <열>열」로 읽는 이름
const fieldInfo=n=>n?S()?.fields?.find(f=>f.name===n):null;
const ledCol=f=>L()?.columns?.find(c=>c.field===f)?.col||null;
const effMap=()=>{const m={};for(const c of L()?.columns||[])if(c.field)m[c.field]=c.col;return {...m,...T.pend.fields}};
const fieldAt=col=>{const m=effMap();return Object.keys(m).find(f=>m[f]===col)||null};
const short=s=>String(s??'').split('::').pop();
const rowsOfNeed=n=>{const m=n?.material||{}, r=new Set();
 for(const l of m.locs||[])r.add(l.row);
 if(n?.site==='register.header_range'){for(const l of m.lines||[]){const x=/^(\d+)행/.exec(l);if(x)r.add(+x[1])}for(const o of n.options||[]){const x=/^r(\d+)$/.exec(o.verb);if(x)r.add(+x[1])}}
 return r};

// ---------------------------------------------------------------- 지시 글 — 격자 클릭이 짓는 말(원본 mock_told · 실호출 LLM이 같은 글을 읽는다)
const instructText=()=>{const p=[], P=T.pend, H=P.hdr;if(H)p.push(H[0]===H[1]?`헤더는 ${H[0]}행`:`헤더는 ${H[0]}~${H[1]}행`);if(P.data!=null)p.push(`데이터는 ${P.data}행부터`);
 for(const [f,c] of Object.entries(P.fields).sort((a,b)=>a[1].localeCompare(b[1])))p.push(`${f}${josa(f)} ${c}열`);
 for(const [c,r] of Object.entries(P.roles).sort())p.push(`${c}열은 ${r}`);
 return p.join('\n')};
// 클릭이 바뀌면 초안 줄만 고쳐 쓴다 — 사람이 고치거나 더 쓴 글은 지우지 않는다(쓴 그대로 보낸다)
const draftSync=()=>{const a=instructText(), D=T.draft, old=D.auto, t=D.text;if(a===old)return;
 if(!t.trim()||t===old)D.text=a;
 else if(t.startsWith(old))D.text=[a,t.slice(old.length).replace(/^\n+/,'')].filter(Boolean).join('\n');
 else{const was=old.split('\n'), add=a.split('\n').filter(l=>l&&!was.includes(l)&&!t.split('\n').includes(l));D.text=t.replace(/\s+$/,'')+(add.length?'\n'+add.join('\n'):'')}
 D.auto=a};
// 행 번호: ① 헤더 첫 행 → ② 헤더 끝 행(같은 행 = 한 행 헤더) → ③ 데이터 첫 행. 원본은 header_row를 [시작, 끝]으로 받는다(parser/preflight.span).
const pickRow=r=>{const P=T.pend, h=P.hdr;
 if(h==null||P.data!=null||r<h[0])T.pend={...P,hdr:[r,r],hdrEnd:false,data:null};
 else if(!P.hdrEnd)T.pend={...P,hdr:[h[0],r],hdrEnd:true};
 else if(r<=h[1])T.pend={...P,hdr:[h[0],r]};
 else T.pend={...P,data:r};
 WB.render()};

// ---------------------------------------------------------------- 원문 위 표시
const bandOf=()=>{const by={};let i=0;for(const r of Object.values(PA()?.rows||{})){const p=r.process||r.group;if(p&&!(p in by))by[p]=BANDS[i++%BANDS.length]}return by};
WB.marks.push(sh=>{if(!isT())return {};fresh();
 const M={rows:{},cells:{},cols:{},legend:'',note:''}, n=WB.openNeed(), add=(o,k,x)=>{o[k]=o[k]||{};for(const [a,b] of Object.entries(x))o[k][a]=a==='cls'&&o[k][a]?o[k][a]+' '+b:b};
 const maxR=Math.min(sh.max_row,WB.MAXR);
 // 지금 물음이 짚는 행 — 골격 칸 처분 · 헤더 범위
 for(const r of rowsOfNeed(n))add(M.rows,r,{cls:'focus',title:'지금 물음이 짚는 행'});
 if(n?.site==='ingest.gate_table'&&n.material?.rows)for(const x of n.material.rows)for(const l of x.locs||[])if(l.sheet===sh.name)add(M.rows,l.row,{tag:x.done?'처분':'남음',title:x.done||''});
 if(regOn()){const Ld=L(), P=T.pend, hs=span(Ld.header_row), ds=+Ld.data_start_row, ph=P.hdr, pd=P.data;
  const h0=ph?ph[0]:hs?.[0], h1=ph?ph[1]:hs?.[1], d0=pd??ds, moved=ph&&(ph[0]!==hs?.[0]||ph[1]!==hs?.[1]);
  for(let r=1;r<=maxR;r++){
   if(h0!=null&&r>=h0&&r<=h1)add(M.rows,r,{cls:'hdr'});else if(h0!=null&&r<h0)add(M.rows,r,{cls:'pre'});
   if(r===h1)add(M.rows,r,{cls:moved?'cutHp':'cutH',title:moved?'헤더 끝(보내지 않은 고름)':'헤더 끝'});
   if(r===d0)add(M.rows,r,{cls:pd!=null&&pd!==ds?'cutDp':'cutD',title:'데이터 첫 행'})}
  for(const c of Ld.columns){const f=fieldAt(c.col), fp=f&&T.pend.fields[f]===c.col, fi=fieldInfo(f), pr=T.pend.roles[c.col];
   const role=pr||(fp?fi?.role:c.role)||null, open=String(c.status).startsWith('open')&&!pr&&!f, hl=T.hl?.cols?.includes(c.col);
   const R=ROLE[role];
   M.cols[c.col]={cls:`${open?'orph':''} ${hl?'hlc':''}`,title:`원본 헤더 「${c.label||''}」 — ${f?'필드 '+f:'필드 없음'}${role?' · '+(R?.[0]||role):''}${open?' · 미정(그래프에 안 들어감)':''}`,
    html:`<span class="lab">${esc(c.label||'(헤더 없음)')}</span><span class="fld ${f?'':'none'} ${fp?'pend':''}">${esc(f||'필드 없음')}</span>${role?`<span class="rt ${pr||fp?'pend':''}" style="background:${R?.[1]||'var(--sub)'}">${esc(R?.[0]||role)}</span>`:`<span class="rt" style="background:${open?'var(--undec)':'var(--sub)'}">${open?'미정':'구조'}</span>`}`};
   if(open||role==='unmappable'||hl)for(let r=Math.max(d0||1,1);r<=maxR;r++){const A=c.col+r;add(M.cells,A,{cls:open?'colOrph':role==='unmappable'?'colOff':'hlc'})}}
  M.legend=`헤더 ${h0===h1?h0:h0+'~'+h1}행 · 데이터 ${d0}행부터 ${Object.entries(ROLE).map(([k,v])=>`<span><i class="dot" style="background:${v[1]}"></i>${esc(v[0])}</span>`).join('')}<span><i class="dot" style="background:var(--undec)"></i>미정 열</span>`;
  if(regEdit()&&!n)M.note='행 번호를 차례로 누르면 <b>헤더 첫 행 → 헤더 끝 행 → 데이터 첫 행</b>(같은 행을 두 번 누르면 한 행 헤더). 열 머리를 누르면 그 열에 연결할 <b>스키마 필드</b>를 고릅니다.';
 }
 if(n?.site==='register.orphans'){for(const l of n.block||[]){const x=/^\s+([A-Z]{1,3}) '.+?'\s+예:/.exec(l);if(x)M.cols[x[1]]={...(M.cols[x[1]]||{}),cls:((M.cols[x[1]]||{}).cls||'')+' orph hlc'}}}
 if(n?.site==='register.header_range')M.note='후보 행을 빨간 줄로 짚었습니다. 행 번호를 눌러 답할 수 있습니다.';
 if(ingOn()){const Pd=PA(), Cl=C(), hdr=(Pd?.header||Cl?.header||{})[sh.name]?.row, bands=bandOf();
  if(hdr)for(let r=1;r<=hdr;r++)add(M.rows,r,{cls:r===hdr?'hdr cutH':'pre'});
  for(const [k,v] of Object.entries(Pd?.rows||{})){const [s,r]=k.split('!');if(s!==sh.name)continue;const p=v.process||v.group;if(p&&bands[p])add(M.rows,+r,{band:bands[p],title:`${v.group&&v.group!==p?v.group+' › ':''}${p}${v.no?' · '+v.no:''}`})}
  let nd=0;for(const d of Pd?.ditto||[]){const [s,A]=d.cell.split('!');if(s!==sh.name)continue;nd++;add(M.cells,A,{html:`<span class="ditto" title="위 값을 이어 받음(${esc(d.raw)})">→ ${esc(d.value)}</span>`})}
  const cnt={};if(Cl)for(const x of Object.values(Cl.cells))if(x.node_id&&x.role==='entity')cnt[x.node_id]=(cnt[x.node_id]||0)+1;
  if(Cl)for(const [k,v] of Object.entries(Cl.cells)){const [s,A]=k.split('!');if(s!==sh.name)continue;
   add(M.cells,A,{cls:`${VCLS[v.verdict]||''} ${T.sel===k?'sel':''} ${T.lit&&v.node_id===T.lit?'lit':''}`,title:`${v.label||v.field} — ${VWORD[v.verdict]||v.verdict}${v.canonical?' · '+String(v.canonical).split('::').join(' › '):''}`,
    badge:v.role==='entity'&&cnt[v.node_id]>1?'×'+cnt[v.node_id]:''})}
  const vc={};if(Cl)for(const x of Object.values(Cl.cells))vc[x.verdict]=(vc[x.verdict]||0)+1;
  M.legend=`${Object.entries(bands).map(([p,c])=>`<span><i class="dot" style="background:${c}"></i>${esc(p)}</span>`).join('')}${nd?`<span><b style="color:var(--anchor)">→</b> 「〃」 풀이 ${nd}칸</span>`:''}`+
   (Cl?` · ${Cl.written?'판정':'쓰기 전 판정'} ${['match','new','uncertain','orphan','pending','anchor','attached'].filter(v=>vc[v]).map(v=>`<span><i class="sw ${VCLS[v]}"></i>${esc(VWORD[v])} ${vc[v]}</span>`).join('')}`:'');
  if(Cl&&!n)M.note='칸을 누르면 그 값이 붙은 노드와 근거가 오른쪽에 나옵니다.';
 }
 return M});

// ---------------------------------------------------------------- 원문 클릭
WB.click.table={
 rowOn:()=>regEdit()||WB.openNeed()?.site==='register.header_range',
 row(r){const n=WB.openNeed();if(n?.site==='register.header_range'){if(WB.has(n,'r'+r))WB.pick('r'+r);else{WB.UI.err=`${r}행은 시스템이 낸 후보가 아닙니다(${(n.options||[]).map(o=>o.label).join(' · ')})`;WB.render()}return}
  if(regEdit())pickRow(r)},
 colOn:()=>regEdit()&&!WB.openNeed(),
 col(c,el){T.hl={col:c,field:fieldAt(c),cols:[c]};WB.render();openMenu(c,document.querySelector(`#left th[data-col="${c}"]`)||el)},
 cellOn:()=>!!C()&&ingOn(),
 cell(A){const sh=WB.sheetNow(), k=sh?.name+'!'+A, v=C()?.cells?.[k];if(!v)return;T.sel=k;T.lit=v.node_id||null;WB.render()},
};

// ---------------------------------------------------------------- 열 머리 메뉴 — 이 열에 연결할 스키마 필드 · 필드 없이 역할만
function openMenu(col,el){const m=$('menu'), Ld=L(), Sc=S();if(!Ld||!m||!el)return;
 const x=Ld.columns.find(c=>c.col===col), rc=el.getBoundingClientRect(), cur=fieldAt(col), M=effMap(), ci=fieldInfo(cur);
 const fs=(Sc?.fields||[]).filter(f=>!f.auto), own=fs.filter(f=>!STRUCT.includes(f.src)), str=fs.filter(f=>STRUCT.includes(f.src));
 const item=f=>{const at=M[f.name], why=!SAYABLE(f.name)?'이름에 빈칸 · 기호가 있어 지금 해석(mock)이 「필드는 열」 글로 읽지 못합니다 — 실호출 LLM이면 읽습니다':'';
  return `<button type="button" data-f="${esc(f.name)}" ${why||f.name===cur?'disabled':''} title="${esc(why||(f.name===cur?'지금 이 열의 필드':`${f.name}${josa(f.name)} ${col}열`))}"><i class="dot" style="background:${ROLE[f.role]?.[1]||'var(--sub)'}"></i><span><b>${esc(f.name)}</b> <small>${esc(ROLE[f.role]?.[0]||'구조')}${f.category?' · '+esc(f.category):''} · ${at?(at===col?'이 열':'지금 '+at+'열'):'빈 필드'}</small></span></button>`};
 m.innerHTML=`<div class="sec"><b>${esc(col)}열 「${esc(x?.label||'')}」</b> — 지금 필드 ${esc(cur||'없음')}${ci?.category?' · '+esc(ci.category):''}${String(x?.status).startsWith('open')?' · 미정':''}</div>`+
  `<div class="sec">형식 ${esc(Sc?.doc_type||'')}의 필드 — 고르면 이 열에 연결(자리를 비우는 필드와는 맞바꿈)</div>`+own.map(item).join('')+
  (str.length?`<div class="sec">구조 필드(시스템이 씀)</div>`+str.map(item).join(''):'')+
  `<div class="sec">필드 없이 역할만</div>`+Object.entries(ROLE).map(([k,v])=>`<button type="button" data-r="${k}" ${k==='unmappable'?'disabled title="지금 해석(mock)의 역할 목록에 「안 읽음」이 없어 글로 보내지 못합니다 — 남는 열 물음에서 정합니다"':''}><i class="dot" style="background:${v[1]}"></i><span>${esc(v[0])} <small>${esc(v[2])}</small></span></button>`).join('')+
  (T.pend.roles[col]||Object.values(T.pend.fields).includes(col)?`<button type="button" data-clear="1">이 열에서 고른 것 지우기</button>`:'');
 m.style.left=Math.max(4,Math.min(rc.left,innerWidth-320))+'px';m.style.top=Math.max(4,Math.min(rc.bottom+4,innerHeight-300))+'px';m.hidden=false;
 const P=()=>T.pend;
 m.querySelectorAll('button[data-f]').forEach(b=>b.onclick=e=>{e.stopPropagation();const f=b.dataset.f, prev=M[f], fields={...P().fields,[f]:col};
  if(cur&&cur!==f&&prev&&prev!==col&&SAYABLE(cur))fields[cur]=prev;
  for(const [k,v] of Object.entries(fields))if(ledCol(k)===v)delete fields[k];
  T.pend={...P(),fields};T.hl={col,field:f,cols:[col]};m.hidden=true;WB.render()});
 m.querySelectorAll('button[data-r]').forEach(b=>b.onclick=e=>{e.stopPropagation();const r=b.dataset.r, roles={...P().roles};if(r&&r!==x?.role)roles[col]=r;else delete roles[col];T.pend={...P(),roles};m.hidden=true;WB.render()});
 m.querySelectorAll('button[data-clear]').forEach(b=>b.onclick=e=>{e.stopPropagation();const roles={...P().roles},fields={...P().fields};delete roles[col];for(const [k,v] of Object.entries(fields))if(v===col)delete fields[k];T.pend={...P(),roles,fields};m.hidden=true;WB.render()});
}

// ---------------------------------------------------------------- 보낸 지시 — 문장마다 시스템이 받았는지(원본 화면 줄 「사람 지시를 이렇게 읽었다」)
const pieces=t=>String(t||'').split(/[·;\n]|\.\s|교정:|→/).map(x=>x.trim()).filter(Boolean);
const fold=t=>String(t||'').replace(/\s+/g,'');
const lastInstruct=()=>{const st=[...(WB.ST?.steps||[])].reverse().find(s=>(s.cmd||[]).includes('--instruct'));return st?st.cmd[st.cmd.indexOf('--instruct')+1]:null};
const readAll=()=>{const sc=WB.ST?.screen||[];let i=-1;for(let j=sc.length-1;j>=0;j--)if(/^\$ python run\.py register review/.test(sc[j])){i=j;break}
 return i<0?[]:sc.slice(i).map(l=>/사람 지시를 이렇게 읽었다: (\S+) (.+?) — 근거 '(.*?)' · (.*)$/.exec(l)).filter(Boolean).map(m=>({key:m[1],val:m[2],quote:m[3],rest:m[4]}))};
const readPlain=x=>{const good=/사실 ✔/.test(x.rest), v=x.val.replace(/^'|'$/g,'');
 const what=x.key==='header_row'?`헤더 ${v.replace(/^\[\s*(\d+)\s*,\s*(\d+)\s*\]$/,'$1~$2')}행`:x.key==='data_start_row'?`데이터 첫 행 ${v}`:x.key.startsWith('role.')?`${x.key.slice(5)}열 → ${ROLE[v]?.[0]||v}`:x.key.startsWith('columns.')?`필드 ${x.key.slice(8)} → ${v}열`:x.key;
 if(!good){const why=(/사실 ✗ ([^·→]+)/.exec(x.rest)||/— (.+?) → 적용 0/.exec(x.rest)||[])[1]||x.rest;return `<li class="no">✗ ${esc(what)} — 받지 않았습니다: ${esc(why.trim())}</li>`}
 return `<li class="yes">✔ ${esc(what)}</li>`};
const sentenceReport=text=>{const all=readAll(), used=new Set();
 return pieces(text).map(q=>{const R=all.filter((x,i)=>x.quote&&fold(q).includes(fold(x.quote))&&used.add(i));
  if(!R.length)return `<li class="no">✗ 「${esc(q)}」 — 이 문장에서 시스템이 읽은 것이 없습니다</li>`;
  const y=R.some(x=>/사실 ✔/.test(x.rest));return `<li class="${y?'yes':'no'}">${y?'✔':'✗'} 「${esc(q)}」<ul>${R.map(readPlain).join('')}</ul></li>`}).join('')};

// ---------------------------------------------------------------- 등록 화면(물음 없을 때) — 격자 조작이 지은 지시 · 시스템이 받은 상태 · 확정
function regPane(){const Ld=L(), Sc=S(), name=(WB.GRID?.path||WB.ST?.doc||'').split('/').pop(), ap=Ld.approved;
 const open=Ld.columns.filter(c=>String(c.status).startsWith('open')&&!c.field), linked=Ld.columns.filter(c=>c.field);
 const empty=Sc?Sc.fields.filter(f=>!f.auto&&!(f.cols||[]).length&&!STRUCT.includes(f.src)):[];
 draftSync();const hs=span(Ld.header_row), txt=T.draft.text.trim(), sent=lastInstruct(), pass=!(Ld.fail||[]).length;
 const fails=(Ld.fail||[]).map(g=>g.code).join(' · ');
 return {kicker:`등록 · ${name} → 형식 「${Ld.doc_type}」 · 초안 ${Ld.revision}판${ap?' · 확정됨':''}`,
  title:ap?`「${Ld.doc_type}」 등록을 확정했습니다`:`${name}을 형식 「${Ld.doc_type}」로 읽는 규칙을 정합니다`,
  html:`<ul class="facts">
    <li>헤더는 <b>${hs?(hs[0]===hs[1]?hs[0]:hs[0]+'~'+hs[1]):'?'}행</b>, 데이터는 <b>${Ld.data_start_row??'?'}행부터</b> 읽습니다(격자의 파랑 · 초록 선).</li>
    <li>열 ${Ld.columns.length}개 중 ${linked.length}개가 스키마 필드에 연결됐습니다.${open.length?` 필드 없는 열 <b>${open.map(c=>c.col+' '+esc(c.label||'')).join(', ')}</b>은 빨간 테두리이고 그래프에 들어가지 않습니다.`:''}${empty.length?` 열이 없는 필드: ${esc(empty.map(f=>f.name).join(', '))}.`:''}</li>
    <li>${pass?`기계 관문 ${(Ld.gate||[]).length}개를 모두 넘었습니다.`:`기계 관문 ${Ld.fail.length}개(${esc(fails)})를 넘지 못해 아직 확정할 수 없습니다.`}</li></ul>
   ${ap?`<p>승인 ${esc(ap.by||'')} — 이제 같은 문서를 인입합니다.</p>`:`
   <p class="small">보낼 지시 — 격자를 누르면 여기 글이 쓰입니다. 고치거나 더 써도 되고, 쓴 그대로 시스템에 갑니다.</p>
   <textarea class="instr" id="instr" rows="${Math.max(3,T.draft.text.split('\n').length+1)}" placeholder="예: 헤더는 3~5행&#10;판정기준은 D열">${esc(T.draft.text)}</textarea>
   <div class="acts"><button class="${txt?'go':''}" id="send" type="button" ${txt?'':'disabled'}>이 지시로 다시 읽기</button><button id="clr" type="button" ${txt?'':'disabled'}>고른 것 지우기</button></div>`}
   ${sent?`<h4 class="lh">방금 보낸 지시 — 문장마다 시스템이 받았는지</h4><ul class="read">${sentenceReport(sent)}</ul>`:''}
   <div class="acts">${ap?WB.thenActs(['ingest']):`<button type="button" class="${pass&&!txt?'go':''}" id="conf" ${pass?'':'disabled'} title="${pass?(txt?'보내지 않은 고름은 확정에 들어가지 않습니다':''):'관문을 넘어야 확정할 수 있습니다'}">등록 확정</button>`}</div>
   ${txt&&!ap?'<p class="small">보내지 않은 고름은 확정에 들어가지 않습니다.</p>':''}`,
  bind(root){const ti=root.querySelector('#instr');
   if(ti){ti.oninput=()=>{T.draft.text=ti.value;const on=!!ti.value.trim(), s=root.querySelector('#send');s.disabled=!on;s.className=on?'go':'';root.querySelector('#clr').disabled=!on}}
   const on=(id,f)=>{const e=root.querySelector('#'+id);if(e)e.onclick=f};
   on('send',async()=>{const t=T.draft.text.trim();if(!t)return;const r=await WB.more('instruct',t);if(r.ok){T.pend=P0();T.draft={auto:'',text:''};T.hl=null}});
   on('clr',()=>{T.pend=P0();T.draft={auto:'',text:''};T.hl=null;WB.render()});
   on('conf',()=>WB.more('confirm',''));
   WB.bindThen(root)}}}
// 아래 칸: 정보층 스키마 — 필드 ↔ 열, 줄을 누르면 격자의 그 열
function schemaPane(){const Sc=S();if(!Sc)return '';const M=effMap(), pf=new Set(Object.keys(T.pend.fields));
 const rows=Sc.fields.filter(f=>!f.auto).map(f=>{const cur=M[f.name]||null, pend=pf.has(f.name), hl=T.hl&&(T.hl.field===f.name||cur&&T.hl.cols?.includes(cur));
  const emp=!cur&&!STRUCT.includes(f.src);
  return `<tr class="${hl?'hl':''} ${emp?'empty':''}" data-field="${esc(f.name)}" tabindex="0" role="button"><td><b>${esc(f.name)}</b>${f.optional?' <small>선택</small>':''}</td>
   <td>${f.role?`<i class="dot" style="background:${ROLE[f.role]?.[1]}"></i> ${esc(ROLE[f.role]?.[0]||f.role)}`:'구조'}</td><td>${esc(f.category||'')}${f.attach_to?`<div class="small">→ ${esc(f.attach_to)}에 붙음</div>`:''}</td>
   <td>${cur?`<span class="col ${pend?'pend':''}">${esc(cur)}</span>`:'<span class="small">빈 필드</span>'}</td></tr>`}).join('');
 return `<div class="sch"><h4 class="lh">스키마 — 층 ${esc(Sc.layer)} · 형식 ${esc(Sc.doc_type)} · 줄을 누르면 격자의 그 열</h4>
  <div class="cats">${(Sc.categories||[]).map(c=>`<span class="pill" title="${esc(c.def)}">${esc(c.name)}</span>`).join('')}</div>
  <table class="lt sf"><thead><tr><th>필드</th><th>역할</th><th>카테고리</th><th>열</th></tr></thead><tbody>${rows}</tbody></table>
  <p class="small">관계: ${(Sc.edges||[]).map(e=>esc(`${e.from} —${e.rel}→ ${e.to}`)).join(' · ')||'—'}</p></div>`}
const bindSchema=root=>root.querySelectorAll('tr[data-field]').forEach(tr=>tr.onclick=()=>{const f=tr.dataset.field, c=effMap()[f];T.hl={field:f,cols:c?[c]:[]};WB.render();
 const th=document.querySelector(`#left th[data-col="${c}"]`);th?.scrollIntoView?.({block:'nearest',inline:'center'})});

// ---------------------------------------------------------------- 골격 나무(처분 후보 · 문서 좌표)
function tree(items,cell){const root={kids:new Map()};
 for(const it of items){let cur=root;const parts=it.path.split(' › ');
  parts.forEach((nm,i)=>{if(!cur.kids.has(nm))cur.kids.set(nm,{name:nm,kids:new Map(),path:parts.slice(0,i+1).join(' › ')});cur=cur.kids.get(nm)});cur.it=it}
 const li=node=>`<li>${cell(node)}${node.kids.size?`<ul>${[...node.kids.values()].map(li).join('')}</ul>`:''}</li>`;
 return `<ul class="tree">${[...root.kids.values()].map(li).join('')}</ul>`}

// ---------------------------------------------------------------- 판단 자리
const where=m=>(m.locs||[]).map(l=>`${l.row}행`).join(' · ');
const bindP=r=>r.querySelectorAll('[data-p]').forEach(x=>x.onclick=()=>WB.pick(x.dataset.p));
WB.site['ingest.gate_table']=n=>{const m=n.material||{};
 if(!m.row)return {kicker:'인입 · 골격 칸 처분 — 정리',title:'처분한 내용을 확인합니다',
  html:`<ul class="queue">${(m.rows||[]).map(r=>`<li class="${r.done?'ok':''}" data-row="${(r.locs||[])[0]?.row||''}" data-sheet="${esc((r.locs||[])[0]?.sheet||'')}"><span>${esc(where(r))} · ${esc(r.surface)}</span><span>${esc(r.done||'남음')}</span></li>`).join('')}</ul>
   ${WB.goStop(n,'이대로 계속')}`,
  bind(root){WB.bindGoStop(root);root.querySelectorAll('li[data-row]').forEach(li=>li.onclick=()=>WB.goRow(li.dataset.sheet,+li.dataset.row))}};
 const r=m.row, LL=r.llm, target=((m.acts?.a?.line||'').split('→')[1]||'').trim(), kNew=((m.acts?.k?.line||'').split('→')[1]||'').split('·')[0].trim();
 const what=r.kind==='상위 칸 어긋남'?`원문 ${where(m)}의 공정 「${r.surface}」은 문서에서 「${r.doc_up}」 밑에 있는데, 골격에서는 「${r.real_up}」 밑에 있습니다.`:`원문 ${where(m)}의 「${r.surface}」 — ${r.kind}.`;
 const groups={};for(const p of m.picks||[])(groups[p.group]=groups[p.group]||[]).push(p);
 const conf=LL?Math.round(100*Number(LL.confidence||0)):null;
 return {kicker:`인입 · 골격 칸 처분 ${r.i}/${r.total}`,title:`「${r.surface}」을 골격 어디에 붙일까요?`,
  html:`<p>${esc(what)} 원문 행을 빨간 줄로 짚었습니다.</p>
   <h4 class="lh">처분 후보</h4><ul class="opts">
    ${WB.has(n,'a')?`<li><b>그대로 연결</b> → ${esc(target||'골격 자리')} <span class="small">골격에 이미 있는 자리라 새 노드를 만들지 않습니다</span></li>`:''}
    ${WB.has(n,'k')?`<li><b>새로 만들기</b> → ${esc(kNew||'문서 상위 밑에 새 공정')} <span class="small">잠정 공정으로 섭니다</span></li>`:''}
    ${WB.has(n,'m')?`<li><b>같은 것으로</b> → 아래 골격 나무에서 노드를 누릅니다 <span class="small">후보 ${(m.picks||[]).length}개: ${Object.entries(groups).map(([g,v])=>`${esc(g)} ${v.length}`).join(' · ')}</span></li>`:''}</ul>
   <p class="small">시스템 판단(LLM): ${LL?`<b>${esc(LL.verdict||'—')}</b> · 확신 ${conf}%${LL.under?` · 밑에 둘 곳 ${esc(LL.under)}`:''}${LL.why?' — '+esc(LL.why):''}`:'없음'}</p>
   <div class="acts">${WB.has(n,'a')?WB.btn('그대로 연결','data-p="a"','go'):''}${WB.has(n,'k')?WB.btn('새로 만들기','data-p="k"'):''}${WB.has(n,'d')?WB.btn('버리기','id="gd"'):''}${WB.has(n,'skip')?WB.btn('건너뛰기','data-p="skip"'):''}${WB.has(n,'again')?WB.btn('다시 판단','data-p="again"'):''}</div>
   <div class="row" id="dbox" hidden><input id="dwhy" placeholder="버리는 까닭"><button id="dok" type="button">버리기</button></div>
   <p class="small">클릭으로 안 되면 말로 — 시스템이 그 자리의 해석으로 읽습니다.</p>
   <div class="row"><input id="say" placeholder="예: 극성 붙은 이름은 극성 빼고 같은 공정"><button type="button" id="sayb">보내기</button></div>`,
  bind(root){bindP(root);
   const gd=root.querySelector('#gd');if(gd)gd.onclick=()=>{root.querySelector('#dbox').hidden=false;root.querySelector('#dwhy').focus()};
   const dk=root.querySelector('#dok');if(dk)dk.onclick=()=>{const w=root.querySelector('#dwhy').value.trim();if(!w){WB.UI.err='버리는 까닭을 적어야 합니다';WB.render();return}WB.pick('d',{reason:w})};
   root.querySelector('#sayb').onclick=()=>{const v=root.querySelector('#say').value.trim();if(v)WB.say(v)}},
  aux:`<div class="pane"><h4 class="lh">골격 나무 — 노드를 누르면 「같은 것으로」, 「+ 아래에 새로」는 그 밑에 새 공정</h4>`+tree(m.picks||[],node=>{const p=node.it, sug=node.path===target, can=p&&WB.has(n,'m');
   return `<span class="n ${can?'click':''} ${sug?'sug':''}" ${can?`data-m="${p.n}" tabindex="0" role="button"`:''}>${esc(node.name)}${p?` <small>${esc(p.group)}</small>`:''}${sug?' <small>· 그대로 연결 자리</small>':''}</span>`+
    (p&&WB.has(n,'k_under')?`<button class="add" type="button" data-k="${p.n}">+ 아래에 새로</button>`:'')})+`</div>`,
  bindAux(A){A.querySelectorAll('[data-m]').forEach(e=>{const f=()=>WB.pick('m',{n:+e.dataset.m});e.onclick=f;e.onkeydown=ev=>{if(ev.key==='Enter')f()}});
   A.querySelectorAll('[data-k]').forEach(e=>e.onclick=()=>WB.pick('k_under',{n:+e.dataset.k}))}}};

WB.site['ingest.doc_coord']=n=>{const m=n.material||{}, nodes=m.nodes||[];
 const by=new Map(nodes.map(x=>[x.name,x])), path=x=>{const p=[];for(let c=x,i=0;c&&i<12;c=by.get(c.parent),i++)p.unshift(short(c.name));return p.join(' › ')};
 return {kicker:'인입 · 문서 좌표',title:'이 문서는 어느 공정의 문서입니까?',
  html:`<p>${m.suggest?`${/파일/.test(m.part||'')?esc(m.part):'파일 이름 조각 「'+esc(m.part||'')+'」'}에서 <b>${esc(short(m.suggest))}</b>을 제안합니다 — 골격 나무에 굵게 표시했습니다.`:'파일 이름에서 찾은 제안이 없습니다.'}</p>
   <p class="small">골격 나무에서 노드를 누르면 그 노드가 이 문서의 좌표가 됩니다. 문서 좌표는 문서 안 공정 표기를 맞출 때 먼저 봅니다.</p>
   <div class="acts">${m.suggest?WB.btn(`${short(m.suggest)}으로 정하기`,'data-p="enter"','go')+(WB.has(n,'none')?WB.btn('좌표 없이','data-p="none"'):''):WB.btn('좌표 없이','data-p="enter"')}</div>`,
  bind:bindP,
  aux:`<div class="pane"><h4 class="lh">골격 나무 — 노드 ${nodes.length}개, 누르면 그 노드</h4>`+tree(nodes.map(x=>({...x,path:path(x)})),node=>{const x=node.it, sug=x&&x.name===m.suggest;
   return `<span class="n ${x?'click':''} ${sug?'sug':''}" ${x?`data-node="${esc(x.name)}" tabindex="0" role="button"`:''}>${esc(node.name)}${sug?' <small>· 제안</small>':''}</span>`})+`</div>`,
  bindAux(A){A.querySelectorAll('[data-node]').forEach(e=>{const f=()=>WB.pick('node',{text:e.dataset.node});e.onclick=f;e.onkeydown=ev=>{if(ev.key==='Enter')f()}})}}};

// 쓰기 전 확인 — 판정 색 · 먼저 볼 것(애매 · 보류, 그다음 판정 뒤 자리가 바뀐 값)
const firstLook=m=>{const Cl=C(), out=[];if(!Cl)return out;
 for(const [k,v] of Object.entries(Cl.cells))if(['uncertain','orphan','pending'].includes(v.verdict))out.push({k,t:`${k.split('!')[1]} · ${v.surface||''}`,w:VWORD[v.verdict]+(v.hold?' — '+v.hold:'')});
 const seen=new Set(out.map(x=>x.k));
 for(const l of m.lines||[]){const x=/^\s+(.+?): (.+?) → (.+?)\((.*?)\)\s*$/.exec(l);if(!x)continue;
  const hit=Object.entries(Cl.cells).find(([k,v])=>!seen.has(k)&&String(v.surface).trim()===x[1].trim());
  if(hit){seen.add(hit[0]);out.push({k:hit[0],t:`${hit[0].split('!')[1]} · ${x[1]}`,w:`붙는 자리가 바뀜 ${short(x[2])} → ${x[3].split('::').join(' › ')}`})}}
 return out};
WB.site['ingest.go.write_result']=n=>{const m=n.material||{}, s=m.sum||{}, F=firstLook(m), unc=(s.uncertain||0)+(s['문']||0);
 return {kicker:'인입 · 그래프에 쓰기 전',title:'이대로 그래프에 쓸까요?',
  html:`<div class="nums"><div><b>${s.match??0}</b><span>기존 노드와 같음</span></div><div><b>${s.new??0}</b><span>새 노드</span></div><div><b>${s.uncertain??0}</b><span>애매</span></div>${s['문']?`<div><b>${s['문']}</b><span>문에 걸림</span></div>`:''}</div>
   <p>원문 칸마다 판정 색을 칠했습니다. 칸을 누르면 그 값이 어디에 붙을지 아래에 보입니다.</p>
   <h4 class="lh">먼저 볼 것${unc?'':' — 애매 · 보류는 없고, 판정 뒤 붙는 자리가 바뀐 값'}</h4>
   ${F.length?`<ul class="queue">${F.slice(0,12).map(x=>`<li data-k="${esc(x.k)}" class="${T.sel===x.k?'cur':''}" tabindex="0" role="button"><span>${esc(x.t)}</span><span class="small">${esc(x.w)}</span></li>`).join('')}</ul>${F.length>12?`<p class="small">그 밖 ${F.length-12}칸</p>`:''}`:'<p class="small">따로 볼 칸이 없습니다.</p>'}
   ${WB.goStop(n,'그래프에 쓰기')}<p class="small">그만두면 아무것도 쓰지 않습니다(판정은 저장돼 다시 넣을 때 LLM을 부르지 않습니다).</p>`,
  bind(root){WB.bindGoStop(root);root.querySelectorAll('li[data-k]').forEach(li=>li.onclick=()=>{const k=li.dataset.k, v=C()?.cells?.[k];T.sel=k;T.lit=v?.node_id||null;const [sh,A]=k.split('!');WB.goCell(sh,A)})}}};

// 등록 중 물음(원본이 코드로 못 가를 때만 묻는다)
WB.site['register.header_range']=n=>{const m=n.material, rows=(m?.lines||[]).map(x=>/^(\d+)행\s+(.*)$/.exec(x)).filter(Boolean);
 const same=(WB.ST?.needs||[]).filter(x=>x.step===n.step&&x.site===n.site&&!!x.material===!!m).length;
 const btns=(n.options||[]).filter(o=>/^r\d+$/.test(o.verb)).map((o,i)=>WB.btn(m?`${o.verb.slice(1)}행까지 헤더`:`${o.verb.slice(1)}행부터 데이터`,`data-p="${o.verb}"`,i===0?'go':'')).join('');
 return {kicker:`등록 · ${n.stage?.doc_type||''} · 헤더 범위`,title:m?'열 이름(헤더)은 몇 행까지입니까?':'데이터는 몇 행부터입니까?',
  html:(m?`<p>초안 읽기 규칙이 헤더 행을 잘못 짚어 열 이름이 서지 않았습니다. 시스템이 후보를 가르지 못해 묻습니다.</p><ul class="queue">${rows.map(r=>`<li data-row="${r[1]}" tabindex="0" role="button"><span><b>${r[1]}행</b></span><span class="small">${esc(r[2])}</span></li>`).join('')}</ul><p class="small">윗줄이 묶음 이름이면 아래 줄까지가 헤더입니다.</p>`:`<p>헤더 끝을 정했으니, 값이 든 첫 행을 고릅니다.</p>`)+
   `<div class="acts">${btns}</div><p class="small">격자의 행 번호를 눌러도 같습니다.</p>`+
   (same>=3?`<p class="err">같은 물음이 ${same}번째입니다. 원본은 고른 답이 관문을 못 넘으면 같은 물음을 되풀이합니다(원본 결함). 그만두고 등록 화면에서 행 번호를 눌러 「헤더는 a~b행」 지시로 고칠 수 있습니다.</p>${WB.has(n,'stop')||true?WB.btn('그만두고 지시로 고치기','id="hq"'):''}`:''),
  bind(root){bindP(root);
   root.querySelectorAll('li[data-row]').forEach(li=>li.onclick=()=>{const v='r'+li.dataset.row;if(WB.has(n,v))WB.pick(v)});
   const q=root.querySelector('#hq');if(q)q.onclick=()=>WB.say('q')}}};
WB.site['register.orphans']=n=>{const B=n.block||[], cols=[];
 for(const x of B){const r=/^\s+([A-Z]{1,3}) '(.+?)'\s+예: (.*)$/.exec(x);if(r)cols.push(r.slice(1))}
 const one=!WB.has(n,'each');
 return {kicker:`등록 · ${n.stage?.doc_type||''} · 남는 열`,title:one?'이 열을 읽지 않음으로 둘까요?':`스키마에 없는 열 ${cols.length||''}개를 읽지 않음으로 둘까요?`,
  html:`${cols.length?`<ul class="queue">${cols.map(c=>`<li data-col="${c[0]}" tabindex="0" role="button"><span><b>${c[0]}</b> 「${esc(c[1])}」</span><span class="small">예: ${esc(c[2])}</span></li>`).join('')}</ul>`:''}
   <p>안 읽음으로 두면 이 열은 그래프에 들어가지 않습니다. 넣으려면 아니오를 고른 뒤 등록 화면에서 그 열 머리를 눌러 필드를 고릅니다.</p>
   <div class="acts">${WB.btn(one?'안 읽음':'모두 안 읽음','data-p="yes"','go')}${WB.has(n,'each')?WB.btn('하나씩','data-p="each"'):''}${WB.has(n,'no')?WB.btn('아니오','data-p="no"'):''}</div>`,
  bind(root){bindP(root);
   root.querySelectorAll('li[data-col]').forEach(li=>li.onclick=()=>{const th=document.querySelector(`#left th[data-col="${li.dataset.col}"]`);th?.scrollIntoView({block:'nearest',inline:'center'})})}}};
WB.site['register.variant']=n=>{const m=n.material||{}, base=/(?:양식|가까운) '([^']+)'/.exec(m.title||n.prompt||''), diff=m.lines||[], b=base?base[1]:'?';
 if(WB.has(n,'yes'))return {kicker:`등록 · ${n.stage?.doc_type||''} · 같은 양식`,title:`이미 있는 양식 「${b}」와 같습니다 — 그 양식을 새 판으로 고칠까요?`,
  html:`<p>열 이름이 「${esc(b)}」와 모두 같습니다. 스키마는 그대로 두고 읽기 규칙만 이 표본으로 다시 만듭니다. 아니오면 지금 판을 그대로 둡니다.</p><div class="acts">${WB.btn('새 판으로','data-p="yes"','go')}${WB.btn('아니오','data-p="no"')}</div>`,bind:bindP};
 const name=(WB.opt(n,'enter')?.label||'').replace(/^이름\s*/,'');
 return {kicker:`등록 · ${n.stage?.doc_type||''} · 새 양식`,title:`같은 종류의 다른 양식입니다 — 「${name}」으로 만들까요?`,
  html:`<p>가장 가까운 양식 「${esc(b)}」와 다른 열: ${diff.map(x=>`<b>${esc(x)}</b>`).join(' · ')||'—'}. 스키마는 그대로 두고 이 양식을 읽는 규칙만 새로 만듭니다.</p>
   <div class="acts">${WB.has(n,'enter')?WB.btn(`「${name}」으로 만들기`,'data-p="enter"','go'):''}${WB.has(n,'no')?WB.btn('아니오','data-p="no"'):''}</div>
   ${WB.has(n,'name')?`<div class="row"><input id="vname" placeholder="다른 이름"><button type="button" id="vgo">이 이름으로</button></div>`:''}`,
  bind(r){bindP(r);const g=r.querySelector('#vgo');if(g)g.onclick=()=>{const v=r.querySelector('#vname').value.trim();if(v)WB.pick('name',{text:v})}}}};
WB.site['register.coord_llm']=n=>{const m=n.material||{}, c=/좌표 미스 ([\d,]+)행 · 표기 ([\d,]+)종/.exec(m.title||''), cap=/최대 ([\d,]+)회/.exec(m.title||n.prompt||'');
 return {kicker:'등록 · 검수 · 공정 좌표',title:'공정 골격에 없는 표기를 LLM으로 찾아볼까요?',
  html:`<p>공정 좌표가 안 붙은 행 ${c?c[1]:'?'}개, 표기 ${c?c[2]:'?'}가지: ${(m.lines||[]).map(x=>`<b>${esc(x)}</b>`).join(' · ')}.</p><p>켜면 LLM을 많아야 ${cap?cap[1]:'?'}번 부릅니다. 끄면 이 행들은 좌표 없이 둡니다.</p>
   <div class="acts">${WB.btn('LLM으로 찾기','data-p="yes"','go')}${WB.btn('끄기','data-p="no"')}</div>`,bind:bindP}};

// ---------------------------------------------------------------- 결과 — 칸 ↔ 노드
const nodeName=id=>{const Cl=C(), x=Cl?.nodes?.[id]||Object.values(Cl?.cells||{}).find(v=>v.node_id===id);return x?short(x.canonical||id):short(id)};
function cellPane(){const Cl=C(), v=Cl?.cells?.[T.sel];if(!v)return '';
 const [sh,A]=T.sel.split('!'), val=WB.GRID?.sheets?.find(s=>s.name===sh)?.cells?.[A];
 const on=Object.entries(Cl.cells).filter(([k,x])=>x.node_id&&x.node_id===v.node_id), made=on.filter(([k,x])=>x.role!=='attribute'&&x.role!=='content'&&x.verdict!=='attached').map(([k])=>k.split('!')[1]), hang=on.length-made.length;
 const name=v.canonical?String(v.canonical).split('::').join(' › '):'';
 const say={anchor:`골격 공정 「${name}」에 바로 이었습니다.`,match:`기존 노드 「${name}」와 같은 것으로 판정했습니다.`,new:`새 노드 「${name}」를 ${Cl.written?'만들었습니다':'만듭니다'}.`,
  attached:`노드 「${name}」에 ${v.role==='content'?'글':'값'}으로 붙${Cl.written?'었습니다':'습니다'}.`,uncertain:'후보가 갈려 애매합니다 — 사람 검토로 갑니다.',orphan:`보류 — ${v.hold||'붙을 자리를 못 정했습니다'}.`,pending:`보류 — ${v.hold||'붙을 자리를 못 정했습니다'}.`}[v.verdict]||v.verdict;
 const rel=(v.attached||[]).map(x=>`${x.dir==='←'?'←':'→'} ${x.rel} ${short(x.other)}`);
 return `<div class="need now"><div class="k">${Cl.written?'결과':'쓰기 전 판정'} · ${esc(v.label||v.field)} ${esc(A)}</div><h3>「${esc(val??v.surface??'')}」 — ${esc(VWORD[v.verdict]||v.verdict)}</h3>
  <p>${esc(say)}</p>${v.category?`<p class="small">카테고리 ${esc(v.category)}${v.scope?' · 범위 '+esc(v.scope):''}${v.confidence!=null?' · 확신 '+Math.round(100*v.confidence)+'%':''}${v.candidates_n?' · 후보 '+v.candidates_n+'개':''}</p>`:''}
  ${rel.length?`<p><b>관계</b> ${rel.map(x=>`<span class="pill">${esc(x)}</span>`).join(' ')}</p>`:''}
  ${on.length>1?`<p class="small">이 노드는 원문 ${made.length}칸(${esc(made.slice(0,8).join(' · '))}${made.length>8?' …':''})에서 나왔고${hang?`, 값 ${hang}칸이 붙어 있습니다`:''} — 원문에 초록 테두리로 켰습니다.</p>`:''}
  ${v.queue_kind?`<p class="small">${v.queue_kind==='auto_node'?'자동으로 만든 노드라 나중에 볼 목록에 올랐습니다.':'나중에 볼 목록: '+esc(v.queue_kind)}</p>`:''}</div>`}
const QK={auto_node:'자동으로 만든 노드',coord_mismatch:'공정 짝 어긋남',spec_conflict:'같은 항목 다른 규격'};
function resultPane(){const r=C().result||{}, hold=Object.values(r['보류']||{}).reduce((a,b)=>a+b,0), q=Object.values(r['큐 이번']||{}).reduce((a,b)=>a+b,0);
 return {kicker:'결과',title:'인입을 마쳤습니다 — 칸을 누르면 노드와 근거',
  html:`<div class="nums"><div><b>${r['값']??'?'}</b><span>값</span></div><div><b>${r['사전 연결']??0}</b><span>기존에 연결</span></div><div><b>${r['새 노드']??0}</b><span>새 노드</span></div>${hold?`<div><b>${hold}</b><span>보류</span></div>`:''}</div>
   ${q?`<p>나중에 볼 목록 ${q}건 — ${Object.entries(r['큐 이번']||{}).map(([k,v])=>`${QK[k]||k} ${v}`).map(esc).join(' · ')}.</p>`:''}
   <p class="small">원문 칸을 누르면 그 값의 노드 · 관계가, 아래 그래프에서 노드를 누르면 그 노드를 만든 칸이 원문에서 켜집니다.</p>
   ${WB.thenActs()}`,bind:WB.bindThen}}
function graphHtml(){const id=T.lit, Cl=C();if(!id||!Cl)return '';
 return `<div class="pane"><h4 class="lh">그래프 — 「${esc(nodeName(id))}」 주변 · 노드를 누르면 그 노드를 만든 원문 칸</h4><svg id="mg" role="img" aria-label="고른 노드 주변 그래프" style="width:100%;height:250px"></svg>${Cl.written?'':'<p class="small">쓰기 전이라 판정대로 그렸습니다.</p>'}</div>`}
function drawGraph(A){const svg=A.querySelector('#mg'), Cl=C(), id=T.lit;if(!svg||!Cl)return;
 const canon=new Map();for(const [k,x] of Object.entries(Cl.nodes||{}))canon.set(String(x.canonical),k);
 for(const x of Object.values(Cl.cells))if(x.node_id&&x.canonical&&!canon.has(String(x.canonical)))canon.set(String(x.canonical),x.node_id);
 const mine=Object.values(Cl.cells).filter(x=>x.node_id===id), nb=[];
 for(const e of Cl.edges||[]){if(e.src===id)nb.push([e.dst,e.rel,'→']);else if(e.dst===id)nb.push([e.src,e.rel,'←'])}
 if(!nb.length)for(const x of mine)for(const a of x.attached||[])nb.push([canon.get(String(a.other))||String(a.other),a.rel,a.dir==='←'?'←':'→']);
 const U=[...new Map(nb.map(x=>[x[0]+'|'+x[1],x])).values()].slice(0,14);
 const W=svg.clientWidth||420, H=250, cx=W/2, cy=H/2, R=Math.min(W,H)/2-36;
 const cat=x=>Cl.nodes?.[x]?.category||Object.values(Cl.cells).find(v=>v.node_id===x)?.category||null;
 const col=x=>{const c=cat(x);return c==='Process'?'var(--anchor)':c==='Property'||c==='Spec'?'var(--attr)':'var(--entity)'};
 const pos=U.map((x,i)=>{const a=-Math.PI/2+i*2*Math.PI/Math.max(U.length,1);return [cx+Math.cos(a)*Math.min(R*1.6,W/2-50),cy+Math.sin(a)*R]});
 let s='';U.forEach((x,i)=>{const [px,py]=pos[i];s+=`<line x1="${cx}" y1="${cy}" x2="${px}" y2="${py}" stroke="var(--line)" stroke-width="1.5"/><text x="${(cx+px)/2}" y="${(cy+py)/2-3}" text-anchor="middle" style="font-size:10px;fill:var(--sub)">${esc(x[2]+' '+x[1])}</text>`});
 U.forEach((x,i)=>{const [px,py]=pos[i];s+=`<g class="nd" data-n="${esc(x[0])}" tabindex="0" role="button" style="cursor:pointer"><circle cx="${px}" cy="${py}" r="9" fill="${col(x[0])}"/><text x="${px}" y="${py+22}" text-anchor="middle" style="font-size:11px;fill:var(--ink)">${esc(nodeName(x[0]))}</text></g>`});
 s+=`<circle cx="${cx}" cy="${cy}" r="14" fill="${col(id)}" stroke="var(--ink)" stroke-width="2"/><text x="${cx}" y="${cy-20}" text-anchor="middle" style="font-weight:700;font-size:12px;fill:var(--ink)">${esc(nodeName(id))}</text>`;
 if(!U.length)s+=`<text x="${cx}" y="${cy+36}" text-anchor="middle" style="font-size:11px;fill:var(--sub)">이 노드에 이어진 관계가 없습니다</text>`;
 svg.innerHTML=s;
 svg.querySelectorAll('.nd').forEach(g=>{const f=()=>{T.lit=g.dataset.n;T.sel=null;
  const k=Object.entries(Cl.cells).find(([k,x])=>x.node_id===T.lit)?.[0];if(k){const [sh,a]=k.split('!');WB.goCell(sh,a)}else WB.render()};g.onclick=f;g.onkeydown=e=>{if(e.key==='Enter')f()}})}

// ---------------------------------------------------------------- 판단 칸(물음 없을 때) · 아래 칸
WB.idle.table=()=>{const St=WB.ST;fresh();
 if(regOn()&&!St.running)return regPane();
 if(!St.running&&St.rc===0&&C()?.written&&/^ingest-file/.test(curCmd())){const R=resultPane();return T.sel?{raw:true,html:cellPane()+WB.box(R),bind:R.bind}:R}
 return null};
WB.auxOf.table=()=>{const n=WB.openNeed();
 if(regOn()&&!n){const h=schemaPane();return (h?`<div class="pane">${h}</div>`:'')+WB.layChange()}
 if(C()&&(T.sel||T.lit))return (n&&T.sel?`<div class="pane">${cellPane()}</div>`:'')+graphHtml();
 return ''};
WB.auxBind.table=A=>{bindSchema(A);drawGraph(A)};
})();
