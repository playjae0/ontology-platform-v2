// 판단 자리 공통 — 선택지 이름(화면 말) · 시스템 설명 줄 정리. 자리별 화면은 종류 모듈(table · prose · ppt · layer)이 WB.site에 단다.
'use strict';
// 시스템 선택지 이름 중 화면 말과 겹치는 것 — 「멈춤」은 작업대의 멈춤 버튼(다음 관문에서 섬)과 다르다
WB.VERB={stop:'여기서 그만두기',continue:'이대로 계속'};
(()=>{const g=WB.genericNeed;WB.genericNeed=n=>{const m={...n,options:(n.options||[]).map(o=>WB.VERB[o.verb]?{...o,label:WB.VERB[o.verb]}:o)};return g(m)}})();
// 시스템 설명 줄(**굵게** · 「」)을 화면 글로
WB.md=s=>esc(String(s??'')).replace(/\*\*(.+?)\*\*/g,'<b>$1</b>');
// 그만두기 · 이대로 계속 버튼(자리 화면이 공통으로 쓴다)
WB.goStop=(n,goLabel='이대로 계속')=>`<div class="acts">${WB.has(n,'continue')?WB.btn(goLabel,'data-go="c"','go'):''}${WB.has(n,'stop')?WB.btn('여기서 그만두기','data-go="q"'):''}</div>`;
WB.bindGoStop=root=>root.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>WB.say(b.dataset.go));
