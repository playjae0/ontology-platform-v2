// 견본 하나씩 넣어 보기 — 레포 견본을 첫 화면에서 골라 같은 세계(그래프)에 쌓고, 넣은 견본마다 결과를 본다.
// 서버: /api/samples(목록) · /api/more {kind:'lib_add'}(원본 CLI 줄 그대로 돈다) · /api/lib_pick · /api/libview(읽기만) · /api/reset(처음부터 다시).
// 화면: 원문(그 행 · 그 쪽) | 묶음 그래프(공정 묶음 · 연결 수 크기 · 누르면 펼침) | 단계 · 근거 · 노드 표 · 관계 표.
// 근거는 시스템 기록(ingest_log · review_queue · chunks · graph)에 있는 것만 보인다 — 없으면 「원본 기록 없음」.
'use strict';
WB.SAMPLES=[];WB.LV=null;WB.lvFor=null;
WB.L={mode:'step',i:0,play:null,speed:1000,tab:'step',open:new Set(),sel:null,filt:'cur',cur:null,view:null,drag:null};
WB.isLib=()=>WB.ST?.flow==='wb_lib';
WB.libOn=()=>WB.isLib()&&WB.UI.screen==='work';
WB.REL_KO={part_of:'소속',precedes:'다음 공정',has_property:'특성',causes:'원인',affects:'영향',occurs_in:'발생 공정',controlled_by:'관리 수단',mirrors:'층 사이 같은 것'};
WB.relKo=r=>WB.REL_KO[r]?`${WB.REL_KO[r]}`:r;
WB.FORM_KO={table:'엑셀 표',prose:'엑셀 산문',ppt:'PPT',word:'Word'};
const LV=()=>WB.LV||{};
const curDoc=()=>(LV().docs||[])[0]||null;
const nodeBy=()=>{const m={};for(const n of LV().nodes||[])m[n.id]=n;return m};
const groupBy=()=>{const m={};for(const g of LV().groups||[])m[g.id]=g;return m};
const sampleOf=id=>WB.SAMPLES.find(s=>s.id===id);
const atText=a=>!a?'':a.sheet!=null?(u=>`${a.sheet} ${a.r1===a.r2?a.r1+u:a.r1+'–'+a.r2+u}`)(a.para?'번째 문단':'행'):a.slide!=null?`${a.slide}쪽${a.part?' · '+a.part:''}`:(a.raw||'');

// ---------------------------------------------------------------- 들어가기 · 넣기 · 다시
WB.libAdd=async id=>{if(WB.ST?.running)return;
 if(!WB.isLib()){await WB.api('/api/flow',{flow:'wb_lib'});await WB.api('/api/gates',{auto:true,hold:false})}
 WB.UI.screen='work';location.hash='wb_lib';WB.L.mode='step';WB.L.i=0;WB.L.sel=null;
 const r=await WB.api('/api/more',{kind:'lib_add',text:id});if(!r.ok){WB.UI.err=r.why||'넣지 못했습니다'}
 WB.ST=await WB.api('/api/state');await WB.syncGrid();await WB.syncLib(true);WB.render()};
WB.libPick=async id=>{await WB.api('/api/lib_pick',{id});WB.ST=await WB.api('/api/state');await WB.syncGrid();await WB.syncLib(true);WB.render()};
WB.libReset=async()=>{if(WB.ST?.running)return;WB.libStop();await WB.api('/api/reset',{});WB.LV=null;WB.lvFor=null;WB.L.cur=null;WB.L.open=new Set();WB.L.sel=null;
 WB.ST=await WB.api('/api/state');WB.render()};
WB.syncLib=async force=>{if(!WB.isLib())return;const S=WB.ST||{};
 const sig=[S.gen,S.lib_cur,(S.lib||[]).length,(S.steps||[]).map(s=>s.rc).join(','),S.running].join('|');
 if(!force&&WB.lvFor===sig)return;WB.lvFor=sig;
 if(!(S.lib||[]).length){WB.LV=null;return}
 try{WB.LV=await WB.api('/api/libview')}catch(e){WB.LV={none:true,why:String(e)}}
 if(WB.LV&&WB.LV.cur!==WB.L.cur){WB.L.cur=WB.LV.cur;WB.L.i=0;WB.L.mode='step';WB.L.sel=null;WB.libStop()}
 const N=(curDoc()?.steps||[]).length;if(WB.L.i>=N)WB.L.i=Math.max(0,N-1)};

// ---------------------------------------------------------------- 첫 화면 — 견본 목록(올리기 없이)
WB.sampleList=(added)=>`<div class="samples">${WB.SAMPLES.map(s=>{const done=added.includes(s.id);
 return `<button type="button" class="smp ${done?'done':''}" data-smp="${esc(s.id)}" ${WB.ST?.running?'disabled':''}>
  <span class="nm"><b>${esc(s.name)}</b><span class="badge2 ${s.kind==='등록'?'reg':'ing'}">${esc(s.kind)}</span><span class="form">${esc(WB.FORM_KO[s.form]||s.form)}</span></span>
  <span class="what">${esc(s.what)}</span><span class="file">${esc(s.file)}${done?' · 넣음':''}</span></button>`}).join('')}</div>`;
WB.bindSamples=root=>root.querySelectorAll('[data-smp]').forEach(b=>b.onclick=()=>WB.libAdd(b.dataset.smp));
const _shelf=WB.renderShelf;
WB.renderShelf=()=>{_shelf();const added=WB.isLib()?(WB.ST?.lib||[]).map(x=>x.id):[];
 const sec=document.createElement('section');sec.className='libshelf';
 sec.innerHTML=`<h2>견본 하나씩 넣어 보기 <small>레포 안 시험 견본 ${WB.SAMPLES.length}개 — 올리기 없이 골라서 넣습니다</small></h2>
  <p class="what">하나를 고르면 그 파일만 원본 CLI 순서 그대로 돌고, 결과가 한 그래프에 쌓입니다. 「등록」은 형식이 아직 없어 등록부터 하는 견본, 「인입」은 이미 있는 형식으로 바로 넣는 견본입니다.${added.length?` 지금 세계에 ${added.length}개를 넣었습니다 — <a href="#wb_lib" id="libgo">결과 보기</a>`:''}</p>
  ${WB.sampleList(added)}`;
 const sh=$('shelf');sh.insertBefore(sec,sh.firstChild);WB.bindSamples(sec);
 const g=sec.querySelector('#libgo');if(g)g.onclick=e=>{e.preventDefault();WB.UI.screen='work';location.hash='wb_lib';WB.render()}};

// ---------------------------------------------------------------- 걸기(공통 틀에)
const _render=WB.render, _H=WB.H, _kind=WB.kind, _views=WB.syncViews, _boot=WB.boot, _sgrid=WB.syncGrid;
WB.H=()=>WB.libOn()?WB.LIBCLICK:_H();
WB.kind=()=>{if(WB.libOn()){const f=sampleOf(WB.ST?.lib_cur)?.form;return f==='ppt'?'ppt':f==='prose'||f==='word'?'prose':'table'}return _kind()};
WB.syncViews=async()=>{if(WB.isLib())return WB.syncLib();return _views()};
WB.syncGrid=async()=>{const S=WB.ST;if(WB.isLib()&&S&&WB.gridFor!==S.flow+'|'+S.gen+'|'+S.doc+'|'+(S.custom?.file||''))WB.lvFor=null;return _sgrid()};
WB.boot=async()=>{try{WB.SAMPLES=(await WB.api('/api/samples')).samples||[]}catch(e){WB.SAMPLES=[]}return _boot()};
WB.render=()=>{const on=WB.libOn();$('lib').hidden=!on;
 if(!on)return _render();
 $('shelf').hidden=true;$('work').hidden=true;$('docname').textContent='견본 하나씩 넣어 보기';$('steps').innerHTML='';$('hold').hidden=true;
 WB.renderLibBar();WB.renderLib();WB.renderDetail()};

WB.renderLibBar=()=>{const S=WB.ST, run=S.running, cur=sampleOf(S.lib_cur), last=(S.lib||[]).slice(-1)[0];
 const st=!(S.lib||[]).length?'견본을 고릅니다':run?`${sampleOf(last?.id)?.name||''} 넣는 중 — 시스템이 처리하는 중`:S.rc&&S.rc!==0?`${sampleOf(last?.id)?.name||''} — 시스템이 멈춤(끝 코드 ${S.rc})`:`${cur?.name||''} — 끝`;
 $('bar').innerHTML=`<span class="now">${esc(st)}</span><span class="ev"></span>${WB.modeChip()}`};

// ---------------------------------------------------------------- 견본 띠(위) — 넣은 차례 · 새로 더한 수 · 고르기 · 더 넣기 · 처음부터 다시
WB.libStrip=()=>{const S=WB.ST, L=LV(), info={};for(const x of L.samples||[])info[x.id]=x;
 const chips=(S.lib||[]).map(x=>{const s=sampleOf(x.id)||{}, v=info[x.id]||{}, on=x.id===S.lib_cur;
  const rc=(S.steps||[]).slice(x.from,x.to).map(t=>t.rc), run=rc.some(r=>r==null)&&S.running, bad=rc.find(r=>r!=null&&r!==0);
  const tail=run?'넣는 중':bad!=null?`멈춤`:`노드 +${v.new_nodes??'?'} · 관계 +${v.new_edges??'?'}`;
  return `<button type="button" class="lchip ${on?'on':''} ${bad!=null?'bad':''}" data-pick="${esc(x.id)}"><i>${x.n}</i><b>${esc(s.name||x.id)}</b><span class="badge2 ${s.kind==='등록'?'reg':'ing'}">${esc(s.kind||'')}</span><span>${esc(tail)}</span></button>`}).join('<span class="arrow">→</span>');
 const added=(S.lib||[]).map(x=>x.id);
 return `<div class="lstrip"><span class="ttl">넣은 차례</span>${chips||'<span class="small">아직 없음</span>'}
  <span class="sp"></span>
  <select id="lmore" ${S.running?'disabled':''}><option value="">견본 더 넣기…</option>${WB.SAMPLES.map(s=>`<option value="${esc(s.id)}">${esc(s.name)} · ${esc(s.kind)}${added.includes(s.id)?' (넣음)':''}</option>`).join('')}</select>
  <button type="button" class="mini" id="lreset" ${S.running?'disabled':''} title="이 세계를 처음 상태(골격만)로 되돌립니다 — 넣은 견본은 모두 빠집니다">처음부터 다시</button></div>`};

// ---------------------------------------------------------------- 견본 화면 전체
WB.renderLib=()=>{const S=WB.ST, R=$('lib');
 if(!(S.lib||[]).length){R.innerHTML=`${WB.libStrip()}<div class="lempty"><h2>넣을 견본을 고릅니다</h2><p class="what">세계는 지금 골격만 있는 처음 상태입니다. 하나를 고르면 그 파일만 돌고, 다음 견본은 그 위에 쌓입니다.</p>${WB.sampleList([])}</div>`;
  WB.bindStrip(R);WB.bindSamples(R);return}
 const run=S.running, cur=sampleOf(S.lib_cur)||{}, info=(LV().samples||[]).find(x=>x.id===S.lib_cur)||{};
 const lastLib=(S.lib||[]).find(x=>x.id===S.lib_cur), rcs=lastLib?(S.steps||[]).slice(lastLib.from,lastLib.to).map(t=>t.rc):[], bad=rcs.find(r=>r!=null&&r!==0);
 const cmds=(info.cmds||[]).map(c=>'python run.py '+c.replace(/\S*\/gen\//g,'<작업 자리>/')+' --io json --by 작업대').join('\n');
 const head=`<div class="lhead"><b>${esc(cur.name||'')}</b> <span class="small">${esc(cur.file||'')} · ${esc(WB.FORM_KO[cur.form]||'')} · ${esc(cur.kind||'')}</span>
  <span class="small">${esc(cur.what||'')}</span>
  <details class="cmds"><summary>원본 CLI와 같은 명령</summary><pre>${esc(cmds)}</pre></details></div>`;
 const why=bad!=null?`<div class="lbad"><b>이 견본은 시스템이 멈췄습니다(끝 코드 ${bad}).</b> ${esc(WB.stopWhy())}</div>`:'';
 R.innerHTML=`${WB.libStrip()}${head}${why}<div class="lgrid"><section id="lsrc"></section><section id="lgraph"></section><section id="lside"></section></div>`;
 WB.bindStrip(R);
 if(run&&!LV().docs){$('lgraph').innerHTML='<div class="pane">시스템이 처리하는 중…</div>'}
 WB.renderLibSrc();WB.renderGraph();WB.renderSide()};
WB.stopWhy=()=>{const sc=WB.ST?.screen||[];for(let i=sc.length-1;i>=0&&i>sc.length-40;i--){const t=String(sc[i]).trim();if(/보류|중복|실패|오류|없다|않는다|않음|거부|중단/.test(t))return t.replace(/^[\s>|·•-]+/,'').slice(0,200)}
 return '까닭은 「상세 보기」의 시스템 줄에 있습니다.'};
WB.bindStrip=R=>{R.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>WB.libPick(b.dataset.pick));
 const m=R.querySelector('#lmore');if(m)m.onchange=()=>{if(m.value)WB.libAdd(m.value)};
 const x=R.querySelector('#lreset');if(x)x.onclick=WB.libReset};

// ---------------------------------------------------------------- 단계(되감기) 셈
const steps=()=>curDoc()?.steps||[];
const rows=()=>curDoc()?.rows||[];
WB.firstStep=()=>{const m={};steps().forEach((s,i)=>{for(const id of s.nodes||[])if(!(id in m))m[id]=i});return m};
WB.visible=()=>{const N=LV().nodes||[];if(WB.L.mode!=='step')return new Set(N.map(n=>n.id));
 const fs=WB.firstStep(), i=WB.L.i, cur=WB.ST.lib_cur, last=i>=steps().length-1;
 return new Set(N.filter(n=>n.added_by!==cur?true:(n.id in fs?fs[n.id]<=i:last)).map(n=>n.id))};
WB.stepNow=()=>WB.L.mode==='step'?steps()[WB.L.i]||null:null;
WB.libStop=()=>{if(WB.L.play){clearInterval(WB.L.play);WB.L.play=null}};
WB.libGo=i=>{const N=steps().length;if(!N)return;WB.L.mode='step';WB.L.i=Math.max(0,Math.min(N-1,i));WB.L.sel=null;
 const s=steps()[WB.L.i];WB.litAt(s?.at);WB.render()};
WB.libPlay=()=>{if(WB.L.play){WB.libStop();WB.render();return}
 if(WB.L.i>=steps().length-1)WB.L.i=-1;
 WB.L.play=setInterval(()=>{if(WB.L.i>=steps().length-1){WB.libStop();WB.render();return}WB.libGo(WB.L.i+1)},WB.L.speed);WB.libGo(WB.L.i+1)};
// 원문 자리로 — 표는 그 행(그 칸), PPT는 그 쪽(그 상자)
WB.litAt=a=>{if(!a)return;const G=WB.GRID;
 if(a.sheet!=null&&G?.sheets){const i=G.sheets.findIndex(s=>s.name===a.sheet);if(i>=0)WB.UI.sheet=i;WB.UI.lit=(a.col||'A')+a.r1;WB.UI.scroll=true}
 else if(a.slide!=null){WB.UI.lit=a.part||null;WB.UI.litSlide=a.slide;WB.UI.scroll=true}};

// ---------------------------------------------------------------- 원문(왼쪽) — 지금 단계 행 · 판정 표시 · 눌러서 근거
const VCLS={match:'v-match',anchor:'v-match',attached:'v-match',new:'v-new',created:'v-new',auto:'v-new',hold:'v-hold',held:'v-hold',uncertain:'v-unc'};
const vcls=r=>r.hold?'v-hold':VCLS[r.verdict]||(/새/.test(r.verdict_ko||'')?'v-new':/보류/.test(r.verdict_ko||'')?'v-hold':'v-match');
const vtag=r=>r.hold?'보류':r.verdict==='anchor'?'공정':/새/.test(r.verdict_ko||'')?'새로':r.verdict==='attached'?'글':/보류/.test(r.verdict_ko||'')?'보류':'붙음';
WB.libMark=(sh)=>{const d=curDoc();if(!d)return{};const R=rows(), S=steps(), now=WB.stepNow(), M={rows:{},cells:{},cols:{},legend:''};
 const hdr=d.header?.[sh.name];if(hdr){for(const [f,C] of Object.entries(hdr.cols||{}))M.cols[C]={tag:WB.fieldLabel(f),cls:'lcol'};M.rows[hdr.row]={cls:'lhdr',tag:'머리'}}
 const upto=WB.L.mode==='step'?WB.L.i:S.length-1;
 S.forEach((s,j)=>{if(j>upto||s.at?.sheet!==sh.name)return;const cur=now&&j===WB.L.i;
  for(let r=s.at.r1;r<=s.at.r2;r++)M.rows[r]={...(M.rows[r]||{}),cls:cur?'lstep':'ldone',band:cur?'#e8a400':'var(--acc)',title:`${j+1}단계`};
  for(const k of s.rows){const x=R[k];if(!x?.at?.col)continue;const A=x.at.col+x.at.r1;M.cells[A]={cls:cur?vcls(x):'',badge:cur?vtag(x):'',title:`${x.label||x.field}: ${x.why||''}`}}});
 M.legend=WB.L.mode==='step'?`<span class="lg"><i style="background:#e8a400"></i>지금 단계</span><span class="lg"><i style="background:var(--acc)"></i>지난 단계</span>`:'<span class="lg"><i style="background:var(--acc)"></i>처리한 행</span>';
 return M};
WB.fieldLabel=f=>{const r=rows().find(x=>x.field===f);return r?.label||f};
WB.libSlideMark=(s)=>{const d=curDoc();if(!d)return{};const S=steps(), now=WB.stepNow(), upto=WB.L.mode==='step'?WB.L.i:S.length-1, R=rows();
 const mine=S.map((x,j)=>[x,j]).filter(([x,j])=>j<=upto&&x.at?.slide===s.index);if(!mine.length)return{cls:'ldim'};
 const cur=mine.some(([x,j])=>now&&j===WB.L.i), M={shapes:{},cur,cls:cur?'lstep':'ldone',side:''};
 const rs=mine.flatMap(([x])=>x.rows.map(k=>R[k])).filter(Boolean);
 for(const x of rs)if(x.at?.part)M.shapes[x.at.part]={cls:vcls(x),badge:vtag(x)};
 M.side=`<ul class="lsl">${rs.slice(0,8).map(x=>`<li><span class="badge3 ${vcls(x)}">${vtag(x)}</span>${esc(x.label||x.field)}: ${esc(x.surface||x.canonical||'')}</li>`).join('')}${rs.length>8?`<li class="small">…외 ${rs.length-8}</li>`:''}</ul>`;
 return M};
WB.renderLibSrc=()=>{const L=$('lsrc'), G=WB.GRID;if(!L)return;
 if(!G){L.innerHTML='<div class="pane">원문을 읽는 중…</div>';return}
 if(G.none||G.error){L.innerHTML=`<div class="pane"><b>원문 없음</b><p class="small">${esc(G.note||G.error||'')}</p></div>`;return}
 const sm=WB.marks, ss=WB.slideMarks;WB.marks=[WB.libMark];WB.slideMarks=[WB.libSlideMark];
 try{if(G.slides)WB.renderSlides(L);else if(G.paragraphs)WB.renderLibParas(L);else if(G.sheets)WB.renderSheets(L)}finally{WB.marks=sm;WB.slideMarks=ss}
 if(G.slides&&WB.UI.litSlide&&WB.UI.scroll!==false){const el=L.querySelector('#sl'+WB.UI.litSlide);if(el)el.scrollIntoView({block:'center'});WB.UI.litSlide=null}};
// Word 산문 — 문단 줄(번호 · 글). 단계의 문단 범위에 띠, 지금 단계 줄의 판정 표시. 문단을 누르면 그 자리의 근거
WB.renderLibParas=L=>{const G=WB.GRID, ps=G.paragraphs||[], S=steps(), R=rows(), now=WB.stepNow(), upto=WB.L.mode==='step'?WB.L.i:S.length-1;
 const sheet=(S.find(s=>s.at?.para)||{}).at?.sheet||'본문', mk={};
 S.forEach((s,j)=>{if(j>upto||!s.at?.para)return;const cur=now&&j===WB.L.i;
  for(let r=s.at.r1;r<=s.at.r2;r++)mk[r]={cls:cur?'lstep':'ldone',badges:[]};
  if(cur)mk[s.at.r1].badges=s.rows.map(k=>R[k]).filter(Boolean).map(x=>`<span class="badge3 ${vcls(x)}" title="${esc((x.label||x.field)+': '+(x.why||''))}">${vtag(x)}</span>`)});
 const lit=WB.L.sel?.t==='loc'&&WB.L.sel.q.para?WB.L.sel.q.r:null;
 L.innerHTML=`${WB.fileBar(WB.L.mode==='step'?' <span class="lg"><i style="background:#e8a400"></i>지금 단계</span> <span class="lg"><i style="background:var(--acc)"></i>지난 단계</span>':'')}
  <div class="gridwrap"><table class="g lparas">${ps.map(p=>{const m=mk[p.index]||{}, h=p.outline!=null;
   return `<tr class="${m.cls||''}" data-para="${p.index}"><td class="rn">${esc(p.index??'')}</td><td class="${h?'ph':''} ${lit===p.index?'lit':''}">${(m.badges||[]).join('')}${p.kind==='table'||p.rows?esc((p.rows||[]).map(r=>(r||[]).join(' | ')).join(' / ')):esc(p.text)}</td></tr>`}).join('')}</table></div>`;
 L.querySelectorAll('tr[data-para]').forEach(tr=>tr.onclick=()=>WB.selLoc({sheet,r:+tr.dataset.para,para:true}));
 if(WB.UI.scroll){const el=L.querySelector('tr.lstep')||L.querySelector(`tr[data-para="${lit}"]`);if(el)el.scrollIntoView({block:'center'});WB.UI.scroll=false}};
// 원문 클릭 — 그 자리의 기록(근거)
WB.LIBCLICK={
 row:(r)=>WB.selLoc({sheet:WB.sheetNow()?.name,r}),
 cell:(A)=>{const p=WB.addr(A);WB.selLoc({sheet:WB.sheetNow()?.name,r:p.r,col:WB.colName(p.c)})},
 shape:(slide,id)=>WB.selLoc({slide,part:id}),
};
WB.selLoc=q=>{const S=steps();
 const hit=j=>{const a=S[j].at||{};return q.slide!=null?a.slide===q.slide:a.sheet===q.sheet&&a.r1<=q.r&&q.r<=a.r2};
 const j=S.findIndex((s,k)=>hit(k));
 if(j>=0&&WB.L.mode==='step')WB.L.i=j;
 WB.L.sel={t:'loc',q};WB.L.tab='why';WB.UI.lit=q.slide!=null?q.part:(q.col||'A')+q.r;WB.render()};

// ---------------------------------------------------------------- 묶음 그래프(가운데) — 공정 묶음 · 크기 = 연결 수 · 눌러서 펼침 · 자리 고정(떨림 없음)
WB.layout=()=>{const L=LV(), G=L.groups||[], N=L.nodes||[], E=L.edges||[];const key=G.map(g=>g.id+':'+g.n).join(',')+'|'+N.length;
 if(WB._lay?.key===key)return WB._lay;
 const byG={};for(const n of N)(byG[n.group]=byG[n.group]||[]).push(n);
 const adj={};for(const e of E){(adj[e.src]=adj[e.src]||[]).push(e.dst);(adj[e.dst]=adj[e.dst]||[]).push(e.src)}
 const SP=30, nr=n=>Math.min(16,4+2.2*Math.sqrt(n.degree||0));
 const root=G.find(g=>/맨 위/.test(g.name)), ring=G.filter(g=>g!==root);
 const rad={};for(const g of G)rad[g.id]=Math.max(40,SP*Math.sqrt((byG[g.id]||[]).length)+22);
 const gap=40, circ=ring.reduce((a,g)=>a+2*rad[g.id]+gap,0), R=Math.max(circ/(2*Math.PI),(root?rad[root.id]:0)+Math.max(0,...ring.map(g=>rad[g.id]))+gap);
 const gpos={};if(root)gpos[root.id]={x:0,y:0};
 let a=-Math.PI/2;for(const g of ring){const w=(2*rad[g.id]+gap)/circ*2*Math.PI;a+=w/2;gpos[g.id]={x:R*Math.cos(a),y:R*Math.sin(a)};a+=w/2}
 const pos={};
 for(const g of G){const ns=byG[g.id]||[], c=gpos[g.id];if(!ns.length)continue;
  // 묶음 중심(공정)에서 가까운 차례 — 중심 · 그 이웃 · 그다음
  const dep={}, q=[g.center];dep[g.center]=0;const ids=new Set(ns.map(n=>n.id));
  while(q.length){const x=q.shift();for(const y of adj[x]||[])if(ids.has(y)&&!(y in dep)){dep[y]=dep[x]+1;q.push(y)}}
  const ord=[...ns].sort((p,r)=>((dep[p.id]??9)-(dep[r.id]??9))||((r.degree||0)-(p.degree||0))||String(p.name).localeCompare(String(r.name)));
  ord.forEach((n,k)=>{const rr=k?SP*Math.sqrt(k+.4):0, th=k*2.39996;pos[n.id]={x:c.x+rr*Math.cos(th),y:c.y+rr*Math.sin(th),r:nr(n)}})}
 const ext=R+Math.max(60,...G.map(g=>rad[g.id]))+30;
 WB._lay={key,gpos,rad,pos,ext};WB.L.userView=false;return WB._lay};
WB.renderGraph=()=>{const P=$('lgraph');if(!P)return;const L=LV();if(!L.nodes){P.innerHTML=`<div class="pane">${esc(L.why||'결과를 읽는 중…')}</div>`;return}
 const Y=WB.layout(), vis=WB.visible(), cur=WB.ST.lib_cur, now=WB.stepNow(), nb=nodeBy(), gb=groupBy();
 const nowIds=new Set(now?.nodes||[]), sel=WB.L.sel, selIds=new Set(sel?.t==='node'?[sel.id]:sel?.t==='edge'?[sel.src,sel.dst]:sel?.t==='loc'?WB.locRows(sel.q).map(x=>x.node_id).filter(Boolean):[]);
 const auto=new Set();for(const id of [...nowIds,...selIds]){const n=nb[id];if(n)auto.add(n.group)}
 const open=g=>WB.L.open.has(g)||auto.has(g);
 const vN=(L.nodes||[]).filter(n=>vis.has(n.id));
 const cnt={};for(const n of vN){const c=cnt[n.group]=cnt[n.group]||{n:0,mine:0,deg:0,now:0};c.n++;c.deg+=n.degree||0;if(n.added_by===cur)c.mine++;if(nowIds.has(n.id))c.now++}
 const at=id=>{const n=nb[id];if(!n||!vis.has(id))return null;return open(n.group)?{...Y.pos[id],k:id}:{...Y.gpos[n.group],k:'g:'+n.group}};
 // 엣지 — 펼친 묶음은 노드끼리, 접힌 묶음은 묶음끼리 합쳐서
 const agg={}, lines=[];
 for(const e of L.edges||[]){const p=at(e.src), q=at(e.dst);if(!p||!q||p.k===q.k)continue;
  const hot=(nowIds.has(e.src)&&nowIds.has(e.dst))||(sel?.t==='edge'&&sel.key===e.key)||(selIds.has(e.src)&&selIds.has(e.dst));
  if(p.k.startsWith('g:')||q.k.startsWith('g:')){const k=[p.k,q.k].sort().join('~');const x=agg[k]=agg[k]||{p,q,n:0,mine:0,hot:false};x.n++;if(e.added_by===cur)x.mine++;x.hot=x.hot||hot}
  else lines.push({p,q,e,hot,mine:e.added_by===cur})}
 let s='';
 for(const g of L.groups||[]){const c=Y.gpos[g.id];if(!c||!open(g.id))continue;s+=`<circle class="ghalo" cx="${c.x}" cy="${c.y}" r="${Y.rad[g.id]}"/><text class="glab" x="${c.x}" y="${c.y-Y.rad[g.id]-6}" text-anchor="middle" data-g="${esc(g.id)}">${esc(g.name)} ▾</text>`}
 for(const x of Object.values(agg))s+=`<line class="eg ${x.mine?'mine':''} ${x.hot?'hot':''}" x1="${x.p.x}" y1="${x.p.y}" x2="${x.q.x}" y2="${x.q.y}" stroke-width="${Math.min(7,1+Math.log2(x.n+1)*1.3)}"><title>${x.n}개 관계</title></line>`;
 for(const l of lines)s+=`<line class="e ${l.e.status==='seed'?'seed':''} ${l.mine?'mine':''} ${l.hot?'hot':''}" x1="${l.p.x}" y1="${l.p.y}" x2="${l.q.x}" y2="${l.q.y}" data-e="${esc(l.e.key)}"><title>${esc(nb[l.e.src]?.short)} —${esc(WB.relKo(l.e.rel))}→ ${esc(nb[l.e.dst]?.short)}</title></line>`;
 for(const g of L.groups||[]){const c=Y.gpos[g.id], k=cnt[g.id];if(!c||!k||open(g.id))continue;const r=Math.min(Y.rad[g.id]-2,12+3.2*Math.sqrt(k.deg));
  s+=`<g class="gb ${k.mine?'mine':''} ${k.now?'now':''}" data-g="${esc(g.id)}"><circle cx="${c.x}" cy="${c.y}" r="${r}"/><text x="${c.x}" y="${c.y}" dy=".35em" text-anchor="middle" class="gn">${k.n}</text>
   <text x="${c.x}" y="${c.y+r}" dy="1.2em" text-anchor="middle" class="gname">${esc(g.name)}</text>${k.mine?`<text x="${c.x}" y="${c.y+r}" dy="2.6em" text-anchor="middle" class="gnew">이 견본 +${k.mine}</text>`:''}<title>${esc(g.name)} — 노드 ${k.n} · 연결 ${k.deg} · 눌러서 펼침</title></g>`}
 for(const n of vN){if(!open(n.group))continue;const p=Y.pos[n.id];if(!p)continue;const hot=nowIds.has(n.id), sl=selIds.has(n.id), mine=n.added_by===cur;
  const lab=hot||sl||n.category==='Process', nm=String(n.short||''), tx=lab&&!(hot||sl)&&nm.length>9?nm.slice(0,8)+'…':nm;
  s+=`<g class="n ${n.status==='seed'?'seed':'auto'} ${mine?'mine':''} ${hot?'hot':''} ${sl?'sel':''}" data-n="${esc(n.id)}"><circle cx="${p.x}" cy="${p.y}" r="${p.r}"/>${lab?`<text x="${p.x}" y="${p.y-p.r-3}" text-anchor="middle" class="${hot||sl?'big':''}">${esc(tx)}</text>`:''}<title>${esc(n.name)} · ${esc(n.cat_ko||n.category||'')} · 연결 ${n.degree} · ${n.status==='seed'?'골격':'새로 생긴 노드'}</title></g>`}
 if(!WB.L.userView){let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;const add=(x,y,r)=>{x0=Math.min(x0,x-r);y0=Math.min(y0,y-r);x1=Math.max(x1,x+r);y1=Math.max(y1,y+r)};
  for(const g of L.groups||[]){const c=Y.gpos[g.id];if(!c||!cnt[g.id])continue;add(c.x,c.y,open(g.id)?Y.rad[g.id]+22:Math.min(Y.rad[g.id],12+3.2*Math.sqrt(cnt[g.id].deg))+34)}
  const m=20;WB.L.view={x:x0-m,y:y0-m,w:x1-x0+2*m,h:y1-y0+2*m}}
 const V=WB.L.view, total=(L.nodes||[]).length;
 P.innerHTML=`<div class="gtool"><span class="small">노드 ${vN.length}/${total} · 묶음 ${(L.groups||[]).length}${WB.L.mode==='step'?` · ${WB.L.i+1}단계까지`:''}</span>
  <span class="lg"><i class="seed"></i>골격</span><span class="lg"><i class="auto"></i>새로 생긴 노드</span><span class="lg"><i class="mine"></i>이 견본이 더함</span><span class="lg"><i class="hot"></i>지금 단계</span>
  <span class="sp"></span><button type="button" class="mini" id="gall">${WB.L.open.size?'모두 접기':'모두 펼치기'}</button><button type="button" class="mini" id="gfit">처음 자리</button></div>
  <svg id="gsvg" viewBox="${V.x} ${V.y} ${V.w} ${V.h}" preserveAspectRatio="xMidYMid meet">${s}</svg>
  <p class="small gnote">묶음 = 공정(골격 맨 위 공정의 바로 아래)과 거기 이어진 노드 · 원의 크기 = 연결 수. 묶음을 누르면 펼치고, 노드를 누르면 근거를 봅니다. 휠로 확대 · 끌어서 옮김.</p>`;
 const svg=$('gsvg');WB.gk(svg);
 svg.onclick=e=>{if(WB.L.drag?.moved)return;const n=e.target.closest('[data-n]'), g=e.target.closest('[data-g]'), ed=e.target.closest('[data-e]');
  if(n){WB.selNode(n.dataset.n);return}if(ed){WB.selEdge(ed.dataset.e);return}
  if(g){const id=g.dataset.g;WB.L.open.has(id)?WB.L.open.delete(id):WB.L.open.add(id);if(auto.has(id)&&!WB.L.open.has(id))WB.L.sel=null;WB.renderGraph()}};
 svg.onwheel=e=>{e.preventDefault();const V=WB.L.view, f=e.deltaY>0?1.15:1/1.15, rc=svg.getBoundingClientRect(), mx=V.x+(e.clientX-rc.left)/rc.width*V.w, my=V.y+(e.clientY-rc.top)/rc.height*V.h;
  WB.L.view={x:mx-(mx-V.x)*f,y:my-(my-V.y)*f,w:V.w*f,h:V.h*f};WB.L.userView=true;svg.setAttribute('viewBox',`${WB.L.view.x} ${WB.L.view.y} ${WB.L.view.w} ${WB.L.view.h}`);WB.gk(svg)};
 svg.onmousedown=e=>{WB.L.drag={x:e.clientX,y:e.clientY,v:{...WB.L.view},moved:false}};
 svg.onmousemove=e=>{const D=WB.L.drag;if(!D)return;const rc=svg.getBoundingClientRect(), dx=(e.clientX-D.x)/rc.width*D.v.w, dy=(e.clientY-D.y)/rc.height*D.v.h;if(Math.abs(e.clientX-D.x)+Math.abs(e.clientY-D.y)>4)D.moved=true;
  if(D.moved){WB.L.view={...D.v,x:D.v.x-dx,y:D.v.y-dy};WB.L.userView=true;svg.setAttribute('viewBox',`${WB.L.view.x} ${WB.L.view.y} ${WB.L.view.w} ${WB.L.view.h}`)}};
 svg.onmouseup=svg.onmouseleave=()=>{setTimeout(()=>{WB.L.drag=null},0)};
 $('gall').onclick=()=>{if(WB.L.open.size)WB.L.open.clear();else for(const g of L.groups||[])WB.L.open.add(g.id);WB.renderGraph()};
 $('gfit').onclick=()=>{WB.L.userView=false;WB.renderGraph()}};
// 화면 1px당 그래프 길이 — 글자 · 선 굵기를 확대와 상관없이 같은 크기로
WB.gk=svg=>{const rc=svg.getBoundingClientRect(), V=WB.L.view;if(!rc.width)return;svg.style.setProperty('--k',Math.max(V.w/rc.width,V.h/rc.height).toFixed(3))};
WB.selNode=id=>{const n=nodeBy()[id];WB.L.sel={t:'node',id};WB.L.tab='why';
 const loc=(n?.prov||[]).map(p=>String(p).split('#')).find(([d])=>d===curDoc()?.doc_id);if(loc)WB.litLoc(loc[1]);WB.render()};
WB.selEdge=key=>{const e=(LV().edges||[]).find(x=>x.key===key);if(!e)return;WB.L.sel={t:'edge',key,src:e.src,dst:e.dst};WB.L.tab='why';
 const loc=(e.prov||[]).map(p=>String(p).split('#')).find(([d])=>d===curDoc()?.doc_id);if(loc)WB.litLoc(loc[1]);WB.render()};
WB.litLoc=loc=>{const r=rows().find(x=>x.locator===loc);if(r)WB.litAt(r.at);else{const m=/^(.*)!R(\d+)/.exec(loc||''), s=/슬라이드 (\d+)|^S(\d+)/.exec(loc||'');if(m)WB.litAt({sheet:m[1],r1:+m[2],r2:+m[2]});else if(s)WB.litAt({slide:+(s[1]||s[2])})}};

// ---------------------------------------------------------------- 오른쪽 — 단계 · 근거 · 노드 표 · 관계 표
WB.renderSide=()=>{const P=$('lside');if(!P)return;const d=curDoc(), T=WB.L.tab;
 const tabs=[['step','단계'],['why','근거'],['nodes','노드 표'],['edges','관계 표']];
 P.innerHTML=`<div class="ltabs">${tabs.map(([k,t])=>`<span data-tab="${k}" class="${k===T?'on':''}">${t}</span>`).join('')}</div><div class="lbody" id="lbody"></div>`;
 P.querySelectorAll('[data-tab]').forEach(t=>t.onclick=()=>{WB.L.tab=t.dataset.tab;WB.renderSide()});
 const B=$('lbody');
 if(!d){B.innerHTML=`<p class="small">${WB.ST.running?'시스템이 처리하는 중입니다.':'이 견본의 처리 기록이 없습니다.'}</p>`;return}
 B.innerHTML=T==='step'?WB.stepHtml():T==='why'?WB.whyHtml():T==='nodes'?WB.nodeTable():WB.edgeTable();
 WB.bindSide(B)};
WB.bindSide=B=>{
 B.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>{const v=b.dataset.go;WB.libStop();
  if(v==='prev')WB.libGo(WB.L.i-1);else if(v==='next')WB.libGo(WB.L.i+1);else if(v==='play')WB.libPlay();
  else if(v==='result'){WB.L.mode='result';WB.L.sel=null;WB.render()}else if(v==='steps'){WB.libGo(0)}});
 const sp=B.querySelector('#lspeed');if(sp)sp.onchange=()=>{WB.L.speed=+sp.value;if(WB.L.play){WB.libStop();WB.libPlay()}};
 const rg=B.querySelector('#lrange');if(rg)rg.oninput=()=>{WB.libStop();WB.libGo(+rg.value)};
 B.querySelectorAll('[data-node]').forEach(b=>b.onclick=e=>{e.stopPropagation();WB.selNode(b.dataset.node)});
 B.querySelectorAll('[data-edge]').forEach(b=>b.onclick=()=>WB.selEdge(b.dataset.edge));
 B.querySelectorAll('[data-row]').forEach(b=>b.onclick=()=>{const x=rows()[+b.dataset.row];if(!x)return;WB.L.sel={t:'row',k:+b.dataset.row};WB.L.tab='why';WB.litAt(x.at);WB.render()});
 B.querySelectorAll('[data-loc]').forEach(b=>b.onclick=()=>{WB.litLoc(b.dataset.loc);WB.render()});
 const f=B.querySelector('#lfilt');if(f)f.onchange=()=>{WB.L.filt=f.value;WB.renderSide()}};
const rowLine=(x)=>`<li class="lrow" data-row="${x.k}"><span class="badge3 ${vcls(x)}">${vtag(x)}</span><b>${esc(x.label||x.field||'')}</b> ${esc(x.surface??(x.role==='content'?'(글 조각)':''))}${x.node_id&&x.canonical?` → <a data-node="${esc(x.node_id)}">${esc(String(x.canonical).split('::').pop())}</a>`:''}</li>`;
WB.stepHtml=()=>{const S=steps(), d=curDoc(), N=S.length;
 if(WB.L.mode!=='step'){const r=d.result||{}, q=d.queue||[];
  const keys=['값','사전 연결','경로 연결','LLM 연결','새 노드','불확실'];
  return `<div class="acts">${WB.btn('단계별로 다시 보기','data-go="steps"','go')}</div>
   <h3 class="lh">이 견본이 낸 결과</h3>${d.has_log?`<div class="kv">${keys.filter(k=>r[k]!=null).map(k=>`<span><b>${esc(r[k])}</b>${esc(k)}</span>`).join('')}</div>`:'<p class="small">처리 기록 없음</p>'}
   ${r['보류']&&Object.keys(r['보류']).length?`<p class="small">보류: ${Object.entries(r['보류']).map(([k,v])=>`${esc(k)} ${v}`).join(' · ')}</p>`:''}
   <h3 class="lh">나중에 볼 것 ${q.length}</h3><ul class="lq">${q.slice(0,40).map(x=>`<li data-loc="${esc(x.locator||'')}"><b>${esc(x.kind_ko||x.kind)}</b> ${esc(x.reason||'')} <span class="small">${esc(x.locator||'')}</span></li>`).join('')}</ul>
   <details class="raw"><summary>원본 기록 보기(결과 요약)</summary><pre>${esc(JSON.stringify(r,null,1))}</pre></details>`}
 if(!N)return '<p class="small">원본 기록에 단계가 없습니다.</p>';
 const s=S[WB.L.i], R=rows(), mine=s.rows.map(k=>R[k]).filter(Boolean), nb=nodeBy();
 const newN=(s.nodes||[]).filter(id=>WB.firstStep()[id]===WB.L.i&&nb[id]?.added_by===WB.ST.lib_cur);
 return `<div class="lplay">
   ${WB.btn('◀ 이전','data-go="prev" '+(WB.L.i<=0?'disabled':''))}${WB.btn(WB.L.play?'❚❚ 멈춤':'▶ 자동 재생','data-go="play"','go')}${WB.btn('다음 ▶','data-go="next" '+(WB.L.i>=N-1?'disabled':''))}
   <select id="lspeed" title="자동 재생 속도"><option value="2000" ${WB.L.speed==2000?'selected':''}>느리게</option><option value="1000" ${WB.L.speed==1000?'selected':''}>보통</option><option value="400" ${WB.L.speed==400?'selected':''}>빠르게</option></select>
   ${WB.btn('결과로 바로','data-go="result"','mini')}</div>
  <input type="range" id="lrange" min="0" max="${N-1}" value="${WB.L.i}">
  <h3 class="lh">${WB.L.i+1} / ${N}단계 — ${esc(atText(s.at))}${s.again?' <span class="small">(같은 자리 다시)</span>':''}</h3>
  <p class="small">원문 이 자리에서 값 ${mine.length}개를 읽어 ${newN.length?`새 노드 ${newN.length}개를 만들고 `:''}${s.links.length?`관계 ${s.links.length}개를 이었습니다`:'노드에 붙였습니다'}${s.held?` · 보류 ${s.held}`:''}.</p>
  <ul class="lrows">${mine.map(rowLine).join('')}</ul>
  ${s.links.length?`<h3 class="lh">이은 관계</h3><ul class="llinks">${s.links.map(l=>`<li><a data-node="${esc(l.src)}">${esc(String(nb[l.src]?.short||''))}</a> —${esc(WB.relKo(l.rel))}→ <a data-node="${esc(l.other_id||'')}">${esc(String(l.other||'').split('::').pop())}</a></li>`).join('')}</ul>`:''}
  <p class="small">줄을 누르면 근거(원문 값 → 찾은 후보 → 고른 노드 → 고른 이유)가 열립니다.</p>`};
WB.cellText=a=>{if(!a?.col||a.sheet==null)return null;const sh=(WB.GRID?.sheets||[]).find(s=>s.name===a.sheet);return sh?.cells?.[a.col+a.r1]??null};
// 근거 — 원문 값 → 찾은 후보 → 고른 노드 → 고른 이유(원본 기록에 있는 것만)
WB.locRows=q=>rows().filter(x=>{const a=x.at||{};if(q.slide!=null)return a.slide===q.slide&&(!q.part||!a.part||a.part===q.part);return a.sheet===q.sheet&&a.r1<=q.r&&q.r<=a.r2&&(!q.col||!a.col||a.col===q.col)});
WB.chain=x=>{const nb=nodeBy(), n=nb[x.node_id];
 const cand=[];if(x.scope)cand.push(`범위 「${esc(x.scope)}」 안에서`);
 for(const [k,t] of [['nearest','가까운 이름'],['emb_top','뜻이 가까운 것'],['narrow','좁힌 후보']]){const v=x[k];if(v&&(Array.isArray(v)?v.length:true))cand.push(`${t}: ${esc((Array.isArray(v)?v:[v]).slice(0,5).map(y=>typeof y==='object'?(y.canonical||y.name||y.c||JSON.stringify(y)):y).join(' · '))}`)}
 const cellTxt=WB.cellText(x.at), ditto=cellTxt!=null&&x.surface!=null&&String(cellTxt).trim()!==String(x.surface).trim()?` <span class="small">(칸 글 「${esc(String(cellTxt).slice(0,40))}」을 시스템이 「${esc(x.surface)}」로 읽음)</span>`:'';
 const chunk=x.role==='content'?(curDoc()?.chunks||[]).find(c=>c.locator===x.locator&&(c.field===x.field||c.field===x.label)):null;
 return `<div class="chain">
  <div class="c1"><span class="k">원문 값</span><span><b>${esc(x.label||x.field||'')}</b> ${x.surface!=null?`「${esc(x.surface)}」`:chunk?`「${esc(String(chunk.text).slice(0,120))}」`:'(값 없음 — 글로 붙음)'} <a class="small" data-loc="${esc(x.locator)}">${esc(atText(x.at))}</a>${ditto}</span></div>
  <div class="c2"><span class="k">찾은 후보</span><span>${esc(x.path_ko||x.path||'')}${x.candidates_n?` · 후보 ${x.candidates_n}개`:''}${x.confidence?` · 확신 ${(+x.confidence).toFixed(2)}`:''}${cand.length?`<br><span class="small">${cand.join('<br>')}</span>`:''}</span></div>
  <div class="c3"><span class="k">고른 노드</span><span>${x.node_id?`<a data-node="${esc(x.node_id)}">${esc(x.canonical||n?.name||'')}</a>`:'(없음)'} <span class="badge3 ${vcls(x)}">${esc(x.verdict_ko||x.verdict||'')}</span>${n?` <span class="small">${esc(n.cat_ko||'')} · ${n.status==='seed'?'골격 노드':'문서에서 생긴 노드'}</span>`:''}${x.queue_ko?`<br><span class="small">나중에 볼 것: ${esc(x.queue_ko)}</span>`:''}${x.hold?`<br><span class="small">보류: ${esc(typeof x.hold==='string'?x.hold:JSON.stringify(x.hold))}</span>`:''}</span></div>
  <div class="c4"><span class="k">고른 이유</span><span>${esc(x.why||'원본 기록 없음')}</span></div>
  ${(x.links||[]).length?`<div class="c5"><span class="k">이은 관계</span><span>${x.links.map(l=>`${l.dir==='←'?'←':''}${esc(WB.relKo(l.rel))}${l.dir==='→'?'→':''} <a data-node="${esc(l.other_id||'')}">${esc(String(l.other||'').split('::').pop())}</a>`).join(' · ')}</span></div>`:''}
  <details class="raw"><summary>원본 기록 보기</summary><pre>${esc(JSON.stringify(x.raw||{},null,1))}</pre></details></div>`};
WB.whyHtml=()=>{const sel=WB.L.sel, nb=nodeBy(), gb=groupBy(), d=curDoc();
 if(!sel)return '<p class="small">원문의 칸 · 행 · 상자나 그래프의 노드를 누르면, 그 자리에서 원문 값 → 찾은 후보 → 고른 노드 → 고른 이유가 여기 보입니다.</p>';
 if(sel.t==='row')return WB.chain(rows()[sel.k]);
 if(sel.t==='loc'){const rs=WB.locRows(sel.q);const q=(d.queue||[]).filter(x=>{const r=rows().find(y=>y.locator===x.locator);return r&&WB.locRows(sel.q).some(y=>y.locator===x.locator)});
  return `<h3 class="lh">${esc(sel.q.slide!=null?`${sel.q.slide}쪽${sel.q.part?' · '+sel.q.part:''}`:sel.q.para?`${sel.q.sheet} ${sel.q.r}번째 문단`:`${sel.q.sheet} ${sel.q.r}행${sel.q.col?' · '+sel.q.col+'열':''}`)}</h3>
   ${rs.length?rs.map(WB.chain).join(''):'<p class="small">이 자리에 원본 기록 없음 — 시스템이 이 자리에서 값을 읽지 않았습니다(머리 · 빈 칸 · 처리 밖).</p>'}
   ${q.length?`<h3 class="lh">나중에 볼 것</h3><ul class="lq">${q.map(x=>`<li><b>${esc(x.kind_ko)}</b> ${esc(x.reason)}</li>`).join('')}</ul>`:''}`}
 if(sel.t==='node'){const n=nb[sel.id];if(!n)return '<p class="small">원본 기록 없음</p>';
  const rs=rows().filter(x=>x.node_id===n.id), es=(LV().edges||[]).filter(e=>e.src===n.id||e.dst===n.id), q=(d.queue||[]).filter(x=>x.node_id===n.id);
  const prov=(n.prov||[]);
  return `<h3 class="lh">${esc(n.short)} <span class="small">${esc(n.name)}</span></h3>
   <div class="kv"><span><b>${esc(n.cat_ko||n.category||'')}</b>종류</span><span><b>${esc(gb[n.group]?.name||'')}</b>묶음</span><span><b>${n.degree}</b>연결 수</span><span><b>${n.status==='seed'?'골격':'새로'}</b>상태</span><span><b>${esc(sampleOf(n.added_by)?.name||(n.status==='seed'?'처음부터':'—'))}</b>넣은 견본</span></div>
   ${(n.aliases||[]).length?`<p class="small">다른 이름: ${esc(n.aliases.join(' · '))}</p>`:''}
   <h3 class="lh">이 문서에서 이 노드를 고른 자리 ${rs.length}</h3>${rs.length?rs.slice(0,6).map(WB.chain).join('')+(rs.length>6?`<p class="small">…외 ${rs.length-6}자리</p>`:''):'<p class="small">이 문서에는 없음(다른 견본이나 골격에서 온 노드)</p>'}
   <h3 class="lh">출처(원문 위치) ${prov.length}</h3><ul class="lq">${prov.slice(0,30).map(p=>{const [doc,loc]=String(p).split('#');return `<li ${doc===d.doc_id?`data-loc="${esc(loc)}"`:''}>${esc(doc)} · ${esc(loc||'')}</li>`}).join('')}</ul>
   <h3 class="lh">관계 ${es.length}</h3><ul class="llinks">${es.map(e=>{const o=e.src===n.id?e.dst:e.src;return `<li data-edge="${esc(e.key)}">${e.src===n.id?'':'← '}${esc(WB.relKo(e.rel))}${e.src===n.id?' →':''} <a data-node="${esc(o)}">${esc(nb[o]?.short||o)}</a> <span class="small">${e.status==='seed'?'골격':esc(sampleOf(e.added_by)?.name||'')}</span></li>`}).join('')}</ul>
   ${q.length?`<h3 class="lh">나중에 볼 것</h3><ul class="lq">${q.map(x=>`<li><b>${esc(x.kind_ko)}</b> ${esc(x.reason)}</li>`).join('')}</ul>`:''}`}
 if(sel.t==='edge'){const e=(LV().edges||[]).find(x=>x.key===sel.key);if(!e)return '<p class="small">원본 기록 없음</p>';
  return `<h3 class="lh"><a data-node="${esc(e.src)}">${esc(nb[e.src]?.short)}</a> —${esc(WB.relKo(e.rel))}→ <a data-node="${esc(e.dst)}">${esc(nb[e.dst]?.short)}</a></h3>
   <div class="kv"><span><b>${esc(e.rel)}</b>관계</span><span><b>${e.status==='seed'?'골격':'새로'}</b>상태</span><span><b>${esc(e.layer||'')}</b>층</span><span><b>${esc(sampleOf(e.added_by)?.name||(e.status==='seed'?'처음부터':'—'))}</b>넣은 견본</span></div>
   <h3 class="lh">출처(원문 위치) ${(e.prov||[]).length}</h3><ul class="lq">${(e.prov||[]).slice(0,30).map(p=>{const [doc,loc]=String(p).split('#');return `<li ${doc===d.doc_id?`data-loc="${esc(loc)}"`:''}>${esc(doc)} · ${esc(loc||'')}</li>`}).join('')||'<li class="small">원본 기록 없음</li>'}</ul>`}
 return ''};
// 표 — 노드 · 관계(출처 행 · 근거와 이어짐)
WB.filtSel=()=>`<select id="lfilt"><option value="cur" ${WB.L.filt==='cur'?'selected':''}>이 견본이 더한 것</option><option value="doc" ${WB.L.filt==='doc'?'selected':''}>이 문서가 닿은 것</option><option value="all" ${WB.L.filt==='all'?'selected':''}>전부</option></select>`;
const pass=x=>WB.L.filt==='all'?true:WB.L.filt==='doc'?x.in_doc:x.added_by===WB.ST.lib_cur;
const firstLoc=x=>{const d=curDoc()?.doc_id;const p=(x.prov||[]).find(p=>String(p).startsWith(d+'#'));return p?String(p).split('#')[1]:''};
WB.nodeTable=()=>{const gb=groupBy(), sel=WB.L.sel, N=(LV().nodes||[]).filter(pass).sort((a,b)=>String(gb[a.group]?.name).localeCompare(String(gb[b.group]?.name))||(b.degree-a.degree));
 return `<div class="ltbar">${WB.filtSel()}<span class="small">${N.length}개 · 줄을 누르면 그래프와 원문이 그 노드로</span></div>
  <table class="lt"><thead><tr><th>이름</th><th>종류</th><th>묶음</th><th>연결</th><th>상태</th><th>원문 위치</th></tr></thead><tbody>
  ${N.map(n=>`<tr data-node="${esc(n.id)}" class="${sel?.t==='node'&&sel.id===n.id?'on':''}"><td title="${esc(n.name)}">${esc(n.short)}</td><td>${esc(n.cat_ko||n.category||'')}</td><td>${esc(gb[n.group]?.name||'')}</td><td>${n.degree}</td><td>${n.status==='seed'?'골격':'새로'}</td><td>${esc(firstLoc(n))}${n.prov_n>1?` <span class="small">외 ${n.prov_n-1}</span>`:''}</td></tr>`).join('')}</tbody></table>`};
WB.edgeTable=()=>{const nb=nodeBy(), sel=WB.L.sel, E=(LV().edges||[]).filter(pass);
 return `<div class="ltbar">${WB.filtSel()}<span class="small">${E.length}개</span></div>
  <table class="lt"><thead><tr><th>출발</th><th>관계</th><th>도착</th><th>상태</th><th>원문 위치</th></tr></thead><tbody>
  ${E.map(e=>`<tr data-edge="${esc(e.key)}" class="${sel?.t==='edge'&&sel.key===e.key?'on':''}"><td title="${esc(nb[e.src]?.name)}">${esc(nb[e.src]?.short||'')}</td><td>${esc(WB.relKo(e.rel))}</td><td title="${esc(nb[e.dst]?.name)}">${esc(nb[e.dst]?.short||'')}</td><td>${e.status==='seed'?'골격':'새로'}</td><td>${esc(firstLoc(e))}</td></tr>`).join('')}</tbody></table>`};
