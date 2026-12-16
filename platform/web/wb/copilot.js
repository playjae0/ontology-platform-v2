// 코파일럿 — 옆 패널. 지금 무슨 단계인가 · 무엇을 해야 하나 · 무엇이 문제인가.
// 근거는 지금 세계가 낸 글(시스템 줄 · 판단 자리 · 되돌린 답 · 명령 · 화면 패널)의 한 줄 그대로 — 서버가 다시 대조해 없으면 「근거 확인 안 됨」.
// 답을 넣거나 명령을 돌리지 않는다(누르는 것은 사람).
'use strict';
WB.CP={open:false,busy:false,log:[]};
WB.CP_Q=['지금 무슨 단계인가요?','무엇을 해야 하나요?','무엇이 문제인가요?'];
WB.cpAsk=async q=>{if(WB.CP.busy)return;WB.CP.busy=true;WB.CP.log.push({q});WB.cpRender();
 const r=await WB.api('/api/copilot',{q,panel:$('panel')?.innerText||''});WB.CP.busy=false;
 WB.CP.log[WB.CP.log.length-1].a=r;WB.cpRender()};
WB.cpRender=()=>{const A=$('copilot');if(!A)return;A.hidden=!WB.CP.open;document.body.classList.toggle('cp-on',WB.CP.open);$('copb')?.classList.toggle('on',WB.CP.open);
 if(!WB.CP.open)return;
 const ans=x=>{const a=x.a;if(!a)return '<p class="small">맥락을 읽는 중…</p>';if(a.ok===false)return `<p class="err">${esc(a.why)}</p>`;
  return `<p>${esc(a.answer)}</p>${a.error?`<p class="err small">${esc(a.error)}</p>`:''}
   ${a.evidence?.length?`<div class="ev">${a.evidence.map(e=>`<blockquote class="${e.ok?'':'no'}"><span class="w">${esc(e.where||'')}${e.ok?'':' · 근거 확인 안 됨'}</span>${esc(e.quote)}</blockquote>`).join('')}</div>`:''}
   ${a.next?.length?`<p class="small">고를 수 있는 것</p><ul>${a.next.map(n=>`<li>${esc(n)}</li>`).join('')}</ul>`:''}
   <p class="by">${esc(a.by)}</p>`};
 A.innerHTML=`<div class="cph"><b>코파일럿</b><span class="small">지금 세계의 글만 근거로 답합니다 · 누르는 것은 사람</span><button type="button" class="mini" id="cpx">닫기</button></div>
  <div class="cplog">${WB.CP.log.length?WB.CP.log.map(x=>`<div class="qa"><p class="q">${esc(x.q)}</p>${ans(x)}</div>`).join(''):'<p class="small">아래에서 묻거나 자주 묻는 것을 누릅니다.</p>'}</div>
  <div class="cpq">${WB.CP_Q.map(q=>`<button type="button" class="mini" data-cpq="${esc(q)}" ${WB.CP.busy?'disabled':''}>${esc(q)}</button>`).join('')}
   <form id="cpf"><input id="cpi" placeholder="묻기 — 예: 왜 적용이 안 되나요?" ${WB.CP.busy?'disabled':''}><button type="submit" class="go mini" ${WB.CP.busy?'disabled':''}>묻기</button></form></div>`;
 A.querySelector('#cpx').onclick=()=>{WB.CP.open=false;WB.cpRender()};
 A.querySelectorAll('[data-cpq]').forEach(b=>b.onclick=()=>WB.cpAsk(b.dataset.cpq));
 A.querySelector('#cpf').onsubmit=e=>{e.preventDefault();const v=A.querySelector('#cpi').value.trim();if(v)WB.cpAsk(v)};
 const L=A.querySelector('.cplog');L.scrollTop=L.scrollHeight};
(()=>{const h=document.querySelector('header'), b=document.createElement('button');b.type='button';b.id='copb';b.textContent='코파일럿';b.title='지금 단계 · 할 일 · 문제를 묻습니다';
 h.insertBefore(b,$('detailb'));b.onclick=()=>{WB.CP.open=!WB.CP.open;WB.cpRender()};
 const a=document.createElement('aside');a.id='copilot';a.hidden=true;document.body.appendChild(a)})();
