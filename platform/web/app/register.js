// 양식 등록 1, 2단계 — 표의 모양과 열의 뜻. 상태는 모두 서버(/api/register)에 있다.
// 클릭은 고침(op)이 되어 바로 들어가고, 말은 코파일럿이 같은 고침으로 바꿔 전과 후를 보인 뒤 눌러야 들어간다.
'use strict';
let V = null, G = null, busy = '', note = '', pick = null, form = null, waiting = null, gridSig = '';
const st = () => V?.state, C = c => st()?.cols.find(x => x.col === c), nm = c => c === '공정' ? '공정' : C(c)?.head.replace(/\s+/g, ' ') || `${c}열`;
const span = a => a[0] === a[1] ? `${a[0]}행` : `${a[0]}~${a[1]}행`;
const jo = (w, a, b) => { const c = w.charCodeAt(w.length - 1); return w + (c >= 0xac00 && c <= 0xd7a3 ? ((c - 0xac00) % 28 ? a : b) : b); };

// ---------------------------------------------------------------- 뜻을 글로
const TONE = {coord: 'c1', kind: 'c2', point: 'c2', value: 'c3', text: 'c4', meta: 'c5'};
const say1 = (m, S = st()) => { const to = c => S.cols.find(x => x.col === c)?.head || (c ? c + '열' : '?');
  return m.as === 'coord' ? S.choose.coords[m.name] : m.as === 'kind' ? `대상: ${m.name}` : m.as === 'point' ? `골격의 ${m.name}` :
    m.as === 'value' ? `${to(m.to)}의 값${m.by_model ? '(모델마다)' : ''}` : m.as === 'text' ? `${to(m.to)}의 설명` : m.as === 'meta' ? '문서 정보' : '?'; };
const says = (c, S = st()) => c.state === 'unsure' ? '모르겠음' : c.ms.length ? c.ms.map(m => say1(m, S)).join(', ') : '읽지 않음';
const tone = c => c.state === 'unsure' ? 'cu' : c.ms.length ? TONE[c.ms[0].as] || '' : 'c0';
const BLANK = {'윗행과 같음': '윗행과 같음', '상위까지만 앎': '상위 공정까지만 앎', '값 없음': '값이 없는 것이 정상', '있어야 하는데 없음': '있어야 하는데 빠짐'};

// ---------------------------------------------------------------- 서버
async function post(act, body, say) {
  if (busy) return null;
  busy = say || '처리하는 중입니다.'; note = ''; render();
  let d;
  try { d = await (await fetch((['sample', 'drop_sample'].includes(act) ? '/api/prepare/' : '/api/register/') + act, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: V.name, ...body})})).json(); }
  catch { d = {ok: false, why: '서버와 연결이 끊겼습니다. 저장된 내용은 남아 있습니다.'}; }
  busy = '';
  if (d.ok && d.view && 'rev' in d.view) V = d.view;
  if (!d.ok) note = d.why;
  return d;
}
async function act(name, body, say) { const d = await post(name, body, say); render(); if (['judge', 'guess', 'edit', 'answer', 'ask'].includes(name)) llmPanel(); return d?.ok; }
const edit = (ops, what) => act('edit', {ops: [].concat(ops), what}, '고치고 다시 검사하는 중입니다.');

// ---------------------------------------------------------------- 위: 표본, 정하기
function setupBox() {
  const s = V.setup, f = form ??= {sheet: s?.sheet || V.sheets.find(x => x.main)?.name || '', layer: s?.layer || '', kind: s?.kind || ''}, g = V.guess;
  const hint = (k, t) => g ? `<p class="sub">${g[k].value ? `제안: <b>${esc(g[k].value)}</b> <button type="button" class="mini" data-take="${k}">이것으로</button><br>` : `제안 없음. `}${esc(g[k].why)}</p>` : '';
  const same = s && s.sheet === f.sheet && s.layer === f.layer && s.kind === f.kind.trim();
  return `<form id="setup" class="setup"><div class="three">
    <div><b>읽을 시트</b><div class="opts">${V.sheets.map(x => `<label class="opt"><input type="radio" name="sheet" value="${esc(x.name)}" ${x.name === f.sheet ? 'checked' : ''} ${x.hidden ? 'disabled' : ''}>${esc(x.name)} <span class="sub">${x.hidden ? '숨긴 시트' : `글자 있는 칸 ${x.cells}`}</span></label>`).join('')}</div>${V.sheets.length > 1 ? hint('sheet') : ''}</div>
    <div><b>정보층</b><div class="opts">${V.layers.map(x => `<label class="opt"><input type="radio" name="layer" value="${esc(x.name)}" ${x.name === f.layer ? 'checked' : ''}>${esc(x.name)} <span class="sub">${esc(x.cats.join(', '))}</span></label>`).join('')}</div>${hint('layer')}</div>
    <div><label><b>문서 종류</b><input type="text" name="kind" value="${esc(f.kind)}" placeholder="예: 관리계획서" maxlength="60"></label>${hint('kind')}</div></div>
    <div class="row"><button class="go" id="judge" ${busy || !V.llm ? 'disabled' : ''}>${st() && same ? '다시 판정' : '판정 시작'}</button>
      <button type="button" id="guess" ${busy || !V.llm ? 'disabled' : ''}>제안 받기</button>
      <span class="sub">${V.llm ? '둘 다 표본의 내용을 사내 LLM으로 보냅니다.' : 'LLM이 연결되어 있지 않습니다.'}${st() ? ' 다시 판정해도 직접 정한 것은 남습니다.' : ''}</span></div></form>`;
}

// ---------------------------------------------------------------- 가운데: 정할 것
function todoBox() {
  const S = st(), out = [], at = c => c ? `<button class="mini" data-see="${c}">${c}열 보기</button>` : '';
  for (const b of S.blocks) out.push(`<div class="problem"><b>${esc(b.title)}</b>${esc(b.why)}${b.hit.length ? `<details class="more"><summary>걸린 곳</summary>${b.hit.map(esc).join('<br>')}</details>` : ''}
    <div class="row acts">${b.opts.map(o => `<button class="mini" data-key="${esc(b.key)}" data-i="${o.i}">${esc(o.label)}</button>`).join('')}${at(b.col)}</div></div>`);
  for (const t of S.todo) {
    const c = t.col, n = esc(nm(c));
    if (t.kind === 'over') out.push(`<div class="ask1"><b>끝 행을 ${t.end}행으로 정했지만, 그 아래 ${t.rows.length}개 행도 읽히고 있습니다.</b>데이터와 모양이 같기 때문입니다. 같은 양식이라도 문서마다 행 수가 달라서 모양으로 가립니다.<br>${t.ex.map(([, x]) => esc(x)).join('<br>')}${t.rows.length > t.ex.length ? '<br>…' : ''}
      <div class="row acts"><button class="mini" data-over="skip">이 행들은 읽지 않기</button><button class="mini" data-over="read">읽어도 됩니다</button></div></div>`);
    if (t.kind === 'rows') out.push(`<div class="ask1"><b>글자가 있는데 읽지 않는 행이 ${t.rows.length}개 있습니다. 읽지 않아도 되나요?</b>${t.ex.map(([, x]) => esc(x)).join('<br>')}${t.rows.length > t.ex.length ? '<br>…' : ''}
      <div class="row acts"><button class="mini" data-leave="${t.rows.join()}">네, 읽지 않아도 됩니다</button><button class="mini" data-seer="${t.rows[0]}">${t.rows[0]}행 보기</button></div></div>`);
    if (t.kind === 'drop') out.push(`<div class="ask1"><b>${n} 열은 읽지 않으려고 합니다. 괜찮은가요?</b>${esc(t.text)}<div class="row acts"><button class="mini" data-skip="${c}">네, 읽지 않습니다</button><button class="mini" data-see="${c}">뜻 고르기</button></div></div>`);
    if (t.kind === 'unsure') out.push(`<div class="ask1"><b>${n} 열은 무엇인가요?</b>${esc(t.text)}<div class="row acts"><button class="mini" data-see="${c}">뜻 고르기</button><button class="mini" data-skip="${c}">읽지 않기</button></div></div>`);
    if (t.kind === 'carry') out.push(`<div class="ask1"><b>${n} 열의 빈칸 ${t.n}개는 윗행과 같다는 뜻인가요?</b>${t.rows.join(', ')}행${t.n > t.rows.length ? ' 등' : ''}이 비어 있습니다. LLM은 그렇게 보았지만, 맞는지는 직접 정해 주세요.
      <div class="row acts"><button class="mini" data-blank="${c}" data-m="윗행과 같음">네, 윗행과 같습니다</button><button class="mini" data-blank="${c}" data-m="값 없음">아니요, 값이 없는 것입니다</button><button class="mini" data-blank="${c}" data-m="있어야 하는데 없음">빠뜨린 것입니다</button>${at(c)}</div></div>`);
    if (t.kind === 'loose') out.push(`<div class="ask1"><b>${jo(n, '이', '가')} 아직 어디에도 이어지지 않았습니다.</b>${t.opts.length ? '어떻게 이을지 골라 주세요. 설정에서 허용한 관계만 나옵니다.' : S.proc ? '지금 표의 다른 열과 이을 수 있는 관계가 층 설정에 없습니다.' : '이 표에서 공정을 알려 주는 열을 찾지 못했습니다. 있으면 그 열의 뜻을 「공정」으로 정해 주세요. 공정이 열이 아니라 제목 행이나 시트 이름에 적혀 있으면 다음 단계의 전용 읽기 코드가 필요합니다.'}
      <div class="row acts">${t.opts.map(o => `<button class="mini" data-edge="${esc(o.join('|'))}">${esc(nm(o[0]))} → ${esc(o[1])} → ${esc(nm(o[2]))}</button>`).join('')}${at(c)}</div></div>`);
    if (t.kind === 'clash') out.push(`<div class="ask1"><b>${n}: 같은 대상에 값이 둘 이상인 곳이 ${t.n}곳 있습니다.</b>${esc(t.text)}<div class="row acts"><button class="mini" data-keep="${c}">그대로 두기</button>${at(c)}</div></div>`);
  }
  const N = V.notes;
  return `<section id="todo"><h2>정할 것 ${S.blocks.length + S.todo.length}개</h2>${out.join('') || '<p class="done">남은 것이 없습니다.</p>'}
    ${N?.length ? `<details class="more" open><summary>참고: 한 행이 한 건이 아닌 곳이 있는 것 같습니다 (${N.length})</summary>${N.map(x => `<p>${esc(x.what)} <span class="sub">${esc(x.rows)}행, 「${esc(x.quote.slice(0, 60))}」</span></p>`).join('')}<p class="sub">LLM이 본 것이라 틀릴 수 있습니다. 이런 곳을 바르게 읽는 일은 다음 단계에서 이 양식 전용 읽기 코드로 처리합니다.</p></details>` : ''}
    ${N === null ? '<p class="sub">표의 모양을 따로 살피는 일은 LLM이 답하지 않아 건너뛰었습니다.</p>' : ''}</section>`;
}
function relBox() {
  const S = st();
  return `<details class="more rel"><summary>관계 ${S.edges.length}개</summary>${S.edges.map(e => `<div class="row">${esc(nm(e.a))} → <b>${esc(e.rel)}</b> → ${esc(nm(e.b))}${e.lock ? '<span class="tag">직접 정함</span>' : ''}<button class="mini" data-cut="${esc([e.a, e.rel, e.b].join('|'))}">빼기</button></div>`).join('') || '<p class="sub">없습니다.</p>'}</details>`;
}

// ---------------------------------------------------------------- 열, 행 고치기
function pickBox() {
  if (!pick) return '<div class="pickbox"><span class="sub">표에서 열 머리나 행 번호를 누르면 여기서 바꿀 수 있습니다.</span></div>';
  const S = st(), H = S.choose;
  if (pick.r) {
    const r = pick.r, R = S.rows, b = (k, t, on) => `<button class="mini" data-row="${k}" aria-pressed="${!!on}">${t}</button>`;
    return `<div class="pickbox"><b>${r}행을 무엇으로 읽을까요?</b><div class="row acts">${b('h1', 'header 첫 행', r === R.header[0])}${b('h2', 'header 끝 행', r === R.header[1])}${b('d1', '데이터 첫 행', r === R.start)}${b('d2', '데이터 끝 행', r === R.end)}
      ${r >= R.start && r <= R.end ? b('skip', R.skip.includes(r) ? '다시 읽기' : '이 행은 건너뛰기', R.skip.includes(r)) : ''}<button class="mini" data-close="1">닫기</button></div>
      <p class="sub">header 행을 바꾸면 열 이름이 달라져 LLM이 열의 뜻을 다시 판정합니다. 직접 정한 것은 남습니다.</p></div>`;
  }
  const c = C(pick.c), m = c.ms[0] || {}, f = pick.f ??= {as: c.state === 'unsure' ? '' : m.as || 'skip', name: m.name || '', to: m.to || '', by: !!m.by_model};
  const tos = S.cols.filter(x => x.col !== c.col && x.ms.some(y => y.as === 'kind' || y.as === 'point')), sel = (id, lab, os, v) => `<label>${lab}<select id="${id}"><option value="">고르세요</option>${os.map(([a, t]) => `<option value="${esc(a)}" ${a === v ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>`;
  const AS = [['coord', '공정 위치를 알려 주는 열'], ['kind', '값마다 따로 세우는 대상'], ['value', '다른 열에 붙는 값 (비교, 검색할 것)'], ['text', '다른 열에 붙는 설명 글'], ['meta', '문서 정보 (그래프에 넣지 않음)'], ['skip', '읽지 않음']];
  if (m.as === 'point') AS.splice(2, 0, ['point', '이미 골격에 있는 대상을 가리킴']);
  const ok = f.as && (!['coord', 'kind', 'point'].includes(f.as) || f.name) && (!['value', 'text'].includes(f.as) || f.to);
  return `<div class="pickbox"><b>${c.col}열 ${esc(c.head)}</b> <span class="sub">지금: ${esc(says(c))}${c.lock ? ' (직접 정함)' : ''}${c.quote ? `. 근거: 「${esc(c.quote.slice(0, 50))}」` : ''}${c.why ? `. ${esc(c.why)}` : ''}</span>
    <div class="fields">${sel('fas', '이 열의 뜻', AS, f.as)}
      ${f.as === 'coord' ? sel('fname', '무엇의 위치', Object.entries(H.coords), f.name) : ''}
      ${f.as === 'kind' || f.as === 'point' ? sel('fname', '종류', Object.keys(H.cats).map(k => [k, k]), f.name) : ''}
      ${f.as === 'value' || f.as === 'text' ? sel('fto', '어느 열에 붙나요', tos.map(x => [x.col, `${x.col}열 ${nm(x.col)}`]), f.to) : ''}
      ${c.ms.length ? sel('fblank', `빈칸의 뜻 (빈칸 ${c.empty}개)`, H.blanks.map(k => [k, BLANK[k] || k]), c.blank?.m) : ''}</div>
    ${f.as === 'value' ? `<label class="chk"><input type="checkbox" id="fby" ${f.by ? 'checked' : ''}>모델이나 라인에 따라 값이 다릅니다</label>` : ''}
    ${c.ms.length ? `<label class="chk"><input type="checkbox" id="fmulti" ${c.multi ? 'checked' : ''}>한 칸에 값이 여러 개 들어 있습니다</label>` : ''}
    ${['kind', 'point'].includes(f.as) && H.cats[f.name] ? `<details class="more"><summary>${esc(f.name)}의 정의</summary>${esc(H.cats[f.name])}</details>` : ''}
    ${['value', 'text'].includes(f.as) && !tos.length ? '<p class="err">붙일 대상이 되는 열이 없습니다. 대상 열을 먼저 정해 주세요.</p>' : ''}
    <div class="row acts"><button class="go mini" id="fgo" ${ok ? '' : 'disabled'}>이 뜻으로 정하기</button>${c.lock || c.state === 'unsure' ? '' : '<button class="mini" id="fok">지금 판정이 맞음</button>'}<button class="mini" data-close="1">닫기</button></div></div>`;
}

// ---------------------------------------------------------------- 원문
function marks() {
  const S = st(); if (!S) return {};
  const R = S.rows, un = new Set(R.unread);
  return {
    head: c => { const x = C(c); return `<button aria-pressed="${pick?.c === c}"><span>${c}</span><b>${x ? esc(says(x)) : ''}</b>${x?.lock ? '<i>직접 정함</i>' : ''}</button>`; },
    col: c => { const x = C(c); return (x ? tone(x) : '') + (pick?.c === c ? ' on' : ''); },
    row: r => ({cls: (r >= R.header[0] && r <= R.header[1] ? 'hd' : r < R.header[0] ? 'pre' : R.skip.includes(r) || un.has(r) || r > R.end && !un.has(r) ? 'off' : '') + (pick?.r === r ? ' on' : ''),
      tag: r >= R.header[0] && r <= R.header[1] ? 'header' : r === R.start ? '시작' : r === R.end ? '끝' : R.skip.includes(r) || un.has(r) ? '안 읽음' : '', title: '누르면 바꿀 수 있습니다'}),
  };
}
function grid() {
  const s = G?.sheets.find(x => x.name === (st() ? V.setup.sheet : form?.sheet)); if (!s) return '';
  const S = st(), off = S?.cols.filter(c => c.state === 'skip' && c.ex.length) || [];
  return `<section id="gridsec"><div class="row"><h2>원문</h2>${S ? `<span class="sub">header ${span(S.rows.header)}, 데이터 ${S.rows.start}~${S.rows.end}행. 읽는 행 ${S.rows.read}개${S.rows.unread.length ? `, 읽지 않는 행 ${S.rows.unread.length}개` : ''}${off.length ? `, 읽지 않는 열 ${off.map(c => c.col).join(', ')}` : ''}</span>` : ''}</div>
    ${S ? `<div class="legend"><span class="c1">공정 위치</span><span class="c2">대상</span><span class="c3">값</span><span class="c4">설명</span><span class="c5">문서 정보</span><span class="cu">모르겠음</span><span class="c0">읽지 않음</span></div>${pickBox()}` : ''}${Sheet.html(s, marks())}</section>`;
}

function render() {
  const B = $('body'), box = document.querySelector('.gridbox'), y = box && [box.scrollLeft, box.scrollTop];
  if (!V.applied) { B.innerHTML = '<div class="problem"><b>준비가 끝나지 않았습니다.</b>층 설정과 공정 골격을 먼저 적용해야 합니다.</div><p><a class="go" href="/prepare">준비 화면으로</a></p>'; talk(); return; }
  B.innerHTML = `<div class="row files">${V.samples.map(n => `<button class="mini" data-s="${esc(n)}" aria-pressed="${n === V.name}">${esc(n)}</button>`).join('')}
      <button class="mini" id="add">표본 넣기</button>${V.name ? '<button class="mini" id="del">이 표본 빼기</button>' : ''}</div><input id="file" type="file" accept=".xlsx,.xlsm" hidden>
    ${V.samples.length ? '' : '<div id="drop" tabindex="0" role="button"><b>표본 엑셀 파일을 놓거나 눌러서 고르세요</b><span>프로젝트 폴더에만 저장됩니다. 넣는 것만으로는 LLM에 보내지 않습니다.</span></div>'}
    ${V.name && V.sheets ? setupBox() : ''}
    <p id="busy" role="status">${esc(busy)}</p>${note ? `<div class="problem" role="alert"><b>${esc(note)}</b></div>` : ''}
    ${V.stale ? '<div class="problem warn"><b>판정한 뒤에 정보층 설정이 바뀌었습니다.</b>「다시 판정」을 눌러 주세요.</div>' : ''}
    ${st() ? `<div class="row"><button id="undo" ${V.undo.length ? '' : 'disabled'}>한 번 되돌리기</button>${V.undo.length ? `<span class="sub">마지막에 한 것: ${esc(V.undo[0])}</span>` : ''}</div>${todoBox()}${relBox()}` : ''}
    ${V.name ? grid() : ''}`;
  const nb = document.querySelector('.gridbox'); if (y && nb) [nb.scrollLeft, nb.scrollTop] = y;
  if (busy) B.querySelectorAll('button,input,select').forEach(b => { b.disabled = true; });
  talk();
}

// ---------------------------------------------------------------- 누르기
async function put(f) {
  if (!f) return;
  if (f.size > 25e6) { note = '파일이 너무 큽니다(25MB까지).'; render(); return; }
  const data = await new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1] || ''); r.readAsDataURL(f); });
  const d = await post('sample', {name: f.name, data}, '여는 중입니다.');
  if (d?.ok) await show(d.out.name); else render();
}
async function show(n) {
  busy = '여는 중입니다.'; note = ''; pick = form = G = null; if (V.applied) render();
  try {
    const [a, b] = await Promise.all(['/api/register', '/api/sample'].map(async u => { const r = await fetch(`${u}?name=${encodeURIComponent(n)}`, {cache: 'no-store'}), d = await r.json(); if (!r.ok) throw Error(d.why); return d; }));
    V = a; G = b; form = null;                                   // 앞 표본에서 고르던 것이 남지 않게
  } catch (e) { note = e.message; }
  busy = ''; render();
}
const goCol = c => { pick = {c}; render(); document.querySelector('.pickbox').scrollIntoView({block: 'center'}); const h = document.querySelector(`.grid th[data-c="${c}"]`), g = document.querySelector('.gridbox'); if (h) g.scrollLeft = Math.max(0, h.offsetLeft - 200); };
$('body').onclick = async e => {
  const b = e.target.closest('button,#drop'); if (!b || busy) return;
  const D = b.dataset, S = st();
  if (b.id === 'drop' || b.id === 'add') $('file').click();
  else if (D.s) show(D.s);
  else if (b.id === 'del') { if (confirm(`${V.name}과(와) 그 등록 초안을 지울까요?`)) { const d = await post('drop_sample', {}); if (d?.ok) boot(); else render(); } }
  else if (b.id === 'guess') act('guess', {}, 'LLM이 표본을 보고 있습니다.');
  else if (D.take) { form[D.take] = V.guess[D.take].value; render(); }
  else if (b.id === 'undo') { pick = null; act('undo'); }
  else if (D.see) goCol(D.see);
  else if (D.seer) { pick = {r: +D.seer}; render(); const g = document.querySelector('.gridbox'), h = g.querySelector(`th[data-r="${D.seer}"]`); g.scrollIntoView({block: 'center'}); if (h) g.scrollTop = Math.max(0, h.offsetTop - 120); }
  else if (D.over) { const t = S.todo.find(x => x.kind === 'over'), R = S.rows; edit({do: 'rows', header: R.header, data: {start: R.start, end: t.rows.at(-1), skip: D.over === 'skip' ? [...R.skip, ...t.rows] : R.skip}}, '끝 행 아래의 행'); }
  else if (D.leave) edit({do: 'leave', rows: D.leave.split(',').map(Number)}, '읽지 않는 행 확인');
  else if (D.close) { pick = null; render(); }
  else if (D.skip) edit({do: 'col', col: D.skip, as: 'skip'}, `${nm(D.skip)}을(를) 읽지 않기로 함`);
  else if (D.blank) edit({do: 'blank', col: D.blank, meaning: D.m}, `${nm(D.blank)}의 빈칸`);
  else if (D.key) edit({do: 'opt', key: D.key, i: +D.i}, b.textContent);
  else if (D.keep) edit({do: 'keep', col: D.keep}, `${nm(D.keep)} 그대로 두기`);
  else if (D.edge || D.cut) { const [a, rel, z] = (D.edge || D.cut).split('|'); edit({do: D.edge ? 'edge_add' : 'edge_del', col: a, rel, other: z}, `관계 ${D.edge ? '더하기' : '빼기'}`); }
  else if (b.id === 'fok') { const c = pick.c; pick = null; edit({do: 'ok', col: c}, `${nm(c)} 확인`); }
  else if (b.id === 'fgo') { const c = pick.c, f = pick.f; if (await edit({do: 'col', col: c, as: f.as, name: f.name, to: f.to, by_model: f.by}, `${nm(c)}의 뜻`)) { pick = {c}; render(); } }
  else if (D.row) {
    const r = pick.r, R = S.rows, h = [...R.header], d = {start: R.start, end: R.end, skip: [...R.skip]};
    if (D.row === 'h1') { h[0] = r; h[1] = Math.max(h[1], r); if (r < R.header[0] && R.header[0] - r > 1) h[1] = r; }
    if (D.row === 'h2') { h[1] = r; h[0] = Math.min(h[0], r); }
    if (D.row === 'd1') d.start = r;
    if (D.row === 'd2') d.end = r;
    if (D.row === 'skip') d.skip = d.skip.includes(r) ? d.skip.filter(x => x !== r) : [...d.skip, r];
    if (D.row[0] === 'h' && d.start <= h[1]) d.start = h[1] + 1;
    pick = null; edit({do: 'rows', header: h, data: d}, `${r}행`);
  }
  else if (b.closest('th')) { const t = b.closest('th').dataset; if (!S) return; pick = t.c ? (pick?.c === t.c ? null : {c: t.c}) : t.r ? (pick?.r === +t.r ? null : {r: +t.r}) : null; render(); }
};
$('body').onchange = e => {
  const t = e.target;
  if (t.id === 'file') put(t.files[0]);
  else if (t.name) { form[t.name] = t.value; if (t.name === 'sheet' || t.name === 'layer') render(); }
  else if (t.id === 'fas') { pick.f = {as: t.value, name: '', to: '', by: false}; render(); }
  else if (t.id === 'fname') { pick.f.name = t.value; render(); }
  else if (t.id === 'fto') { pick.f.to = t.value; render(); }
  else if (t.id === 'fby') pick.f.by = t.checked;
  else if (t.id === 'fblank' && t.value) edit({do: 'blank', col: pick.c, meaning: t.value}, `${nm(pick.c)}의 빈칸`);
  else if (t.id === 'fmulti') edit({do: 'multi', col: pick.c, on: t.checked}, `${nm(pick.c)}의 여러 값`);
};
$('body').onkeydown = e => { if (e.target.id === 'drop' && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); $('file').click(); } };
$('body').onsubmit = async e => {
  e.preventDefault(); if (busy) return;
  form.kind = e.target.elements.kind.value; const s = V.setup;
  if (st() && s && (s.sheet !== form.sheet || s.layer !== form.layer) && !confirm('시트나 정보층을 바꾸면 앞 판정과 직접 정한 것이 사라집니다. 바꿀까요?')) return;
  pick = null; const f = {...form}, d = await post('setup', f); if (!d?.ok) { render(); return; }
  form = null; act('judge', {}, 'LLM이 header 행과 열의 뜻을 찾고, 코드가 검사하는 중입니다. 30초쯤 걸립니다.');
};
const main = document.querySelector('main');
main.ondragover = e => e.preventDefault();
main.ondrop = e => { e.preventDefault(); if (V?.applied && !busy) put(e.dataTransfer.files[0]); };

// ---------------------------------------------------------------- 코파일럿
function changes(a, b) {
  const out = [];
  if (span(a.rows.header) !== span(b.rows.header)) out.push(['header', span(a.rows.header), span(b.rows.header)]);
  const d = r => `${r.start}~${r.end}행${r.skip.length ? `, 건너뜀 ${r.skip.join(', ')}` : ''}`; if (d(a.rows) !== d(b.rows)) out.push(['데이터', d(a.rows), d(b.rows)]);
  a.cols.forEach((x, i) => { const y = b.cols[i], full = (c, S) => says(c, S) + (c.multi ? ', 여러 값' : '') + (c.blank && c.empty ? `, 빈칸은 ${BLANK[c.blank.m]}` : ''), p = full(x, a), q = full(y, b); if (p !== q) out.push([`${x.col}열 ${x.head}`, p, q, x.lock]); });
  const E = s => new Set(s.edges.map(e => `${s.cols.find(c => c.col === e.a)?.head || e.a} → ${e.rel} → ${s.cols.find(c => c.col === e.b)?.head || e.b}`)), p = E(a), q = E(b);
  p.forEach(x => q.has(x) || out.push(['관계', x, '없음'])); q.forEach(x => p.has(x) || out.push(['관계', '없음', x]));
  const n = b.blocks.length + b.todo.length, m = a.blocks.length + a.todo.length; if (n !== m) out.push(['정할 것', `${m}개`, `${n}개`]);
  return out;
}
const bubble = m => { const E = m.edit; return `<div class="msg ${m.who === 'me' ? 'me' : ''} ${m.bad ? 'bad' : ''} ${E?.ops ? 'wide' : ''}">${m.pick ? `<span class="tag">${esc(m.pick)}</span> ` : ''}${esc(m.text)}${!E ? '' : E.state !== 'open' ? `<div class="row sub">${E.state === 'done' ? '고쳤습니다.' : '고치지 않았습니다.'}</div>` :
  `<table class="ba"><tr><th></th><th>전</th><th>후</th></tr>${E.head ? `<tr><td>header</td><td>${span(E.before.rows.header)}</td><td>${span(E.ops[0].header)}</td></tr>` : changes(E.before, E.after).map(([k, a, b, l]) => `<tr><td>${esc(k)}${l ? '<br><span class="tag">직접 정했던 것</span>' : ''}</td><td>${esc(a)}</td><td>${esc(b)}</td></tr>`).join('')}</table>
  ${E.head ? '<p class="sub">고치면 LLM이 열의 뜻을 다시 판정합니다.</p>' : ''}<div class="row"><button class="go mini" data-yes="1">이대로 고치기</button><button class="mini" data-yes="0">그만두기</button></div>`}</div>`; };
function talk() {
  const g = V.guide, c = V.chat || [], parts = c.map(bubble);
  const now = g ? `<div class="msg now"><b>${esc(g.now)}</b>${esc(g.todo)}</div>` : `<div class="msg now"><b>${V.applied ? '표본 엑셀을 넣어 주세요.' : '준비를 먼저 끝내 주세요.'}</b>${V.applied ? '등록하려는 양식으로 된 문서 한 건이면 됩니다.' : ''}</div>`;
  if (waiting) parts.push(`<div class="msg me">${esc(waiting)}</div><div class="msg sub" id="wait">원문과 판정을 보고 있습니다.</div>`); else parts.push(now);
  $('log').innerHTML = parts.join(''); $('log').scrollTop = $('log').scrollHeight;
  $('clear').hidden = !c.length; const can = !!st() && V.llm; $('ask').disabled = !can; $('ask').placeholder = can ? '묻거나 고칠 것을 적으세요' : '판정한 뒤에 물어볼 수 있습니다';
  $('askf').querySelector('button').disabled = !can || !!busy;
  const p = pick?.c ? `${pick.c}열 ${nm(pick.c)}` : pick?.r ? `${pick.r}행` : ''; $('pick').hidden = !p; $('pick').innerHTML = p ? `짚은 곳: <b>${esc(p)}</b>` : '';
}
$('askf').onsubmit = async e => {
  e.preventDefault(); const text = $('ask').value.trim(); if (!text || busy) return;
  const p = pick?.c ? `${pick.c}열 ${nm(pick.c)}` : pick?.r ? `${pick.r}행` : null;
  $('ask').value = ''; $('ask').style.height = ''; waiting = text; const d = await post('ask', {text, pick: p}, '코파일럿이 보고 있습니다.'); waiting = null;
  if (d && !d.ok) await refresh(); render(); llmPanel();
};
async function refresh() { try { const d = await (await fetch(`/api/register?name=${encodeURIComponent(V.name)}`, {cache: 'no-store'})).json(); if (d.rev) V = d; } catch { /* 연결 안내는 이미 보였다 */ } }
$('ask').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askf').requestSubmit(); } };
$('ask').oninput = () => { $('ask').style.height = 'auto'; $('ask').style.height = $('ask').scrollHeight + 2 + 'px'; };
$('log').onclick = e => { const b = e.target.closest('[data-yes]'); if (b && !busy) { pick = null; act('answer', {yes: b.dataset.yes === '1'}, b.dataset.yes === '1' ? '고치고 다시 검사하는 중입니다.' : ''); } };
$('clear').onclick = () => { if (!busy && confirm('대화를 지울까요? 판정은 그대로 있습니다.')) act('clear'); };

async function boot() {
  try { V = await (await fetch('/api/register', {cache: 'no-store'})).json(); G = form = pick = null; if (V.applied && V.samples[0]) await show(V.samples[0]); else render(); }
  catch { $('body').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b></div>'; }
}
boot();
