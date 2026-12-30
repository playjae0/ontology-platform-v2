// 준비 화면 — 상태는 모두 서버(/api/prepare)에 있다. 화면이 기억하는 것은 열어 둔 항목과 저장하지 않은 글뿐이다.
'use strict';
let V = null, open = null, mode = 'form', dirty = null, busy = false, node = '', guideAt = 0, guideWas = '', waiting = null, F = null, vers = null;
const modeOf = k => V.items.find(i => i.key === k)?.tree ? 'tree' : 'form';      // 처음 보이는 꼴: 골격은 나무, 설정은 양식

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
const rowHtml = (r, name) => { const st = stOf(r); return `<button type="button" class="item" data-key="${esc(r.key)}" data-open="${esc(r.key)}" aria-current="${open === r.key}"><b>${name}</b><span class="st ${st[0]}">${st[1]}</span></button>`; };
// 정보층마다 설정과 골격을 묶고, 모든 층이 함께 쓰는 공통 설정은 따로 둔다
function listHtml() {
  const lay = [...new Set(V.items.filter(i => i.key !== 'common' && i.key !== 'skeleton:?').map(i => i.key.split(':')[1]))], at = k => V.items.find(i => i.key === k), g = (h, rows) => `<div class="lg"><h3>${h}</h3>${rows}</div>`;
  return lay.map(l => g(`정보층 ${esc(l)}`, [['config:' + l, '설정'], ['skeleton:' + l, '공정 골격']].filter(([k]) => at(k)).map(([k, n]) => rowHtml(at(k), n)).join(''))).join('') +
    (at('skeleton:?') ? g('층을 정하지 않음', rowHtml(at('skeleton:?'), '공정 골격')) : '') +
    (at('common') || V.made ? g('모든 층', at('common') ? rowHtml(at('common'), '공통 설정') : `<button type="button" class="item" data-open="${MADE}" aria-current="${open === MADE}"><b>공통 설정</b><span class="st">자동</span></button>`) : '');
}
function detailHtml(r) {
  if (!r) return V.made ? `<div class="dhead"><h2>공통 설정</h2><span class="st">층 설정에서 자동으로 만듭니다</span></div>${V.made.text ? `<pre class="made">${esc(V.made.text)}</pre>` : ''}` : '';
  const st = stOf(r), tab = (m, n) => `<button class="mini" data-mode="${m}" aria-pressed="${mode === m}">${n}</button>`;
  if (mode === 'form') { if (F?.key !== r.key || F.base !== r.text) F = makeForm(r, dirty?.key === r.key ? dirty.text : null); } else F = null;
  return `<div class="dhead"><h2>${esc(title(r.key))}</h2><span>${esc(r.sum)}</span><span class="st ${st[0]}">${st[1]}</span></div>
    ${r.key === 'skeleton:?' && V.owners.length > 1 ? `<div class="row" style="margin-bottom:8px">붙일 층: ${V.owners.map(o => `<button class="mini" data-assign="${esc(o)}">${esc(o)}</button>`).join('')}</div>` : ''}
    <div class="row bar"><div class="tabs">${r.tree ? tab('tree', '골격') : tab('form', '양식')}${tab('text', 'JSON')}${tab('ver', '이전 판')}</div>
      ${mode === 'tree' ? `<input type="search" id="find" aria-label="공정 찾기" placeholder="공정 이름이나 다른 표기로 찾기" value="${esc(find)}"><span class="st" id="found"></span><button class="mini" data-fold="1">모두 접기</button><button class="mini" data-fold="0">모두 펴기</button>` : '<i style="flex:1"></i>'}
      <button class="mini" data-file="${esc(r.key)}">파일로 내려받기</button></div>
    ${mode === 'tree' ? `<div class="treewrap"><div class="treebox">${tree(r.tree.kids)}</div>${nodeBox(r)}</div>` : mode === 'form' ? formHtml() : mode === 'ver' ? versHtml() :
      `<textarea class="code" id="code" spellcheck="false" aria-label="${esc(title(r.key))} 내용"></textarea><p class="err" id="live" role="alert"></p>
       <div class="row" style="margin-top:8px"><button class="go" id="save">저장</button>
       ${r.key.startsWith('config:') && r.state !== 'new' ? '' : `<button data-drop="${esc(r.key)}">빼기</button>`}</div>`}`;
}
// 오른쪽만 다시 그린다
function drawDetail() {
  $('detail').innerHTML = V.items.length ? detailHtml(V.items.find(i => i.key === open)) : '<p>아직 넣은 것이 없습니다. 층 설정, 공통 설정, 공정 골격 파일을 넣으세요.</p>';
  document.querySelectorAll('.treebox details').forEach(d => { d.querySelector('summary').addEventListener('click', e => { if (!find.trim() && !e.target.closest('.n')) d.open ? shut.add(d.dataset.path) : shut.delete(d.dataset.path); }); });
  if ($('find')) { $('find').oninput = () => { find = $('find').value; sift(); }; if (find) sift(); }
  const code = $('code'), it = V.items.find(i => i.key === open);
  if (code && it) {
    code.value = dirty?.key === open ? dirty.text : it.text;
    code.oninput = () => { dirty = code.value === it.text ? null : {key: open, text: code.value}; live(code.value); buttons(); mapSoon(); };
    live(code.value);
  }
  if (mode === 'ver' && it && (vers?.key !== open || vers.sha !== V.sha)) loadVers();
  buttons();
}

// ---------------------------------------------------------------- 설정 양식 — JSON의 정해진 칸만 고친다. 나머지 칸은 그대로 둔다
const FORMED = {config: ['layer', 'config_version', 'categories', 'uses', 'relations', 'relation_patterns'], common: ['parent_pairs', 'null_markers']};
const LBL = {config_version: '판', categories: '종류', uses: '빌려 쓰는 종류', relations: '관계 이름', relation_patterns: '관계', parent_pairs: '위아래 관계', null_markers: '빈 값 표시'};
const isObj = x => !!x && typeof x === 'object' && !Array.isArray(x);
const parse = t => { try { return JSON.parse(t); } catch { return null; } };
const kindOf = k => k === 'common' ? 'common' : k.startsWith('config:') ? 'config' : null;
// 양식으로 보일 수 있는 꼴인가. 아니면 JSON으로 고친다
function formable(key, d) {
  if (!isObj(d)) return false;
  const objs = a => a === undefined || (Array.isArray(a) && a.every(isObj)), strs = a => a === undefined || (Array.isArray(a) && a.every(x => typeof x === 'string'));
  return kindOf(key) === 'common' ? objs(d.parent_pairs) && strs(d.null_markers) :
    (d.categories === undefined || (isObj(d.categories) && Object.values(d.categories).every(v => typeof v === 'string'))) && strs(d.uses) && strs(d.relations) && objs(d.relation_patterns);
}
// 저장하지 않은 글(JSON에서 고치다 넘어온 것)이 있으면 그것으로 양식을 채운다. saved는 저장된 글이다
function makeForm(it, text) {
  const d = parse(text ?? it.text), k = kindOf(it.key), saved = parse(it.text);
  if (!k || !formable(it.key, d)) return {key: it.key, base: it.text, off: true};
  return k === 'common' ? {key: it.key, base: it.text, kind: k, d, saved, pairs: (d.parent_pairs || []).map(p => ({...p})), nulls: (d.null_markers || []).join(', ')} :
    {key: it.key, base: it.text, kind: k, d, saved, ver: d.config_version ?? '', cats: Object.entries(d.categories || {}).map(([name, def]) => ({name, def, was: name})),
     uses: [...(d.uses || [])], rels: (d.relation_patterns || []).map(r => ({...r}))};
}
// 양식 → 글. 양식에 없는 칸과 칸의 차례는 그대로다
function build() {
  const d = {...F.d};
  if (F.kind === 'common') {
    if (F.pairs.some(p => !p.lower || !p.upper || !String(p.rel || '').trim())) return {err: '위아래 관계에 빈 칸이 있습니다. 채우거나 그 줄을 빼 주세요.'};
    if (F.pairs.length || 'parent_pairs' in d) d.parent_pairs = F.pairs.map(p => ({...p, rel: p.rel.trim()}));
    const nm = F.nulls.split(',').map(x => x.trim()).filter(Boolean);
    if (nm.length || 'null_markers' in d) d.null_markers = nm;
  } else {
    const names = F.cats.map(c => c.name.trim());
    if (names.some(n => !n)) return {err: '이름이 빈 종류가 있습니다. 이름을 적거나 그 줄을 빼 주세요.'};
    if (new Set(names).size !== names.length) return {err: '같은 이름의 종류가 둘 있습니다.'};
    if (F.rels.some(r => !r.src || !r.dst || !String(r.rel || '').trim())) return {err: '관계에 빈 칸이 있습니다. 채우거나 그 줄을 빼 주세요.'};
    if (F.ver || 'config_version' in d) d.config_version = F.ver;
    d.categories = Object.fromEntries(F.cats.map(c => [c.name.trim(), c.def]));
    d.uses = F.uses.filter(u => !names.includes(u));
    const rels = F.rels.map(r => ({...r, rel: r.rel.trim()})), had = new Set((F.d.relation_patterns || []).map(r => r.rel)), has = new Set(rels.map(r => r.rel));
    d.relation_patterns = rels;                                             // 관계 이름 목록은 뺀 관계만 빼고 새 관계만 더한다(골격과 공통 설정이 쓰는 이름은 남는다)
    d.relations = [...(F.d.relations || []).filter(r => !had.has(r) || has.has(r)), ...[...has].filter(r => !(F.d.relations || []).includes(r))];
  }
  return {text: JSON.stringify(d, null, 2) + '\n'};
}
const allCats = () => { const s = new Set(); V.items.forEach(i => { const d = parse(i.text); if (!isObj(d)) return; if (kindOf(i.key) && isObj(d.categories)) Object.keys(d.categories).forEach(c => s.add(c)); if (isObj(d.skeleton) && d.skeleton.category) s.add(d.skeleton.category); }); return [...s]; };
const opts = (list, cur) => [...new Set(['', ...list, cur || ''])].map(c => `<option value="${esc(c)}" ${c === (cur || '') ? 'selected' : ''}>${c ? esc(c) : '고르세요'}</option>`).join('');
const rowsOf = t => Math.min(8, Math.max(2, Math.ceil(String(t || '').length / 54)));
function formHtml() {
  if (F.off) return '<p>JSON 형식이 깨졌거나 양식으로 보일 수 없는 꼴입니다. JSON에서 고쳐 주세요.</p>';
  const rest = Object.keys(F.d).filter(k => !k.startsWith('_') && !FORMED[F.kind].includes(k));
  const tail = `${rest.length ? `<p class="rest">JSON에서 고치는 칸: ${esc(rest.join(', '))}</p>` : ''}<p class="err" id="ferr" role="alert"></p>
    <div class="row savebar"><button class="go" id="save">저장</button>${F.key.startsWith('config:') && V.items.find(i => i.key === F.key).state !== 'new' ? '' : `<button data-drop="${esc(F.key)}">빼기</button>`}</div>`;
  if (F.kind === 'common') {
    const cs = allCats();
    return `<div class="form"><h3>위아래 관계</h3>
      ${F.pairs.length ? '<div class="frow pr hd"><span>아래 종류</span><span>위 종류</span><span>관계 이름</span><span>관계의 방향</span><span></span></div>' : '<p>아직 없습니다.</p>'}
      ${F.pairs.map((p, i) => `<div class="frow pr"><select data-f="pl:${i}" aria-label="아래 종류">${opts(cs, p.lower)}</select><select data-f="pu:${i}" aria-label="위 종류">${opts(cs, p.upper)}</select>
        <input type="text" data-f="pr:${i}" aria-label="관계 이름" value="${esc(p.rel || '')}"><select data-f="ps:${i}" aria-label="관계의 방향"><option value="lower" ${p.src !== 'upper' ? 'selected' : ''}>아래에서 위로</option><option value="upper" ${p.src === 'upper' ? 'selected' : ''}>위에서 아래로</option></select>
        <button class="mini" data-fdel="pair:${i}">빼기</button><textarea data-f="pt:${i}" aria-label="뜻" rows="${rowsOf(p['정의문'])}" placeholder="이 관계의 뜻">${esc(p['정의문'] || '')}</textarea>${V.llm ? `<button class="mini" data-def="pair:${i}" title="LLM이 뜻의 초안을 씁니다">초안</button>` : ''}</div>`).join('')}
      <button class="mini" data-fadd="pair">위아래 관계 더하기</button>
      <h3>빈 값으로 보는 표시</h3><input type="text" data-f="nm" aria-label="빈 값으로 보는 표시" value="${esc(F.nulls)}" placeholder="쉼표로 나눠 적습니다">${tail}</div>`;
  }
  const mine = F.cats.map(c => c.name.trim()).filter(Boolean), others = [...new Set([...allCats(), ...F.uses])].filter(c => !mine.includes(c)), ends = [...new Set([...mine, ...F.uses, ...(isObj(F.d.skeleton) && F.d.skeleton.category ? [F.d.skeleton.category] : [])])];
  const named = (F.d.relations || []).filter(r => !F.rels.some(x => x.rel === r));
  return `<div class="form"><div class="frow two"><span>정보층</span><b>${esc(F.d.layer ?? '')}</b><span>판</span><input type="text" data-f="ver" aria-label="판" value="${esc(F.ver)}"></div>
    <h3>이 층이 정하는 종류</h3>
    ${F.cats.length ? '<div class="frow ct hd"><span>이름</span><span>정의</span><span></span></div>' : '<p>아직 없습니다.</p>'}
    ${F.cats.map((c, i) => `<div class="frow ct"><input type="text" data-f="cn:${i}" aria-label="종류 이름" value="${esc(c.name)}"><textarea data-f="cd:${i}" aria-label="정의" rows="${rowsOf(c.def)}">${esc(c.def)}</textarea><span class="side2"><button class="mini" data-fdel="cat:${i}">빼기</button>${V.llm ? `<button class="mini" data-def="cat:${i}" title="LLM이 정의의 초안을 씁니다">초안</button>` : ''}</span></div>`).join('')}
    <button class="mini" data-fadd="cat">종류 더하기</button>
    <h3>다른 층에서 빌려 쓰는 종류</h3>
    ${others.length ? `<div class="uses">${others.map(c => `<label><input type="checkbox" data-f="use:${esc(c)}" ${F.uses.includes(c) ? 'checked' : ''}>${esc(c)}</label>`).join('')}</div>` : '<p>다른 층에 종류가 없습니다.</p>'}
    <h3>이 층의 관계</h3>
    ${F.rels.length ? '<div class="frow rl hd"><span>앞</span><span>관계 이름</span><span>뒤</span><span></span><span></span></div>' : '<p>아직 없습니다.</p>'}
    ${F.rels.map((r, i) => `<div class="frow rl"><select data-f="rs:${i}" aria-label="앞 종류">${opts(ends, r.src)}</select><input type="text" data-f="rr:${i}" aria-label="관계 이름" value="${esc(r.rel || '')}"><select data-f="rd:${i}" aria-label="뒤 종류">${opts(ends, r.dst)}</select>
      <label><input type="checkbox" data-f="ry:${i}" ${r.symmetric ? 'checked' : ''}>방향 없음</label><button class="mini" data-fdel="rel:${i}">빼기</button>
      <textarea data-f="rt:${i}" aria-label="뜻" rows="${rowsOf(r['정의문'])}" placeholder="이 관계의 뜻">${esc(r['정의문'] || '')}</textarea>${V.llm ? `<span></span><button class="mini" data-def="rel:${i}" title="LLM이 뜻의 초안을 씁니다">초안</button>` : ''}</div>`).join('')}
    <button class="mini" data-fadd="rel">관계 더하기</button>
    ${named.length ? `<p class="rest">이름만 적어 둔 관계: ${esc(named.join(', '))}</p>` : ''}${tail}</div>`;
}
// 칸 하나를 고침. 종류 이름을 바꾸면 이 층의 관계에 적힌 이름도 따라 바꾼다
function formSet(el) {
  const [f, i] = el.dataset.f.split(/:(.*)/), v = el.type === 'checkbox' ? el.checked : el.value;
  if (f === 'ver') F.ver = v; else if (f === 'nm') F.nulls = v;
  else if (f === 'cn') { const old = F.cats[i].name; F.cats[i].name = v; if (old.trim()) F.rels.forEach(r => { if (r.src === old.trim()) r.src = v.trim(); if (r.dst === old.trim()) r.dst = v.trim(); }); }
  else if (f === 'cd') F.cats[i].def = v;
  else if (f === 'use') F.uses = v ? [...F.uses, i] : F.uses.filter(u => u !== i);
  else if (f[0] === 'r') F.rels[i][{rs: 'src', rr: 'rel', rd: 'dst', ry: 'symmetric', rt: '정의문'}[f]] = v;
  else if (f[0] === 'p') F.pairs[i][{pl: 'lower', pu: 'upper', pr: 'rel', ps: 'src', pt: '정의문'}[f]] = v;
  formDirty();
}
function formDirty() { const b = build(), same = b.text && JSON.stringify(parse(b.text)) === JSON.stringify(F.saved); dirty = same ? null : {key: F.key, text: b.text || ''}; if ($('ferr')) $('ferr').textContent = ''; buttons(); mapSoon(); }
function formList(add, del) {
  if (add === 'cat') F.cats.push({name: '', def: ''}); if (add === 'rel') F.rels.push({src: '', rel: '', dst: '', symmetric: false, '정의문': ''}); if (add === 'pair') F.pairs.push({lower: '', upper: '', rel: '', src: 'lower', '정의문': ''});
  if (del) { const [w, i] = del.split(':'); ({cat: F.cats, rel: F.rels, pair: F.pairs})[w].splice(+i, 1); }
  formDirty(); drawDetail(); drawMap();
  if (add) { const rows = document.querySelectorAll(`.frow.${({cat: 'ct', rel: 'rl', pair: 'pr'})[add]}:not(.hd)`); rows[rows.length - 1]?.querySelector('input,select')?.focus(); }
}

// ---------------------------------------------------------------- 온톨로지 맵 — 지금 적힌 설정(저장하지 않은 양식 포함)으로 그린다. 적용된 것에 없으면 「새」
// 글들 `{열쇠: 내용}` → 종류와 관계. from은 그것이 적힌 항목이다
function mapOf(ds) {
  const kinds = [], lines = [], kind = (name, layer, from) => { if (name && !kinds.some(k => k.name === name)) kinds.push({name, layer, from}); }, line = (src, rel, dst, from) => { if (src && rel && dst && !lines.some(x => x.src === src && x.rel === rel && x.dst === dst)) lines.push({src, rel, dst, from}); };
  const pairs = (ps, from) => (Array.isArray(ps) ? ps : []).forEach(p => isObj(p) && (p.src === 'upper' ? line(p.upper, p.rel, p.lower, from) : line(p.lower, p.rel, p.upper, from)));
  const cfg = Object.entries(ds).filter(([k, d]) => k.startsWith('config:') && isObj(d));
  cfg.forEach(([k, d]) => Object.keys(isObj(d.categories) ? d.categories : {}).forEach(c => kind(c, k.slice(7), k)));
  cfg.forEach(([k, d]) => { const s = isObj(d.skeleton) ? d.skeleton : null; if (!s?.category) return; kind(s.category, k.slice(7), k); Object.values(isObj(s.relations) ? s.relations : {}).forEach(r => line(s.category, r, s.category, k)); });
  cfg.forEach(([k, d]) => { (Array.isArray(d.relation_patterns) ? d.relation_patterns : []).forEach(r => isObj(r) && line(r.src, r.rel, r.dst, k)); if (isObj(d.common)) pairs(d.common.parent_pairs, k); });
  if (isObj(ds.common)) pairs(ds.common.parent_pairs, 'common');
  return {kinds, lines, layers: cfg.map(([k]) => k.slice(7))};
}
// 양식에서 고치는 중인 것. 빈 칸이 있어도 그릴 수 있는 만큼 그린다
const formNow = () => !F || F.off ? null : F.kind === 'common' ? {...F.d, parent_pairs: F.pairs} : {...F.d, categories: Object.fromEntries(F.cats.filter(c => c.name.trim()).map(c => [c.name.trim(), c.def])), relation_patterns: F.rels};
function drawMap() {
  if (!V || !$('pmap')) return;
  const now = {}, was = {};
  V.items.forEach(i => { now[i.key] = dirty?.key === i.key && mode === 'text' ? parse(dirty.text) ?? parse(i.text) : parse(i.text); const w = i.state === 'applied' ? i.text : i.was; if (w != null) was[i.key] = parse(w); });
  if (F && !F.off && now[F.key]) now[F.key] = formNow();
  const m = mapOf(now), old = V.applied ? mapOf(was) : null, has = (a, f) => !old || a.some(f);
  m.kinds.forEach(k => { k.n = has(old?.kinds, o => o.name === k.name) ? 1 : 0; });
  m.lines.forEach(x => { x.n = has(old?.lines, o => o.src === x.src && o.rel === x.rel && o.dst === x.dst) ? 1 : 0; });
  const fresh = m.kinds.filter(k => !k.n).length + m.lines.filter(x => !x.n).length;
  $('mapb').hidden = !m.kinds.length; if (!m.kinds.length) $('mapsec').hidden = true;
  if ($('mapsec').hidden) return;
  $('mapkey').textContent = fresh ? `빈 원과 점선 ${fresh}개는 아직 적용하지 않은 것입니다.` : '';
  OMap.draw($('pmap'), {...m, plan: true}, (what, v) => {                    // 누르면 그것이 적힌 설정으로 간다
    const from = what === 'k' ? m.kinds.find(k => k.name === v)?.from : m.lines.find(x => [x.src, x.rel, x.dst].join('|') === v)?.from;
    if (!from || from === open || !V.items.some(i => i.key === from) || !leave()) return;
    dirty = null; node = ''; open = from; mode = 'form'; render();
  });
}
let mapT = 0;
const mapSoon = () => { clearTimeout(mapT); mapT = setTimeout(drawMap, 250); };

// ---------------------------------------------------------------- 설명 초안 — LLM이 쓰고, 사람이 보고 넣는다
async function defAsk(spec) {
  const [w, i] = spec.split(':'), row = ({cat: F.cats, rel: F.rels, pair: F.pairs})[w][+i], now = {};
  V.items.forEach(x => { now[x.key] = x.key === F.key ? formNow() : parse(x.text); });
  const defs = Object.entries(now).filter(([k, d]) => k.startsWith('config:') && isObj(d)).flatMap(([k, d]) => Object.entries(isObj(d.categories) ? d.categories : {}).map(([n, t]) => ({'이름': n, '정보층': k.slice(7), '정의': typeof t === 'string' ? t : ''})));
  const rels = Object.entries(now).flatMap(([k, d]) => !isObj(d) ? [] : k === 'common' ? (d.parent_pairs || []).map(p => ({'앞': p.src === 'upper' ? p.upper : p.lower, '관계': p.rel, '뒤': p.src === 'upper' ? p.lower : p.upper, '뜻': p['정의문'] || ''})) : (d.relation_patterns || []).map(r => ({'앞': r.src, '관계': r.rel, '뒤': r.dst, '뜻': r['정의문'] || ''})));
  const t = w === 'cat' ? {'무엇': '종류', '이름': row.name.trim(), '정보층': F.d.layer || ''} : w === 'rel' ? {'무엇': '관계', '앞': row.src, '관계': (row.rel || '').trim(), '뒤': row.dst, '방향 없음': !!row.symmetric} :
    {'무엇': '관계', '앞': row.src === 'upper' ? row.upper : row.lower, '관계': (row.rel || '').trim(), '뒤': row.src === 'upper' ? row.lower : row.upper};
  if (w === 'cat' ? !t['이름'] : !(t['앞'] && t['관계'] && t['뒤'])) { $('ferr').textContent = w === 'cat' ? '종류의 이름을 먼저 적어 주세요.' : '관계의 앞, 이름, 뒤를 먼저 채워 주세요.'; return; }
  const d = await post('define', {target: t, kinds: defs.filter(x => x['이름'] !== t['이름']), relations: rels.filter(x => !(x['앞'] === t['앞'] && x['관계'] === t['관계'] && x['뒤'] === t['뒤']))}, '초안을 쓰는 중입니다.');
  llmPanel();
  if (!d?.ok) { $('ferr').textContent = d?.why || ''; return; }
  const name = w === 'cat' ? t['이름'] : `${t['앞']} ${t['관계']} ${t['뒤']}`;
  if (!await dlg(`${name}: LLM이 쓴 초안`, `<p style="white-space:pre-wrap">${esc(d.out.text)}</p>`, '이 글 넣기')) return;
  if (w === 'cat') row.def = d.out.text; else row['정의문'] = d.out.text;
  formDirty(); drawDetail();
}

// ---------------------------------------------------------------- 저장하기 전에 바뀌는 곳을 보이고, 이전 판으로 되돌린다
function changes(a, b, path = []) {
  if (Array.isArray(a) && Array.isArray(b)) { const A = a.map(x => JSON.stringify(x)), B = b.map(x => JSON.stringify(x)); return [...a.filter((_, i) => !B.includes(A[i])).map(x => ({path, was: x})), ...b.filter((_, i) => !A.includes(B[i])).map(x => ({path, now: x}))]; }
  if (isObj(a) && isObj(b)) return [...new Set([...Object.keys(a), ...Object.keys(b)])].flatMap(k => changes(a[k], b[k], [...path, k]));
  return JSON.stringify(a) === JSON.stringify(b) ? [] : [{path, was: a, now: b}];
}
const shown = x => typeof x === 'string' ? x : isObj(x) && x.rel && x.src && x.dst ? `${x.src} ${x.rel} ${x.dst}${x.symmetric ? ' (방향 없음)' : ''}${x['정의문'] ? ': ' + x['정의문'] : ''}` :
  isObj(x) && x.rel && x.lower ? `${x.lower} ${x.rel} ${x.upper} (${x.src === 'upper' ? '위에서 아래로' : '아래에서 위로'})${x['정의문'] ? ': ' + x['정의문'] : ''}` : JSON.stringify(x, null, 1);
const chHtml = ch => `<div class="chg">${ch.map(c => `<div><b>${esc(c.path.map(p => LBL[p] || p).join(' › '))}</b>${c.was !== undefined ? `<div class="m">${c.now !== undefined ? '전' : '뺌'} ${esc(shown(c.was))}</div>` : ''}${c.now !== undefined ? `<div class="p">${c.was !== undefined ? '후' : '더함'} ${esc(shown(c.now))}</div>` : ''}</div>`).join('')}</div>`;
function dlg(head, body, yes) {
  const d = $('dlg');
  d.innerHTML = `<h2>${esc(head)}</h2><div class="dbody">${body}</div><div class="row">${yes ? `<button class="go" value="yes">${esc(yes)}</button>` : ''}<button value="no">${yes ? '그만두기' : '닫기'}</button></div>`;
  d.returnValue = ''; d.showModal();
  return new Promise(ok => { d.querySelectorAll('button').forEach(b => { b.onclick = () => d.close(b.value); }); d.onclose = () => ok(d.returnValue === 'yes'); });
}
// 바뀌는 곳을 보이고, 사람이 누르면 저장한다
async function saveAsk(key, text, what, head, lines) {
  const it = V.items.find(i => i.key === key), a = parse(it.text), b = parse(text);
  if (text === it.text) { await dlg('바뀐 것이 없습니다', '', null); return false; }
  const ch = a && b && !it.tree ? changes(a, b) : null;
  const body = lines ? diffs({[key]: lines}) : ch ? (ch.length ? chHtml(ch) : '<p>뜻은 그대로이고 적힌 모양만 바뀝니다.</p>') : b ? '' : '<p>JSON 형식이 깨져 있습니다. 저장은 되지만 검사에서 걸립니다.</p>';
  if (!await dlg(head || `${title(key)}: 이렇게 바뀝니다`, body, head ? '이 판으로 되돌리기' : '저장')) return false;
  const d = await post('save', {key, text, what, base: it.text}, '저장하는 중');
  if (d?.ok) { dirty = null; F = null; vers = null; render(); if (!V.need.length && V.dirty) check(); return true; }
  fail(d); return false;
}
const when = at => { const d = new Date(at * 1000), p = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };
const versHtml = () => !vers || vers.key !== open ? '<p>불러오는 중입니다.</p>' : !vers.list.length ? '<p>아직 남은 판이 없습니다. 고치면 그때부터 남습니다.</p>' :
  `<table class="vers"><thead><tr><th>때</th><th>한 일</th><th></th><th></th></tr></thead><tbody>${vers.list.map(v => `<tr><td>${when(v.at)}</td><td>${esc(v.what)}</td><td>${[v.now ? '지금' : '', v.applied ? '적용됨' : ''].filter(Boolean).join(', ')}</td>
    <td>${v.now ? '' : `<button class="mini" data-ver="${v.id}">보기, 되돌리기</button>`}</td></tr>`).join('')}</tbody></table>`;
async function loadVers() {
  const key = open, list = await (await fetch('/api/prepare/versions?key=' + encodeURIComponent(key), {cache: 'no-store'})).json();
  vers = {key, list, sha: V.sha}; if (open === key && mode === 'ver') drawDetail();
}
async function seeVer(id) {
  const key = open, v = await (await fetch(`/api/prepare/version?key=${encodeURIComponent(key)}&id=${id}`, {cache: 'no-store'})).json();
  if (!v.text && v.text !== '') return;
  await saveAsk(key, v.text, `이전 판으로 되돌림 (${when(v.at)})`, `${when(v.at)}의 판으로 되돌리면`, V.items.find(i => i.key === key).tree || !parse(v.text) ? v.diff : null);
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
    <div class="row"><a class="go" href="/ingest">문서 인입으로</a>${V.dirty ? '<span class="st">고치던 내용은 아직 적용되지 않았습니다.</span>' : ''}</div>`;
  if (!V.items.some(i => i.key === open) && !(open === MADE && V.made)) {       // 늘 하나는 열려 있다: 고칠 곳이 있는 것, 없으면 골격
    const s = V.items.find(i => problemsOf(i.key).length) || V.items.find(i => i.tree) || V.items[0];
    open = s?.key || null; mode = s ? modeOf(s.key) : 'form';
  }
  $('items').innerHTML = listHtml();
  document.querySelector('.split').classList.toggle('empty', !V.items.length);
  drawDetail();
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
  drawMap(); talk(); buttons();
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
  open = key; mode = line ? 'text' : modeOf(key); render();
  if (!line) { $('detail').scrollIntoView({block: 'nearest'}); return; }
  const t = $('code'), ls = t.value.split('\n'), at = ls.slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
  t.focus(); t.setSelectionRange(at, at + (ls[line - 1] || '').length);
  t.scrollTop = Math.max(0, (line - 6) * 19.5); t.scrollIntoView({block: 'center'});
}
const leave = () => !dirty || confirm('저장하지 않은 내용이 있습니다. 버릴까요?');
async function check() { const d = await post('check', {}, '검사하는 중입니다. 몇 초 걸립니다.'); render(); fail(d); }
document.querySelector('main').onclick = async e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.open) { if (open === b.dataset.open || !leave()) return; dirty = null; node = ''; open = b.dataset.open; mode = open === MADE ? 'form' : modeOf(open); render(); }
  else if (b.dataset.node) { e.preventDefault(); node = node === b.dataset.node ? '' : b.dataset.node; const y = document.querySelector('.treebox').scrollTop; render(); document.querySelector('.treebox').scrollTop = y; }
  else if (b.dataset.tree) treeDo(b.dataset.tree);
  else if (b.dataset.fold) { document.querySelectorAll('.treebox details').forEach(d => { d.open = b.dataset.fold === '0'; d.open ? shut.delete(d.dataset.path) : shut.add(d.dataset.path); }); }
  else if (b.dataset.file) save(fileOf(b.dataset.file), dirty?.key === b.dataset.file ? dirty.text : V.items.find(i => i.key === b.dataset.file).text);
  else if (b.dataset.help) { if (!leave()) return; dirty = null; const text = `이 문제를 어떻게 고치면 되는지 알려 주고, 고칠 수 있으면 고칠 안을 보여 줘. ${b.dataset.help}`; $('log').scrollIntoView({block: 'nearest'}); talkDo('ask', {text}, {text, say: '걸린 곳을 보고 있습니다.'}); }
  else if (b.dataset.mode) {
    const to = b.dataset.mode, pair = m => m === 'form' || m === 'text';
    if (to === mode) return;
    if (pair(mode) && pair(to) && dirty?.key === open) {                    // 양식과 JSON은 같은 글이다. 저장하지 않은 것도 그대로 넘어간다
      if (mode === 'form' && !F.off) { const t = build(); if (t.err) { $('ferr').textContent = t.err; return; } dirty = {key: open, text: t.text}; }
      mode = to; F = null; drawDetail(); return;
    }
    if (!leave()) return; dirty = null; mode = to; render();
  }
  else if (b.dataset.def) defAsk(b.dataset.def);
  else if (b.dataset.go) { if (dirty && dirty.key !== b.dataset.go && !leave()) return; if (dirty?.key !== b.dataset.go) dirty = null; goLine(b.dataset.go, +b.dataset.line); }
  else if (b.dataset.assign) { const d = await post('assign', {layer: b.dataset.assign}); render(); fail(d); }
  else if (b.dataset.drop) { if (!confirm(`${title(b.dataset.drop)}을(를) 뺄까요?`)) return; dirty = null; const d = await post('drop', {key: b.dataset.drop}); open = null; render(); fail(d); }
  else if (b.dataset.fadd || b.dataset.fdel) formList(b.dataset.fadd, b.dataset.fdel);
  else if (b.dataset.ver) seeVer(b.dataset.ver);
  else if (b.id === 'save') {
    if (mode !== 'form') return saveAsk(open, $('code').value, 'JSON에서 고침');
    const t = build();
    if (t.err) { $('ferr').textContent = t.err; return; }
    saveAsk(open, t.text, '양식에서 고침');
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

$('detail').addEventListener('input', e => { if (e.target.dataset.f) formSet(e.target); });
$('detail').addEventListener('change', e => { if (e.target.dataset.f && /^(cn|use|rs|rd|pl|pu)/.test(e.target.dataset.f)) { formSet(e.target); setTimeout(() => { const a = document.activeElement?.dataset?.f; drawDetail(); if (a) document.querySelector(`[data-f="${CSS.escape(a)}"]`)?.focus(); }, 0); } });
// 맵은 띄워 놓고 보는 창이다. 고치는 동안 열어 둘 수 있고, 제목 줄을 끌어 옮긴다
const mapShow = s => { $('mapsec').hidden = !s; $('mapb').setAttribute('aria-expanded', String(s)); try { localStorage.setItem('pmap', s ? 'open' : ''); } catch { /* 기억하지 못해도 열린다 */ } if (s) drawMap(); };
$('mapb').onclick = () => mapShow($('mapsec').hidden);
$('mapx').onclick = () => mapShow(false);
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('mapsec').hidden && !$('dlg').open) mapShow(false); });
$('mapsec').querySelector('.row').onpointerdown = e => {
  if (e.target.closest('button')) return;
  const s = $('mapsec'), b = s.getBoundingClientRect(), dx = e.clientX - b.left, dy = e.clientY - b.top, move = m => { s.style.left = Math.max(0, Math.min(innerWidth - 80, m.clientX - dx)) + 'px'; s.style.top = Math.max(0, Math.min(innerHeight - 60, m.clientY - dy)) + 'px'; s.style.right = 'auto'; };
  const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); };
  addEventListener('pointermove', move); addEventListener('pointerup', up);
};
window.onbeforeunload = e => { if (dirty) e.preventDefault(); };
(async () => {
  try {
    V = await (await fetch('/api/prepare', {cache: 'no-store'})).json();
    try { $('mapsec').hidden = localStorage.getItem('pmap') !== 'open'; $('mapb').setAttribute('aria-expanded', String(!$('mapsec').hidden)); } catch { /* 닫아 둔다 */ }
    render();
  }
  catch { $('result').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b>서버가 켜져 있는지 확인하세요.</div>'; }
})();
