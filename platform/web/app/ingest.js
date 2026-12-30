// 문서 인입 — 문서를 읽어 보고, 골격에서 찾지 못한 이름을 정한 뒤 넣는다. 상태는 모두 서버(/api/ingest)에 있다.
'use strict';
let V = null, G = null, busy = '', note = '', hot = null, waiting = null, tab = 'names', row = null, node = null, colAt = null, lit = [];       // tab: 오른쪽 위에 보이는 것, row: 고른 행, node: 스키마에서 고른 동그라미, colAt: 고른 열, lit: 원문에서 함께 짚은 행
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
  Docs.forget(); busy = name ? '문서를 읽고 골격과 맞춰 보는 중입니다.' : '불러오는 중입니다.'; note = ''; hot = row = node = colAt = null; lit = []; tab = 'names'; if (V) render();
  const get = async u => { const d = await (await fetch(u, {cache: 'no-store'})).json(); if (d.why && !d.guide) throw d.why; return d; };
  try {
    const q = name ? '?name=' + encodeURIComponent(name) : '';
    [V, G] = await Promise.all([get('/api/ingest' + q), name ? get('/api/ingest/grid' + q) : null]);
  } catch (e) { note = typeof e === 'string' ? e : '서버와 연결이 끊겼습니다.'; if (name && V) V.name = null; }
  busy = '';
  history.replaceState(null, '', V?.name ? '#' + encodeURIComponent(V.name) : location.pathname);
  if (V) render(); else $('doc').innerHTML = `<div class="problem">${esc(note)}</div>`;
}
async function upload(files) {                                           // 하나면 바로 열고, 여럿이면 목록에 남는다
  const L = [...files], bad = []; let last; if (!L.length || busy) return;
  for (const [i, f] of L.entries()) {
    const data = await new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result.split(',')[1]); r.readAsDataURL(f); });
    const d = await post('add', {name: f.name, data, folder: Docs.now()}, `문서를 올리는 중입니다.${L.length > 1 ? ` ${i + 1}/${L.length}` : ''}`);
    if (d.ok) last = d.out.name; else bad.push(`${f.name}: ${d.why}`);
  }
  if (L.length === 1) { if (last) open(last); return; }
  await open(); if (bad.length) { note = `올리지 못한 문서 ${bad.length}개. ${bad.join(' / ')}`; render(); }
}

// ---------------------------------------------------------------- 그리기
function render() {
  if (V.prose) Prose.render(); else { Prose.off(); setup(); tools(); sheet(); side(); chat(); }
  $('notice').innerHTML = busy ? `<div class="run">${esc(busy)}</div>` : note ? `<div class="problem" role="alert"><b>${esc(note)}</b></div>` : '';
  document.querySelectorAll('main button,aside button,main select').forEach(b => { if (busy) b.disabled = true; });
}
function setup() {
  const f = V.form;
  if (!V.ready) { $('setup').innerHTML = ''; return; }
  if (!V.name) { $('setup').innerHTML = `<form><div class="line home">${B('id="up"', '문서 올리기', true)}${B('id="how"', '넣는 방법')}</div></form>`; return; }
  const own = V.docs.find(d => d.name === V.name)?.at, by = f => V.docs.filter(d => d.at === f), opts = L => L.map(d => `<option ${d.name === V.name ? 'selected' : ''} value="${esc(d.name)}">${esc(d.name)}</option>`).join('');
  $('setup').innerHTML = `<form><div class="crumb"><span><button type="button" class="lnk" data-home="1">문서 인입</button>${own ? ` › ${esc(own.replaceAll('/', ' › '))}` : ''}</span><button type="button" class="lnk" id="how">넣는 방법</button></div>
    <select id="which" class="docname" aria-label="보고 있는 문서" title="보고 있는 문서. 누르면 다른 문서로 바꿉니다">${V.folders.length ? [...V.folders, ''].filter(f => by(f).length).map(f => `<optgroup label="${esc(f.replaceAll('/', ' › ') || '폴더 밖')}">${opts(by(f))}</optgroup>`).join('') : opts(V.docs)}</select>${steps()}
    <div class="line fold">${f ? `<label ${V.suggest && V.coord === V.suggest ? 'class="got"' : ''}>이 문서의 공정<select id="coord"><option value="">정하지 않음</option>${V.tree.filter(t => t.depth < 2 || t.id === V.coord).map(t => `<option value="${esc(t.id)}" ${t.id === V.coord ? 'selected' : ''}>${'　'.repeat(t.depth)}${esc(t.name)}</option>`).join('')}</select></label>
      <dl class="chosen"><div><dt>양식</dt><dd>${esc(f.dt)}${f.variant ? '의 변형' : ''}</dd></div><div><dt>정보층</dt><dd>${esc(f.layer)}</dd></div><div><dt>시트</dt><dd>${esc(f.sheet)}</dd></div></dl>` : ''}
    ${V.put ? '' : B('id="dropd"', '목록에서 빼기')}</div>${f && V.suggest && V.coord === V.suggest ? '<span class="sub">이 문서의 공정은 파일이나 시트 이름에서 찾았습니다. 다르면 바꾸세요.</span>' : ''}</form>`;
}
// 문서 하나가 지나는 길. 표는 맞는 양식이 없으면 등록을 거친다
function steps() {
  if (!V.name) return '';
  const c = V.count, i = V.no ? 0 : c.names && !(V.put && !c.todo) ? 1 : !V.put || c.todo ? 2 : c.names ? 1 : V.later.length ? 3 : 4;
  return `<ol class="steps">${[V.no ? '양식 등록' : '양식 맞음', '공정 맞추기', '넣기', '확인할 것'].map((t, k) => `<li ${k === i ? 'aria-current="step"' : k < i ? 'class="past"' : ''}>${t}</li>`).join('')}</ol>`;
}
function how() {
  const D = $('dlg');
  D.innerHTML = `<div class="pickbox"><div class="top"><h2>문서를 넣는 방법</h2>${B('data-close="1"', '닫기')}</div>
    <h3>표 (엑셀)</h3><ol><li>문서를 올립니다. 등록한 양식과 열 이름이 같으면 바로 읽습니다.</li><li>맞는 양식이 없으면 <b>먼저 양식을 등록합니다.</b> 어느 열이 공정이고 이름이고 값인지 LLM이 찾고 사람이 확인합니다. 양식마다 한 번만 하면 됩니다.<br><span class="sub">종류는 같은데 열 이름만 다르면 「변형」, 처음 보는 종류면 「새 양식」입니다.</span></li><li>골격에 없는 공정 이름을 맞추고 넣습니다.</li></ol>
    <h3>산문 (엑셀 글, PPT)</h3><ol><li>양식을 등록하지 않습니다. 올린 문서에서 「산문으로 읽기」를 누르면 시트마다 LLM이 목차를 읽습니다.</li><li>어디서 자르고 무엇이 제목인지 확인하고 정합니다.</li><li>정보층과 값도 받을 종류를 고르고 뽑은 뒤, 틀린 것을 고치거나 뺍니다.</li></ol><p class="sub">그다음 단계(제목의 자리, 넣기)와 PPT는 아직 만들지 않았습니다.</p></div>`;
  D.onclick = e => { if (e.target === D || e.target.closest('[data-close]')) D.close(); }; D.showModal();
}
function tools() {
  const c = V.count, p = V.put; if (!c) { $('tools').innerHTML = ''; return; }
  const more = p && !c.todo, n = p && Object.values(p.result.nodes).reduce((a, b) => a + b, 0);
  $('tools').innerHTML = `<div class="sum"><span><i class="k-in"></i>${p && more ? '들어간 행' : '들어갈 행'} <b>${more ? p.result.in.length : c.in}</b></span><span><i class="k-hold"></i>보류 <b>${more ? p.result.left.length - c.out : c.hold}</b></span>${c.out ? `<span><i class="k-out"></i>제외 <b>${c.out}</b></span>` : ''}<span class="sub">전체 ${c.rows}행</span></div>
    <span class="gap"></span>${V.undo ? B('id="undo"', '방금 넣은 것 되돌리기') : ''}
    ${B(`id="put" ${more ? 'disabled title="새로 정한 이름이 없습니다"' : ''}`, p ? '다시 넣기' : `${c.in}행 넣기`, true)}
    ${p ? `<div class="says" style="flex:1 0 100%;margin:0"><span><b>${esc(p.at)}에 넣었습니다.</b> 새 노드 ${n}개, 관계 ${p.result.edges}개가 그래프에 있습니다.</span>${V.later.length ? `<span>확인할 것이 ${V.later.length}건 있습니다. ${B('data-tab="check"', '확인할 것 보기')}</span>` : ''}</div>` : ''}${fore()}`;
}
// 지금 넣으면 어떻게 되나 — 이름의 수로 센다. 같은 공정의 같은 이름은 한 번이다
function fore() {
  const n = {new: new Set(), in: new Set(), ask: new Set()}, bad = new Set(); let later = 0;
  for (const r of V.rows) if (where(r) === 'in' && !V.put?.result.in.includes(r.row)) { if (r.key) later++; r.pre.forEach(x => { n[x.do]?.add(x.key); if (x.diff?.length) bad.add(x.key); }); }
  const say = [n.new.size && `새로 만드는 이름 <b>${n.new.size}</b>`, n.in.size && `이미 있는 것에 합치는 이름 <b>${n.in.size}</b>`, n.ask.size && `같은 공정의 다른 이름과 LLM이 견줄 이름 <b>${n.ask.size}</b>`, later && `새로 정한 공정의 행 <b>${later}</b>(넣을 때 정해짐)`].filter(Boolean);
  return say.length ? `<div class="says" style="flex:1 0 100%;margin:0"><span>넣으면: ${say.join(' · ')}</span>${bad.size ? `<span class="badtx">이미 있는 값과 다른 값을 가진 이름이 ${bad.size}개 있습니다. 「값 다름」 표시가 있는 행을 눌러 보세요.</span>` : ''}</div>` : '';
}
function sheet() {
  const D = $('doc');
  if (!V.ready) { D.innerHTML = '<div class="problem"><b>준비가 끝나지 않았습니다.</b>정보층과 공정 골격을 먼저 적용해야 합니다.</div><p><a class="go" href="/prepare">준비로</a></p>'; return; }
  if (!V.name) {
    D.innerHTML = Docs.html();
    return;
  }
  if (V.no?.near) { noForm(D); return; }
  if (V.no) { D.innerHTML = `<div class="problem"><b>${esc(V.no.why)}</b><details><summary>자세히</summary><pre>${esc(V.no.raw)}</pre></details></div>${/xls[xm]$/i.test(V.name) ? `<p>${B('data-as=""', '이 문서로 양식 등록하기', true)}</p>` : ''}`; return; }
  const s = G?.sheets.find(x => x.name === V.form.sheet); if (!s) { D.innerHTML = ''; return; }
  const old = D.querySelector('.gridbox'), at = old && [old.scrollTop, old.scrollLeft];
  const by = Object.fromEntries(V.rows.map(r => [r.row, r])), L = V.layout, used = new Set([...L.skip, ...L.meta]);
  const cut = {top: Array.from({length: L.top - 1}, (_, i) => i + 1), skip: L.skip, meta: L.meta, none: Sheet.empty(s).filter(c => !used.has(c))}, gone = k => show[k] ? [] : cut[k];
  const say = {top: n => `header 위 ${n}행`, skip: n => `읽지 않는 열 ${n}개`, meta: n => `문서 정보 열 ${n}개`, none: n => `값 없는 열 ${n}개`};
  const C = Object.fromEntries(L.cols.map(c => [c.col, c])), [h1, h2] = L.header, nil = Object.fromEntries(V.rows.map(r => [r.row, new Set(r.nil)])), cls = c => !C[c] ? '' : C[c].ms.length ? ROLE[AS2[C[c].ms[0].as]].cls : 'c0';
  D.innerHTML = Sheet.html(s, {min: 120, col: cls, cell: (r, c) => nil[r]?.has(c) ? C[c].must ? ' nil must' : ' nil' : '', head: c => `<span class="let"><span>${c}</span></span>${C[c] ? `<span class="nm">${esc(C[c].head)}</span><span class="pill ${cls(c)}">${esc(roleOf(C[c]))}</span>${C[c].ms[0]?.to ? `<span class="to">→ ${C[c].ms[0].to} ${esc(C[C[c].ms[0].to]?.head || '')}</span>` : ''}` : ''}`,
    hideR: new Set(gone('top')), hideC: new Set([...gone('skip'), ...gone('meta'), ...gone('none')]), row: r => { const k = by[r], on = r === row ? ' on' : ''; if (r >= h1 && r <= h2) return {cls: 'hd' + on, tag: 'header'}; if (!k) return {cls: (r < h1 ? 'pre' : 'off') + on, tag: r > h2 && Sheet.filled(s, r) ? '안 읽음' : ''}; const w = where(k); return {cls: `k-${w}${hot && k.key === hot || lit.includes(r) ? ' lit2' : ''}${on}`, tag: {hold: '보류', out: '제외'}[w] || (V.put?.result.in.includes(r) ? '' : k.pre.some(x => x.diff?.length) ? '값 다름' : k.pre.some(x => x.do === 'in') ? '합침' : k.pre.some(x => x.do === 'ask') ? '견줌' : '')}; }})
    + `<p class="sub cuts">${Object.keys(cut).filter(k => cut[k].length).map(k => B(`data-show="${k}" aria-pressed="${show[k]}"`, `${say[k](cut[k].length)} ${show[k] ? '숨기기' : '보이기'}`)).join('')}</p>`;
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
  const s = G?.sheets.find(x => x.name === V.no.near[0]?.sheet) || G?.sheets[0];
  const word = V.no.like !== 'table';                                    // 표로 보이지 않으면 산문을 먼저 권한다
  D.innerHTML = `<div class="pickform"><h2>${word ? '표로 넣을까요, 글로 읽을까요?' : V.no.near.length ? '맞는 양식이 없습니다. 어떻게 등록할까요?' : '처음 넣는 표입니다. 양식부터 등록합니다.'}</h2>
    <p class="sub">${V.no.near.length ? '종류는 같고 열 이름만 다르면 <b>변형</b>입니다. ' : ''}한 번 등록하면 다음부터 같은 양식은 바로 읽습니다.</p>
    ${word ? Prose.card(true) : ''}${Object.entries(by).map(card).join('')}
    <div class="card"><div class="t"><b>새 양식으로 등록</b><span class="sub">${V.no.near.length ? '종류가 다르거나, 위 양식에 없는 정보를 넣어야 할 때' : '어느 열이 공정이고 이름이고 값인지 LLM이 찾고 확인합니다'}</span></div><div class="a">${B('data-as=""', '새 양식으로 등록')}</div></div>${word ? '' : Prose.card(false)}</div>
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
  if (V.ready && !V.name) { $('tabs').innerHTML = '<h2>등록한 표 양식</h2>'; $('nacts').innerHTML = '<a class="sub" href="/schema">스키마 보기</a>'; $('names').innerHTML = `<div class="pad">${Docs.kinds()}</div>`; return; }
  if (!V.form) tab = 'names';
  const n = V.form ? V.names.filter(x => ['name', 'pair'].includes(x.kind) && !V.picks[x.key]).length : 0;
  $('tabs').innerHTML = [['names', `공정 맞추기${n ? ` ${n}` : ''}`], ...(V.form ? [['schema', '이 문서의 스키마'], ['row', row ? `${row}행` : '고른 행'], ...(V.put && V.later.length || tab === 'check' ? [['check', `확인할 것 ${V.later.length}`]] : [])] : [])].map(([k, t]) => `<button type="button" role="tab" data-tab="${k}" aria-selected="${tab === k}">${t}</button>`).join('');
  if (tab === 'names') return names();
  $('nacts').innerHTML = ''; $('names').innerHTML = `<div class="pad">${{schema, row: rowBox, check}[tab]()}</div>`;
}
function schema() {
  const S = V.layout, coord = S.cols.flatMap(c => c.ms.filter(m => m.as === 'coord').map(m => `<dt><span class="pill c1">${m.name}</span></dt><dd><button class="lnk" data-go="${c.col}">${c.col} ${esc(one1(c.head))}</button></dd>`));
  return `${colAt ? colBox(colOf(colAt)) : ''}<div class="fmap">${Form.svg(S, {pick: node})}</div>${node ? Form.info(S, node) : '<p class="sub">동그라미를 누르면 정의가 나옵니다. 속이 빈 점은 이 문서에 값이 없는 열입니다.</p>'}
    ${node === '공정' ? '' : `<dl class="rolelist">${coord.join('')}</dl>`}${S.lack.length ? `<p><b>이 문서에 열이 없는 역할 ${S.lack.length}개</b><br><span class="sub">${esc(S.lack.map(f => f.replaceAll('_', ' ')).join(', '))}</span></p>` : ''}
    ${gaps()}<p class="sub">역할이 틀렸으면 원문의 열 머리를 눌러 고칩니다.</p>`;
}
const nilOf = c => V.rows.filter(r => r.nil.includes(c)).map(r => r.row), ALL = rs => `<button class="lnk" data-lit="${rs.join()}">${rs.length}행</button>`;
function colBox(c) {
  const S = V.layout, n = nilOf(c.col), to = S.sample && c.was && `/register?col=${c.was}&from=${encodeURIComponent(V.name)}#${encodeURIComponent(S.sample)}`;
  return `<div class="info"><b>${c.col} ${esc(one1(c.head))}</b><p><span class="pill ${c.ms.length ? ROLE[AS2[c.ms[0].as]].cls : 'c0'}">${esc(roleOf(c))}</span>${c.ms[0]?.to ? ` → ${c.ms[0].to} ${esc(one1(colOf(c.ms[0].to)?.head))}` : ''}${n.length ? ` · 빈 칸 ${ALL(n)}` : ''}</p>${to ? `<a class="mini" href="${esc(to)}">이 열의 역할 고치기</a> <span class="sub">등록한 표본 ${esc(S.sample)}의 ${c.was}열로 갑니다.</span>` : '<span class="sub">등록할 때 없던 열이라 읽지 않습니다.</span>'}</div>`;
}
function gaps() {                                                        // 값이 빈 칸 — 모든 행이 빈 열은 따로 센다
  const L = V.layout.cols.map(c => [c, nilOf(c.col)]).filter(([, n]) => n.length), some = L.filter(([, n]) => n.length < V.rows.length).sort((a, b) => b[0].must - a[0].must), all = L.filter(([, n]) => n.length === V.rows.length);
  return !L.length ? '' : `<p><b>값이 빈 칸</b></p>${some.length ? `<dl class="rolelist">${some.map(([c, n]) => `<dt><button class="lnk" data-go="${c.col}">${c.col} ${esc(one1(c.head))}</button></dt><dd>${ALL(n)}${c.must ? ' <span class="badtx">있어야 하는데 없음</span>' : ''}</dd>`).join('')}</dl>` : ''}${all.length ? `<p class="sub">모든 행이 빈 열 ${all.length}개: ${esc(all.map(([c]) => one1(c.head)).join(', '))}</p>` : ''}`;
}
const kv = (a, b) => { const K = [...new Set([...Object.keys(a), ...Object.keys(b || {})])]; return K.map(k => `<tr class="${b && a[k] !== b[k] ? 'ne' : ''}"><td>${esc(k)}</td><td>${esc(a[k] ?? '없음')}</td>${b ? `<td>${esc(b[k] ?? '없음')}</td>` : ''}</tr>`).join(''); };
// 넣은 뒤 확인할 것 — 확실하지 않은 이름은 여기서 정하고, 나머지는 어디가 왜 그런지 보인다
function check() {
  const U = V.later.filter(x => x.kind === 'uncertain_match'), E = V.later.filter(x => x.kind !== 'uncertain_match'), go = r => r ? `<button class="lnk" data-lit="${r}">${r}행</button>` : '';
  return `${V.back ? `<p><span class="ok">✓ ${esc(V.back)}</span> ${B('id="back"', '되돌리기')}</p>` : ''}${U.length ? '<p class="sub">같은 것인지 LLM이 정하지 못해 따로 둔 이름입니다. 합칠 때 값이 다르면 먼저 있던 값이 남습니다.</p>' : ''}
    ${U.map(x => { const w = x.near.find(y => y.id === cmp[x.id]) || x.near[0]; return `<div class="made1" data-un="${x.id}"><b>${esc(x.name)}</b> <span class="sub">${go(x.row)} · ${esc(path(x.at))}</span>
      ${w ? `<div class="set"><label class="sub">견줄 이름 <select data-cmp>${x.near.map(y => `<option value="${y.id}" ${y === w ? 'selected' : ''}>${esc(y.name)}${y.llm ? ' (LLM이 가깝다고 본 것)' : ''}</option>`).join('')}</select></label></div><table class="list"><tr><th></th><th>이 이름</th><th>견줄 이름</th></tr>${kv(x.has, w.has)}</table>
      <div class="set">${B(`data-same="${w.id}"`, '같은 것, 합치기')}${B('data-same=""', '모두와 다른 것')}</div>` : `<div class="sub">같은 공정에 견줄 이름이 없습니다.</div><div class="set">${B('data-same=""', '새 이름이 맞음')}</div>`}</div>`; }).join('')}
    ${E.map(x => `<div class="made1"><b>${esc(x.say)}</b> <span class="sub">${go(x.row)}${x.at ? ` · ${esc(path(x.at))}` : ''}</span>${x.kind === 'spec_conflict' ? `<div>${esc(x.name || '')} · ${esc(x.attr)}: <b>${esc(x.old)}</b> 남음, <b>${esc(x.new)}</b> 들어가지 않음</div>` : x.kind === 'missing_field' ? '<div class="sub">공정이나 이름 칸이 비어 이 행은 들어가지 않았습니다. 공정 칸이 비었으면 위의 「이 문서의 공정」을 정하면 됩니다.</div>' : x.why ? `<div class="sub">${esc(x.why)}</div>` : ''}</div>`).join('') || (U.length ? '' : '<p class="ok">✓ 확인할 것이 없습니다.</p>')}
    ${E.some(x => x.kind === 'spec_conflict') ? '<p class="sub">서로 다른 값 가운데 무엇이 맞는지 고르는 것은 아직 만들지 않았습니다.</p>' : ''}`;
}
const cmp = {};                                                          // 확실하지 않은 이름마다 지금 견주는 이름
function preBox(o, r) {                                                  // 고른 행의 이름 하나: 새로 만드나, 있던 것에 합치나
  const x = r.pre.find(p => p.f === o.m.field); if (!x) return where(r) === 'in' ? '<div class="sub">공정을 새로 정한 행이라 넣을 때 정해집니다.</div>' : '';
  if (x.do === 'mine') return '<div class="sub">이 문서를 넣어 새로 생긴 이름입니다.</div>';
  if (x.do === 'new') return '<div><b class="st in">새로 만듦</b> <span class="sub">같은 공정에 다른 문서에서 온 이름이 없습니다.</span></div>';
  if (x.do === 'ask') return `<div><b class="st">LLM이 견줌</b> <span class="sub">같은 공정에 이미 있는 이름 ${x.all}개와 같은 것인지 넣을 때 정합니다.</span></div><details class="more"><summary>비슷한 이름부터 ${x.near.length}개</summary>${x.near.map(y => `<div class="made1"><b>${esc(y.name)}</b> <span class="sub">${esc(Object.entries(y.has).map(([k, v]) => `${k} ${v}`).join(', '))}</span></div>`).join('')}</details>`;
  return `<div><b class="st in">이미 있는 「${esc(x.name)}」에 합침</b> <span class="sub">${esc(x.docs.filter(d => d).join(', '))}에서 온 이름</span></div>${x.diff.length ? `<table class="list"><tr><th></th><th>이미 있는 값</th><th>이 문서의 값</th></tr>${x.diff.map(d => `<tr class="ne"><td>${esc(d.name)}</td><td>${esc(d.old)}</td><td>${esc(d.new)}</td></tr>`).join('')}</table><div class="sub">이대로 넣으면 이미 있는 값이 남고, 이 문서의 값은 확인할 것으로 나옵니다.</div>` : ''}`;
}
function rowBox() {
  if (!row) return '<p class="sub">원문에서 행을 누르면, 그 행이 골격의 어느 공정에 무엇으로 들어가는지 보입니다.</p>';
  const S = V.layout, r = V.rows.find(x => x.row === row), [a, b] = S.header;
  if (!r) return `<p>${row >= a && row <= b ? 'header 행입니다. 열의 이름으로만 씁니다.' : '데이터로 읽지 않는 행입니다.'}</p>`;
  const w = where(r), p = r.key && V.picks[r.key], x = r.key && nm(r.key), t = r.at && T(r.at);
  const at = p && w === 'in' ? DID(p, x || p) : r.empty ? '공정 칸이 비어 있음' : t && !r.key ? t.path : [r.group, r.ref].filter(Boolean).join(' > ');
  const say = v => Array.isArray(v) ? v.join(', ') : v && typeof v === 'object' ? Object.entries(v).map(([k, z]) => `${k}: ${z}`).join(', ') : String(v), seen = new Set();
  const things = S.cols.flatMap(c => c.ms.filter(m => (m.as === 'kind' || m.as === 'point') && !seen.has(m.field) && seen.add(m.field)).map(m => ({m, with: S.cols.filter(k => k.ms.some(q => q.field === m.field)).map(k => k.col)})));
  const vals = o => { const got = new Set(); return S.cols.flatMap(c => c.ms.filter(m => o.with.includes(m.to) && !got.has(m.field) && got.add(m.field)).map(m => r.v[m.field] === undefined ? (c.ex.length ? `<tr><td><button class="lnk" data-go="${c.col}">${esc(one1(c.head))}</button></td><td><span class="pill ${ROLE[AS2[m.as]].cls}">${AS2[m.as]}</span></td><td class="${c.must ? 'badtx' : 'sub'}">빈 칸</td></tr>` : '') : `<tr><td><button class="lnk" data-go="${c.col}">${esc(one1(c.head))}</button></td><td><span class="pill ${ROLE[AS2[m.as]].cls}">${AS2[m.as]}</span></td><td>${esc(say(r.v[m.field]))}</td></tr>`)).join(''); };
  const rel = o => S.edges.filter(e => o.with.includes(e.a) || o.with.includes(e.b)).map(e => `${e.a === '공정' ? '공정' : esc(colOf(e.a)?.ms[0]?.name || e.a)} → ${esc(e.rel)} → ${e.b === '공정' ? '공정' : esc(colOf(e.b)?.ms[0]?.name || e.b)}`).join(', ');
  return `<p><b class="st ${w}">${{in: V.put?.result.in.includes(row) ? '들어간 행' : '들어갈 행', hold: '보류', out: '제외'}[w]}</b>${r.bare ? ' <span class="sub">이름을 적는 칸이 비어 있어 들어갈 것이 없습니다. 원본을 고쳐 다시 올리세요.</span>' : w === 'hold' && !r.empty ? ` <span class="sub">「${esc(x?.surface || '')}」이 골격의 어느 공정인지 정하면 들어갑니다.</span>` : ''}</p>
    <div class="made1"><span class="pill c1">${esc(S.choose.process)}</span> <b>${esc(at)}</b>${!r.ref && r.group ? ' <span class="tag">공정 칸이 비어 상위 공정에 붙음</span>' : ''}</div>
    ${things.map(o => r.v[o.m.field] === undefined ? `<div class="made1"><span class="pill c0">${esc(o.m.name)}</span> <span class="sub">이 행에는 이름이 없습니다.</span></div>` : `<div class="made1"><span class="pill c2">${esc(o.m.name)}</span> <b>${esc(say(r.v[o.m.field]))}</b> <span class="sub">${rel(o)}</span>${preBox(o, r)}<table class="list">${vals(o)}</table></div>`).join('')}
    ${r.v.context ? `<p class="sub">적용 범위: ${esc(say(r.v.context))}</p>` : ''}`;
}
function where(r) {
  if (r.empty || r.bare) return 'hold';
  if (!r.key) return 'in';
  const d = V.picks[r.key]?.do;
  return ['same', 'new', 'keep'].includes(d) ? 'in' : d === 'out' || nm(r.key)?.kind === 'out' ? 'out' : 'hold';
}
const arrow = t => String(t || '').replaceAll(' > ', ' → ');
const DID = (p, x) => ({same: `= ${arrow(path(p.to))}`, new: `새 공정, ${arrow(path(p.to || x.up)) || '맨 위'} 아래`, keep: '골격의 자리로', out: '제외'})[p.do];
function names() {
  const L = $('names'), A = $('nacts'); A.innerHTML = '';
  if (!V.form) { L.innerHTML = '<p class="sub">문서를 열면 골격에 없는 공정 이름이 나옵니다.</p>'; return; }
  const left = V.names.filter(x => ['name', 'pair'].includes(x.kind) && !V.picks[x.key]), put = Object.entries(V.picks).filter(([k, p]) => p.put && !nm(k));
  if (left.length && V.llm) A.innerHTML = B('id="sug"', '추천 받기');
  const edit = [...V.chat].reverse().find(m => m.edit?.state === 'open')?.edit.picks || {};
  const one = x => {
    const p = V.picks[x.key], s = edit[x.key], stuck = x.kind === 'stuck';
    return `<div class="nm1 ${hot === x.key ? 'on' : ''}" data-key="${esc(x.key)}"><div class="who">${x.groups.length ? `<span class="up">${esc(x.groups.join(', '))} →</span>` : ''}<button type="button" data-hot="${esc(x.key)}" title="누르면 원문에서 보입니다">${esc(x.surface)}</button><span class="sub">${x.rows.length}행</span></div>
      ${x.kind === 'pair' ? `<div class="sub">골격에서는 ${esc(x.real.replaceAll(' › ', ' → '))} 아래</div>` : ''}
      ${stuck ? '<div class="sub">골격의 여러 곳에 있거나 자리가 없습니다. 준비에서 골격을 고쳐야 합니다.</div>' : ''}
      ${s && !p ? `<div class="set"><span class="did ${s.do}">추천 ${esc(s.do ? DID(s, x) : '정한 것 거두기')}</span>${B('data-yes="1"', '받기')}</div><div class="sub">${esc(s.why || '')}</div>` : ''}
      <div class="set">${p ? `<span class="did ${p.do}">${esc(DID(p, x))}</span>${p.put ? '' : B('data-do=""', '바꾸기')}` : ''}${(p && !p.put) || stuck ? '' : `${B('data-do="same"', '같은 공정 고르기')}${B('data-do="new"', '새 공정')}${x.kind === 'pair' ? B('data-do="keep"', '골격의 자리로') : ''}${x.kind === 'out' ? '' : B('data-do="out"', '제외')}`}</div></div>`;
  };
  const gap = V.rows.filter(r => r.empty).map(r => r.row);
  L.innerHTML = (gap.length ? `<div class="nm1"><b>공정 칸이 빈 행 ${gap.length}개</b><div class="sub">${gap.slice(0, 12).join(', ')}${gap.length > 12 ? ' …' : ''}행. 위의 「이 문서의 공정」을 정하면 들어갑니다.</div></div>` : '') + (V.names.length ? V.names.map(one).join('') : '<p class="ok">✓ 모든 이름을 골격에서 찾았습니다.</p>')
    + (put.length ? `<p class="sub">이미 넣은 이름</p>${put.map(([, p]) => `<div class="nm1"><b>${esc(p.surface)}</b> <span class="did ${p.do}">${esc(DID(p, p))}</span></div>`).join('')}` : '') + auto();
}
// 저절로 맞춘 공정 — 문서에 적힌 이름이 골격의 어디로 갔나. 글자가 다른 것을 먼저 보인다
function auto() {
  const by = {}; for (const r of V.rows) if (!r.key && r.at) { const k = `${r.group || ''}|${r.ref || ''}`; (by[k] ??= {g: r.group, n: r.ref, at: r.at, rows: []}).rows.push(r.row); }
  const eq = (a, b) => one1(a).trim().toLowerCase() === one1(b).trim().toLowerCase(), L = Object.values(by).map(x => { const t = T(x.at), up = t && T(t.up); return {...x, path: path(x.at), diff: !t || !eq(x.n || x.g, t.name) || !!(x.n && x.g && up && !eq(x.g, up.name)), up: !x.n}; }), odd = L.filter(x => x.diff || x.up), same = L.filter(x => !x.diff && !x.up);
  if (!L.length) return '';
  const one = x => `<div class="nm1"><div class="who"><button type="button" data-lit="${x.rows.join()}" title="누르면 원문에서 보입니다">${esc(one1([x.g, x.n].filter(Boolean).join(' → ') || '빈 칸'))}</button><span class="sub">${x.rows.length}행</span></div><div class="sub">= ${esc(arrow(x.path))}${x.up && x.g ? ', 공정 칸이 비어 위 공정에 붙음' : ''}</div></div>`;
  return `<details class="auto" ${V.names.length ? '' : 'open'}><summary>저절로 맞춘 공정 ${L.length}개${odd.length ? ` (표기가 다른 것 ${odd.length})` : ''}</summary><p class="sub">틀린 것은 <a href="/prepare">준비</a>의 골격에서 다른 표기를 고칩니다.</p>${odd.map(one).join('')}${same.length ? `<details class="auto"><summary>골격과 글자까지 같은 것 ${same.length}개</summary>${same.map(one).join('')}</details>` : ''}</details>`;
}
function chat() {
  const g = V.guide;
  $('log').innerHTML = hi('안녕하세요. 문서 인입의 코파일럿입니다.\n공정 이름을 어디에 맞출지 묻거나 말로 정할 수 있습니다. 정할 안을 먼저 보여 드리고, 받으셔야 정해집니다.') + `<div class="msg now"><b>${esc(g.now)}</b>${esc(g.todo)}</div>` + V.chat.map(m => {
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
  hot = k || null; lit = []; if (k) tab = 'names'; render();
  if (move && hot) document.querySelector('.grid tr.lit2')?.scrollIntoView({block: 'center'});
}
async function ask(text, key) {
  if (busy || !text.trim()) return;
  waiting = text; const d = V.prose ? await Prose.ask(text) || {} : await post('ask', {text, key}, '코파일럿이 살펴보는 중입니다.'); waiting = null; render();
  return d.ok;
}
document.addEventListener('click', e => {
  if (Prose.click(e)) return;
  const li = e.target.closest('[data-lit]');
  if (li && !busy) { const a = li.dataset.lit.split(',').map(Number); lit = a.join() === lit.join() ? [] : a; hot = null; const y = $('names').scrollTop, open = [...document.querySelectorAll('#names details')].map(d => d.open); render(); document.querySelectorAll('#names details').forEach((d, i) => { d.open = open[i]; }); $('names').scrollTop = y; document.querySelector('.grid tr.lit2')?.scrollIntoView({block: 'center'}); return; }
  if (!busy && V?.form && V.name) {
    const g = e.target.closest('.grid'), go = e.target.closest('#names [data-go]'), nd = e.target.closest('#names [data-node]');
    if (nd) { node = node === nd.dataset.node ? null : nd.dataset.node; return side(); }
    if (go) { const h = document.querySelector(`.grid th[data-c="${go.dataset.go}"]`), x = document.querySelector('.gridbox'); if (h) { x.scrollLeft = Math.max(0, h.offsetLeft - 160); h.classList.add('lit3'); setTimeout(() => h.classList.remove('lit3'), 1600); } else { show.skip = show.meta = show.none = true; render(); } return; }
    if (g) {
      const c = e.target.closest('th[data-c]')?.dataset.c, r = +e.target.closest('tr')?.querySelector('th.r')?.dataset.r;
      if (c && colOf(c)) { const m = colOf(c).ms[0]; node = !m ? null : m.as === 'coord' ? '공정' : m.to || c; const own = node && V.layout.cols.find(x => x.ms.some(y => y.field && y.field === colOf(node)?.ms[0]?.field)); if (node !== '공정' && own && m?.as !== 'meta') node = own.col; if (m?.as === 'meta') node = null; colAt = c; tab = 'schema'; return render(); }
      if (r) { row = r; lit = []; tab = 'row'; return render(); }
      return;
    }
  }
  const b = e.target.closest('button,#drop'); if (!b || busy || b.closest('#dlg,#llm')) return;
  const k = b.closest('.nm1')?.dataset.key, s = b.dataset;
  if (!V.name && Docs.click(e)) return;
  if (s.prose) { post('prose', {}, '시트마다 읽을 글인지 보는 중입니다.').then(d => d.ok && V.prose.sheets.length === 1 && Prose.readAll()); return; }
  if (b.id === 'up' || b.id === 'drop') $('file').click();
  else if (s.open) open(s.open);
  else if (s.take) post('add', {name: s.take}, '문서를 가져오는 중입니다.').then(d => d.ok && open(d.out.name));
  else if (b.id === 'how') how();
  else if (s.home) open();
  else if (b.id === 'dropd') { if (confirm(`「${V.name}」을 목록에서 뺄까요? 정한 이름도 지워집니다.`)) post('drop', {}).then(d => d.ok && open()); }
  else if (s.tab) { tab = s.tab; render(); }
  else if ('as' in s) handOver(s.as, s.sheet);
  else if (s.roles) rolesBox(s.roles);
  else if (s.show) { show[s.show] = !show[s.show]; render(); }
  else if (b.id === 'put') post('put', {}, '그래프에 넣는 중입니다. 이름이 비슷한 값은 LLM이 같은 것인지 판단합니다. 1분쯤 걸릴 수 있습니다.');
  else if (b.id === 'back') post('back', {}, '되돌리는 중입니다.');
  else if ('same' in s) post('decide', {id: b.closest('[data-un]').dataset.un, to: s.same || null}, s.same ? '합치는 중입니다.' : '적는 중입니다.');
  else if (b.id === 'undo') { if (confirm('방금 넣은 것을 되돌릴까요? 정한 공정 이름은 남아 있어 다시 고칠 수 있습니다. 「확인할 것」에서 합치거나 나눈 것은 함께 되돌아갑니다.')) post('undo', {}, '되돌리는 중입니다.'); }
  else if (b.id === 'sug') ask('아직 정하지 않은 이름을 골격과 견주어 추천해 주세요.');
  else if (b.id === 'clear') post('clear', {});
  else if ('hot' in s) point(s.hot === hot ? null : s.hot, true);
  else if ('all' in s) post('answer', {yes: !!s.all});
  else if (s.yes) post('answer', {yes: true, key: k});
  else if ('do' in s) ['same', 'new'].includes(s.do) ? choose(nm(k), s.do) : post('pick', {keys: [k], do: s.do || null});
});
document.addEventListener('change', e => {
  if (e.target.matches('[data-cmp]')) { cmp[e.target.closest('[data-un]').dataset.un] = e.target.value; const y = $('names').scrollTop; side(); $('names').scrollTop = y; }
  else if (e.target.id === 'which') open(e.target.value);
  else if (e.target.id === 'coord') post('coord', {coord: e.target.value}, '문서를 다시 읽는 중입니다.');
  else if (e.target.id === 'file') { upload([...e.target.files]); e.target.value = ''; }
});
$('askf').onsubmit = async e => { e.preventDefault(); const t = $('ask').value; if (busy || !t.trim() || !(V.form || V.prose)) return; $('ask').value = ''; if (!await ask(t, hot)) $('ask').value = t; };
$('ask').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askf').requestSubmit(); } };
addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.id === 'drop') { e.preventDefault(); $('file').click(); } });
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); if (V?.ready) upload(e.dataTransfer.files); });
open(decodeURIComponent(location.hash.slice(1)) || null);
