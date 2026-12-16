// 원문 그리기 — 엑셀 격자(시트 탭 · 병합 · 굵기 · 채움 그대로)와 PPT 슬라이드(상자 위치 그대로).
// 그 위 표시는 종류 모듈이 WB.marks · WB.slideMarks에 건다. 클릭은 WB.click[종류]의 row · col · cell · shape로 간다
// (rowOn · colOn · cellOn이 있으면 그것이 참일 때만 누를 수 있게 그린다).
'use strict';
WB.colName=i=>{let s='';i++;while(i>0){const m=(i-1)%26;s=String.fromCharCode(65+m)+s;i=Math.floor((i-1)/26)}return s};
WB.colIndex=c=>{let n=0;for(const ch of c)n=n*26+(ch.charCodeAt(0)-64);return n-1};
WB.addr=a=>{const m=/^([A-Z]+)(\d+)$/.exec(a);return m?{c:WB.colIndex(m[1]),r:+m[2]}:null};
WB.sheetNow=()=>WB.GRID?.sheets?.[WB.UI.sheet]||null;
WB.MAXR=400;
WB.click={};
WB.H=()=>WB.click[WB.kind()]||{};

WB.renderSheets=L=>{const G=WB.GRID, sh=WB.sheetNow();if(!sh){L.innerHTML='<div class="pane">시트가 없습니다.</div>';return}
 // 표시 합치기
 const M={rows:{},cells:{},cols:{},note:'',legend:''};
 for(const f of WB.marks){const x=f(sh,WB.UI.sheet)||{};Object.assign(M.rows,x.rows||{});Object.assign(M.cells,x.cells||{});Object.assign(M.cols,x.cols||{});if(x.note)M.note+=x.note;if(x.legend)M.legend+=x.legend}
 const tabs=G.sheets.length>1?`<div class="tabs">${G.sheets.map((s,i)=>`<span data-sheet="${i}" class="${i===WB.UI.sheet?'on':''}">${esc(s.name)}<small> ${s.max_row}×${s.max_col}</small>${(WB.sheetTag&&WB.sheetTag(s,i))||''}</span>`).join('')}</div>`:'';
 const nR=Math.min(sh.max_row,WB.MAXR), nC=Math.min(sh.max_col,60);
 // 병합: 왼쪽 위 칸이 rowspan · colspan, 나머지는 숨김
 const span={}, hide=new Set();
 for(const rg of sh.merged||[]){const [a,b]=rg.split(':'), p=WB.addr(a), q=WB.addr(b);if(!p||!q)continue;
  span[a]={rs:q.r-p.r+1,cs:q.c-p.c+1};for(let r=p.r;r<=q.r;r++)for(let c=p.c;c<=q.c;c++)if(r!==p.r||c!==p.c)hide.add(WB.colName(c)+r)}
 const bold=new Set(sh.bold||[]), fill=sh.fill||{}, cells=sh.cells||{};
 const H=WB.H(), clickCol=!!H.col&&(!H.colOn||H.colOn()), clickRow=!!H.row&&(!H.rowOn||H.rowOn()), clickCell=!!H.cell&&(!H.cellOn||H.cellOn());
 let h=`<thead><tr><th class="rn"></th>`;
 for(let c=0;c<nC;c++){const C=WB.colName(c), m=M.cols[C]||{};h+=`<th data-col="${C}" class="${clickCol?'click':''} ${m.cls||''}" title="${esc(m.title||'')}" ${m.color?`style="background:${m.color}"`:''}>${C}${m.tag?`<span class="tag">${esc(m.tag)}</span>`:''}${m.html||''}</th>`}
 h+='</tr></thead><tbody>';
 for(let r=1;r<=nR;r++){const rm=M.rows[r]||{};
  h+=`<tr class="${rm.cls||''}" ${rm.bg?`style="background:${rm.bg}"`:''}><td class="rn ${clickRow?'click':''}" data-row="${r}" title="${esc(rm.title||'')}" ${rm.band?`style="box-shadow:inset 5px 0 0 ${rm.band}"`:''}>${r}${rm.tag?`<span class="ntag">${esc(rm.tag)}</span>`:''}</td>`;
  for(let c=0;c<nC;c++){const A=WB.colName(c)+r;if(hide.has(A))continue;const v=cells[A], cm=M.cells[A]||{}, sp=span[A];
   const f=fill[A]&&!/^(00000000|FFFFFFFF)$/i.test(fill[A])?`background:#${String(fill[A]).slice(-6)};`:'';
   h+=`<td data-a="${A}"${sp?` rowspan="${sp.rs}" colspan="${sp.cs}"`:''} class="${bold.has(A)?'b':''} ${clickCell&&v!=null?'cellclick':''} ${cm.cls||''} ${WB.UI.lit===A?'lit':''}" title="${esc(cm.title||(v!=null?String(v):''))}" style="${f}${cm.style||''}">${v!=null?esc(String(v).slice(0,140)):''}${cm.badge?`<span class="badge">${esc(cm.badge)}</span>`:''}${cm.html||''}</td>`}
  h+='</tr>'}
 h+='</tbody>';
 const more=sh.max_row>nR?`<p class="small" style="padding:6px 10px">${sh.max_row}행 중 ${nR}행까지 보입니다.</p>`:'';
 L.innerHTML=`${WB.fileBar(M.legend?`<span class="legend">${M.legend}</span>`:'')}${tabs}${M.note?`<div class="hint" style="padding:6px 10px">${M.note}</div>`:''}<div class="gridwrap"><table class="g ${WB.kind()==='prose'?'prose':''}">${h}</table>${more}</div>`;
 L.querySelectorAll('[data-sheet]').forEach(t=>t.onclick=()=>{WB.UI.sheet=+t.dataset.sheet;WB.UI.lit=null;WB.render()});
 const T=L.querySelector('table.g');
 // 행 번호 끌기 — 여러 행 고르기(H.rowRange가 있을 때)
 let drag=null, dragged=false;
 if(clickRow&&H.rowRange){
  T.onmousedown=e=>{const rn=e.target.closest('td[data-row]');if(!rn||e.button)return;drag=+rn.dataset.row;dragged=false;e.preventDefault()};
  T.onmouseover=e=>{if(drag==null)return;const rn=e.target.closest('td[data-row]');if(!rn)return;const a=Math.min(drag,+rn.dataset.row), b=Math.max(drag,+rn.dataset.row);
   T.querySelectorAll('tr.dragsel').forEach(x=>x.classList.remove('dragsel'));if(a!==b)for(let r=a;r<=b;r++)T.querySelector(`td[data-row="${r}"]`)?.parentElement.classList.add('dragsel')};
  T.onmouseup=e=>{if(drag==null)return;const rn=e.target.closest('td[data-row]'), a=drag;drag=null;
   if(rn&&+rn.dataset.row!==a){dragged=true;H.rowRange(a,+rn.dataset.row,rn,e)}else T.querySelectorAll('tr.dragsel').forEach(x=>x.classList.remove('dragsel'))}}
 T.onclick=e=>{if(dragged){dragged=false;e.stopPropagation();return}const th=e.target.closest('th[data-col]'), rn=e.target.closest('td[data-row]'), td=e.target.closest('td[data-a]');
  if(th&&clickCol)return H.col(th.dataset.col,th,e);if(rn&&clickRow)return H.row(+rn.dataset.row,rn,e);if(td&&clickCell)return H.cell(td.dataset.a,td,e)};
 if(WB.UI.lit){const el=T.querySelector(`[data-a="${WB.UI.lit}"]`)||T.querySelector(`td[data-row="${String(WB.UI.lit).replace(/\D/g,'')}"]`);if(el&&WB.UI.scroll){el.scrollIntoView({block:'center',inline:'nearest'});WB.UI.scroll=false}}};
// 원문의 한 자리로 가기(셀 주소 'B7' · 시트 이름) — 노드 · 값 클릭에서 부른다
WB.goCell=(sheetName,A)=>{const G=WB.GRID;if(!G?.sheets)return;const i=G.sheets.findIndex(s=>s.name===sheetName);if(i>=0)WB.UI.sheet=i;WB.UI.lit=A;WB.UI.scroll=true;WB.render()};
WB.goRow=(sheetName,r)=>WB.goCell(sheetName,'A'+r);

// ---------------------------------------------------------------- 슬라이드
// 표 · 차트 상자 — 리더가 낸 글(표 「a | b」 줄 · 차트 「분류: 계열 값 · …」 줄)을 원문 꼴로 다시 그린다(글은 그대로 · 화면만)
WB.shapeBody=p=>{const t=String(p.text||'');
 if(p.kind==='table'){const rows=t.split('\n').filter(Boolean).map(r=>r.split(' | '));
  return `<table class="stb">${rows.map((r,i)=>`<tr>${r.map(c=>i?`<td>${esc(c)}</td>`:`<th>${esc(c)}</th>`).join('')}</tr>`).join('')}</table>`}
 if(p.kind==='chart'){const ls=t.split('\n'), m=/^\[차트: (.*)\] 종류 (\S+)/.exec(ls[0]||'');if(!m)return esc(t.slice(0,160));
  const cats=[], ser={};for(const ln of ls.slice(1)){const i=ln.indexOf(': ');if(i<0)continue;cats.push(ln.slice(0,i));
   for(const part of ln.slice(i+2).split(' · ')){const k=part.lastIndexOf(' ');const nm=part.slice(0,k), v=parseFloat(part.slice(k+1));(ser[nm]=ser[nm]||[]).push(isNaN(v)?0:v)}}
  const names=Object.keys(ser), mx=Math.max(...names.flatMap(n=>ser[n]),1), W=300, H=120, x0=24, y0=104, cw=(W-x0-6)/Math.max(cats.length,1), Y=v=>y0-v/mx*88;
  const col=['var(--acc)','#e8a400','#7a8ca0'];let g='';
  if(/LINE/.test(m[2]))names.forEach((n,j)=>{const pt=ser[n].map((v,i)=>`${x0+cw*(i+.5)},${Y(v)}`);g+=`<polyline points="${pt.join(' ')}" fill="none" stroke="${col[j%3]}" stroke-width="2"/>`+pt.map(q=>`<circle cx="${q.split(',')[0]}" cy="${q.split(',')[1]}" r="2.5" fill="${col[j%3]}"/>`).join('')});
  else{const bw=cw*.7/Math.max(names.length,1);names.forEach((n,j)=>ser[n].forEach((v,i)=>{g+=`<rect x="${x0+cw*i+cw*.15+bw*j}" y="${Y(v)}" width="${bw-1}" height="${y0-Y(v)}" fill="${col[j%3]}"/>`}))}
  const lab=cats.map((c,i)=>`<text x="${x0+cw*(i+.5)}" y="${y0+11}" text-anchor="middle">${esc(c)}</text>`).join('');
  return `<div class="sch"><b>${esc(m[1])}</b><svg viewBox="0 0 ${W} ${H+4}" preserveAspectRatio="none"><line x1="${x0}" y1="${y0}" x2="${W}" y2="${y0}" stroke="currentColor" stroke-opacity=".3"/><text x="2" y="${Y(mx)+3}">${mx}</text>${g}${lab}</svg>${names.length>1?`<small>${names.map((n,j)=>`<i style="background:${col[j%3]}"></i>${esc(n)}`).join(' ')}</small>`:''}</div>`}
 return esc(t.slice(0,160))};
WB.renderSlides=L=>{const G=WB.GRID, [W,H]=G.slide_size||[12192000,6858000];
 const out=G.slides.map(s=>{const M={shapes:{},side:'',cur:false,cls:''};
  for(const f of WB.slideMarks){const x=f(s)||{};Object.assign(M.shapes,x.shapes||{});if(x.side)M.side+=x.side;if(x.cur)M.cur=true;if(x.cls)M.cls+=' '+x.cls}
  const shp=(s.shapes||[]).map(p=>{const m=M.shapes[p.id]||{};const st=`left:${p.left/W*100}%;top:${p.top/H*100}%;width:${Math.max(p.width/W*100,2)}%;height:${Math.max(p.height/H*100,3)}%`;
   return `<div class="shp ${esc(p.kind||'')} ${m.cls||''} ${WB.H().shape?'click':''} ${WB.UI.lit===p.id?'lit':''}" data-shape="${esc(p.id)}" data-slide="${s.index}" style="${st}" title="${esc(m.title||p.text||p.kind||'')}">${p.kind==='picture'?(G.images?.[p.id]?`<img class="pimg" src="/api/img/${esc(G.images[p.id])}" alt="${esc(p.id)} 원본 그림" loading="lazy">`:'[그림]'):WB.shapeBody(p)}${m.badge?`<span class="badge">${esc(m.badge)}</span>`:''}<span class="sid">${esc(p.id)}</span></div>`}).join('');
  return `<div class="slide ${M.cur?'cur':''} ${M.cls}" id="sl${s.index}"><div class="k">${s.index}쪽${s.hidden?' · 숨김':''} — ${esc(s.title||'(제목 없음)')}</div>
   <div class="canvas" style="aspect-ratio:${W}/${H}">${shp}</div><div class="sside">${M.side||`<span class="t">${esc(s.layout||'')}</span>`}</div></div>`}).join('');
 L.innerHTML=`${WB.fileBar(`<span class="small">${G.slides.length}쪽${G.deck_title?' · '+esc(G.deck_title):''}</span>`)}<div class="slides">${out}</div>`;
 L.querySelector('.slides').onclick=e=>{const d=e.target.closest('[data-shape]');const H=WB.H();if(d&&H.shape)H.shape(+d.dataset.slide,d.dataset.shape,d,e)};
 if(WB.UI.scroll){const el=L.querySelector(WB.UI.lit?`[data-shape="${WB.UI.lit}"]`:'.slide.cur');if(el)el.scrollIntoView({block:'center'});WB.UI.scroll=false}};
WB.goShape=(id)=>{WB.UI.lit=id;WB.UI.scroll=true;WB.render()};
