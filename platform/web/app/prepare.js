// 준비 화면 — 상태는 모두 서버(/api/prepare)에 있다. 화면이 기억하는 것은 열어 둔 항목과 저장하지 않은 글뿐이다.
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
let V = null, open = null, mode = 'text', dirty = null, busy = false;

const title = k => k === 'common' ? '공통 설정' : k.startsWith('config:') ? `층 설정 ${k.slice(7)}` :
  k === 'skeleton:?' ? '공정 골격 (층 미정)' : `공정 골격 ${k.slice(9)}`;

async function post(name, body, say) {
  if (busy) return null;
  busy = true; $('busy').textContent = say || ''; buttons();
  try {
    const r = await fetch('/api/prepare/' + name, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
    const d = await r.json();
    if (d.view) V = d.view;
    return d;
  } catch {
    return {ok: false, why: '서버와 연결이 끊겼습니다. 서버가 켜져 있는지 확인하세요. 저장한 내용은 남아 있습니다.'};
  } finally { busy = false; $('busy').textContent = ''; buttons(); }
}
const fail = d => { if (d && !d.ok) { $('result').innerHTML = `<div class="problem" role="alert"><b>${esc(d.why)}</b></div>`; return true; } return !d; };

// ---------------------------------------------------------------- 그리기
const problemsOf = k => [...(V.need || []), ...(V.check?.stops || [])].filter((p, i, a) => p.key === k && a.findIndex(q => q.what === p.what && q.key === p.key) === i);
const problem = (p, cls = '') => `<div class="problem ${cls}"><b>${p.key && p.key !== 'config:' ? esc(title(p.key)) + ': ' : ''}${esc(p.what)}</b>${esc(p.how || '')}
  ${p.line && V.items.some(i => i.key === p.key) ? `<div><button class="mini" data-go="${esc(p.key)}" data-line="${p.line}">${p.line}번째 줄 보기</button></div>` : ''}
  ${p.raw ? `<details><summary>자세히</summary><pre>${esc(p.raw)}</pre></details>` : ''}</div>`;

const KO = {Process: '공정', Unit: '설비 유닛', FailureEffect: '고장 영향', FailureMode: '고장 형태', FailureCause: '고장 원인', Property: '항목'};
const nums = f => `<dl class="nums">${Object.entries(f.nodes).map(([c, n]) => `<div><dt>${esc(KO[c] || c)}</dt><dd>${n}</dd></div>`).join('')}
  <div><dt>카테고리</dt><dd>${f.categories.length}</dd></div><div><dt>허용 관계</dt><dd>${f.relations}</dd></div></dl>
  <p class="sub">층 ${esc(f.layers.join(', '))}. 카테고리 ${esc(f.categories.join(', '))}. 허용 관계는 층 안 ${f.relations_in_layer}개, 층 사이 ${f.relations_between}개입니다.</p>`;

const tree = ns => `<ul class="tree">${ns.filter(n => n.mark !== 'marker').map(n => {
  const t = esc(n.name) + (n.aliases.length ? ` <span class="sub">${esc(n.aliases.join(', '))}</span>` : '');
  return `<li>${n.kids.some(k => k.mark !== 'marker') ? `<details open><summary>${t}</summary>${tree(n.kids)}</details>` : t}</li>`; }).join('')}</ul>`;

function itemHtml(r) {
  const bad = problemsOf(r.key), st = bad.length ? ['bad', `고칠 곳 ${bad.length}`] :
    r.state === 'applied' ? ['ok', '적용됨'] : r.state === 'changed' ? ['', '고침, 적용 전'] : ['', '적용 전'];
  const isOpen = open === r.key;
  return `<div class="item ${bad.length ? 'bad' : ''}" data-key="${esc(r.key)}"><div class="head"><b>${esc(title(r.key))}</b><span class="sub">${esc(r.sum)}</span>
    <span class="st ${st[0]}">${st[1]}</span>
    <span class="row"><button class="mini" data-open="${esc(r.key)}" aria-expanded="${isOpen}">${isOpen ? '닫기' : '보기, 고치기'}</button></span></div>
    ${r.key === 'skeleton:?' && V.owners.length > 1 ? `<div class="row" style="margin-top:8px">붙일 층: ${V.owners.map(o => `<button class="mini" data-assign="${esc(o)}">${esc(o)}</button>`).join('')}</div>` : ''}
    ${isOpen ? `<div class="edit">
      ${r.tree ? `<div class="row" style="margin-bottom:8px"><button class="mini" data-mode="tree" aria-pressed="${mode === 'tree'}">공정 나무</button><button class="mini" data-mode="text" aria-pressed="${mode === 'text'}">파일 내용</button></div>` : ''}
      ${r.tree && mode === 'tree' ? `<div class="treebox">${tree(r.tree) || ''}</div>` :
        `<textarea class="code" id="code" rows="18" spellcheck="false" aria-label="${esc(title(r.key))} 내용"></textarea>
         <div class="row" style="margin-top:8px"><button class="go" id="save">저장</button>
         ${r.key.startsWith('config:') && r.state !== 'new' ? '' : `<button data-drop="${esc(r.key)}">빼기</button>`}</div>`}</div>` : ''}</div>`;
}

function buttons() {
  if (!V) return;
  document.querySelectorAll('main button, #askf button').forEach(b => { b.disabled = busy; });
  $('check').disabled = busy || !V.items.length || !V.dirty;
  $('apply').disabled = busy || !V.check?.ok || !V.dirty || !!dirty;
  $('apply').title = dirty ? '저장하지 않은 내용이 있습니다' : '';
}

function render() {
  const f = $('facts');
  f.hidden = !V.applied;
  if (V.applied) f.innerHTML = `<h2>지금 적용된 것</h2>${nums(V.applied)}${V.docs ? `<p class="sub">넣은 문서 ${V.docs}건</p>` : ''}`;
  $('items').innerHTML = V.items.length ? V.items.map(itemHtml).join('') : '<p class="sub">아직 없습니다.</p>';
  const code = $('code'), it = V.items.find(i => i.key === open);
  if (code && it) {
    code.value = dirty?.key === open ? dirty.text : it.text;
    code.oninput = () => { dirty = code.value === it.text ? null : {key: open, text: code.value}; buttons(); };
  }
  $('revert').hidden = !(V.dirty && V.applied);
  const c = V.check, out = [];
  if (V.items.length) (c ? c.stops : V.need).forEach(p => out.push(problem(p)));
  (c?.warns || []).forEach(p => out.push(problem(p, 'warn')));
  if (c?.ok && V.dirty) {
    const p = c.preview, list = (t, a) => a.length ? `<details class="more" ${a.length < 30 ? 'open' : ''}><summary>${t} ${a.length}개</summary><div class="names">${esc(a.join(', '))}</div></details>` : '';
    out.push(`<div class="preview"><h3>적용하면 이렇게 됩니다</h3>${nums(p)}${list('사라지는 것', p.gone)}${V.applied ? list('새로 생기는 것', p.added) : ''}
      ${p.stay.length ? `<div class="problem warn"><b>골격에서 뺀 공정 ${p.stay.length}개는 결과에 남습니다.</b>이미 넣은 문서가 있어 지우지 않습니다. 문서를 처음부터 다시 넣어야 사라집니다. ${esc(p.stay.join(', '))}</div>` : ''}
      ${p.docs ? `<div class="problem warn"><b>이미 넣은 문서가 ${p.docs}건 있습니다.</b>${p.impact.map(esc).join('<br>') || '문서를 다시 읽을 필요는 없습니다.'}</div>` : ''}</div>`);
  }
  $('result').innerHTML = out.join('');
  guide(); buttons();
}

function guide() {
  const g = V.guide;
  $('guide').innerHTML = `<b>${esc(g.now)}</b>${esc(g.todo)}<div><button class="mini" id="where">어디인지 보기</button></div>`;
  $('where').onclick = () => {
    document.querySelectorAll('.lit').forEach(x => x.classList.remove('lit'));
    const el = [...document.querySelectorAll('.item')].find(x => x.dataset.key === g.target) || $(({check: 'check', apply: 'apply', facts: 'facts'})[g.target] || 'drop');
    el.classList.add('lit'); el.scrollIntoView({block: 'center', behavior: 'smooth'}); setTimeout(() => el.classList.remove('lit'), 3000);
  };
  $('ask').disabled = !V.llm; $('askf').querySelector('button').disabled = busy || !V.llm;
  if (!V.llm) $('ask').placeholder = 'LLM이 연결되어 있지 않습니다. 항목을 눌러 직접 고칠 수 있습니다.';
}

// ---------------------------------------------------------------- 넣기
async function put(files) {
  const d = await post('add', {files}, '넣는 중');
  if (fail(d)) return;
  const L = d.out.left, D = d.out.done;
  $('left').innerHTML = L.map(x => `<div class="problem"><b>${esc(x.name)}: 넣지 못했습니다.</b>${esc(x.why)}</div>`).join('') +
    D.flatMap(x => x.notes.map(n => `<p class="sub">${esc(title(x.key))}: ${esc(n)}</p>`)).join('');
  if (D.some(x => x.key === dirty?.key)) dirty = null;
  if (D.length && files.some(f => f.name === '붙여 넣은 글')) { $('ptext').value = ''; $('paste').hidden = true; }
  render();
  if (D.length && !V.need.length && V.dirty) check();
}
async function readFiles(list) {
  const js = [...list].filter(f => /\.(json|txt|md)$/i.test(f.name));
  if (!js.length) { $('left').innerHTML = '<div class="problem"><b>넣을 수 있는 파일이 없습니다.</b>JSON 파일을 놓으세요. 문서(엑셀, PPT)는 여기가 아니라 인입 화면에서 넣습니다.</div>'; return; }
  put(await Promise.all(js.map(async f => ({name: f.webkitRelativePath || f.name, text: await f.text(), kind: /\.json$/i.test(f.name) ? null : 'skeleton'}))));
}
async function walk(entry) {
  if (entry.isFile) return [await new Promise((ok, no) => entry.file(ok, no))];
  const rd = entry.createReader(), out = [];
  for (;;) { const b = await new Promise((ok, no) => rd.readEntries(ok, no)); if (!b.length) break; for (const e of b) out.push(...await walk(e)); }
  return out;
}
const drop = $('drop');
drop.onclick = () => $('file').click();
drop.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('file').click(); } };
$('file').onchange = e => { readFiles(e.target.files).then(() => { e.target.value = ''; }); };
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = async e => {
  e.preventDefault(); drop.classList.remove('over');
  const es = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()).filter(Boolean), fs = [...e.dataTransfer.files];
  readFiles(es.length ? (await Promise.all(es.map(walk))).flat() : fs);
};
$('pasteb').onclick = () => { $('paste').hidden = false; $('ptext').focus(); };
$('pclose').onclick = () => { $('paste').hidden = true; };
$('paste').onsubmit = e => { e.preventDefault(); put([{name: '붙여 넣은 글', text: $('ptext').value, kind: $('pkind').value || null}]); };

// ---------------------------------------------------------------- 고치기, 검사, 적용
function goLine(key, line) {
  open = key; mode = 'text'; render();
  const t = $('code'), ls = t.value.split('\n'), at = ls.slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
  t.focus(); t.setSelectionRange(at, at + (ls[line - 1] || '').length);
  t.scrollTop = Math.max(0, (line - 6) * 19.5); t.scrollIntoView({block: 'center'});
}
const leave = () => !dirty || confirm('저장하지 않은 내용이 있습니다. 버릴까요?');
async function check() { const d = await post('check', {}, '검사하는 중입니다. 몇 초 걸립니다.'); render(); fail(d); }
document.querySelector('main').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.open) { if (!leave()) return; dirty = null; open = open === b.dataset.open ? null : b.dataset.open; mode = open?.startsWith('skeleton') ? 'tree' : 'text'; render(); }
  else if (b.dataset.mode) { mode = b.dataset.mode; render(); }
  else if (b.dataset.go) { if (dirty && dirty.key !== b.dataset.go && !leave()) return; if (dirty?.key !== b.dataset.go) dirty = null; goLine(b.dataset.go, +b.dataset.line); }
  else if (b.dataset.assign) { const d = await post('assign', {layer: b.dataset.assign}); render(); fail(d); }
  else if (b.dataset.drop) { if (!confirm(`${title(b.dataset.drop)}을(를) 뺄까요?`)) return; dirty = null; const d = await post('drop', {key: b.dataset.drop}); open = null; render(); fail(d); }
  else if (b.id === 'save') {
    const d = await post('save', {key: open, text: $('code').value}, '저장하는 중');
    if (d?.ok) { dirty = null; render(); if (!V.need.length && V.dirty) check(); } else fail(d);
  }
};
$('check').onclick = () => { if (leave()) { dirty = null; check(); } };
$('apply').onclick = async () => {
  const n = V.check?.preview?.gone?.length;
  if (n && !confirm(`지금 있는 것 ${n}개가 사라집니다. 적용할까요?`)) return;
  const d = await post('apply', {sha: V.check.sha}, '적용하는 중입니다.');
  if (d?.ok) open = null;
  render(); if (!fail(d)) $('facts').scrollIntoView({block: 'center'});
};
$('revert').onclick = async () => { if (!confirm('고치던 것을 버리고 적용된 내용으로 되돌릴까요?')) return; dirty = null; const d = await post('revert'); render(); fail(d); };

// ---------------------------------------------------------------- 코파일럿
function say(cls, html) { const e = document.createElement('div'); e.className = cls; e.innerHTML = html; $('talk').append(e); e.scrollIntoView({block: 'nearest'}); return e; }
$('askf').onsubmit = async e => {
  e.preventDefault();
  const text = $('ask').value.trim(); if (!text || busy) return;
  if (dirty) { say('ai err', '저장하지 않은 내용이 있습니다. 먼저 저장하거나 닫아 주세요.'); return; }
  say('me', esc(text)); const w = say('ai', '보고 있습니다.');
  const d = await post('ask', {text});
  if (!d?.ok) { w.className = 'ai err'; w.textContent = d?.why || '보내지 못했습니다.'; render(); return; }
  $('ask').value = '';
  const o = d.out, ks = Object.keys(o.after);
  w.innerHTML = esc(o.answer) + ks.map(k => `<div><b>${esc(title(k))}</b><div class="diff">${o.diff[k].map(x => `<div class="${x.op === '-' ? 'm' : x.op === '+' ? 'p' : ''}">${esc(x.op + ' ' + x.text)}</div>`).join('')}</div></div>`).join('');
  render();
  if (!ks.length) return;
  const row = document.createElement('div'); row.className = 'row';
  row.innerHTML = '<button class="go mini">이대로 고치기</button><button class="mini">그만두기</button>';
  const [yes, no] = row.children; w.append(row);
  no.onclick = () => { row.textContent = '고치지 않았습니다.'; };
  yes.onclick = async () => {
    const r = await post('accept', {sha: o.sha, after: o.after}, '고치는 중');
    if (!r?.ok) { row.innerHTML = `<span class="err">${esc(r?.why || '고치지 못했습니다.')}</span>`; return; }
    row.textContent = '고쳤습니다. 검사하고 적용하면 반영됩니다.'; render(); if (!V.need.length && V.dirty) check();
  };
};

window.onbeforeunload = e => { if (dirty) e.preventDefault(); };
(async () => {
  try { V = await (await fetch('/api/prepare', {cache: 'no-store'})).json(); render(); }
  catch { $('result').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b>서버가 켜져 있는지 확인하세요.</div>'; }
})();
