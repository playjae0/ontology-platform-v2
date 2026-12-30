// 준비 화면 — 상태는 모두 서버(/api/prepare)에 있다. 화면이 기억하는 것은 열어 둔 항목과 저장하지 않은 글뿐이다.
'use strict';
let V = null, open = null, mode = 'text', dirty = null, busy = false, node = '', guideAt = 0, guideWas = '', waiting = null;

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
  <div class="row acts">${V.items.some(i => i.key === p.key) ? `<button class="mini" data-go="${esc(p.key)}" data-line="${p.line || 0}">${p.line ? `${p.line}번째 줄 보기` : '열어 보기'}</button>` : ''}
    ${V.llm && V.items.length ? `<button class="mini" data-help="${esc((p.key && p.key !== 'config:' ? title(p.key) + ': ' : '') + p.what)}">코파일럿에게 맡기기</button>` : ''}</div>
  ${p.raw ? `<details><summary>자세히</summary><pre>${esc(p.raw)}</pre></details>` : ''}</div>`;

const KO = {Process: '공정', Unit: '설비 유닛', FailureEffect: '고장 영향', FailureMode: '고장 형태', FailureCause: '고장 원인', Property: '항목'};
const nums = (f, docs) => `<dl class="nums"><div><dt>정보층</dt><dd>${f.layers.length}</dd></div>${Object.entries(f.nodes).map(([c, n]) => `<div><dt>${esc(KO[c] || c)}</dt><dd>${n}</dd></div>`).join('')}
  <div><dt>종류</dt><dd>${f.categories.length}</dd></div><div><dt>허용 관계</dt><dd>${f.relations}</dd></div>${docs ? `<div><dt>넣은 문서</dt><dd>${docs}</dd></div>` : ''}</dl>`;

const tree = ns => `<ul class="tree">${ns.map(n => {
  const t = `<button class="n" data-node="${n.path}" aria-pressed="${n.path === node}">${esc(n.name)}</button>${n.kids.length ? `<span class="cnt">${n.kids.length}</span>` : ''}${n.un ? '<span class="tag">순서 없음</span>' : ''}${n.aliases.length ? `<span class="al">[${esc(n.aliases.join(', '))}]</span>` : ''}`;
  return `<li data-text="${esc([n.name, ...n.aliases].join('\n').toLowerCase())}">${n.kids.length ? `<details ${shut.has(n.path) ? '' : 'open'} data-path="${n.path}"><summary>${t}</summary>${tree(n.kids)}</details>` : t}</li>`; }).join('')}</ul>`;
const shut = new Set();
let find = '';
// 찾기 — 맞는 공정과 그 위 공정만 남긴다. 접어 둔 것은 찾는 동안만 편다.
function sift() {
  const q = find.trim().toLowerCase(), box = document.querySelector('.treebox'); if (!box) return;
  let hit = 0;
  const go = li => {
    const me = !!q && li.dataset.text.includes(q), kids = [...li.querySelectorAll(':scope>details>ul>li')].map(go).some(Boolean), d = li.querySelector(':scope>details');
    hit += me; li.hidden = !!q && !me && !kids && !li.parentElement.closest('li.hit'); li.classList.toggle('hit', me);
    if (d) d.open = q ? kids || (me && d.open) : !shut.has(d.dataset.path);
    return me || kids;
  };
  // 위가 맞으면 아래도 보이게, 위의 표시를 먼저 붙인다
  box.querySelectorAll('li').forEach(li => li.classList.toggle('hit', !!q && li.dataset.text.includes(q)));
  box.querySelectorAll(':scope>ul>li').forEach(go);
  $('found').textContent = q ? `${hit}개 찾음` : '';
}
function save(name, text) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type: 'application/json'})); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
const fileOf = k => k === 'common' ? 'common.json' : k.startsWith('config:') ? `${k.slice(7)}_config.json` : `${k.slice(9).replace('?', '')}_skeleton.json`.replace(/^_/, '');
const flat = (ns, pre = '') => ns.flatMap(n => [{...n, full: pre + n.name}, ...flat(n.kids, pre + n.name + ' > ')]);
function nodeBox(r) {
  const all = flat(r.tree.kids), n = all.find(x => x.path === node);
  if (!n) return `<div class="nodebox"><b>고칠 공정을 누르세요.</b>
    <label>맨 위에 공정 더하기<input type="text" id="nadd"></label><button class="mini" data-tree="add">더하기</button></div>`;
  return `<div class="nodebox"><label>이름<input type="text" id="nname" value="${esc(n.name)}"></label>
    <label>다른 표기 (한 줄에 하나)<textarea id="nal" rows="${Math.min(8, n.aliases.length + 2)}">${esc(n.aliases.join('\n'))}</textarea></label>
    <label class="chk"><input type="checkbox" id="nun" ${n.un ? 'checked' : ''}>앞뒤 순서에 넣지 않기</label>
    ${n.kids.length ? `<label class="chk"><input type="checkbox" id="nnf" ${n.noflow ? 'checked' : ''}>아래 공정끼리 순서 없음</label>` : ''}
    <div class="row"><button class="go mini" data-tree="set">바꾸기</button><button class="mini" data-tree="up">위로</button><button class="mini" data-tree="down">아래로</button><button class="mini" data-tree="del">빼기</button></div>
    <hr style="border:0;border-top:1px solid var(--line);margin:14px 0">
    <label>아래에 공정 더하기<input type="text" id="nadd"></label><button class="mini" data-tree="add">더하기</button>
    <label style="margin-top:12px">다른 공정 아래로 옮기기<select id="nto"><option value="-">고르세요</option><option value="">맨 위</option>${all.filter(x => x.path !== n.path && !x.path.startsWith(n.path + '.')).map(x => `<option value="${x.path}">${esc(x.full)}</option>`).join('')}</select></label><button class="mini" data-tree="into">옮기기</button></div>`;
}
async function treeDo(what) {
  const box = $('nname'), op = {do: what, path: node};
  if (what === 'set') Object.assign(op, {name: box.value, aliases: $('nal').value.split('\n'), un: $('nun').checked, noflow: !!$('nnf')?.checked});
  if (what === 'add') op.name = $('nadd').value;
  if (what === 'up' || what === 'down') Object.assign(op, {do: 'move', by: what === 'up' ? -1 : 1});
  if (what === 'into') { op.to = $('nto').value; if (op.to === '-') return; }
  if (what === 'del') { const n = flat(V.items.find(i => i.key === open).tree.kids).find(x => x.path === node), k = flat(n.kids).length; if (!confirm(`'${n.name}'${k ? `와(과) 그 아래 ${k}개` : ''}를 뺄까요?`)) return; }
  const d = await post('tree', {key: open, op}, '고치는 중');
  if (d?.ok) {
    const p = node.split('.'), i = +p.pop();
    if (op.do === 'move') node = [...p, i + op.by].join('.');
    if (what === 'del' || what === 'into') node = '';
  }
  const y = document.querySelector('.treebox')?.scrollTop; render(); if (y) document.querySelector('.treebox').scrollTop = y;
  if (d && !d.ok) document.querySelector('.nodebox').insertAdjacentHTML('afterbegin', `<p class="err" role="alert">${esc(d.why)}</p>`);
}

const MADE = '__made';                                                    // 층 설정에서 자동으로 만든 공통 설정
const stOf = r => { const bad = problemsOf(r.key).length; return bad ? ['bad', `고칠 곳 ${bad}`] : r.state === 'applied' ? ['ok', '적용됨'] : r.state === 'changed' ? ['', '고침, 적용 전'] : ['', '적용 전']; };
const rowHtml = r => { const st = stOf(r); return `<button type="button" class="item" data-key="${esc(r.key)}" data-open="${esc(r.key)}" aria-current="${open === r.key}"><b>${esc(title(r.key))}</b><span class="st ${st[0]}">${st[1]}</span></button>`; };
function detailHtml(r) {
  if (!r) return V.made ? `<div class="dhead"><h2>공통 설정</h2><span class="st">층 설정에서 자동으로 만듭니다</span></div>${V.made.text ? `<pre class="made">${esc(V.made.text)}</pre>` : ''}` : '';
  const st = stOf(r), tr = r.tree && mode === 'tree';
  return `<div class="dhead"><h2>${esc(title(r.key))}</h2><span>${esc(r.sum)}</span><span class="st ${st[0]}">${st[1]}</span></div>
    ${r.key === 'skeleton:?' && V.owners.length > 1 ? `<div class="row" style="margin-bottom:8px">붙일 층: ${V.owners.map(o => `<button class="mini" data-assign="${esc(o)}">${esc(o)}</button>`).join('')}</div>` : ''}
    <div class="row bar">${r.tree ? `<div class="tabs"><button class="mini" data-mode="tree" aria-pressed="${mode === 'tree'}">골격</button><button class="mini" data-mode="text" aria-pressed="${mode === 'text'}">JSON</button></div>` : ''}
      ${tr ? `<input type="search" id="find" aria-label="공정 찾기" placeholder="공정 이름이나 다른 표기로 찾기" value="${esc(find)}"><span class="st" id="found"></span><button class="mini" data-fold="1">모두 접기</button><button class="mini" data-fold="0">모두 펴기</button>` : '<i style="flex:1"></i>'}
      <button class="mini" data-file="${esc(r.key)}">파일로 내려받기</button></div>
    ${tr ? `<div class="treewrap"><div class="treebox">${tree(r.tree.kids)}</div>${nodeBox(r)}</div>` :
      `<textarea class="code" id="code" spellcheck="false" aria-label="${esc(title(r.key))} 내용"></textarea><p class="err" id="live" role="alert"></p>
       <div class="row" style="margin-top:8px"><button class="go" id="save">저장</button>
       ${r.key.startsWith('config:') && r.state !== 'new' ? '' : `<button data-drop="${esc(r.key)}">빼기</button>`}</div>`}`;
}

// 적는 동안 형식이 깨지면 바로 알린다. 뜻이 맞는지는 저장과 검사가 본다.
function live(t) {
  let m = '';
  try { JSON.parse(t); } catch (e) {
    const p = /position (\d+)/.exec(e.message), n = p ? t.slice(0, +p[1]).split('\n').length : t.split('\n').length;
    m = `${n}번째 줄 근처에서 형식이 깨졌습니다. 쉼표, 따옴표, 괄호의 짝을 보세요.`;
  }
  $('live').textContent = m;
}

function buttons() {
  if (!V) return;
  document.querySelectorAll('main button, aside button').forEach(b => { b.disabled = busy; });
  $('check').hidden = $('apply').hidden = !V.dirty;
  $('check').disabled = busy || !V.items.length;
  $('ask').disabled = !V.llm; $('askf').querySelector('button').disabled = busy || !V.llm;
  $('apply').disabled = busy || !V.check?.ok || !V.dirty || !!dirty;
  $('apply').title = dirty ? '저장하지 않은 내용이 있습니다' : '';
}

function render() {
  const f = $('facts');
  f.hidden = !V.applied;
  if (V.applied) f.innerHTML = `<h2>적용된 것</h2>${nums(V.applied, V.docs)}
    <div class="row"><a class="go" href="/ingest">문서 인입으로</a><a href="/">메인에서 보기</a>${V.dirty ? '<span class="st">고치던 내용은 아직 적용되지 않았습니다.</span>' : ''}</div>`;
  if (!V.items.some(i => i.key === open) && !(open === MADE && V.made)) {       // 늘 하나는 열려 있다: 고칠 곳이 있는 것, 없으면 골격
    const s = V.items.find(i => problemsOf(i.key).length) || V.items.find(i => i.tree) || V.items[0];
    open = s?.key || null; mode = s?.tree ? 'tree' : 'text';
  }
  $('items').innerHTML = V.items.map(rowHtml).join('') + (V.made ? `<button type="button" class="item" data-open="${MADE}" aria-current="${open === MADE}"><b>공통 설정</b><span class="st">자동</span></button>` : '');
  $('detail').innerHTML = V.items.length ? detailHtml(V.items.find(i => i.key === open)) : '<p>아직 넣은 것이 없습니다. 층 설정, 공통 설정, 공정 골격 파일을 넣으세요.</p>';
  document.querySelector('.split').classList.toggle('empty', !V.items.length);
  document.querySelectorAll('.treebox details').forEach(d => { d.querySelector('summary').addEventListener('click', e => { if (!find.trim() && !e.target.closest('.n')) d.open ? shut.add(d.dataset.path) : shut.delete(d.dataset.path); }); });
  if ($('find')) { $('find').oninput = () => { find = $('find').value; sift(); }; if (find) sift(); }
  const code = $('code'), it = V.items.find(i => i.key === open);
  if (code && it) {
    code.value = dirty?.key === open ? dirty.text : it.text;
    code.oninput = () => { dirty = code.value === it.text ? null : {key: open, text: code.value}; live(code.value); buttons(); };
    live(code.value);
  }
  $('revert').hidden = !(V.dirty && V.applied);
  $('undo').hidden = !V.undo.length; $('undo').title = V.undo[0] || '';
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
  talk(); buttons();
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
const whole = document.querySelector('main');                              // 화면 어디에 놓아도 받는다
whole.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
whole.ondragleave = e => { if (!whole.contains(e.relatedTarget)) drop.classList.remove('over'); };
whole.ondrop = async e => {
  e.preventDefault(); drop.classList.remove('over');
  const es = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()).filter(Boolean), fs = [...e.dataTransfer.files];
  readFiles(es.length ? (await Promise.all(es.map(walk))).flat() : fs);
};
$('pasteb').onclick = () => { $('paste').hidden = false; $('ptext').focus(); };
$('pclose').onclick = () => { $('paste').hidden = true; };
$('paste').onsubmit = e => { e.preventDefault(); put([{name: '붙여 넣은 글', text: $('ptext').value, kind: $('pkind').value || null}]); };

// ---------------------------------------------------------------- 고치기, 검사, 적용
function goLine(key, line) {
  open = key; mode = line ? 'text' : (V.items.find(i => i.key === key)?.tree ? 'tree' : 'text'); render();
  if (!line) { $('detail').scrollIntoView({block: 'nearest'}); return; }
  const t = $('code'), ls = t.value.split('\n'), at = ls.slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
  t.focus(); t.setSelectionRange(at, at + (ls[line - 1] || '').length);
  t.scrollTop = Math.max(0, (line - 6) * 19.5); t.scrollIntoView({block: 'center'});
}
const leave = () => !dirty || confirm('저장하지 않은 내용이 있습니다. 버릴까요?');
async function check() { const d = await post('check', {}, '검사하는 중입니다. 몇 초 걸립니다.'); render(); fail(d); }
document.querySelector('main').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.open) { if (open === b.dataset.open || !leave()) return; dirty = null; node = ''; open = b.dataset.open; mode = V.items.find(i => i.key === open)?.tree ? 'tree' : 'text'; render(); }
  else if (b.dataset.node) { e.preventDefault(); node = node === b.dataset.node ? '' : b.dataset.node; const y = document.querySelector('.treebox').scrollTop; render(); document.querySelector('.treebox').scrollTop = y; }
  else if (b.dataset.tree) treeDo(b.dataset.tree);
  else if (b.dataset.fold) { document.querySelectorAll('.treebox details').forEach(d => { d.open = b.dataset.fold === '0'; d.open ? shut.delete(d.dataset.path) : shut.add(d.dataset.path); }); }
  else if (b.dataset.file) save(fileOf(b.dataset.file), dirty?.key === b.dataset.file ? dirty.text : V.items.find(i => i.key === b.dataset.file).text);
  else if (b.dataset.help) { if (!leave()) return; dirty = null; const text = `이 문제를 어떻게 고치면 되는지 알려 주고, 고칠 수 있으면 고칠 안을 보여 줘. ${b.dataset.help}`; $('log').scrollIntoView({block: 'nearest'}); talkDo('ask', {text}, {text, say: '걸린 곳을 보고 있습니다.'}); }
  else if (b.dataset.mode) { if (!leave()) return; dirty = null; mode = b.dataset.mode; render(); }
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
  if (d?.ok) { open = null; node = ''; }
  render(); if (!fail(d)) $('facts').scrollIntoView({block: 'center'});
};
$('revert').onclick = async () => { if (!confirm('고치던 것을 버리고 적용된 내용으로 되돌릴까요?')) return; dirty = null; const d = await post('revert'); render(); fail(d); };

$('undo').onclick = async () => { if (!leave()) return; dirty = null; node = ''; const d = await post('undo'); render(); fail(d); };

// ---------------------------------------------------------------- 코파일럿 — 대화
const where = () => {
  document.querySelectorAll('.lit').forEach(x => x.classList.remove('lit'));
  const g = V.guide, el = [...document.querySelectorAll('.item')].find(x => x.dataset.key === g.target) || $(({check: 'check', apply: 'apply', facts: 'facts'})[g.target] || 'drop');
  el.classList.add('lit'); el.scrollIntoView({block: 'center', behavior: 'smooth'}); setTimeout(() => el.classList.remove('lit'), 3000);
};
const diffs = d => Object.entries(d).map(([k, ls]) => `<details open><summary>${esc(title(k))}에서 바뀌는 곳</summary><div class="diff">${ls.map(x => `<div class="${x.op === '-' ? 'm' : x.op === '+' ? 'p' : ''}">${esc(x.op + ' ' + x.text)}</div>`).join('')}</div></details>`).join('');
const bubble = m => `<div class="msg ${m.who === 'me' ? 'me' : ''} ${m.bad ? 'bad' : ''} ${m.edit ? 'wide' : ''}">${esc(m.text)}${m.edit ? diffs(m.edit.diff) + (m.edit.state === 'open' ?
  (m.edit.sha === V.sha ? `<div class="row"><button class="go mini" data-yes="${m.edit.sha}">이대로 고치기</button><button class="mini" data-no="${m.edit.sha}">그만두기</button></div>` : '<div class="row sub">그 뒤에 내용이 바뀌어 넣을 수 없습니다.</div>')
  : `<div class="row sub">${m.edit.state === 'done' ? '고쳤습니다.' : '고치지 않았습니다.'}</div>`) : ''}</div>`;
function talk() {
  const g = V.guide, now = g.now + g.todo, c = V.chat;
  if (now !== guideWas) { guideWas = now; guideAt = c.length; }
  guideAt = Math.min(guideAt, c.length);
  const gb = `<div class="msg now"><b>${esc(g.now)}</b>${esc(g.todo)}<div class="row">${g.step === 4 ? '<a class="go" href="/ingest">문서 인입으로</a>' : '<button class="mini" data-where="1">어디인지 보기</button>'}
    ${V.can_gather ? '<button class="mini" data-gather="1" title="층 설정만 있으면 공통 설정을 자동으로 만들게 합니다">공통 설정을 층 설정에서 만들기</button>' : ''}</div></div>`;
  const parts = c.map(bubble); parts.splice(guideAt, 0, gb); parts.unshift(hi('안녕하세요. 준비 화면의 코파일럿입니다.\n정보층 설정과 공정 골격을 말로 고칠 수 있습니다. 고칠 안을 먼저 보여 드리고, 누르셔야 들어갑니다.'));
  if (waiting) parts.push(`${waiting.text ? `<div class="msg me">${esc(waiting.text)}</div>` : ''}<div class="msg sub" id="wait">${esc(waiting.say)}</div>`);
  if (!V.llm) parts.push('<div class="msg">LLM이 연결되어 있지 않아 대화는 할 수 없습니다. 안내와 직접 고치기는 됩니다.</div>');
  $('log').innerHTML = parts.join(''); $('log').scrollTop = $('log').scrollHeight; $('clear').hidden = !c.length;
}
async function talkDo(name, body, w) {
  waiting = w; talk(); const d = await post(name, body); waiting = null; render();
  if (d && !d.ok && !V.chat.at(-1)?.bad) { $('log').insertAdjacentHTML('beforeend', `<div class="msg bad" role="alert">${esc(d.why)}</div>`); $('log').scrollTop = $('log').scrollHeight; }
  llmPanel(); return d;
}
$('log').onclick = async e => {
  const b = e.target.closest('button'); if (!b || busy) return;
  if (b.dataset.where) where();
  else if (b.dataset.gather) { if (leave()) { dirty = null; talkDo('gather', {}, {say: '옮긴 결과가 지금과 같은 뜻인지 확인하고 있습니다. 몇 초 걸립니다.'}); } }
  else if (b.dataset.no) { await post('decline', {sha: b.dataset.no}); render(); }
  else if (b.dataset.yes) {
    if (!leave()) return; dirty = null;
    const m = V.chat.find(x => x.edit?.sha === b.dataset.yes && x.edit.state === 'open'), d = await talkDo('accept', {sha: m.edit.sha, after: m.edit.after}, {say: '고치는 중입니다.'});
    if (d?.ok && !V.need.length && V.dirty) check();
  }
};
$('askf').onsubmit = e => {
  e.preventDefault();
  const text = $('ask').value.trim(); if (!text || busy) return;
  if (!leave()) return; dirty = null;
  $('ask').value = ''; $('ask').style.height = ''; talkDo('ask', {text}, {text, say: '보고 있습니다.'});
};
$('ask').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askf').requestSubmit(); } };
$('ask').oninput = () => { $('ask').style.height = 'auto'; $('ask').style.height = $('ask').scrollHeight + 2 + 'px'; };
$('clear').onclick = async () => { if (confirm('대화를 지울까요? 고친 내용은 그대로 있습니다.')) { await post('clear'); render(); } };

window.onbeforeunload = e => { if (dirty) e.preventDefault(); };
(async () => {
  try {
    V = await (await fetch('/api/prepare', {cache: 'no-store'})).json();
    render();
  }
  catch { $('result').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b>서버가 켜져 있는지 확인하세요.</div>'; }
})();
