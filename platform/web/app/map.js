// 온톨로지 맵 — 준비 화면 아래에 놓인다. 그림은 엔진이 그리고, 여기서는 층 구역과 설명을 더한다.
'use strict';
const OMap = (() => {
  let M = null, pick = null, seen = null;
  const key = (c, t, l) => `<span class="key"><i class="${l ? 'l' : ''}" style="background:${c}"></i>${esc(t)}</span>`;
  const all = s => [...document.querySelectorAll(s)];

  // 종류는 원 위에 층 차례로 놓여 있다. 같은 층끼리 부채꼴로 묶고 층 이름을 적는다.
  function zones() {
    const s = document.querySelector('#omap svg'), [, , w, h] = s.getAttribute('viewBox').split(' ').map(Number), C = w / 2;
    const cats = all('#omap .cat').map(g => { const c = g.querySelector('circle'); return {name: g.dataset.cat, x: +c.getAttribute('cx') - C, y: +c.getAttribute('cy') - C}; });
    const n = cats.length, step = 2 * Math.PI / n, R = Math.hypot(cats[0].x, cats[0].y), by = {}, pad = 40;
    for (const c of cats) { const i = Math.round((Math.atan2(c.y, c.x) + Math.PI / 2) / step); (by[M.homes[c.name]] ??= []).push((i + n) % n); }
    const pt = (r, a) => `${(C + r * Math.cos(a)).toFixed(1)},${(C + r * Math.sin(a)).toFixed(1)}`;
    let out = '';
    for (const [lay, is] of Object.entries(by)) {
      const col = M.layers[lay]; if (!col) continue;
      const a = -Math.PI / 2 + (Math.min(...is) - .5) * step + .03, z = -Math.PI / 2 + (Math.max(...is) + .5) * step - .03, r1 = R * .8, r2 = R + 104, big = z - a > Math.PI ? 1 : 0, m = (a + z) / 2;
      out += `<path class="zone" d="M${pt(r1, a)} L${pt(r2, a)} A${r2},${r2} 0 ${big} 1 ${pt(r2, z)} L${pt(r1, z)} A${r1},${r1} 0 ${big} 0 ${pt(r1, a)} Z" fill="${col}" stroke="${col}"/>`;
      const [x, y] = pt(r2 + 20, m).split(','); out += `<text class="zname" x="${x}" y="${y}" text-anchor="middle" dominant-baseline="middle">${esc(lay)} 층</text>`;
    }
    s.setAttribute('viewBox', `${-pad} ${-pad} ${w + 2 * pad} ${h + 2 * pad}`);
    s.querySelector('defs').insertAdjacentHTML('afterend', out);
    // 엔진의 글(선언만, 엣지 n)은 이어진 수만 남긴다
    all('#omap .lab').forEach(t => { t.textContent = t.textContent.replace(/ · (선언만|엣지 —)$/, '').replace(/ · 엣지 ([\d,]+)$/, ' ($1)'); });
  }
  function mark() {
    const on = x => !pick || x.src === pick || x.dst === pick, near = new Set(M.lines.filter(on).flatMap(x => [x.src, x.dst])), labs = all('#omap .lab');
    all('#omap [data-line]').forEach((p, i) => { const [s, , d] = p.dataset.line.split('|'), off = !on({src: s, dst: d}); p.classList.toggle('off', off); labs[i].classList.toggle('off', off); });
    all('#omap .cat').forEach(g => g.classList.toggle('off', !!pick && !near.has(g.dataset.cat)));
    const ls = M.lines.filter(on), at = c => M.homes[c] ? ` <span class="sub">${esc(M.homes[c])}</span>` : '';
    $('rows').innerHTML = `<details class="more" ${pick ? 'open' : ''}><summary>${pick ? esc(pick) + '의 ' : ''}관계 ${ls.length}개를 표로 보기</summary><table class="list"><thead><tr><th>무엇이</th><th>관계</th><th>무엇에</th><th>뜻</th><th>지금 이어진 수</th></tr></thead><tbody>${ls.map(x =>
      `<tr><td>${esc(x.src)}${at(x.src)}</td><td>${esc(x.rel)}</td><td>${esc(x.dst)}${at(x.dst)}</td><td>${esc(x.what || '')}</td><td>${x.n ?? 0}</td></tr>`).join('')}</tbody></table></details>`;
  }
  // `sig`가 앞과 같으면 다시 그리지 않는다
  return async sig => {
    $('mapbox').hidden = !sig;
    if (!sig || sig === seen) return;
    seen = sig; pick = null;
    if (!M) $('map').textContent = '그리는 중입니다.';
    try {
      const r = await fetch('/api/map', {cache: 'no-store'}), d = await r.json();
      if (seen !== sig) return;
      if (!r.ok) throw Error(d.why);
      M = d;
      $('map').innerHTML = `<p class="sub">지금 적용된 내용입니다. 고치던 내용은 적용하면 바뀝니다. 동그라미를 누르면 그 종류의 관계만 보입니다.</p>
        <div id="omap">${M.svg}</div><p>${Object.entries(M.kinds).map(([k, c]) => key(c, k, true)).join('')}<span class="sub">점선은 층을 넘는 관계이고, 괄호 안은 지금 이어진 수입니다.</span></p><div id="rows"></div>`;
      zones(); mark();
      all('#omap .cat').forEach(g => { g.onclick = () => { pick = pick === g.dataset.cat ? null : g.dataset.cat; mark(); }; });
    } catch (e) { seen = null; $('map').innerHTML = `<div class="problem"><b>지도를 그리지 못했습니다.</b>${esc(e.message)}</div>`; }
  };
})();
