// 온톨로지 맵 — 그림은 엔진이 그린다(관계 지도 SVG, 노드 전체 뷰어). 여기는 고르고 설명을 붙인다.
'use strict';
let M = null, view = 'rel', pick = null;
const key = (c, t, l) => `<span class="key"><i class="${l ? 'l' : ''}" style="background:${c}"></i>${esc(t)}</span>`;

function render() {
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === view));
  const V = $('view');
  if (view === 'all') { V.innerHTML = '<iframe class="viewer" title="공정과 노드 전체" src="/viewer"></iframe>'; return; }
  V.innerHTML = `<p>${Object.entries(M.layers).map(([l, c]) => key(c, `${l} 층`)).join('')}${Object.entries(M.kinds).map(([k, c]) => key(c, k, true)).join('')}<span class="sub">점선은 층을 넘는 관계입니다. 동그라미를 누르면 그 종류의 관계만 보입니다.</span></p>
    <div id="omap">${M.svg}</div><div id="rows"></div>`;
  document.querySelectorAll('#omap .cat').forEach(g => { g.onclick = () => { pick = pick === g.dataset.cat ? null : g.dataset.cat; mark(); }; });
  mark();
}
function mark() {
  const on = x => !pick || x.src === pick || x.dst === pick, near = new Set(M.lines.filter(on).flatMap(x => [x.src, x.dst]));
  document.querySelectorAll('#omap [data-line]').forEach(p => { const [s, , d] = p.dataset.line.split('|'); p.classList.toggle('off', !on({src: s, dst: d})); });
  document.querySelectorAll('#omap .cat').forEach(g => g.classList.toggle('off', !!pick && !near.has(g.dataset.cat)));
  $('rows').innerHTML = `<table class="list"><thead><tr><th>무엇이</th><th>관계</th><th>무엇에</th><th>뜻</th><th>지금 이어진 수</th></tr></thead><tbody>${M.lines.filter(on).map(x =>
    `<tr><td>${esc(x.src)}</td><td>${esc(x.rel)}</td><td>${esc(x.dst)}</td><td>${esc(x.what || '')}</td><td>${x.n ?? 0}</td></tr>`).join('')}</tbody></table>`;
}
document.querySelector('.tabs').onclick = e => { const b = e.target.closest('button'); if (b && M) { view = b.dataset.v; render(); } };
(async () => {
  try {
    const r = await fetch('/api/map', {cache: 'no-store'}), d = await r.json();
    if (!r.ok) { $('view').innerHTML = `<div class="problem"><b>${esc(d.why)}</b></div><p><a class="go" href="/prepare">준비 화면으로</a></p>`; return; }
    M = d; render();
  } catch { $('view').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b></div>'; }
})();
