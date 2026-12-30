// 엑셀 원문 그리기 — 병합을 그대로 보이고, 숨긴 행과 열은 뺀다. 열 넓이는 글자에 맞추되 한도를 둔다.
'use strict';
const Sheet = (() => {
  const MAXR = 300, MAXC = 80, MAX = 38;                       // 넓이는 반각 글자 수
  const col = n => { let s = ''; for (; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s; };
  const idx = s => [...s].reduce((x, c) => x * 26 + c.charCodeAt(0) - 64, 0);
  const at = a => { const m = /^([A-Z]+)(\d+)$/.exec(a); return [+m[2], idx(m[1])]; };
  const text = v => String((v && typeof v === 'object' ? v.value ?? v.v : v) ?? '');
  const wide = s => Math.max(...s.split('\n').map(l => [...l].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 2 : 1), 0)));

  // 값 열에 아홉이 한 줄에 들어가는 넓이. 유난히 긴 글은 줄을 바꾼다.
  function width(s, rows, c, flat, min, max) {
    const L = [];
    for (let r = 1; r <= rows; r++) { const t = flat.has(`${r},${c}`) ? '' : text(s.cells?.[col(c) + r]).trim(); if (t) L.push(wide(t)); }
    L.sort((a, b) => a - b);
    return Math.round(Math.max(min, Math.min(max, L.length ? L[Math.floor((L.length - 1) * .9)] + 1 : 0) * 7.4 + 16));
  }
  // mark = {head(열 글자) → 머리 글, col(열) → class, cell(행, 열) → 칸에 더할 class, row(행) → {cls, tag}, hideR, hideC: Set, min: 열의 최소 픽셀,
  //   글 문서용: rows(보일 행 수), wide(열의 최대 글자 수), look(굵게, 색, 들여쓰기를 그대로), before(행) → 그 행 위에 넣을 한 줄, after(행, 마지막인가) → [{cls, body, note}] 그 행 아래에 넣을 줄들, note: {head, cell(행) → 맨 오른쪽 칸}}
  function html(s, mark = {}) {
    const nr = Math.min(s.max_row, mark.rows || MAXR), nc = Math.min(s.max_col, MAXC), hr = mark.hideR || new Set(), hc = mark.hideC || new Set();
    const R = [], Cs = [], span = {}, cover = new Set(), flat = new Set(), from = {};
    for (let r = 1; r <= nr; r++) if (!hr.has(r)) R.push(r);
    for (let c = 1; c <= nc; c++) if (!hc.has(col(c))) Cs.push(c);
    for (const m of s.merged || []) {
      const [a, b] = String(m).split(':'), [r1, c1] = at(a), [r2, c2] = at(b || a);
      if (c2 > c1) flat.add(`${r1},${c1}`);
      const rs = R.filter(r => r >= r1 && r <= r2), cs = Cs.filter(c => c >= c1 && c <= c2);
      rs.forEach(r => cs.forEach(c => cover.add(`${r},${c}`)));
      if (rs.length && cs.length) { const k = `${rs[0]},${cs[0]}`; cover.delete(k); span[k] = [rs.length, cs.length]; from[k] = a; }   // 첫 칸을 숨겨도 글은 남는다
    }
    const w = Cs.map(c => width(s, nr, c, flat, mark.min || 64, mark.wide || MAX)), cls = Object.fromEntries(Cs.map(c => [c, mark.col?.(col(c)) || '']));
    const bold = new Set(mark.look ? s.bold : []), deep = mark.look && s.indent || {}, fill = mark.look && s.fill || {}, note = mark.note, NW = 330;
    const as = a => { const f = /^(FF|00)?([0-9A-F]{6})$/i.exec(fill[a] || ''), t = [bold.has(a) ? 'font-weight:700' : '', deep[a] ? `padding-left:${7 + deep[a] * 14}px` : '', f && f[2].toUpperCase() !== 'FFFFFF' ? `background:#${f[2]};color:#111` : ''].filter(Boolean).join(';'); return t && ` style="${t}"`; };
    let h = `<thead><tr><th class="r"></th>${Cs.map(c => `<th class="${cls[c]}" data-c="${col(c)}">${mark.head ? mark.head(col(c)) : col(c)}</th>`).join('')}${note ? `<th class="note">${note.head}</th>` : ''}</tr></thead><tbody>`;
    for (const r of R) {
      const k = mark.row?.(r) || {}, up = mark.before?.(r);
      if (up) h += `<tr class="band ${k.cls || ''}"><td colspan="${Cs.length + (note ? 2 : 1)}">${up}</td></tr>`;
      h += `<tr class="${k.cls || ''}"><th class="r" data-r="${r}"><button title="누르면 이 행을 바꿀 수 있습니다">${r}</button>${k.tag ? `<i>${esc(k.tag)}</i>` : ''}</th>`;
      for (const c of Cs) {
        const id = `${r},${c}`; if (cover.has(id)) continue;
        const p = span[id], a = from[id] || col(c) + r;
        h += `<td class="${cls[c]}${mark.cell?.(r, col(c)) || ''}"${p ? ` rowspan="${p[0]}" colspan="${p[1]}"` : ''}${as(a)}>${esc(text(s.cells?.[a]))}</td>`;
      }
      h += `${note ? `<td class="note">${note.cell(r) || ''}</td>` : ''}</tr>`;
      for (const x of mark.after?.(r, r === R.at(-1)) || []) h += `<tr class="${x.cls}"><th class="r"></th><td colspan="${Cs.length}">${x.body}</td>${note ? `<td class="note">${x.note}</td>` : ''}</tr>`;
    }
    return `<div class="gridbox"><table class="grid" style="width:${w.reduce((a, b) => a + b, 0) + 74 + (note ? NW : 0)}px"><colgroup><col style="width:74px">${w.map(x => `<col style="width:${x}px">`).join('')}${note ? `<col style="width:${NW}px">` : ''}</colgroup>${h}</tbody></table></div>
      ${s.max_row > nr || s.max_col > nc ? `<p class="sub">${s.max_row}행, ${s.max_col}열 가운데 ${nr}행, ${nc}열까지 보입니다. 판정은 전체로 합니다.</p>` : ''}`;
  }
  const empty = s => { const out = []; for (let c = 1; c <= Math.min(s.max_col, MAXC); c++) { const k = col(c); if (!Array.from({length: s.max_row}, (_, i) => text(s.cells?.[k + (i + 1)]).trim()).some(Boolean)) out.push(k); } return out; };
  const filled = (s, r) => Object.keys(s.cells || {}).some(a => at(a)[0] === r && text(s.cells[a]).trim());
  return {html, col, idx, empty, filled};
})();
