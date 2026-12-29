// 스키마의 이름과 쉬운 설명, 그리고 고른 역할로 바로 그리는 온톨로지 그림. 서버를 부르지 않는다.
'use strict';
const ROLE = {
  coord: {cls: 'c1', what: '이 행이 어느 공정의 이야기인지 알려 주는 열. 문서를 넣을 때 공정 골격에서 찾아 잇습니다'},
  entity: {cls: 'c2', what: '이름이 적힌 열. 이름마다 동그라미(노드)가 하나씩 생깁니다. 예: 관리항목 「버 높이」'},
  anchor: {cls: 'c2', what: '골격에 이미 있는 대상을 가리킵니다. 새로 만들지 않습니다'},
  attribute: {cls: 'c3', what: '그 이름에 딸린 값. 규격의 단위, Min, Max, 주기처럼 비교하거나 걸러 볼 것. 예: 「버 높이」의 Max = 30'},
  content: {cls: 'c4', what: '그 이름에 딸린 글. 조치 방법처럼 문장으로 읽을 것. 예: 「버 높이」의 대응계획'},
  meta: {cls: 'c5', what: '문서를 관리하는 정보. 개정일, 작성자처럼 온톨로지에 넣지 않을 것'},
  skip: {cls: 'c0', what: '읽지 않습니다'},
};
const AS2 = {coord: 'coord', kind: 'entity', point: 'anchor', value: 'attribute', text: 'content', meta: 'meta', skip: 'skip'};
const COORDS = {
  process_ref: '이 행이 속한 가장 아래 단계의 공정 이름. 골격의 어느 공정인지는 문서를 넣을 때 맞춥니다',
  process_group: 'process_ref의 바로 위 공정',
  process_no: '공정 번호',
  electrode_type: '극성(양극, 음극)',
  context: '라인, 모델 같은 적용 범위. 이것이 다르면 같은 대상의 값이 달라도 됩니다',
};

const Form = (() => {
  // 상태 → 그림의 재료. 이 표에 있는 것만 그린다: 공정 하나와 entity 열마다 하나. `all`이면 쓰지 않는 종류도 빈 동그라미로 둔다.
  const unused = S => Object.keys(S.choose.cats).filter(k => k !== S.choose.process && !S.cols.some(c => c.ms.some(m => (m.as === 'kind' || m.as === 'point') && m.name === k)));
  function parts(S, all) {
    const P = S.choose.process, nodes = [], same = m => nodes.find(n => n.field && n.field === m.field), has = n => S.cols.find(c => c.ms.some(m => m.as === 'coord' && m.name === n));
    const pc = has('process_ref') || has('process_group'), pn = has('process_ref') ? 'process_ref' : 'process_group';
    nodes.push({id: '공정', cat: P, col: pc?.col, sub: pc ? `${pn} = ${pc.col}열` : '알려 주는 열이 없음', on: !!pc, cls: 'c1', at: []});
    for (const c of S.cols) for (const m of c.ms) if (m.as === 'kind' || m.as === 'point') { const o = same(m); if (o) { o.with.push(c.col); o.sub += ` + ${c.col}`; o.none &&= !c.ex.length; } else nodes.push({with: [c.col], field: m.field, id: c.col, cat: m.name, col: c.col, sub: `${c.col} ${c.head}`, on: true, none: !c.ex.length, cls: 'c2', at: []}); }
    for (const c of S.cols) for (const m of c.ms) if (m.as === 'value' || m.as === 'text') nodes.find(n => n.with?.includes(m.to))?.at.push({col: c.col, name: m.field || c.head, head: c.head, none: !c.ex.length, cls: m.as === 'value' ? 'c3' : 'c4'});
    if (all) for (const k of unused(S)) nodes.push({id: '~' + k, cat: k, sub: '안 씀', on: false, cls: 'c2', at: []});
    return nodes;
  }
  // 고른 동그라미의 설명 — 설정의 정의문 그대로, 어느 열인지, 붙은 열의 목록
  function info(S, id, all) {
    const n = parts(S, all).find(x => x.id === id); if (!n) return '';
    const last = t => t.split(' › ').at(-1), dup = n.at.map(t => last(t.head)), go = (c, t, full) => `<button class="lnk" data-go="${c}" title="${esc(full || t)}">${c} ${esc(t)}</button>`;
    const list = (cls, t) => { const L = n.at.filter(x => x.cls === cls); return `<dt><span class="pill ${cls}">${t}</span></dt><dd>${L.map(x => go(x.col, dup.filter(d => d === last(x.head)).length > 1 ? x.head : last(x.head), x.head)).join(', ') || '없음'}</dd>`; };
    const cs = S.cols.flatMap(c => c.ms.filter(m => m.as === 'coord').map(m => `<dt><span class="pill c1">${m.name}</span></dt><dd>= ${go(c.col, c.head)}</dd>`)), nm = k => k === '공정' ? S.choose.process : S.cols.find(c => c.col === k)?.head || k;
    const es = S.edges.filter(e => (n.with || [n.id]).some(k => k === e.a || k === e.b));
    return `<div class="info"><b>${esc(n.cat)}</b><p>${esc(S.choose.cats[n.cat] || '설정에 정의문이 없습니다.')}</p>${id[0] === '~' ? '<p class="sub">이 양식에서는 쓰지 않습니다.</p>' : `<dl>${id === '공정' ? cs.join('') || '<dt></dt><dd>공정 위치로 정한 열이 없습니다.</dd>' : n.with.map(c => `<dt><span class="pill c2">entity</span></dt><dd>= ${go(c, S.cols.find(x => x.col === c).head)}</dd>`).join('') + list('c3', 'attribute') + list('c4', 'content')}${es.length ? `<dt>관계</dt><dd>${es.map(e => `${esc(nm(e.a))} → ${esc(e.rel)} → ${esc(nm(e.b))}`).join('<br>')}</dd>` : ''}</dl>`}</div>`;
  }
  const cut = (t, n) => { t = t.replace(/\s+/g, ' '); return t.length > n ? t.slice(0, n - 1) + '…' : t; };

  // o = {big, all: 쓰지 않는 종류도, pick: 고른 동그라미, hot: 방금 바꾼 열, may: [[a, rel, b]] 이을 수 있는 관계}
  function svg(S, o = {}) {
    const N = parts(S, o.all), big = o.big, W = big ? 1160 : 400, H = big ? 700 : 262, cx = W / 2, cy = H / 2 - (big ? 0 : 6), rx = big ? 330 : 138, ry = big ? 210 : 78, r = big ? 40 : 28;
    N.forEach((n, i) => { const a = N.length === 2 ? Math.PI * (1 + i) : -Math.PI / 2 + 2 * Math.PI * i / N.length; n.x = cx + (N.length > 1 ? rx * Math.cos(a) : 0); n.y = cy + (N.length > 1 ? ry * Math.sin(a) : 0); });
    const by = Object.fromEntries(N.flatMap(n => (n.with || [n.id]).map(k => [k, n]))), used = {}; let e = '', d = '';
    // 글이 놓일 자리를 어림해 겹치지 않는 곳에 관계 이름을 둔다
    const wide = (t, k) => [...t].reduce((s, c) => s + (c.charCodeAt(0) > 0x2e7f ? k : k * .58), 0), taken = [], who = n => cut(n.sub, big ? 24 : 19) + (n.at.length && !big ? ` (+${n.at.length})` : ''), wy = n => n.y + r + (big ? 18 : n.at.length ? 23 : 14);
    for (const n of N) { const w = wide(who(n), 11) / 2 + 3; taken.push([n.x - w, wy(n) - 11, n.x + w, wy(n) + 4], [n.x - r, n.y - r, n.x + r, n.y + r]); }
    const free = b => !taken.some(t => Math.min(b[2], t[2]) > Math.max(b[0], t[0]) && Math.min(b[3], t[3]) > Math.max(b[1], t[1]));
    const line = (a, rel, b, cls, data = '') => {
      if (!a || !b) return;
      const k = [a.id, b.id].sort().join('|'), i = used[k] = (used[k] || 0) + 1, L = Math.hypot(b.x - a.x, b.y - a.y) || 1, ux = (b.x - a.x) / L, uy = (b.y - a.y) / L, f = a.id < b.id ? 1 : -1, off = (i - 1) * (big ? 46 : 26) * f;
      const x1 = a.x + ux * r, y1 = a.y + uy * r, x2 = b.x - ux * (r + 5), y2 = b.y - uy * (r + 5), mx = (x1 + x2) / 2 - uy * off, my = (y1 + y2) / 2 + ux * off;
      e += `<path class="${cls}" d="M${x1},${y1} Q${mx - uy * off},${my + ux * off} ${x2},${y2}" marker-end="url(#ar)"/>`;
      const qx = mx - uy * off, qy = my + ux * off, w = wide('＋ ' + rel, 11.5) / 2 + 2, spot = [.5, .6, .4, .7, .3, .78, .22].flatMap(t => [[0, -4], [0, 12], [28, 4], [-28, 4], [48, 4], [-48, 4], [0, -20], [0, 26]].map(o => [t, ...o])).sort((a, b) => Math.abs(a[1]) + Math.abs(a[2] - 4) - Math.abs(b[1]) - Math.abs(b[2] - 4)).map(([t, dx, dy]) => [(1 - t) ** 2 * x1 + 2 * t * (1 - t) * qx + t * t * x2 + dx, (1 - t) ** 2 * y1 + 2 * t * (1 - t) * qy + t * t * y2 + dy]), [tx, ty] = spot.find(([x, y]) => free([x - w, y - 11, x + w, y + 3])) || spot[0];
      taken.push([tx - w, ty - 11, tx + w, ty + 3]);
      e += `<text class="rel ${cls}" x="${tx}" y="${ty}" ${data}>${cls === 'may' ? '＋ ' : ''}${esc(rel)}</text>`;
    };
    S.edges.forEach(x => line(by[x.a], x.rel, by[x.b], 'real'));
    (o.may || []).forEach(t => line(by[t[0]], t[1], by[t[2]], 'may', `data-edge="${esc(t.join('|'))}" role="button"`));
    // 긴 이름은 낱말에서 나눠 동그라미 안에 넣는다
    const cat = n => { const w = n.cat.length > 9 ? n.cat.split(/(?=[A-Z][a-z])/) : [n.cat], h = big ? 14 : 11; return w.map((t, i) => `<text class="cat" x="${n.x}" y="${n.y + 4 + (i - (w.length - 1) / 2) * h}">${esc(cut(t, 11))}</text>`).join(''); };
    for (const n of N) {
      const q = n.at.length, R3 = big ? 74 : r + 9;
      n.at.forEach((t, i) => {
        const a = -Math.PI / 2 + 2 * Math.PI * (i + .5) / q, left = i >= Math.ceil(q / 2), k = left ? i - Math.ceil(q / 2) : i, m = left ? Math.floor(q / 2) : Math.ceil(q / 2),   // 크게 볼 때는 양옆에 줄을 세워 글이 겹치지 않게 한다
          x = big ? n.x + (left ? -1 : 1) * 62 : n.x + R3 * Math.cos(a), y = big ? n.y + (k - (m - 1) / 2) * 17 : n.y + R3 * Math.sin(a), hot = o.hot === t.col ? ' hot' : '';
        if (big) d += `<path class="tie ${t.cls}" d="M${n.x + (left ? -r : r)},${n.y} L${x},${y}"/>`;
        d += `<circle class="dot ${t.cls}${hot}${t.none ? ' void' : ''}" cx="${x}" cy="${y}" r="${big ? 4.5 : 3.4}" data-go="${t.col}"><title>${esc(t.name)} (${t.col} ${esc(t.head)})</title></circle>`;
        if (big) d += `<text class="att" x="${x + (left ? -8 : 8)}" y="${y + 4}" text-anchor="${left ? 'end' : 'start'}" data-go="${t.col}">${esc(cut(t.name, 24))}</text>`;
      });
      d += `<g class="nd ${n.on ? n.cls : 'none'}${n.none ? ' void' : ''}${o.pick === n.id ? ' pick' : ''}${o.hot && o.hot === n.col ? ' hot' : ''}" data-node="${esc(n.id)}" role="button" tabindex="0"><circle cx="${n.x}" cy="${n.y}" r="${r}"/><title>${esc(n.cat)}: ${esc(S.choose.cats[n.cat] || '')}</title>
        ${cat(n)}<text class="who" x="${n.x}" y="${wy(n)}">${esc(who(n))}</text></g>`;
    }
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="고른 역할로 만든 온톨로지"><defs><marker id="ar" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 Z"/></marker></defs>${e}${d}</svg>`;
  }

  // 스키마 설명 — 역할, 종류의 정의, 허용 관계
  function book(S, layers, lay) {
    const row = (k, w, c) => `<dt><span class="pill ${c}">${esc(k)}</span></dt><dd>${esc(w)}</dd>`;
    const L = layers.find(x => x.name === lay);
    return `<div class="book"><div class="top"><h2>역할 설명</h2><button class="mini" type="button" data-book="0">닫기</button></div><p>열마다 아래 역할 가운데 하나를 줍니다. 역할에 따라 그 열의 값이 온톨로지에 들어가는 모양이 달라집니다.</p>
      <dl>${['entity', 'attribute', 'content', 'meta', 'skip'].map(k => row(k, ROLE[k].what, ROLE[k].cls)).join('')}</dl>
      <h3>공정 위치: ${esc(ROLE.coord.what)}</h3><dl>${Object.entries(COORDS).map(([k, w]) => row(k, w, 'c1')).join('')}</dl>
      <h3>entity로 세울 수 있는 종류${lay ? ` (${esc(lay)} 층)` : ''}</h3>
      ${S ? `<p class="sub">${esc(S.choose.process)}은(는) 여기에 없습니다. 공정이 적힌 열을 위의 공정 위치로 정하면 골격의 ${esc(S.choose.process)}와 이어집니다.</p><dl>${Object.entries(S.choose.cats).filter(([k]) => k !== S.choose.process).map(([k, w]) => row(k, w, 'c2')).join('')}</dl><h3>종류 사이에 허용된 관계</h3><p class="sub">정보층은 자기가 정의한 종류 말고도, 설정의 uses에 적은 다른 층의 종류를 함께 씁니다. 그래서 고른 층에 없는 종류도 나올 수 있습니다.</p><ul>${S.choose.rels.map(p => `<li><b>${esc(p.src)}</b> → ${esc(p.rel)} → <b>${esc(p.dst)}</b> <span class="sub">${esc(p.what || '')}</span></li>`).join('')}</ul>`
        : L ? `<dl>${Object.entries(L.defs).map(([k, w]) => row(k, w, 'c2')).join('')}</dl><p class="sub">판정하면 다른 층에서 함께 쓰는 종류와 허용 관계도 나옵니다.</p>` : '<p class="sub">정보층을 고르면 나옵니다.</p>'}</div>`;
  }
  return {svg, book, parts, info, unused};
})();

// 표본을 읽은 결과
function tree(r) {                                                    // 공정마다 이어진 것을 따라 내려간다. 한 노드는 한 번만 편다
  const by = Object.fromEntries(r.nodes.map(n => [n.id, n])), near = {}, seen = new Set();
  for (const e of r.edges) { (near[e.a] ??= []).push([e.rel, e.b, 1]); (near[e.b] ??= []).push([e.rel, e.a, 0]); }
  const vals = n => n.values.length ? `<details class="more"><summary>값 ${n.values.length}개</summary><table class="list">${n.values.map(v => `<tr${v.clash ? ' class="clash"' : ''}><td>${v.col} ${esc(v.name)}</td><td><span class="pill ${v.as === 'attribute' ? 'c3' : 'c4'}">${v.as}</span></td><td>${esc(v.v)}${v.on ? ` <span class="tag">${esc(v.on)}</span>` : ''}</td><td class="sub">${v.rows.slice(0, 8).join(', ')}${v.rows.length > 8 ? ' …' : ''}행</td></tr>`).join('')}</table></details>` : '';
  const one = (n, rel, from) => {
    const again = seen.has(n.id); seen.add(n.id);
    const kids = again ? [] : (near[n.id] || []).filter(([, id]) => id !== from);
    return `<li>${rel ? `<span class="rel">${rel}</span> ` : ''}<span class="pill ${n.cat === r.process ? 'c1' : 'c2'}">${esc(n.cat)}</span> <b>${esc(n.name)}</b>${n.up ? ` <span class="sub">상위 ${esc(n.up)}</span>` : ''}${n.low ? ' <span class="tag">process_ref가 비어 상위 공정으로</span>' : ''}${again ? ' <span class="sub">위에 있음</span>' : vals(n)}${kids.length ? `<ul>${kids.map(([k, id, out]) => one(by[id], out ? `${esc(k)} →` : `← ${esc(k)}`, n.id)).join('')}</ul>` : ''}</li>`;
  };
  const top = r.nodes.filter(n => n.cat === r.process), MAX = 100, a = top.slice(0, MAX).map(n => seen.has(n.id) ? '' : one(n)).join(''), rest = top.length > MAX ? [] : r.nodes.filter(n => !seen.has(n.id));
  return `<ul class="made">${a}</ul>${top.length > MAX ? `<p class="sub">공정 ${top.length}개 가운데 ${MAX}개까지 보입니다. 전체는 엑셀에 있습니다.</p>` : ''}${rest.length ? `<h3>아직 공정이 없는 것</h3><p class="sub">원문에 공정 이름이 비어 있거나 관계를 정하지 않은 것입니다. 확정과는 상관없고, 문서를 넣을 때 공정을 정합니다.</p><ul class="made">${rest.slice(0, MAX).map(n => seen.has(n.id) ? '' : one(n)).join('')}</ul>` : ''}`;
}
