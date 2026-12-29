// 문서 인입 — 문서를 읽어 보고, 골격에서 찾지 못한 이름을 정한 뒤 넣는다. 상태는 모두 서버(/api/ingest)에 있다.
'use strict';
let V = null, G = null, busy = '', note = '', hot = null, waiting = null, tab = 'names', row = null, node = null;       // tab: 오른쪽 위에 보이는 것, row: 고른 행, node: 스키마에서 고른 동그라미
// 이 페이지를 떠날 때까지 남는다: 숨긴 것을 다시 보일지, 공정 고르기에서 펼친 공정과 보던 자리
const show = {top: false, skip: false, meta: false, none: false}, unfolded = new Set(); let foldSet = false, treeAt = 0;
const B = (a, t, go) => `<button type="button" class="${go ? 'go' : 'mini'}" ${a}>${t}</button>`;
const T = id => V.tree.find(t => t.id === id), path = id => T(id)?.path || id || '';
const nm = k => V.names.find(x => x.key === k);

async function post(act, body, say) {
  if (busy) return {ok: false};
  busy = say || '저장하는 중입니다.'; note = ''; render();
  let d;
  try { d = await (await fetch('/api/ingest/' + act, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: V.name, ...body})})).json(); }
  catch { d = {ok: false, why: '서버와 연결이 끊겼습니다. 서버가 켜져 있는지 확인하세요. 정한 것은 남아 있습니다.'}; }
  busy = '';
  if (d.view) V = d.view; else note = d.why || '처리하지 못했습니다.';
  render(); llmPanel();
  return d;
}
async function open(name) {
  busy = name ? '문서를 읽고 골격과 맞춰 보는 중입니다.' : '불러오는 중입니다.'; note = ''; hot = row = node = null; tab = 'names'; if (V) render();
  const get = async u => { const d = await (await fetch(u, {cache: 'no-store'})).json(); if (d.why && !d.guide) throw d.why; return d; };
  try {
    const q = name ? '?name=' + encodeURIComponent(name) : '';
    [V, G] = await Promise.all([get('/api/ingest' + q), name ? get('/api/ingest/grid' + q) : null]);
  } catch (e) { note = typeof e === 'string' ? e : '서버와 연결이 끊겼습니다.'; if (name && V) V.name = null; }
  busy = '';
  history.replaceState(null, '', V?.name ? '#' + encodeURIComponent(V.name) : location.pathname);
  if (V) render(); else $('doc').innerHTML = `<div class="problem">${esc(note)}</div>`;
}
async function upload(f) {
  if (!f) return;
  const data = await new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1]); r.readAsDataURL(f); });
  const d = await post('add', {name: f.name, data}, '문서를 올리는 중입니다.');
  if (d.ok) open(d.out.name);
}

// ---------------------------------------------------------------- 그리기
function render() {
  setup(); tools(); sheet(); side(); chat();
  $('notice').innerHTML = busy ? `<div class="run">${esc(busy)}</div>` : note ? `<div class="problem" role="alert"><b>${esc(note)}</b></div>` : '';
  document.querySelectorAll('main button,aside button,main select').forEach(b => { if (busy) b.disabled = true; });
}
function setup() {
  const f = V.form;
  $('setup').innerHTML = !V.docs.length || !V.ready || !V.forms.length ? '' : `<form><div class="line">
    <label>문서<select id="which"><option value="">문서 목록</option>${V.docs.map(d => `<option ${d.name === V.name ? 'selected' : ''} value="${esc(d.name)}">${esc(d.name)}${d.put ? ` (${d.put.in}/${d.put.rows}행 들어감)` : ''}</option>`).join('')}</select></label>
    ${B('id="up"', '문서 올리기')}
    ${V.name && f ? `<label ${V.suggest && V.coord === V.suggest ? 'class="got"' : ''}>이 문서의 공정<select id="coord"><option value="">정하지 않음</option>${V.tree.filter(t => t.depth < 2 || t.id === V.coord).map(t => `<option value="${esc(t.id)}" ${t.id === V.coord ? 'selected' : ''}>${'　'.repeat(t.depth)}${esc(t.name)}</option>`).join('')}</select></label>
      <span class="sub">양식 ${esc(f.dt)}${f.variant ? '의 변형' : ''} · 정보층 ${esc(f.layer)} · 시트 ${esc(f.sheet)}${V.suggest && V.coord === V.suggest ? '<br>공정은 파일이나 시트 이름에서 찾았습니다. 다르면 바꾸세요.' : ''}</span>` : ''}
    ${V.name && !V.put ? B('id="dropd"', '목록에서 빼기') : ''}</div></form>`;
}
function tools() {
  const c = V.count, p = V.put; if (!c) { $('tools').innerHTML = ''; return; }
  const more = p && !c.todo, n = p && Object.values(p.result.nodes).reduce((a, b) => a + b, 0);
  $('tools').innerHTML = `<div class="sum"><span><i class="k-in"></i>${p && more ? '들어간 행' : '들어갈 행'} <b>${more ? p.result.in.length : c.in}</b></span><span><i class="k-hold"></i>보류 <b>${more ? p.result.left.length - c.out : c.hold}</b></span>${c.out ? `<span><i class="k-out"></i>제외 <b>${c.out}</b></span>` : ''}<span class="sub">전체 ${c.rows}행</span></div>
    <span class="gap"></span>${V.undo ? B('id="undo"', '방금 넣은 것 되돌리기') : ''}
    ${B(`id="put" ${more ? 'disabled title="새로 정한 이름이 없습니다"' : ''}`, p ? '다시 넣기' : `${c.in}행 넣기`, true)}
    ${p ? `<div class="says" style="flex:1 0 100%;margin:0"><span><b>${esc(p.at)}에 넣었습니다.</b> 새 노드 ${n}개, 관계 ${p.result.edges}개가 그래프에 있습니다.</span>${Object.entries(p.result.later).map(([k, v]) => `<span>${esc(k)} ${v}건은 결과 화면에서 확인합니다(아직 만들지 않았습니다).</span>`).join('')}</div>` : ''}`;
}
function sheet() {
  const D = $('doc');
  if (!V.ready) { D.innerHTML = '<div class="problem"><b>준비가 끝나지 않았습니다.</b>정보층과 공정 골격을 먼저 적용해야 합니다.</div><p><a class="go" href="/prepare">준비로</a></p>'; return; }
  if (!V.forms.length) { D.innerHTML = '<div class="problem"><b>등록한 양식이 없습니다.</b>문서를 읽으려면 그 문서의 양식을 먼저 확정해야 합니다.</div><p><a class="go" href="/register">양식 등록으로</a></p>'; return; }
  if (!V.name) {
    D.innerHTML = `<div class="doclist"><div id="drop" tabindex="0" role="button" aria-label="문서 고르기"><b>문서를 여기에 놓거나 눌러서 고르세요</b><span>엑셀(.xlsx, .xlsm) 한 개씩 넣습니다. 올리면 읽어 보기만 하고, 그래프에는 아직 넣지 않습니다.</span></div>
      ${V.docs.length ? `<h2>올린 문서</h2>${V.docs.map(d => `<div class="one"><button class="lnk" data-open="${esc(d.name)}">${esc(d.name)}</button><span class="sub">${d.put ? `${d.put.rows}행 가운데 ${d.put.in}행 들어감 · ${esc(d.put.at)}` : '아직 넣지 않음'}</span></div>`).join('')}` : ''}
      ${V.samples.length ? `<h2>양식 등록에 쓴 표본</h2>${V.samples.map(s => `<div class="one"><span>${esc(s)}</span>${B(`data-take="${esc(s)}"`, '이 표본을 문서로 넣기')}</div>`).join('')}` : ''}</div>`;
    return;
  }
  if (V.no?.near?.length) { noForm(D); return; }
  if (V.no) { D.innerHTML = `<div class="problem"><b>${esc(V.no.why)}</b>이 문서로 양식을 등록하면 넣을 수 있습니다.<details><summary>자세히</summary><pre>${esc(V.no.raw)}</pre></details></div><p><a class="go" href="/register">양식 등록으로</a></p>`; return; }
  const s = G?.sheets.find(x => x.name === V.form.sheet); if (!s) { D.innerHTML = ''; return; }
  const old = D.querySelector('.gridbox'), at = old && [old.scrollTop, old.scrollLeft];
  const by = Object.fromEntries(V.rows.map(r => [r.row, r])), L = V.layout, used = new Set([...L.skip, ...L.meta]);
  const cut = {top: Array.from({length: L.top - 1}, (_, i) => i + 1), skip: L.skip, meta: L.meta, none: Sheet.empty(s).filter(c => !used.has(c))}, gone = k => show[k] ? [] : cut[k];
  const say = {top: n => `header 위 ${n}행`, skip: n => `읽지 않는 열 ${n}개`, meta: n => `문서 정보 열 ${n}개`, none: n => `값 없는 열 ${n}개`};
  const C = Object.fromEntries(L.cols.map(c => [c.col, c])), [h1, h2] = L.header, cls = c => !C[c] ? '' : C[c].ms.length ? ROLE[AS2[C[c].ms[0].as]].cls : 'c0';
  D.innerHTML = Sheet.html(s, {min: 120, col: cls, head: c => `<span class="let"><span>${c}</span></span>${C[c] ? `<span class="nm">${esc(C[c].head)}</span><span class="pill ${cls(c)}">${esc(roleOf(C[c]))}</span>${C[c].ms[0]?.to ? `<span class="to">→ ${C[c].ms[0].to} ${esc(C[C[c].ms[0].to]?.head || '')}</span>` : ''}` : ''}`,
    hideR: new Set(gone('top')), hideC: new Set([...gone('skip'), ...gone('meta'), ...gone('none')]), row: r => { const k = by[r], on = r === row ? ' on' : ''; if (r >= h1 && r <= h2) return {cls: 'hd' + on, tag: 'header'}; if (!k) return {cls: (r < h1 ? 'pre' : 'off') + on, tag: r > h2 && Sheet.filled(s, r) ? '안 읽음' : ''}; const w = where(k); return {cls: `k-${w}${hot && k.key === hot ? ' lit2' : ''}${on}`, tag: {hold: '보류', out: '제외'}[w]}; }})
    + `<p class="sub cuts">${Object.keys(cut).filter(k => cut[k].length).map(k => B(`data-show="${k}" aria-pressed="${show[k]}"`, `${say[k](cut[k].length)} ${show[k] ? '숨기기' : '보이기'}`)).join('')} 행을 누르면 그 행이 무엇으로 들어가는지, 열 머리를 누르면 스키마에서의 자리가 보입니다.</p>`;
  const now = D.querySelector('.gridbox'); if (at) [now.scrollTop, now.scrollLeft] = at;
}
// 맞는 양식이 없을 때: 어느 양식의 변형인지, 새 양식인지 사람이 고른다. 가까운 순서로 모두 보인다
let F = null;
function noForm(D) {
  if (!F) { F = []; fetch('/api/register', {cache: 'no-store'}).then(r => r.json()).then(d => { F = d.forms || []; if (V.no) render(); }).catch(() => {}); }
  const by = {}; V.no.near.forEach(x => { (by[x.of] ??= []).push(x); });
  const say = x => `이 문서의 열 ${x.hit + x.new.length}개 가운데 이름이 같은 것 ${x.hit}개`, list = (t, a) => a.length ? `<dt>${t} ${a.length}개</dt><dd>${esc(a.map(s => s.replace(/\s+/g, ' ')).join(', '))}</dd>` : '';
  const card = ([dt, xs], i) => { const f = F.find(x => x.dt === dt), x = xs[0];
    return `<div class="card"><div class="t"><b>${esc(f?.kind || dt)}</b>${i === 0 && x.hit ? '<span class="tag">이름이 가장 많이 같음</span>' : ''}<span class="sub">${say(x)}${f?.sample ? ` · 표본 ${esc(f.sample)}` : ''}${xs.length > 1 ? ` · 변형 ${xs.length - 1}개 있음` : ''}</span></div>
      <div class="a">${B(`data-roles="${esc(dt)}"`, '역할 보기')}${B(`data-as="${esc(dt)}" data-sheet="${esc(x.sheet)}"`, '이 양식의 변형으로 맞추기', true)}</div>
      <details class="more"><summary>다른 열 보기</summary><dl>${list('이 문서에만 있는 이름', x.new)}${list('등록한 양식에만 있는 이름', x.gone)}</dl></details></div>`; };
  const s = G?.sheets.find(x => x.name === V.no.near[0].sheet);
  D.innerHTML = `<div class="pickform"><h2>이 문서와 열 이름이 똑같은 양식이 없습니다. 어떻게 등록할까요?</h2>
    <p class="sub">같은 종류의 문서인데 열 이름이나 순서만 다르면 <b>변형</b>입니다. 열 이름이 달라도 역할이 같으면 되고, 역할마다 맞는 열은 다음 화면에서 LLM이 찾고 직접 고칩니다. 한 번 등록하면 같은 header의 문서는 묻지 않고 읽습니다.</p>
    ${Object.entries(by).map(card).join('')}
    <div class="card"><div class="t"><b>새 양식으로 등록</b><span class="sub">위의 어느 것과도 종류가 다르거나, 등록한 역할에 없는 새 정보를 꼭 넣어야 할 때</span></div><div class="a">${B('data-as=""', '새 양식으로 등록')}</div></div></div>
    ${s ? Sheet.html(s) : ''}`;
}
async function rolesBox(dt) {
  const D = $('dlg'); let f; try { const r = await fetch('/api/register/form?dt=' + encodeURIComponent(dt), {cache: 'no-store'}); f = await r.json(); if (!r.ok) throw Error(f.why); } catch (e) { f = null; note = e.message; return render(); }
  const W = {coord: '공정과 적용 범위', kind: '이름', point: '이름', value: '값', text: '글', meta: '문서 정보'}, by = {}; f.cols.forEach(c => c.ms.forEach(m => { (by[W[m.as]] ??= new Set()).add(c.head.replace(/\s+/g, ' ')); }));
  D.innerHTML = `<div class="pickbox"><div class="top"><h2>이 양식에서 읽는 역할</h2>${B('data-close="1"', '닫기')}</div><dl class="rolelist">${Object.values(W).filter((w, i, a) => a.indexOf(w) === i && by[w]).map(w => `<dt>${w}</dt><dd>${esc([...by[w]].join(', '))}</dd>`).join('')}</dl><p class="sub">표본 ${esc(f.sample)}에서 읽은 열의 이름입니다.</p></div>`;
  D.onclick = e => { if (e.target === D || e.target.closest('[data-close]')) D.close(); }; D.showModal();
}
async function handOver(base, sheet) {                                    // 문서를 양식 등록 화면으로 넘긴다. 다시 올리지 않는다
  if (busy) return; const name = V.name; busy = '양식 등록 화면으로 넘기는 중입니다.'; note = ''; render(); let d;
  try { d = await (await fetch('/api/register/take', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name, base: base || null, sheet: sheet || null})})).json(); } catch { d = {ok: false, why: '서버와 연결이 끊겼습니다.'}; }
  if (d.ok) location.href = '/register#' + encodeURIComponent(name); else { busy = ''; note = d.why; render(); }
}
// 열의 역할, 스키마, 고른 행 — 등록한 양식으로 이 문서를 읽은 모습(V.layout). 여기서는 바꾸지 않는다
const roleOf = c => c.ms.map(m => m.as === 'coord' ? m.name : m.as === 'kind' || m.as === 'point' ? `${AS2[m.as]} · ${m.name}` : AS2[m.as]).join(', ') || 'skip';
const colOf = c => V.layout.cols.find(x => x.col === c), one1 = t => String(t || '').replace(/\s+/g, ' ');
function side() {
  if (!V.form) tab = 'names';
  const n = V.form ? V.names.filter(x => ['name', 'pair'].includes(x.kind) && !V.picks[x.key]).length : 0;
  $('tabs').innerHTML = [['names', `이름 맞추기${n ? ` ${n}` : ''}`], ...(V.form ? [['schema', '이 문서의 스키마'], ['row', row ? `${row}행` : '고른 행']] : [])].map(([k, t]) => `<button type="button" role="tab" data-tab="${k}" aria-selected="${tab === k}">${t}</button>`).join('');
  if (tab === 'names') return names();
  $('nacts').innerHTML = ''; $('names').innerHTML = `<div class="pad">${tab === 'schema' ? schema() : rowBox()}</div>`;
}
function schema() {
  const S = V.layout, coord = S.cols.flatMap(c => c.ms.filter(m => m.as === 'coord').map(m => `<dt><span class="pill c1">${m.name}</span></dt><dd><button class="lnk" data-go="${c.col}">${c.col} ${esc(one1(c.head))}</button></dd>`));
  return `<div class="fmap">${Form.svg(S, {pick: node})}</div>${node ? Form.info(S, node) : '<p class="sub">동그라미를 누르면 정의와 붙은 열이 보입니다. 작은 점은 그 이름에 붙는 값과 글이고, 속이 빈 것은 이 문서에 값이 없는 열입니다.</p>'}
    ${node === '공정' ? '' : `<dl class="rolelist">${coord.join('')}</dl>`}${S.lack.length ? `<p><b>이 문서에 열이 없는 역할 ${S.lack.length}개</b><br><span class="sub">${esc(S.lack.map(f => f.replaceAll('_', ' ')).join(', '))}</span></p>` : ''}
    <p class="sub">역할이 틀렸으면 <a href="/register">양식 등록</a>에서 고쳐 다시 확정하세요. 그러면 이 문서도 다시 읽습니다.</p>`;
}
function rowBox() {
  if (!row) return '<p class="sub">원문에서 행을 누르면, 그 행이 골격의 어느 공정에 무엇으로 들어가는지 보입니다.</p>';
  const S = V.layout, r = V.rows.find(x => x.row === row), [a, b] = S.header;
  if (!r) return `<p>${row >= a && row <= b ? 'header 행입니다. 열의 이름으로만 씁니다.' : '데이터로 읽지 않는 행입니다.'}</p>`;
  const w = where(r), p = r.key && V.picks[r.key], x = r.key && nm(r.key), hit = V.tree.filter(t => t.name === (r.ref || r.group)), t = hit.find(t => !r.ref || T(t.up)?.name === r.group) || (hit.length === 1 ? hit[0] : null);
  const at = p && w === 'in' ? DID(p, x || p) : r.empty ? '공정 칸이 비어 있음' : t && !r.key ? t.path : [r.group, r.ref].filter(Boolean).join(' > ');
  const say = v => Array.isArray(v) ? v.join(', ') : v && typeof v === 'object' ? Object.entries(v).map(([k, z]) => `${k}: ${z}`).join(', ') : String(v), seen = new Set();
  const things = S.cols.flatMap(c => c.ms.filter(m => (m.as === 'kind' || m.as === 'point') && !seen.has(m.field) && seen.add(m.field)).map(m => ({m, with: S.cols.filter(k => k.ms.some(q => q.field === m.field)).map(k => k.col)})));
  const vals = o => { const got = new Set(); return S.cols.flatMap(c => c.ms.filter(m => o.with.includes(m.to) && !got.has(m.field) && got.add(m.field)).map(m => r.v[m.field] === undefined ? '' : `<tr><td><button class="lnk" data-go="${c.col}">${esc(one1(c.head))}</button></td><td><span class="pill ${ROLE[AS2[m.as]].cls}">${AS2[m.as]}</span></td><td>${esc(say(r.v[m.field]))}</td></tr>`)).join(''); };
  const rel = o => S.edges.filter(e => o.with.includes(e.a) || o.with.includes(e.b)).map(e => `${e.a === '공정' ? '공정' : esc(colOf(e.a)?.ms[0]?.name || e.a)} → ${esc(e.rel)} → ${e.b === '공정' ? '공정' : esc(colOf(e.b)?.ms[0]?.name || e.b)}`).join(', ');
  return `<p><b class="st ${w}">${{in: V.put?.result.in.includes(row) ? '들어간 행' : '들어갈 행', hold: '보류', out: '제외'}[w]}</b>${w === 'hold' && !r.empty ? ` <span class="sub">「${esc(x?.surface || '')}」이 골격의 어느 공정인지 정하면 들어갑니다.</span>` : ''}</p>
    <div class="made1"><span class="pill c1">${esc(S.choose.process)}</span> <b>${esc(at)}</b>${!r.ref && r.group ? ' <span class="tag">공정 칸이 비어 상위 공정에 붙음</span>' : ''}</div>
    ${things.map(o => r.v[o.m.field] === undefined ? `<div class="made1"><span class="pill c0">${esc(o.m.name)}</span> <span class="sub">이 행에는 이름이 없습니다.</span></div>` : `<div class="made1"><span class="pill c2">${esc(o.m.name)}</span> <b>${esc(say(r.v[o.m.field]))}</b> <span class="sub">${rel(o)}</span><table class="list">${vals(o)}</table></div>`).join('')}
    ${r.v.context ? `<p class="sub">적용 범위: ${esc(say(r.v.context))}</p>` : ''}<p class="sub">같은 이름이 이미 그래프에 있으면 새로 만들지 않고 거기에 합칩니다. 그것은 「넣기」를 누를 때 정해집니다.</p>`;
}
function where(r) {
  if (r.empty) return 'hold';
  if (!r.key) return 'in';
  const d = V.picks[r.key]?.do;
  return ['same', 'new', 'keep'].includes(d) ? 'in' : d === 'out' || nm(r.key)?.kind === 'out' ? 'out' : 'hold';
}
const DID = (p, x) => ({same: `같은 공정: ${path(p.to)}`, new: `새 공정: ${path(p.to || x.up) || '위 공정 없음'} 아래`, keep: '골격의 자리로 넣음', out: '제외'})[p.do];
function names() {
  const L = $('names'), A = $('nacts'); A.innerHTML = '';
  if (!V.form) { L.innerHTML = '<p class="sub">문서를 열면 골격에서 찾지 못한 이름이 여기에 나옵니다.</p>'; return; }
  const left = V.names.filter(x => ['name', 'pair'].includes(x.kind) && !V.picks[x.key]), put = Object.entries(V.picks).filter(([k, p]) => p.put && !nm(k));
  if (left.length && V.llm) A.innerHTML = B('id="sug"', '추천 받기');
  const edit = [...V.chat].reverse().find(m => m.edit?.state === 'open')?.edit.picks || {};
  const one = x => {
    const p = V.picks[x.key], s = edit[x.key], stuck = x.kind === 'stuck';
    return `<div class="nm1 ${hot === x.key ? 'on' : ''}" data-key="${esc(x.key)}"><div class="who"><button type="button" data-hot="${esc(x.key)}" title="누르면 원문에서 보입니다">${esc(x.surface)}</button><span class="sub">${x.groups.length ? `문서의 상위 공정 ${esc(x.groups.join(', '))} · ` : ''}${x.rows.length}행</span></div>
      ${x.kind === 'pair' ? `<div class="sub">문서는 ${esc(path(x.up))} 아래라고 적었는데 골격에는 ${esc(x.real.replaceAll(' › ', ' > '))} 아래에 있습니다.</div>` : ''}
      ${stuck ? '<div class="sub">이 이름은 골격의 여러 곳에 있거나 들어갈 자리가 없습니다. 준비 화면에서 골격을 고치면 들어갑니다.</div>' : ''}
      ${s && !p ? `<div class="set"><span class="did ${s.do}">추천: ${esc(s.do ? DID(s, x) : '정한 것 거두기')}</span>${B('data-yes="1"', '받기')}</div><div class="sub">${esc(s.why || '')}</div>` : ''}
      <div class="set">${p ? `<span class="did ${p.do}">${esc(DID(p, x))}</span>${p.put ? '' : B('data-do=""', '바꾸기')}` : ''}${(p && !p.put) || stuck ? '' : `${B('data-do="same"', '같은 공정 고르기')}${B('data-do="new"', '새 공정')}${x.kind === 'pair' ? B('data-do="keep"', '골격의 자리로') : ''}${x.kind === 'out' ? '' : B('data-do="out"', '제외')}`}</div></div>`;
  };
  const gap = V.rows.filter(r => r.empty).map(r => r.row);
  L.innerHTML = (gap.length ? `<div class="nm1"><b>공정 칸이 빈 행 ${gap.length}개</b><div class="sub">${gap.slice(0, 12).join(', ')}${gap.length > 12 ? ' …' : ''}행. 위의 「이 문서의 공정」을 정하면 그 공정의 것으로 들어갑니다.</div></div>` : '') + (V.names.length ? V.names.map(one).join('') : '<p class="ok">✓ 모든 이름을 골격에서 찾았습니다.</p>')
    + (put.length ? `<p class="sub">이미 넣은 이름</p>${put.map(([, p]) => `<div class="nm1"><b>${esc(p.surface)}</b> <span class="did ${p.do}">${esc(DID(p, p))}</span></div>`).join('')}` : '');
}
function chat() {
  const g = V.guide;
  $('log').innerHTML = `<div class="msg now"><b>${esc(g.now)}</b>${esc(g.todo)}</div>` + V.chat.map(m => {
    const e = m.edit, n = e?.picks ? Object.keys(e.picks).length : 0;
    return `<div class="msg ${m.who === 'me' ? 'me' : ''} ${m.bad ? 'bad' : ''}">${esc(m.text)}${e ? e.state === 'open' ? `<div class="row">${B('data-all="1"', `${n}개 모두 받기`)}${B('data-all=""', '그만두기')}</div><div class="sub">하나씩 받으려면 위의 이름에서 「받기」를 누르세요.</div>` : `<div class="sub">${e.state === 'done' ? '받았습니다.' : '받지 않은 안입니다.'}</div>` : ''}</div>`;
  }).join('') + (waiting ? `<div class="msg me">${esc(waiting)}</div><div class="msg">생각하는 중입니다…</div>` : '');
  $('log').scrollTop = 1e6; $('clear').hidden = !V.chat.length;
  $('pick').hidden = !hot || !V.form; $('pick').innerHTML = hot && nm(hot) ? `「${esc(nm(hot).surface)}」에 대해 ${B('data-hot="" aria-label="가리킨 이름 풀기"', '×')}` : '';
}

// ---------------------------------------------------------------- 고르기
function choose(x, what) {
  const deep = Math.max(...V.tree.map(t => t.depth)), D = $('dlg'), isNew = what === 'new', near = isNew ? x.up : null;
  D.innerHTML = `<div class="pickbox"><div class="top"><h2>${isNew ? `「${esc(x.surface)}」을 어느 공정 아래에 새로 만들까요?` : `「${esc(x.surface)}」은 어느 공정과 같은가요?`}</h2>${B('data-close="1"', '닫기')}</div>
    <p class="sub">${isNew ? '문서에서 온 임시 공정으로 만듭니다. 골격 파일에는 넣지 않습니다.' : '골라 두면 다음 문서부터 이 이름을 그 공정으로 읽습니다.'}</p>
    <div class="line"><input type="search" placeholder="공정 이름이나 다른 표기로 찾기" aria-label="공정 찾기">${B('data-fold="0"', '모두 펴기')}${B('data-fold="1"', '모두 접기')}</div><ul></ul></div>`;
  const ups = new Set(V.tree.map(t => t.up)), U = D.querySelector('ul');
  if (!foldSet) { foldSet = true; V.tree.filter(t => !t.depth).forEach(t => unfolded.add(t.id)); }        // 처음에는 맨 위만 편다
  const seen = t => !t.up || (unfolded.has(t.up) && seen(T(t.up)));
  const list = () => {
    const q = D.querySelector('input').value.trim().toLowerCase(), more = t => !q && ups.has(t.id);
    D.querySelectorAll('[data-fold]').forEach(b => { b.disabled = !!q; });
    U.innerHTML = V.tree.filter(t => q ? [t.path, ...t.aliases].join('\n').toLowerCase().includes(q) : seen(t)).map(t => `<li style="padding-left:${q ? 0 : t.depth * 22}px">${q ? '' : more(t) ? `<button type="button" class="tw" data-tw="${esc(t.id)}" aria-expanded="${unfolded.has(t.id)}" aria-label="${esc(t.name)} ${unfolded.has(t.id) ? '접기' : '펴기'}">${unfolded.has(t.id) ? '▾' : '▸'}</button>` : '<span class="tw"></span>'}<button type="button" data-to="${esc(t.id)}" ${isNew && t.depth >= deep ? 'disabled' : ''}>${esc(q ? t.path : t.name)}${t.temp ? '<small>임시</small>' : ''}${t.id === near ? '<small>문서가 적은 자리</small>' : ''}${t.aliases.length ? `<small>${esc(t.aliases.slice(0, 4).join(', '))}</small>` : ''}</button></li>`).join('') || '<li><p class="sub" style="padding:0 10px">찾은 공정이 없습니다.</p></li>';
  };
  D.querySelector('input').oninput = list; list();
  U.onscroll = () => { if (!D.querySelector('input').value.trim()) treeAt = U.scrollTop; };
  D.onclick = e => {
    if (e.target === D || e.target.closest('[data-close]')) return D.close();
    const f = e.target.closest('[data-fold]'), w = e.target.closest('[data-tw]');
    if (f) { unfolded.clear(); if (f.dataset.fold === '0') ups.forEach(u => u && unfolded.add(u)); return list(); }
    if (w) { const id = w.dataset.tw; unfolded.has(id) ? unfolded.delete(id) : unfolded.add(id); list(); return [...U.querySelectorAll('[data-tw]')].find(b => b.dataset.tw === id)?.focus(); }
    const b = e.target.closest('[data-to]'); if (b) { D.close(); post('pick', {keys: [x.key], do: what, to: b.dataset.to}); }
  };
  const at = treeAt; D.showModal(); D.querySelector('input').focus(); U.scrollTop = at;
}
function point(k, move) {
  hot = k || null; if (k) tab = 'names'; render();
  if (move && hot) document.querySelector('.grid tr.lit2')?.scrollIntoView({block: 'center'});
}
async function ask(text, key) {
  if (busy || !text.trim()) return;
  waiting = text; const d = await post('ask', {text, key}, '코파일럿이 살펴보는 중입니다.'); waiting = null; render();
  return d.ok;
}
document.addEventListener('click', e => {
  if (!busy && V?.form && V.name) {
    const g = e.target.closest('.grid'), go = e.target.closest('#names [data-go]'), nd = e.target.closest('#names [data-node]');
    if (nd) { node = node === nd.dataset.node ? null : nd.dataset.node; return side(); }
    if (go) { const h = document.querySelector(`.grid th[data-c="${go.dataset.go}"]`), x = document.querySelector('.gridbox'); if (h) { x.scrollLeft = Math.max(0, h.offsetLeft - 160); h.classList.add('lit3'); setTimeout(() => h.classList.remove('lit3'), 1600); } else { show.skip = show.meta = show.none = true; render(); } return; }
    if (g) {
      const c = e.target.closest('th[data-c]')?.dataset.c, r = +e.target.closest('tr')?.querySelector('th.r')?.dataset.r;
      if (c && colOf(c)) { const m = colOf(c).ms[0]; node = !m ? null : m.as === 'coord' ? '공정' : m.to || c; const own = node && V.layout.cols.find(x => x.ms.some(y => y.field && y.field === colOf(node)?.ms[0]?.field)); if (node !== '공정' && own && m?.as !== 'meta') node = own.col; if (m?.as === 'meta') node = null; tab = 'schema'; return render(); }
      if (r) { row = r; tab = 'row'; return render(); }
      return;
    }
  }
  const b = e.target.closest('button,#drop'); if (!b || busy || b.closest('#dlg,#llm')) return;
  const k = b.closest('.nm1')?.dataset.key, s = b.dataset;
  if (b.id === 'up' || b.id === 'drop') $('file').click();
  else if (s.open) open(s.open);
  else if (s.take) post('add', {name: s.take}, '문서를 가져오는 중입니다.').then(d => d.ok && open(d.out.name));
  else if (b.id === 'dropd') { if (confirm(`「${V.name}」을 목록에서 뺄까요? 정한 이름도 지워집니다.`)) post('drop', {}).then(d => d.ok && open()); }
  else if (s.tab) { tab = s.tab; render(); }
  else if ('as' in s) handOver(s.as, s.sheet);
  else if (s.roles) rolesBox(s.roles);
  else if (s.show) { show[s.show] = !show[s.show]; render(); }
  else if (b.id === 'put') post('put', {}, '그래프에 넣는 중입니다. 이름이 비슷한 값은 LLM이 같은 것인지 판단합니다. 1분쯤 걸릴 수 있습니다.');
  else if (b.id === 'undo') { if (confirm('방금 넣은 것을 되돌릴까요? 정한 이름은 남아 있어 다시 고칠 수 있습니다.')) post('undo', {}, '되돌리는 중입니다.'); }
  else if (b.id === 'sug') ask('아직 정하지 않은 이름을 골격과 견주어 추천해 주세요.');
  else if (b.id === 'clear') post('clear', {});
  else if ('hot' in s) point(s.hot === hot ? null : s.hot, true);
  else if ('all' in s) post('answer', {yes: !!s.all});
  else if (s.yes) post('answer', {yes: true, key: k});
  else if ('do' in s) ['same', 'new'].includes(s.do) ? choose(nm(k), s.do) : post('pick', {keys: [k], do: s.do || null});
});
document.addEventListener('change', e => {
  if (e.target.id === 'which') open(e.target.value);
  else if (e.target.id === 'coord') post('coord', {coord: e.target.value}, '문서를 다시 읽는 중입니다.');
  else if (e.target.id === 'file') { upload(e.target.files[0]); e.target.value = ''; }
});
$('askf').onsubmit = async e => { e.preventDefault(); const t = $('ask').value; if (busy || !t.trim() || !V.form) return; $('ask').value = ''; if (!await ask(t, hot)) $('ask').value = t; };
$('ask').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askf').requestSubmit(); } };
addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.id === 'drop') { e.preventDefault(); $('file').click(); } });
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); if (V?.ready && V.forms.length) upload(e.dataTransfer.files[0]); });
open(decodeURIComponent(location.hash.slice(1)) || null);
