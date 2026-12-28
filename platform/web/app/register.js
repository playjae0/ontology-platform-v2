// 양식 등록 — 지금은 표본을 넣고 원문을 보는 데까지. 표 읽는 법을 LLM이 만드는 단계는 아직 없다.
'use strict';
let V = null, name = null, G = null, sheet = 0, note = '', busy = '';
const col = n => { let s = ''; for (; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s; };
const at = a => { const m = /^([A-Z]+)(\d+)$/.exec(a); return [+m[2], [...m[1]].reduce((x, c) => x * 26 + c.charCodeAt(0) - 64, 0)]; };

function table(s) {
  const rows = Math.min(s.max_row, 300), cols = Math.min(s.max_col, 60), span = {}, hide = new Set();
  for (const m of s.merged || []) {
    const [a, b] = String(m).split(':'), [r1, c1] = at(a), [r2, c2] = at(b || a);
    span[`${r1},${c1}`] = [r2 - r1 + 1, c2 - c1 + 1];
    for (let r = r1; r <= Math.min(r2, rows); r++) for (let c = c1; c <= Math.min(c2, cols); c++) if (r !== r1 || c !== c1) hide.add(`${r},${c}`);
  }
  let h = `<tr><th class="r"></th>${Array.from({length: cols}, (_, i) => `<th>${col(i + 1)}</th>`).join('')}</tr>`;
  for (let r = 1; r <= rows; r++) {
    h += `<tr><th class="r">${r}</th>`;
    for (let c = 1; c <= cols; c++) {
      const k = `${r},${c}`; if (hide.has(k)) continue;
      const p = span[k], v = s.cells?.[col(c) + r];
      h += `<td${p ? ` rowspan="${Math.min(p[0], rows - r + 1)}" colspan="${Math.min(p[1], cols - c + 1)}"` : ''}>${esc(v && typeof v === 'object' ? v.value ?? v.v : v)}</td>`;
    }
    h += '</tr>';
  }
  return `<p class="sub">${s.max_row}행, ${s.max_col}열${s.max_row > rows || s.max_col > cols ? `. 화면에는 ${rows}행, ${cols}열까지 보입니다` : ''}</p><div class="gridbox"><table class="grid">${h}</table></div>`;
}
function render() {
  if (!V.applied) { $('body').innerHTML = '<div class="problem"><b>준비가 끝나지 않았습니다.</b>층 설정, 공통 설정, 공정 골격을 먼저 적용해야 합니다.</div><p><a class="go" href="/prepare">준비 화면으로</a></p>'; return; }
  $('body').innerHTML = `<div id="drop" tabindex="0" role="button"><b>표본 엑셀 파일을 놓거나 눌러서 고르세요</b><span>프로젝트 폴더에만 저장됩니다. 넣는 것만으로는 LLM에 보내지 않습니다.</span></div>
    <input id="file" type="file" accept=".xlsx,.xlsm" hidden><p role="status">${esc(busy)}</p>${note ? `<div class="problem" role="alert"><b>${esc(note)}</b></div>` : ''}
    ${V.samples.length ? `<div class="tabs">${V.samples.map(n => `<button data-s="${esc(n)}" aria-pressed="${n === name}">${esc(n)}</button>`).join('')}</div>` : ''}
    ${G ? `<div class="problem warn"><b>지금은 원문 보기까지 됩니다.</b>LLM이 이 표를 읽는 방법을 만들고 함께 고치는 단계는 아직 만드는 중입니다.</div>
      <div class="tabs">${G.sheets.map((s, i) => `<button data-t="${i}" aria-pressed="${i === sheet}">${esc(s.name)}</button>`).join('')}<button data-del="1">이 표본 빼기</button></div>${table(G.sheets[sheet])}` : ''}`;
  const d = $('drop'), f = $('file');
  d.onclick = () => f.click(); d.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); f.click(); } };
  d.ondragover = e => { e.preventDefault(); d.classList.add('over'); }; d.ondragleave = () => d.classList.remove('over');
  d.ondrop = e => { e.preventDefault(); d.classList.remove('over'); if (e.dataTransfer.files[0]) put(e.dataTransfer.files[0]); };
  f.onchange = () => f.files[0] && put(f.files[0]);
}
async function post(act, body) {
  try { const d = await (await fetch('/api/prepare/' + act, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})).json(); if (d.view) V = d.view; return d; }
  catch { return {ok: false, why: '서버와 연결이 끊겼습니다.'}; }
}
async function put(f) {
  if (f.size > 25e6) { note = '파일이 너무 큽니다(25MB까지).'; render(); return; }
  busy = '여는 중입니다.'; note = ''; render();
  const data = await new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1] || ''); r.readAsDataURL(f); });
  const d = await post('sample', {name: f.name, data});
  busy = ''; if (!d.ok) { note = d.why; render(); return; }
  await show(d.out.name);
}
async function show(n) {
  name = n; G = null; sheet = 0; note = ''; busy = '여는 중입니다.'; render();
  const r = await fetch('/api/sample?name=' + encodeURIComponent(n)), d = await r.json(); busy = '';
  if (r.ok) G = d; else note = d.why;
  render();
}
$('body').onclick = async e => {
  const b = e.target.closest('button'); if (!b || busy) return;
  if (b.dataset.s) show(b.dataset.s);
  else if (b.dataset.t) { sheet = +b.dataset.t; render(); }
  else if (b.dataset.del && confirm(`${name}을(를) 뺄까요?`)) { const d = await post('drop_sample', {name}); G = null; name = null; note = d.ok ? '' : d.why; render(); }
};
(async () => {
  try { V = await (await fetch('/api/prepare', {cache: 'no-store'})).json(); if (V.applied && V.samples[0]) await show(V.samples[0]); else render(); }
  catch { $('body').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b></div>'; }
})();
