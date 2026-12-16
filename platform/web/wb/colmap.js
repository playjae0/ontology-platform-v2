// 변형 등록 — 컬럼 대응표(원본 cli/register/colmap.py, B250 · B251). need.material.kind === 'colmap'.
// 오른쪽: 기존 컬럼 · 역할 → 이번 컬럼(고르기) · 근거 · 확신 · 표지 · 안 읽음 · 문서 정보 칸 · 헤더 · 데이터 행.
// 왼쪽 원문: 헤더 행 · 데이터 시작 행 띠 · 열마다 대응 줄 번호. 줄을 고른 뒤 원문 열 머리를 누르면 그 열이 그 줄의 이번 컬럼이 된다.
// 보내는 것은 원본이 받는 「고칠 줄」 글 그대로(3=공정명 · 5=없음 · 헤더=4 · 데이터=5 · <칸 키>=<칸>) — Enter = 이대로 확정 · n = 다른 종류의 문서.
'use strict';
(()=>{
const NONE='없음';
const CM={sig:null,sel:null,edit:{},head:null,data:null,cells:{}};
const need=()=>{const n=WB.openNeed();return n&&n.material?.kind==='colmap'?n:null};
const fresh=n=>{const sig=n?`${n.step}:${n.id}`:null;if(CM.sig!==sig){Object.assign(CM,{sig,sel:null,edit:{},head:null,data:null,cells:{}})}};
const nkey=s=>String(s??'').replace(/\s+/g,'').toLowerCase();
const hrows=m=>{const h=m.header_row;if(Array.isArray(h))return h.map(Number);const g=/^(\d+)(?:\D+(\d+))?$/.exec(String(h??''));if(!g)return [];const a=+g[1], b=+(g[2]||g[1]);return Array.from({length:b-a+1},(_,i)=>a+i)};
// 원문 시트에서 이번 헤더 이름 → 열 글자
const sheetOf=m=>WB.GRID?.sheets?.find(s=>s.name===m.sheet)||WB.sheetNow();
const colOfHead=(m)=>{const sh=sheetOf(m), out={};if(!sh)return out;const rs=hrows(m), names=new Map(m.heads.map(h=>[nkey(h.name),h.name]));
 for(let c=0;c<Math.min(sh.max_col||0,80);c++){const C=WB.colName(c), parts=rs.map(r=>sh.cells?.[C+r]).filter(v=>v!=null&&String(v).trim()), whole=nkey(parts.join(''));
  const hit=names.get(whole)||names.get(nkey(parts[parts.length-1]))||[...names.entries()].find(([k])=>k&&k===whole)?.[1];if(hit&&!out[hit])out[hit]=C}
 return out};
const cur=(m,r)=>r.i in CM.edit?CM.edit[r.i]:r.new;
// 한 줄에 이번 컬럼을 맡긴다 — 같은 컬럼을 맡던 다른 줄은 비운다(원본 fix와 같은 규칙)
const setRow=(m,i,h)=>{if(h)for(const r of m.rows)if(r.i!==i&&cur(m,r)===h)CM.edit[r.i]=null;CM.edit[i]=h||null};
const line=m=>{const p=[];for(const r of m.rows)if(r.i in CM.edit&&CM.edit[r.i]!==r.new)p.push(`${r.i}=${CM.edit[r.i]??NONE}`);
 if(CM.head&&String(CM.head)!==String(m.header_row))p.push(`헤더=${CM.head}`);if(CM.data&&+CM.data!==+m.data_start_row)p.push(`데이터=${CM.data}`);
 for(const [k,v] of Object.entries(CM.cells))if(v&&v!==(m.cells.find(c=>c.key===k)?.new||''))p.push(`${k}=${v}`);return p.join(' · ')};
const TAGS='가나다라마바사아자차카타파하';

WB.site['register.variant.colmap']=n=>{fresh(n);const m=n.material, used=new Set(m.rows.map(r=>cur(m,r)).filter(Boolean)), C=colOfHead(m);
 const req=m.rows.filter(r=>/필수/.test(r.tag)&&!cur(m,r)), chk=m.rows.filter(r=>/확인/.test(r.tag)&&!(r.i in CM.edit)), warn=m.rows.filter(r=>r.warn&&!(r.i in CM.edit));
 const fix=line(m), extra=m.heads.map(h=>h.name).filter(h=>!used.has(h));
 const opt=r=>`<select data-cm="${r.i}"><option value="">(${NONE})</option>${m.heads.map(h=>`<option ${cur(m,r)===h.name?'selected':''} ${used.has(h.name)&&cur(m,r)!==h.name?'class="used"':''}>${esc(h.name)}</option>`).join('')}</select>`;
 const vals=h=>(m.heads.find(x=>x.name===h)?.vals||[]).slice(0,2).join(' · ');
 const row=r=>{const v=cur(m,r), ed=r.i in CM.edit&&CM.edit[r.i]!==r.new;
  return `<tr data-ci="${r.i}" class="${CM.sel===r.i?'sel':''} ${/필수/.test(r.tag)&&!v?'req':/확인/.test(r.tag)&&!ed?'chk':''}">
   <td>${r.i}</td><td><b>${esc(r.old)}</b> <small class="role">${esc(r.role)}</small><br><small>${esc((r.old_vals||[]).slice(0,2).join(' · '))}</small></td>
   <td>${opt(r)}${C[v]?` <span class="pill">${C[v]}열</span>`:''}<br><small>${esc(v?vals(v):'')}</small></td>
   <td class="small">${ed?'<b>사람</b>':esc(r.by||'')}${!ed&&r.conf!=null?`<br>${Math.round(100*r.conf)}%`:''}</td>
   <td class="small">${esc(r.tag.replace(/^←\s*/,''))}${r.why&&!ed?`<br>${esc(r.why)}`:''}${r.warn&&!ed?`<br><span class="bad">${esc(r.warn)}</span>`:''}${r.drop&&!ed?`<br>${esc(r.drop)}`:''}</td></tr>`};
 const cand=(m.candidates||[]).length?`<p class="small">헤더 후보 — ${Object.entries(m.candidate_rows||{}).map(([r,t])=>`${r}행: ${esc(t||'(빈 행)')}`).join(' / ')}</p>
   <div class="acts">${m.candidates.map(c=>{const v=Array.isArray(c)?(c[0]===c[c.length-1]?String(c[0]):`${c[0]}-${c[c.length-1]}`):String(c);return WB.btn(`헤더 ${v}행`,`data-cmh="${esc(v)}"`,String(CM.head)===v?'go':'')}).join('')}</div>`:'';
 const html=`<p>기존 양식 「${esc(m.old_type)}」의 컬럼을 이번 문서의 어느 컬럼이 맡는지 원본이 짝지었습니다. 맞으면 이대로 확정하고, 다르면 줄마다 이번 컬럼을 고릅니다(줄을 누른 뒤 왼쪽 원문 열 머리를 눌러도 됩니다).</p>
  <p class="small">이번 문서 — 시트 「${esc(m.sheet)}」 · 헤더 <input class="inl" data-cmhead size="4" value="${esc(CM.head??m.header_row)}">행 · 데이터 <input class="inl" data-cmdata size="3" value="${esc(CM.data??m.data_start_row)}">행부터 · 컬럼 ${m.heads.length}${m.header_check?' · <span class="bad">헤더 확인 필요</span>':''}</p>
  ${cand}
  <div class="cmwrap"><table class="lt cm"><thead><tr><th>#</th><th>기존 컬럼 · 역할</th><th>→ 이번 컬럼</th><th>근거</th><th>표지</th></tr></thead><tbody>${m.rows.map(row).join('')}</tbody></table></div>
  <p class="small">이번 문서에만 있는 컬럼(안 읽음): ${extra.map((h,i)=>`<b>${TAGS[i%TAGS.length]}. ${esc(h)}</b>${C[h]?`(${C[h]}열)`:''}`).join(' · ')||'없음'}</p>
  ${m.cells.length?`<p class="small">문서 정보 칸: ${m.cells.map(c=>`${esc(c.key)} — 기존 ${esc(c.old)} → 이번 <input class="inl" data-cmcell="${esc(c.key)}" size="5" value="${esc(CM.cells[c.key]??c.new??'')}" placeholder="못 찾음">`).join(' · ')}</p>`:''}
  ${req.length?`<p class="bad small">필수가 비어 있습니다 ${req.length}줄(${req.map(r=>r.i).join(', ')}) — 원본은 이대로 확정하지 않습니다.</p>`:''}
  ${chk.length||warn.length?`<p class="small">확인할 줄 ${chk.length}${warn.length?` · 관문 주의 ${warn.length}`:''} — 맞으면 그대로 두고 확정합니다(원본이 확신 문턱 아래라 표시한 줄).</p>`:''}
  ${fix?`<p class="small">원본에 보낼 고칠 줄: <code>${esc(fix)}</code></p>`:''}
  <div class="acts">${fix?WB.btn('고친 것 보내기','id="cmfix"','go'):WB.btn('이대로 확정','id="cmok"',req.length?'':'go')}${fix?WB.btn('고친 것 버리기','id="cmreset"'):''}${WB.btn('다른 종류의 문서','id="cmno"')}</div>`;
 return {kicker:`등록 · ${n.stage?.doc_type||''} · 컬럼 대응`,title:req.length?`필수 컬럼 ${req.length}개가 비어 있습니다 — 이번 컬럼을 골라 주세요`:fix?'고친 대응을 원본에 보냅니다':`컬럼 ${m.rows.length}개 대응 — 맞으면 확정합니다`,
  cls:req.length?'hold':'now',html,
  bind(r){r.querySelectorAll('select[data-cm]').forEach(s=>s.onchange=()=>{setRow(m,+s.dataset.cm,s.value);WB.render()});
   r.querySelectorAll('tr[data-ci]').forEach(t=>t.onclick=e=>{if(e.target.closest('select'))return;CM.sel=CM.sel===+t.dataset.ci?null:+t.dataset.ci;const v=cur(m,m.rows.find(x=>x.i===CM.sel)||{});if(v&&C[v])WB.UI.lit=C[v]+(hrows(m)[0]||1),WB.UI.scroll=true;WB.render()});
   r.querySelectorAll('[data-cmh]').forEach(b=>b.onclick=()=>{CM.head=b.dataset.cmh;WB.render()});
   const h=r.querySelector('[data-cmhead]');if(h)h.onchange=()=>{CM.head=h.value.trim();WB.render()};
   const d=r.querySelector('[data-cmdata]');if(d)d.onchange=()=>{CM.data=d.value.trim();WB.render()};
   r.querySelectorAll('[data-cmcell]').forEach(x=>x.onchange=()=>{CM.cells[x.dataset.cmcell]=x.value.trim();WB.render()});
   const q=s=>r.querySelector(s);
   if(q('#cmok'))q('#cmok').onclick=()=>WB.pick('enter');
   if(q('#cmfix'))q('#cmfix').onclick=()=>{const t=line(m);CM.sig=null;WB.pick('fix',{text:t})};
   if(q('#cmreset'))q('#cmreset').onclick=()=>{Object.assign(CM,{edit:{},head:null,data:null,cells:{}});WB.render()};
   q('#cmno').onclick=()=>WB.pick('no')}}};

// 같은 자리 이름(register.variant)에 갈래가 셋 — 컬럼 대응(colmap) · 담을 수 없음(keys) · 그 밖(새 판 · 새 양식 이름)
const prevVariant=WB.site['register.variant'];
WB.site['register.variant']=n=>{const k=n.material?.kind;
 if(k==='colmap')return WB.site['register.variant.colmap'](n);
 if(k==='keys'){const m=n.material;return {kicker:`등록 · ${n.stage?.doc_type||''} · 담을 수 없음`,title:'이 양식은 기존 스키마로 담을 수 없습니다 — 어떻게 할까요?',
  html:`<p>${esc(m.title)}</p><div class="acts">${m.keys.map((x,i)=>WB.btn(`${x.key}. ${x.label}`,`data-cmk="${esc(x.key)}"`,i===2?'go':'')).join('')}</div>
   <p class="small">① 새 doc_type · ② 스키마 판은 이 등록을 멈추고 다음 명령을 알려 줍니다. ③은 그 컬럼을 안 읽음으로 두고 대응표로 돌아갑니다.</p>`,
  bind(r){r.querySelectorAll('[data-cmk]').forEach(b=>b.onclick=()=>WB.pick(b.dataset.cmk))}}}
 return prevVariant(n)};

// 원문 위 — 헤더 행 · 데이터 시작 행 띠, 열마다 대응 줄 번호, 고른 줄의 열 강조
WB.marks.push(sh=>{const n=need();if(!n)return {};fresh(n);const m=n.material;if(sh.name!==m.sheet&&WB.GRID?.sheets?.some(s=>s.name===m.sheet))return {};
 const C=colOfHead(m), rows={}, cols={};
 for(const r of hrows(CM.head?{header_row:CM.head}:m))rows[r]={cls:'hdr',tag:'헤더'};
 rows[+(CM.data??m.data_start_row)]={...(rows[+(CM.data??m.data_start_row)]||{}),band:'var(--acc)',tag:'데이터'};
 const byHead={};for(const r of m.rows){const v=cur(m,r);if(v)byHead[v]=r};
 for(const [h,c] of Object.entries(C)){const r=byHead[h];cols[c]=r?{tag:`#${r.i}`,title:`${r.i}. ${r.old} → ${h}`,cls:CM.sel===r.i?'cmsel':''}:{tag:'안 읽음',title:`${h} — 이번 문서에만 있는 컬럼`,cls:'cmskip'}}
 return {rows,cols,note:CM.sel?`<b>${CM.sel}번 줄</b>(${esc(m.rows.find(x=>x.i===CM.sel)?.old||'')})에 맡길 열 머리를 누릅니다.`:''}});
const prevClick=WB.click.table||{};
WB.click.table={...prevClick,
 colOn:()=>!!(need()&&CM.sel)||(prevClick.colOn?prevClick.colOn():false),
 col(c,el,e){const n=need();if(n&&CM.sel){const m=n.material, C=colOfHead(m), h=Object.keys(C).find(k=>C[k]===c);
   if(!h){WB.UI.err=`${c}열은 헤더 행에서 이번 컬럼 이름을 찾지 못했습니다`;WB.render();return}
   setRow(m,CM.sel,h);CM.sel=null;WB.UI.err='';WB.render();return}
  return prevClick.col&&prevClick.col(c,el,e)}};
})();
