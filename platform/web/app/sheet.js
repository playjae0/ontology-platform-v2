// 엑셀 원문 그리기 — 병합을 그대로 보이고, 열 넓이는 글자에 맞추되 좁게도 넓게도 한도를 둔다.
'use strict';
const Sheet = (() => {
  const MAXR = 300, MAXC = 60, MIN = 7, MAX = 38;               // 넓이는 반각 글자 수
  const col = n => { let s = ''; for (; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s; };
  const at = a => { const m = /^([A-Z]+)(\d+)$/.exec(a); return [+m[2], [...m[1]].reduce((x, c) => x * 26 + c.charCodeAt(0) - 64, 0)]; };
  const text = v => String((v && typeof v === 'object' ? v.value ?? v.v : v) ?? '');
  const wide = s => Math.max(...s.split('\n').map(l => [...l].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 2 : 1), 0)));

  // 대부분의 값(열에 아홉)이 한 줄에 들어가는 넓이. 유난히 긴 글은 줄을 바꾼다.
  function widths(s, rows, cols, span) {
    return Array.from({length: cols}, (_, i) => {
      const L = [];
      for (let r = 1; r <= rows; r++) { const p = span[`${r},${i + 1}`], t = text(s.cells?.[col(i + 1) + r]).trim(); if (t && !(p && p[1] > 1)) L.push(wide(t)); }
      L.sort((a, b) => a - b);
      return Math.round(Math.min(MAX, Math.max(MIN, L.length ? L[Math.floor((L.length - 1) * .9)] + 1 : MIN)) * 7.4 + 16);
    });
  }
  // `mark` = {head(열 글자) → 열 머리 글, col(열) → class, row(행) → {cls, tag, title}}
  function html(s, mark = {}) {
    const rows = Math.min(s.max_row, MAXR), cols = Math.min(s.max_col, MAXC), span = {}, hide = new Set();
    for (const m of s.merged || []) {
      const [a, b] = String(m).split(':'), [r1, c1] = at(a), [r2, c2] = at(b || a);
      span[`${r1},${c1}`] = [r2 - r1 + 1, c2 - c1 + 1];
      for (let r = r1; r <= Math.min(r2, rows); r++) for (let c = c1; c <= Math.min(c2, cols); c++) if (r !== r1 || c !== c1) hide.add(`${r},${c}`);
    }
    const w = widths(s, rows, cols, span), names = Array.from({length: cols}, (_, i) => col(i + 1)), cc = names.map(c => mark.col?.(c) || '');
    let h = `<thead><tr><th class="r"></th>${names.map((c, i) => `<th class="${cc[i]}" data-c="${c}">${mark.head ? mark.head(c) : c}</th>`).join('')}</tr></thead><tbody>`;
    for (let r = 1; r <= rows; r++) {
      const k = mark.row?.(r) || {};
      h += `<tr class="${k.cls || ''}"><th class="r" data-r="${r}" title="${esc(k.title || '')}">${mark.row ? `<button>${r}</button>` : r}${k.tag ? `<i>${esc(k.tag)}</i>` : ''}</th>`;
      for (let c = 1; c <= cols; c++) {
        if (hide.has(`${r},${c}`)) continue;
        const p = span[`${r},${c}`];
        h += `<td class="${cc[c - 1]}"${p ? ` rowspan="${Math.min(p[0], rows - r + 1)}" colspan="${Math.min(p[1], cols - c + 1)}"` : ''}>${esc(text(s.cells?.[names[c - 1] + r]))}</td>`;
      }
      h += '</tr>';
    }
    return `<div class="gridbox"><table class="grid" style="width:${w.reduce((a, b) => a + b, 0) + 78}px"><colgroup><col style="width:78px">${w.map(x => `<col style="width:${x}px">`).join('')}</colgroup>${h}</tbody></table></div>
      ${s.max_row > rows || s.max_col > cols ? `<p class="sub">${s.max_row}행, ${s.max_col}열 가운데 ${rows}행, ${cols}열까지 보입니다. 판정은 전체로 합니다.</p>` : ''}`;
  }
  return {html, widths, col};
})();
