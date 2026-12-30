// 산문의 추출 결과 — 문서의 줄 옆에 그 줄에서 뽑은 것을 놓고, 눌러서 고치거나 뺀다. prose.js가 부른다.
// 뽑은 것과 그 자리는 모두 서버가 준 것이다(V.prose.got). 여기서는 판단하지 않는다.
'use strict';
const Got = (() => {
  let pick = null, tab = 'kind', only = null, layer = null, again = false;          // pick: 고른 것, only: 짚은 종류, again: 뽑을 것을 다시 고르는 중
  const P = () => V.prose, G_ = () => P().got, items = () => G_().items, live = x => !x.drop, asks = () => !G_() || G_().old || again;
  const odd = () => items().filter(x => live(x) && x.bad.length), reset = () => { pick = only = layer = null; tab = 'kind'; again = false; };
  const count = s => items().filter(x => x.sheet === s && live(x)).length;

  // ---------------------------------------------------------------- 뽑기 전: 정보층과 값도 받을 종류
  function start() {
    const L = P().layers, names = Object.keys(L); layer = L[layer] ? layer : L[G_()?.layer] ? G_().layer : names.length === 1 ? names[0] : null;
    const n = Object.values(P().read).reduce((a, s) => a + s.pieces.length, 0);
    return `<form id="gstart"><h2>정보층</h2><div class="seg">${names.map(k => `<button type="button" data-glayer="${esc(k)}" aria-pressed="${k === layer}">${esc(k)}</button>`).join('')}</div>
      ${layer ? `<h2>뽑을 종류</h2><table class="shl"><thead><tr><th>종류</th><th>값도 받기</th><th>뜻</th></tr></thead><tbody>${L[layer].map(k => `<tr><td><b>${esc(k.name)}</b></td><td><input type="checkbox" name="${esc(k.name)}" ${k.value ? 'checked' : ''} aria-label="${esc(k.name)}의 값도 받기"></td><td>${esc(k.what)}</td></tr>`).join('')}</tbody></table>
      <p>값도 받기는 「${esc(layer)}」 정보층의 설정이라 다른 문서에도 적용됩니다.</p>` : ''}
      <div class="line">${`<button class="go" ${layer ? '' : 'disabled'}>조각 ${n}개에서 뽑기</button>`}${again ? B('data-gagain=""', '그만두기') : ''}</div></form>`;
  }

  // ---------------------------------------------------------------- 가운데: 줄과 뽑은 것
  const cell = x => `<button type="button" class="it ${x.id === pick ? 'on' : ''} ${x.drop ? 'drop' : ''} ${only && x.cat === only ? 'lit' : ''}" data-gi="${x.id}"><span>${esc(x.cat || '종류 없음')}</span><b>${esc(x.name)}</b><span>${esc(x.value || '')}</span><span>${esc(x.own || '')}</span>${x.bad.length && !x.drop ? `<strong>${esc(x.bad.join(' '))}</strong>` : ''}${x.was && !x.drop ? '<i>고침</i>' : ''}</button>`;
  function body(sheet, s, M, pics) {
    if (asks()) return start();
    const mine = items().filter(x => x.sheet === sheet), at = new Map(), left = new Set(G_().left.filter(x => x.sheet === sheet).map(x => x.row)), drawn = new Set();
    const put = (k, L) => { L.forEach(x => drawn.add(x.id)); return L.map(cell).join(''); };
    mine.forEach(x => { if (x.row != null) at.set(x.row, [...(at.get(x.row) || []), x]); });
    const pic = (a, b, i) => pics.filter(p => p.row >= a && p.row < b).map(p => `<div class="ln p${(i || 0) % 2}"><u></u><p>${p.img}</p><div>${put(p, mine.filter(x => x.pic && x.pic === p.cell))}</div></div>`).join('');
    const rows = s.lines.filter(l => !M.off.has(l.row)), html = rows.map((l, k) => {
      const r = l.row, h = M.H.has(r) || r === s.tree.head, i = M.piece.get(r) ?? M.serve.get(r)?.[0], L = at.get(r) || [], d = M.H.has(r) ? M.depth.get(r) - 1 : M.depth.get(M.own.get(r)) || 0;
      return `<div class="ln ${h ? 'h' : 'b'} p${(i || 0) % 2}" data-grow="${r}"><u>${r}</u><p style="padding-left:${d * 16}px">${esc(l.text)}</p><div>${L.length ? put(r, L) : left.has(r) ? '<em>뽑은 것 없음</em>' : ''}</div></div>${pic(r, rows[k + 1]?.row ?? Infinity, i)}`;
    }).join(''), lost = mine.filter(x => !drawn.has(x.id));
    return `<div class="obar"><span>뽑은 것 ${count(sheet)}개, 값 ${mine.filter(x => live(x) && x.value).length}개, 뽑은 것 없는 줄 ${left.size}개</span><span class="gap"></span>${G_().failed.length ? B('data-gretry="1"', '못 읽은 조각 다시 읽기', true) : ''}${B('data-gagain="1"', '뽑을 종류 바꾸기')}</div>
      <div id="gl" class="ol gl" tabindex="0"><div class="ghead"><u></u><p>문서</p><div><span>종류</span><span>이름</span><span>값</span><span>붙는 곳</span></div></div>${html}${lost.length ? `<div class="ln"><u></u><p>자리를 찾지 못한 것</p><div>${lost.map(cell).join('')}</div></div>` : ''}</div>`;
  }

  // ---------------------------------------------------------------- 오른쪽
  function side() {
    if (asks()) { $('tabs').innerHTML = '<h2>추출 결과</h2>'; $('names').innerHTML = ''; return; }
    const n = odd().length + G_().failed.length;
    $('tabs').innerHTML = [['kind', '종류'], ['odd', `살펴볼 것 ${n}`], ['one', '고른 것']].map(([k, t]) => `<button type="button" role="tab" data-gtab="${k}" aria-selected="${tab === k}">${t}</button>`).join('');
    $('names').innerHTML = `<div class="pad">${tab === 'kind' ? kinds() : tab === 'odd' ? odds() : one()}</div>`;
  }
  function kinds() {
    const by = new Map(); items().filter(live).forEach(x => { const c = by.get(x.cat) || [0, 0]; by.set(x.cat, [c[0] + 1, c[1] + !!x.value]); });
    return `<table class="lv gk"><thead><tr><th>종류</th><th>개수</th><th>값</th></tr></thead><tbody>${[...by].sort((a, b) => b[1][0] - a[1][0]).map(([c, [n, v]]) => `<tr><td><button type="button" class="lnk" data-gonly="${esc(c || '')}" aria-pressed="${only !== null && only === c}">${esc(c || '종류 없음')}</button></td><td>${n}</td><td>${v || ''}</td></tr>`).join('')}</tbody></table>`;
  }
  const odds = () => [...G_().failed.map(f => `<div class="made1"><b>LLM이 답하지 않아 못 읽었습니다.</b>${esc(f.sheet)} ${f.from}~${f.to}행</div>`), ...odd().map(x => `<div class="made1"><b>${esc(x.bad.join(' '))}</b><button type="button" class="lnk ln1" data-gi="${x.id}" data-go="1">${x.row ? `${x.row}행 ` : ''}${esc(x.name)}</button></div>`)].join('') || '<p>따로 살펴볼 것이 없습니다.</p>';
  function one() {
    const x = items().find(y => y.id === pick); if (!x) return '<p>뽑은 것을 누르면 여기서 고칩니다.</p>';
    const f = (k, t, more = '') => `<label class="prow"><span>${t}</span><div><input type="text" name="${k}" value="${esc(x[k] || '')}" ${x.drop ? 'disabled' : ''} ${more}></div></label>`, owns = [...new Set(items().filter(y => live(y) && !y.value && y.sheet === x.sheet).map(y => y.name))];
    return `<form id="gone"><div class="prow"><span>종류</span><div>${esc(x.cat || '없음')}</div></div>${f('name', '이름')}${f('value', '값')}${f('own', '붙는 곳', 'list="gowns"')}<datalist id="gowns">${owns.map(o => `<option value="${esc(o)}">`).join('')}</datalist>
      ${x.was ? `<div class="prow"><span>뽑힌 그대로</span><div>${esc([x.was.name, x.was.value, x.was.own].filter(Boolean).join(', '))}</div></div>` : ''}
      <div class="line">${x.drop ? '' : '<button class="go">고치기</button>' + B('data-gdrop="1"', '빼기')}${x.was ? B('data-gback="1"', '처음대로') : ''}</div></form>`;
  }

  // ---------------------------------------------------------------- 하는 일. 처리했으면 true
  const run = values => post('extract', {layer: layer || G_().layer, values}, 'LLM이 조각마다 읽고 뽑는 중입니다. 몇 분 걸릴 수 있습니다.').then(d => { if (d.ok) { again = false; render(); } });
  const see = () => document.querySelector('#gl .it.on,#gl .it.lit')?.scrollIntoView({block: 'center'});
  function click(e, show) {
    const s = e.target.closest('button')?.dataset || {};
    if (s.glayer) { layer = s.glayer; render(); }
    else if ('gagain' in s) { again = !!s.gagain; render(); }
    else if (s.gretry) run({});
    else if (s.gtab) { tab = s.gtab; render(); }
    else if ('gonly' in s) { only = only === (s.gonly || null) ? null : s.gonly || null; render(); see(); }
    else if (s.gi) { pick = s.gi; tab = 'one'; const x = items().find(y => y.id === pick); if (s.go) show(x.sheet); render(); if (s.go) see(); }
    else if (s.gdrop) post('mend', {id: pick, to: {drop: true}});
    else if (s.gback) post('mend', {id: pick, to: null});
    else return false;
    return true;
  }
  document.addEventListener('submit', e => {
    if (!['gstart', 'gone'].includes(e.target.id)) return;
    e.preventDefault(); if (busy) return;
    if (e.target.id === 'gstart') run(Object.fromEntries([...e.target.querySelectorAll('input')].map(i => [i.name, i.checked])));
    else post('mend', {id: pick, to: Object.fromEntries(new FormData(e.target))});
  });
  return {body, side, click, count, reset, asks};
})();
