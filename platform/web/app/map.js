// 온톨로지 맵 — 메인 화면에 놓인다. 종류와 관계의 목록만 보고 그린다. 자리를 정해 둔 종류는 없다: 정보층이나 종류가 늘면 그대로 늘어난다.
// 종류는 정보층끼리 모아 타원 위에 놓고, 원의 크기와 선의 굵기는 지금 들어 있는 수를 따른다. 아직 없는 것은 빈 원과 점선이다.
'use strict';
const OMap = (() => {
  const PAL = ['#2f6db5', '#d9822b', '#c44569', '#0f8b8d', '#6c5fc7', '#7d8f2a'], W = 880, H = 620, RX = 270, RY = 200, cx = W / 2, cy = H / 2;
  const nf = n => Number(n || 0).toLocaleString('ko'), F = p => p.map(v => v.toFixed(1)).join(',');
  const P = (a, x, y) => [cx + x * Math.cos(a), cy + y * Math.sin(a)];
  const hit = (a, b) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

  // D: {kinds: [{name, layer, n}], lines: [{src, rel, dst, n}], layers: [층], plan}, go(무엇, 값): 눌렀을 때
  // plan이면 수를 적지 않는다. n이 0인 것은 아직 적용하지 않은 것이고 「새」라고 적는다(준비 화면)
  function draw(el, D, go) {
    const ks = D.kinds, lay = [...new Set([...D.layers, ...ks.map(k => k.layer || '')])].filter(l => ks.some(k => (k.layer || '') === l));
    if (!ks.length) { el.innerHTML = '<p class="none">종류가 없습니다.</p>'; return; }
    const plan = !!D.plan, hue = l => l ? PAL[lay.indexOf(l) % PAL.length] : '#7b8494', gap = .55, step = 2 * Math.PI / (ks.length + gap * lay.length), at = {}, of = {};
    ks.forEach(k => { of[k.name] = k; });
    const r = c => of[c].n ? 17 + Math.min(15, Math.log10(of[c].n + 1) * 4.6) : 13;
    let a0 = -Math.PI / 2 - step * .5, arcs = '', lines = '', nodes = '';
    for (const l of lay) {
      const m = ks.filter(k => (k.layer || '') === l), a = a0 - step * .1, b = a + step * (m.length + .2), o = [RX + 62, RY + 62], mid = (a + b) / 2, q = P(mid, RX + 84, RY + 82), c = Math.cos(mid);
      arcs += `<path d="M${F(P(a, ...o))} A${o} 0 ${b - a > Math.PI ? 1 : 0} 1 ${F(P(b, ...o))}" fill="none" stroke="${hue(l)}" stroke-width="2.5" stroke-linecap="round"/>
        <text class="lay" x="${q[0].toFixed(1)}" y="${(q[1] + 5).toFixed(1)}" text-anchor="${c > .3 ? 'start' : c < -.3 ? 'end' : 'middle'}" fill="${hue(l)}">${esc(l || '층 없음')}</text>`;
      m.forEach((k, j) => { at[k.name] = a0 + step * (j + .5); });
      a0 += step * (m.length + gap);
    }
    const ls = D.lines.filter(x => x.src in at && x.dst in at);
    ls.forEach((x, i) => {
      const p = P(at[x.src], RX, RY), q = P(at[x.dst], RX, RY), w = x.n ? 1.2 + Math.log10(x.n + 1) * .9 : 1; let d, fix = '';
      if (x.src === x.dst) {
        const s = ls.filter(y => y.src === x.src && y.dst === x.src), u = at[x.src] + (s.indexOf(x) - (s.length - 1) / 2) * .66, R = r(x.src), f = (v, o) => [p[0] + Math.cos(u + v) * o, p[1] + Math.sin(u + v) * o];
        d = `M${F(f(-.28, R))} C${F(f(-.5, R + 46))} ${F(f(.5, R + 46))} ${F(f(.28, R + 4))}`;
        const t = f(0, R + 44), c = Math.cos(u); fix = ` x="${t[0].toFixed(1)}" y="${(t[1] + 4).toFixed(1)}" data-fix="1" text-anchor="${c > .3 ? 'start' : c < -.3 ? 'end' : 'middle'}"`;      // 고리의 이름은 고리 바깥에 둔다
      } else {
        const c = [cx + ((p[0] + q[0]) / 2 - cx) * .55, cy + ((p[1] + q[1]) / 2 - cy) * .55], T = (o, s) => { const h = Math.hypot(c[0] - o[0], c[1] - o[1]) || 1; return [o[0] + (c[0] - o[0]) / h * s, o[1] + (c[1] - o[1]) / h * s]; };
        d = `M${F(T(p, r(x.src)))} Q${F(c)} ${F(T(q, r(x.dst) + 4))}`;
      }
      lines += `<g class="ln ${x.n ? '' : 'none'}" data-i="${i}"><path d="${d}" fill="none" stroke-width="${w.toFixed(1)}" marker-end="url(#omapArrow)"/>
        <text class="rel"${fix || ' text-anchor="middle"'} tabindex="0" role="link" data-go="${esc([x.src, x.rel, x.dst].join('|'))}">${esc(x.rel)}${plan ? (x.n ? '' : ' (새)') : x.n ? ` ${nf(x.n)}` : ''}</text></g>`;
    });
    for (const k of ks) {
      const p = P(at[k.name], RX, RY), R = r(k.name), c = hue(k.layer);
      nodes += `<g class="nd" data-k="${esc(k.name)}" tabindex="0" role="link" aria-label="${esc(k.name)}${plan ? (k.n ? '' : ' 새로 만든 것') : ` ${nf(k.n)}개`}"><circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${R.toFixed(1)}" fill="${k.n ? c : 'var(--bg)'}" stroke="${c}" stroke-width="2"/>
        <text class="cnt" x="${p[0].toFixed(1)}" y="${(p[1] + 4.5).toFixed(1)}" text-anchor="middle" fill="${k.n ? '#fff' : c}">${plan ? (k.n ? '' : '새') : nf(k.n)}</text><text class="nm" x="${p[0].toFixed(1)}" y="${(p[1] + R + 17).toFixed(1)}" text-anchor="middle">${esc(k.name)}</text></g>`;
    }
    el.innerHTML = `<svg class="omap" viewBox="-70 0 ${W + 140} ${H}" role="img" aria-label="온톨로지 맵"><defs><marker id="omapArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0,0L10,5L0,10z" fill="context-stroke"/></marker></defs>${arcs}${lines}${nodes}</svg>`;
    place(el);
    const near = c => new Set(ls.filter(x => x.src === c || x.dst === c).flatMap(x => [x.src, x.dst]));
    const lit = c => { const n = c && near(c); el.querySelectorAll('.ln').forEach(g => { const x = ls[g.dataset.i]; g.classList.toggle('dim', !!c && x.src !== c && x.dst !== c); g.classList.toggle('on', !!c && (x.src === c || x.dst === c)); }); el.querySelectorAll('.nd').forEach(g => g.classList.toggle('dim', !!c && g.dataset.k !== c && !n.has(g.dataset.k))); };
    el.querySelectorAll('.nd').forEach(g => { g.onmouseenter = g.onfocus = () => lit(g.dataset.k); g.onmouseleave = g.onblur = () => lit(null); g.onclick = () => go('k', g.dataset.k); g.onkeydown = e => { if (e.key === 'Enter') go('k', g.dataset.k); }; });
    el.querySelectorAll('.rel').forEach(t => { t.onclick = () => go('r', t.dataset.go); t.onkeydown = e => { if (e.key === 'Enter') go('r', t.dataset.go); }; });
  }

  // 관계의 이름은 제 선 위에서, 원과 다른 이름을 가장 덜 가리는 자리에 놓는다
  function place(el) {
    const box = [...el.querySelectorAll('.nd')].flatMap(g => { const c = g.querySelector('circle'), x = +c.getAttribute('cx'), y = +c.getAttribute('cy'), R = +c.getAttribute('r'), w = (g.querySelector('.nm').getComputedTextLength?.() || 60) + 8; return [{x: x - R, y: y - R, w: 2 * R, h: 2 * R}, {x: x - w / 2, y: y + R + 4, w, h: 18}]; });
    for (const g of [...el.querySelectorAll('.ln')].sort((a, b) => a.classList.contains('none') - b.classList.contains('none'))) {
      const p = g.querySelector('path'), t = g.querySelector('text'), L = p.getTotalLength(), w = (t.getComputedTextLength?.() || t.textContent.length * 6.5) + 8; let best = null;
      if (t.dataset.fix) { const x = +t.getAttribute('x'), a = t.getAttribute('text-anchor'); box.push({x: a === 'start' ? x : a === 'end' ? x - w : x - w / 2, y: +t.getAttribute('y') - 13, w, h: 16}); continue; }
      for (const f of [.5, .4, .6, .32, .68, .25, .75, .18, .82]) {
        const q = p.getPointAtLength(L * f), b = {x: q.x - w / 2, y: q.y - 9, w, h: 16}, bad = box.reduce((s, o) => s + hit(b, o), 0);
        if (!best || bad < best.bad) best = {b, bad, q};
        if (!bad) break;
      }
      t.setAttribute('x', best.q.x.toFixed(1)); t.setAttribute('y', (best.q.y + 4).toFixed(1)); box.push(best.b);
    }
  }
  return {draw, PAL};
})();
