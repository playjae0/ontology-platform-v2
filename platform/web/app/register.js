// 양식 등록 1, 2단계 — 문서를 고정해 두고 그 위에서 묻고 고친다. 상태는 서버(/api/register)에 있다.
// 고른 것은 화면과 온톨로지 그림에 먼저 그리고(L), 검사는 뒤에서 모아 보낸다(Q). 답이 오면 서버의 것으로 바꾼다.
'use strict';
let V = null, G = null, L = null, Q = [], sending = false, busy = '', note = '', form = null, waiting = null;
let menu = null, hot = null, node = null, R3 = null, at = -1;
const st = () => L || V?.state, C = c => st()?.cols.find(x => x.col === c), nm = c => c === '공정' ? '공정' : C(c)?.head.replace(/\s+/g, ' ') || `${c}열`;
const span = a => a[0] === a[1] ? `${a[0]}행` : `${a[0]}~${a[1]}행`, clone = x => JSON.parse(JSON.stringify(x));
const BLANK = {'윗행과 같음': '윗행과 같음', '상위까지만 앎': '상위 공정까지만 앎', '값 없음': '값이 없는 것이 정상', '있어야 하는데 없음': '있어야 하는데 빠짐'};
const keep = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem('reg:' + k)); localStorage.setItem('reg:' + k, JSON.stringify(v)); } catch { return null; } };
const model = () => (V.models.includes(keep('model')) ? keep('model') : V.models[0]) || '';

// ---------------------------------------------------------------- 스키마 이름으로 적기
const role1 = m => m.as === 'coord' ? m.name : m.as === 'kind' || m.as === 'point' ? `${AS2[m.as]} · ${m.name}` : AS2[m.as];
const isVar = () => !!(st() ? V.setup?.base : form?.base), CAME = new URLSearchParams(location.search),      // CAME: 문서 인입에서 어느 열을 고치러 왔나(col, from)
  goIn = cls => { const from = CAME.get('from'), to = from || (V.back ? V.name : ''); return CAME.get('back') ? `<a class="${cls}" href="/schema">스키마로 돌아가기</a>` : `<a class="${cls}" href="/ingest${to ? '#' + encodeURIComponent(to) : ''}">${from ? '보던 문서로 돌아가기' : V.back ? '인입으로 돌아가 이 문서 넣기' : '문서 인입으로'}</a>`; };
const roles = c => V.state?.roles ? c.ms.map(m => Var.label(Var.of(m.field) || {label: m.field})).join(', ') || (st().new.some(n => n.col === c.col) ? '새 열, 읽지 않음' : '읽지 않음') : c.state === 'unsure' ? '미정' : c.ms.length ? c.ms.map(role1).join(', ') : 'skip';
const tone = c => c.state === 'unsure' && !V.state?.roles ? 'cu' : c.ms.length ? ROLE[AS2[c.ms[0].as]].cls : 'c0';
const full = (c, S = st()) => roles(c) + (S.roles ? [] : c.ms).filter(m => m.to).map(m => ` → ${m.to} ${S.cols.find(x => x.col === m.to)?.head || ''}${m.by_model ? ' (모델마다)' : ''}`).join('') + (c.multi ? ', 한 칸에 여러 값' : '') + (c.blank && c.empty ? `, 빈칸은 ${BLANK[c.blank.m]}` : '');

// ---------------------------------------------------------------- 서버
async function send(act, body) {
  try { return await (await fetch((['sample', 'drop_sample'].includes(act) ? '/api/prepare/' : '/api/register/') + act, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: V.name, ...body})})).json(); }
  catch { return {ok: false, why: '서버와 연결이 끊겼습니다. 저장된 내용은 남아 있습니다.'}; }
}
const got = d => { if (d.ok && d.view && 'rev' in d.view) V = d.view; if (!d.ok) note = d.why; return d; };
async function act(name, body, say) {                               // 오래 걸리는 일 — 고치던 것을 다 보낸 뒤에 한다
  if (busy) return null;
  busy = say || '처리하는 중입니다.'; note = ''; menu = null; render();
  while (sending || Q.length) { await flush(); await new Promise(r => setTimeout(r, 60)); }
  const d = got(await send(name, body)); busy = ''; L = null;
  if (!d.ok && name === 'ask') await refresh();
  render(); llmPanel(); return d;
}
const refresh = async () => { try { const d = await (await fetch(`/api/register?name=${encodeURIComponent(V.name)}`, {cache: 'no-store'})).json(); if (d.rev) V = d; } catch { /* 연결 안내는 이미 보였다 */ } };

function edit(ops, what) {
  if (busy) return;
  ops = [].concat(ops); Q.push({ops, what}); note = '';
  if (V.state) { L = clone(st()); ops.forEach(o => guessOp(L, o)); }
  else V.rows = {header: ops[0].header, data: ops[0].data};
  render(); flush();
}
async function flush() {
  if (sending || !Q.length) return;
  sending = true; tools();
  let lot = Q.splice(0), d = got(await send('edit', {ops: lot.flatMap(x => x.ops), what: lot.length > 1 ? `${lot[0].what} 외 ${lot.length - 1}건` : lot[0].what}));
  if (!d.ok && lot.length > 1) { const bad = []; for (const x of lot) { d = got(await send('edit', x)); if (!d.ok) bad.push(`${x.what}: ${d.why}`); } note = bad.join(' / '); }
  sending = false;
  if (!d.ok) await refresh();
  L = null; if (Q.length && V.state) { L = clone(V.state); Q.forEach(x => x.ops.forEach(o => guessOp(L, o))); }
  render(); if (Q.length) flush(); else llmPanel();
}

// 고른 것을 서버의 답보다 먼저 그리기 위한 어림. 맞는지는 서버가 다시 정한다.
const catOf = (S, id) => id === '공정' ? (S.cols.some(c => c.ms.some(m => m.name === 'process_ref' || m.name === 'process_group')) ? S.choose.process : null) : S.cols.find(c => c.col === id)?.ms.find(m => m.as === 'kind' || m.as === 'point')?.name;
function links(S, c) {
  const me = catOf(S, c), out = []; if (!me) return out;
  for (const k of ['공정', ...S.cols.map(x => x.col)]) { const o = k !== c && catOf(S, k); if (o) for (const p of S.choose.rels) { if (p.src === me && p.dst === o) out.push([c, p.rel, k]); if (p.src === o && p.dst === me) out.push([k, p.rel, c]); } }
  return out.filter(t => !S.edges.some(e => e.a === t[0] && e.rel === t[1] && e.b === t[2]));
}
function guessOp(S, o) {
  const c = S.cols.find(x => x.col === o.col), done = (...k) => { S.todo = S.todo.filter(t => !(k.includes(t.kind) && (t.col === o.col || !o.col))); };
  if (o.do === 'role') return Var.guess(S, o);
  if (o.do === 'col') {
    if (o.as === 'coord') S.cols.forEach(x => { if (x !== c && x.ms.some(m => m.name === o.name && m.as === 'coord')) Object.assign(x, {ms: [], state: 'unsure'}); });
    c.ms = o.as === 'skip' ? [] : [{as: o.as, name: o.name || '', to: o.to || '', by_model: !!o.by_model, field: o.as === 'coord' ? o.name : c.ms[0]?.as !== 'coord' && c.ms[0]?.field || c.head.replace(/[^\wㄱ-힣]+/g, '_')}];
    c.state = o.as === 'skip' ? 'skip' : 'read'; c.lock = true; if (o.as === 'skip') c.blank = null; if (['value', 'text'].includes(o.as)) S.todo = S.todo.filter(t => t.kind !== 'lost' || (t.cols = t.cols.filter(x => x !== o.col)).length);
    S.edges = S.edges.filter(e => ![e.a, e.b].includes(o.col) || S.choose.rels.some(p => p.rel === e.rel && p.src === catOf(S, e.a) && p.dst === catOf(S, e.b)));
    if (o.as === 'kind' && !S.edges.some(e => [e.a, e.b].includes(o.col))) { const n = links(S, o.col).filter(t => t.includes('공정')); if (n.length === 1) S.edges.push({a: n[0][0], rel: n[0][1], b: n[0][2]}); }
    if (o.name === 'process_ref' || o.name === 'process_group') for (const k of S.cols) { const n = catOf(S, k.col) && !S.edges.some(e => [e.a, e.b].includes(k.col)) ? links(S, k.col) : []; if (n.length === 1) { S.edges.push({a: n[0][0], rel: n[0][1], b: n[0][2]}); S.todo = S.todo.filter(t => !(t.kind === 'loose' && t.col === k.col)); } }
    S.blocks = S.blocks.filter(b => b.col !== o.col); done('unsure', 'drop', 'loose', 'carry', 'clash');
    const e = S.todo.find(t => t.kind === 'empty'); if (e) { e.cols = e.cols.filter(x => x !== o.col); if (!e.cols.length) S.todo.splice(S.todo.indexOf(e), 1); else e.col = e.cols[0]; }
  } else if (o.do === 'blank') { c.blank = {m: o.meaning, ok: true, lock: true}; done('carry'); }
  else if (o.do === 'multi') c.multi = o.on;
  else if (o.do === 'ok') c.lock = true;
  else if (o.do === 'keep') done('clash');
  else if (o.do === 'leave') S.todo = S.todo.filter(t => t.kind !== 'rows');
  else if (o.do === 'shape') S.todo = S.todo.filter(t => t.id !== o.id || o.ok !== true);
  else if (o.do === 'edge_add') { S.edges.push({a: o.col, rel: o.rel, b: o.other, lock: true}); S.todo = S.todo.filter(t => !(t.kind === 'loose' && [o.col, o.other].includes(t.col) || t.kind === 'adrift' && [o.col, o.other].includes('공정') && t.mem.some(c => [o.col, o.other].includes(c)))); }
  else if (o.do === 'edge_del') S.edges = S.edges.filter(e => !(e.a === o.col && e.rel === o.rel && e.b === o.other));
  else if (o.do === 'rows') Object.assign(S.rows, {header: o.header, ...o.data, lock: true});
  else if (o.do === 'opt') S.blocks = S.blocks.filter(b => b.key !== o.key);
}

// ---------------------------------------------------------------- 위: 정하기
const FIELD = {sheet: '시트', layer: '정보층', kind: '문서 종류'};
let wide = false;                                                      // 판정한 뒤에는 고른 것을 한 줄로 접는다. 「바꾸기」로 편다
const same = () => { const s = V.setup, f = form || V.form || s; return !!s && ['sheet', 'layer', 'kind', 'base'].every(k => (s[k] || '') === (f[k] || '').trim()); };
function steps() {                                                      // 새 양식이 지나는 길. 변형의 것은 variant.js에 있다
  const S = V.state, i = V.done?.now ? 3 : !S ? 0 : S.todo.length || S.blocks.length ? 1 : 2;
  return `<ol class="steps">${['시트와 정보층 고르기', '열 역할 정하기', '결과 보고 확정', '인입에서 넣기'].map((t, k) => `<li ${k === i ? 'aria-current="step"' : k < i ? 'class="past"' : ''}>${k < i ? '✓ ' : ''}${t}</li>`).join('')}</ol>`;
}
function setup() {
  const B = $('setup');
  if (!V.applied) { B.innerHTML = '<div class="problem"><b>준비가 끝나지 않았습니다.</b>층 설정과 공정 골격을 먼저 적용해야 합니다.</div><p><a class="go" href="/prepare">준비 화면으로</a></p>'; return; }
  const f = form ??= {sheet: '', layer: '', kind: '', base: '', ...(V.form || V.setup)}, g = f.base ? null : V.guess, again = V.state && same(), fold = again && !wide, bases = V.forms.filter(x => !x.of), kindOf = dt => bases.find(x => x.dt === dt)?.kind || dt;
  const cls = k => g?.[k]?.put && g[k].value === f[k] ? 'got' : note && !f[k] ? 'need' : '', off = busy ? 'disabled' : '', opt = (v, t, on, d) => `<option value="${esc(v)}" ${on ? 'selected' : ''} ${d ? 'disabled' : ''}>${esc(t)}</option>`;
  const run = `<span class="run1"><label>LLM 모델<select name="model" ${off} title="추천, 판정, 코파일럿에 모두 씁니다">${V.models.map(m => opt(m, m, m === model())).join('') || '<option>연결 안 됨</option>'}</select></label>
    <button class="${fold ? 'mini' : 'go'}" id="judge" ${busy || !V.llm ? 'disabled' : ''} title="표본의 내용을 사내 LLM으로 보냅니다">${f.base ? again ? '다시 맞추기' : '역할 맞추기' : again ? '열 역할 다시 판정' : '열 역할 판정 시작'}</button></span>`;
  const chosen = [['시트', f.sheet], ...(f.base ? [['변형', `${kindOf(f.base)}의 변형`]] : [['정보층', f.layer], ['문서 종류', f.kind]])];
  B.innerHTML = `<form id="sform"><div class="crumb"><span><a href="/ingest">문서 인입</a> › 양식 등록</span>${V.name && !V.done?.now ? `<a href="/ingest${V.back ? '#' + encodeURIComponent(V.name) : ''}">인입으로 돌아가기</a>` : ''}</div>
    ${V.samples.length ? `<select name="sample" class="docname" aria-label="등록하는 문서" title="등록하는 문서. 누르면 다른 문서로 바꿉니다" ${off}>${V.samples.map(n => opt(n, n, n === V.name)).join('')}${V.name ? '<option value="-">이 문서를 등록에서 빼기…</option>' : ''}</select>` : ''}
    ${f.base ? Var.steps() : steps()}
    ${!V.sheets ? '' : fold ? `<div class="line fold"><dl class="chosen">${chosen.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl><button type="button" class="lnk" data-wide="1">바꾸기</button>${run}</div>`
    : `<div class="line">${bases.length ? `<label>등록 방법<select name="base" ${off || (V.done ? 'disabled title="바꾸려면 확정을 먼저 취소하세요"' : '')}>${opt('', '새 양식으로', !f.base)}${bases.map(x => opt(x.dt, `${x.kind}의 변형으로`, x.dt === f.base)).join('')}</select></label>` : ''}
      <label class="${cls('sheet')}">시트<select name="sheet" ${off}>${opt('', '고르세요', !f.sheet)}${V.sheets.map(x => opt(x.name, x.name + (x.hidden ? ' (숨긴 시트)' : ''), x.name === f.sheet, x.hidden)).join('')}</select></label>
      ${f.base ? '' : `<label class="${cls('layer')}">정보층<select name="layer" ${off}>${opt('', '고르세요', !f.layer)}${V.layers.map(x => opt(x.name, `${x.name} (${x.cats.join(', ')})`, x.name === f.layer)).join('')}</select></label>
      <label class="${cls('kind')}">문서 종류<input type="text" name="kind" value="${esc(f.kind)}" placeholder="예: 관리계획서" maxlength="60" ${off}></label>
      <button type="button" id="guess" ${busy || !V.llm ? 'disabled' : ''} title="비어 있는 칸을 LLM이 채워 봅니다">빈칸 추천</button>`}
      ${again ? '<button type="button" class="lnk" data-wide="">접기</button>' : ''}${run}</div>`}</form>
    ${g && !V.state ? `<div class="says" role="status">${['sheet', 'layer', 'kind'].map(k => `<div><b>${FIELD[k]}</b>${g[k].put ? `「${esc(g[k].value)}」을(를) 넣었습니다.` : g[k].value === f[k] ? '고르신 것과 추천이 같습니다.' : g[k].value ? `추천은 「${esc(g[k].value)}」이고, 먼저 고른 것은 그대로 두었습니다.` : '고르지 못했습니다. 직접 정해 주세요.'} <span class="sub">${esc(g[k].why)}</span></div>`).join('')}<div class="sub">아직 판정한 것은 아닙니다. 칸을 확인하고 「열 역할 판정 시작」을 누르면 header와 열의 역할이 표시됩니다.</div></div>` : ''}`;
}

// ---------------------------------------------------------------- 정할 것: 문서의 자리(열, 행)마다
const nums = t => [...String(t).matchAll(/(\d+)(?:\s*[~-]\s*(\d+))?/g)].flatMap(m => Array.from({length: Math.min(300, (m[2] || m[1]) - m[1] + 1)}, (_, i) => +m[1] + i));
function asks() {
  const S = st(); if (!S) return [];
  return [...S.todo.filter(t => t.rows && t.kind !== 'carry').map(t => ({...t, r: t.rows[0]})), ...[...S.blocks.map(b => ({...b, kind: 'block'})), ...S.todo.filter(t => t.col || t.kind === 'role')].sort((a, b) => Sheet.idx(a.col || 'A') - Sheet.idx(b.col || 'A'))];
}
const B = (d, t, go) => `<button class="mini${go ? ' go' : ''}" ${d}>${t}</button>`;
function askHtml(t) {
  const n = esc(nm(t.col)), q = (b, x, acts, c = '') => `<div class="q ${c}"><b>${b}</b>${x}<div class="row">${acts}</div></div>`, ex = t.ex?.map(([, x]) => esc(x)).join('<br>');
  switch (t.kind) {
    case 'block': return q(esc(t.title), `${esc(t.why)}${t.hit.length ? `<details class="more"><summary>걸린 곳</summary>${t.hit.map(esc).join('<br>')}</details>` : ''}`, t.opts.map(o => B(`data-key="${esc(t.key)}" data-i="${o.i}"`, esc(o.label))).join(''));
    case 'unsure': return q('LLM이 정하지 못했습니다. 아래에서 역할을 골라 주세요.', esc(t.text), '');
    case 'empty': return q(`이 표본에 값이 하나도 없는 열이 ${t.cols.length}개 있습니다.`, `${t.cols.map(c => `${c} ${esc(nm(c))}`).join(', ')}<br>쓸 열이면 역할을 정하고, 아니면 읽지 않아도 됩니다.`, B(`data-skips="${t.cols.join()}"`, '모두 skip으로') + B(`data-skip="${t.col}"`, '이 열만 skip으로'));
    case 'lost': return q(`남은 ${t.cols.length}개 열이 어디에 붙을지 정해지지 않았습니다.`, `${t.cols.map(c => `${c} ${esc(nm(c))}`).join(', ')}<br>값과 글은 entity 열에만 붙습니다.${t.opts.length ? ' 어느 열에 붙일까요?' : ' entity 열을 먼저 정해 주세요.'}`, t.opts.map(o => B(`data-tie="${o}" data-cols="${t.cols.join()}"`, `${t.cols.length}개 모두 ${o} ${esc(nm(o))}에 붙이기`)).join('') + B(`data-skips="${t.cols.join()}"`, `${t.cols.length}개 모두 읽지 않기`));
    case 'drop': return q('LLM이 이 열을 읽지 않으려고 합니다. 괜찮은가요?', esc(t.text), B(`data-skip="${t.col}"`, '네, 읽지 않습니다'));
    case 'carry': return q(`빈칸 ${t.n}개는 윗행과 같다는 뜻인가요?`, `${t.rows.join(', ')}행${t.n > t.rows.length ? ' 등' : ''}이 비어 있습니다. LLM은 그렇게 보았지만 직접 정해 주세요.`, B(`data-blank="${t.col}" data-m="윗행과 같음"`, '네, 윗행과 같습니다') + B(`data-blank="${t.col}" data-m="값 없음"`, '값이 없는 것입니다') + B(`data-blank="${t.col}" data-m="있어야 하는데 없음"`, '빠뜨린 것입니다'));
    case 'loose': return q('이 대상이 아직 어디에도 이어지지 않았습니다.', t.opts.length ? '설정에서 허용한 관계 가운데 고르세요. 오른쪽 그림의 초록 점선을 눌러도 됩니다.' : st().proc ? '지금 다른 열과 이을 수 있는 관계가 설정에 없습니다.' : '이 표에 <span class="pill c1">process_ref</span>(공정 이름)로 정한 열이 없습니다. 공정이 적힌 열이 있으면 그 역할로 정해 주세요. 공정이 제목 행이나 시트 이름에 적혀 있으면 다음 단계의 전용 읽기 코드가 필요합니다.',
      t.opts.map(o => B(`data-edge="${esc(o.join('|'))}"`, `${esc(nm(o[0]))} → ${esc(o[1])} → ${esc(nm(o[2]))}`)).join(''));
    case 'adrift': return q('이 이름들이 어느 공정의 것인지 이어지지 않았습니다.', `${t.mem.map(c => `${c} ${esc(nm(c))}`).join(', ')}은(는) 서로만 이어져 있습니다. 이대로 넣으면 공정에서 찾아갈 수 없습니다. 공정과 이을 것을 골라 주세요.`,
      t.opts.map(o => B(`data-edge="${esc(o.join('|'))}"`, `${esc(nm(o[0]))} → ${esc(o[1])} → ${esc(nm(o[2]))}`)).join('') + (t.opts.length > 1 ? B(`data-edges="${esc(t.opts.map(o => o.join('|')).join(';'))}"`, '모두 잇기') : ''));
    case 'clash': return q(`같은 대상에 값이 둘 이상인 곳이 ${t.n}곳 있습니다.`, esc(t.text), B(`data-keep="${t.col}"`, '그대로 두기'));
    case 'shape': return q(t.sure || t.said === 'bad' ? '읽을 수 없는 표입니다.' : '이 표를 바르게 읽을 수 있는지 확인해 주세요.',
      esc(t.what) + (t.sure ? '<br>표를 하나씩 다른 시트로 나누어 다시 올려 주세요. 한쪽 표만 읽으려면 다른 쪽 열을 모두 skip으로 정합니다.' : t.said === 'bad' ? '<br>한 행에 한 건, 한 칸에 한 가지가 되도록 문서를 고쳐 다시 올려 주세요.' : `<br>${t.llm ? 'LLM이 본 것이라' : '줄 수만 보고 짐작한 것이라'} 틀릴 수 있습니다. 맞다면 이 표는 읽지 않습니다.`),
      t.sure ? '' : t.said === 'bad' ? B(`data-shape="${esc(t.id)}" data-ok=""`, '답을 거두기') : B(`data-shape="${esc(t.id)}" data-ok="1"`, '아닙니다. 이대로 읽어도 됩니다') + B(`data-shape="${esc(t.id)}" data-ok="0"`, '맞습니다. 읽을 수 없는 표입니다'));
    case 'rows': return q(`글자가 있는데 읽지 않는 행이 ${t.rows.length}개 있습니다. 읽지 않아도 되나요?`, ex, B(`data-leave="${t.rows.join()}"`, '네, 읽지 않아도 됩니다'));
    case 'over': return q(`끝 행을 ${t.end}행으로 정했지만 그 아래 ${t.rows.length}개 행도 읽히고 있습니다.`, `데이터와 모양이 같기 때문입니다. 같은 양식이라도 문서마다 행 수가 달라서 모양으로 가립니다.<br>${ex}`, B('data-over="skip"', '이 행들은 읽지 않기') + B('data-over="read"', '읽어도 됩니다'));
  }
  return '';
}

// ---------------------------------------------------------------- 메뉴: 열 머리와 행 번호 아래로 열린다
const mine = m => asks().filter(t => m.c ? t.col === m.c || t.mem?.includes(m.c) || (t.kind === 'empty' || t.kind === 'lost') && t.cols.includes(m.c) : m.r ? t.r && t.rows.includes(m.r) : t === asks()[m.q]);
const SPAN = m => m.rs ? `${m.rs[0]}~${m.rs.at(-1)}행` : `${m.cs[0]}~${m.cs.at(-1)}열`;
function manyRows(S) {
  const rs = menu.rs, a = rs[0], z = rs.at(-1), R = S?.rows || {header: V.rows?.header || [0, 0], start: V.rows?.data.start, end: V.rows?.data.end, skip: []}, all = rs.every(r => R.skip.includes(r)), b = (k, t, w, on, dis) => `<button class="r" data-row="${k}" aria-pressed="${!!on}" ${dis ? 'disabled' : ''}><span>${t}</span><small>${w}</small></button>`;
  return `<h3>${SPAN(menu)}</h3>${b('h', 'header로', `이 ${z - a + 1}개 행이 열 이름`, a === R.header[0] && z === R.header[1])}${b('d', '데이터로', '첫 행부터 끝 행까지', a === R.start && z === R.end, a <= R.header[1])}
    ${S && a >= R.start && z <= R.end ? b('skip', all ? '다시 읽기' : '읽지 않기', `이 ${rs.length}개 행은 데이터가 아님`, all) : ''}
    <div class="foot">${B(`data-hr="${rs.join()}"`, `${rs.length}개 행 숨기기`)}<span class="sub">숨겨도 읽는 방법은 바뀌지 않습니다.${S ? ` header를 바꾸면 LLM이 ${S.roles ? '역할을 다시 맞춥니다' : '열을 다시 판정합니다'}.` : ''}</span></div>`;
}
function manyCols(S) {
  const cs = menu.cs, hide = `<div class="foot">${B(`data-hc="${cs.join()}"`, `${cs.length}개 열 숨기기`)}<span class="sub">숨겨도 읽는 방법은 바뀌지 않습니다.</span></div>`, r = (d, cls, t) => `<button class="r" ${d}><span class="pill ${cls}">${t}</span></button>`, g = (k, x) => `<div class="grp"><b>${k}</b><div>${x}</div></div>`;
  if (!S) return `<h3>${SPAN(menu)}</h3>${hide}`;
  if (S.roles) return `<h3>${SPAN(menu)}</h3>${g('한 번에', r('data-none="1"', 'c0', '읽지 않음'))}${hide}`;
  const tos = S.cols.filter((x, i) => !cs.includes(x.col) && x.ms.some(y => (y.as === 'kind' || y.as === 'point') && !S.cols.slice(0, i).some(z => z.ms.some(w => w.field === y.field)))), none = '<small class="sub">붙일 entity 열이 없습니다</small>';
  const to = (as, c) => tos.map(x => r(`data-many="${as}|${x.col}"`, c, `→ ${x.col} ${esc(nm(x.col).slice(0, 18))}`)).join('') || none;
  return `<h3>${SPAN(menu)} <span class="sub">${cs.length}개 열을 한 번에</span></h3>${g('attribute', to('value', 'c3'))}${g('content', to('text', 'c4'))}${g('그 밖', r('data-many="meta|"', 'c5', 'meta') + r(`data-skips="${cs.join()}"`, 'c0', 'skip'))}<p class="sub">공정 위치와 entity는 열마다 다르므로 열 머리를 하나씩 눌러 정합니다.</p>${hide}`;
}
function menuHtml() {
  const S = st(), qs = mine(menu).map(askHtml).join('');
  if (menu.rs) return manyRows(S);
  if (menu.cs) return manyCols(S);
  if (menu.r) {
    const r = menu.r, R = S?.rows || {header: V.rows?.header || [0, 0], start: V.rows?.data.start, end: V.rows?.data.end, skip: []}, b = (k, t, w, on) => `<button class="r" data-row="${k}" aria-pressed="${!!on}"><span>${t}</span><small>${w}</small></button>`;
    return `<h3>${r}행</h3>${qs}${b('h', 'header로', '이 한 행이 열 이름', r === R.header[0] && r === R.header[1])}${b('h1', 'header 첫 행', 'header가 여러 줄일 때', r === R.header[0] && R.header[0] !== R.header[1])}${b('h2', 'header 끝 행', '', r === R.header[1] && R.header[0] !== R.header[1])}
      ${b('d1', '데이터 첫 행', '', r === R.start)}${b('d2', '데이터 끝 행', '', r === R.end)}${S && r >= R.start && r <= R.end ? b('skip', R.skip.includes(r) ? '다시 읽기' : '읽지 않기', '이 행은 데이터가 아님', R.skip.includes(r)) : ''}
      <div class="foot">${B(`data-hr="${r}"`, '화면에서 숨기기')}<span class="sub">숨겨도 읽는 방법은 바뀌지 않습니다.${S ? ` header를 바꾸면 LLM이 ${S.roles ? '역할을 다시 맞춥니다' : '열을 다시 판정합니다'}.` : ''}</span></div>`;
  }
  if (menu.q !== undefined) return qs;
  const c = C(menu.c);
  if (!c) return `<h3>${menu.c}열</h3><p>「열 역할 판정 시작」을 누르면 열마다 역할이 정해지고 여기서 바꿀 수 있습니다. 판정하기 전에는 행 번호를 눌러 header 행을 정해 둘 수 있습니다.</p><div class="foot">${B(`data-hc="${menu.c}"`, '화면에서 숨기기')}</div>`;
  if (S.roles) return Var.menuOf(c, qs);
  const m = c.ms[0] || {}, H = S.choose, now = c.state === 'unsure' ? '' : m.as || 'skip';
  const r = (as, name, to, label, what, dis) => `<button class="r" data-as="${as}" data-name="${esc(name || '')}" data-to="${to || ''}" ${dis ? 'disabled' : ''} aria-pressed="${now === as && (m.name || '') === (name || '') && (m.to || '') === (to || '')}" title="${esc(what)}"><span class="pill ${ROLE[AS2[as]].cls}">${esc(label)}</span></button>`;
  const tos = S.cols.filter((x, i) => x.col !== c.col && x.ms.some(y => (y.as === 'kind' || y.as === 'point') && !S.cols.slice(0, i).some(z => z.col !== c.col && z.ms.some(w => w.field === y.field)))), short = t => (t = t.split(' › ').at(-1).replace(/\s+/g, ' '), t.length > 18 ? t.slice(0, 17) + '…' : t);
  const es = S.edges.filter(e => e.a === c.col || e.b === c.col), more = now === 'kind' ? links(S, c.col) : [];
  const g = (k, x) => `<div class="grp"><b>${k}</b><div>${x}</div></div>`;
  return `<h3>${c.col} ${esc(c.head)}</h3><p class="sub" style="margin:0">${c.ex.length ? `값: ${esc(c.ex.map(x => x.slice(0, 24)).join(', '))}` : '값이 없습니다'}</p>${qs}
    ${c.why && !qs && !c.lock ? `<p class="sub" style="margin:4px 0">LLM의 까닭: ${esc(c.why)}</p>` : ''}
    ${g('공정 위치', Object.entries(COORDS).map(([k, w]) => r('coord', k, '', k, w)).join(''))}
    ${g('entity', Object.entries(H.cats).filter(([k]) => k !== H.process || (now === 'kind' && m.name === k)).map(([k, w]) => r('kind', k, '', k, w)).join('') + (m.as === 'point' ? r('point', m.name, '', `anchor · ${m.name}`, ROLE.anchor.what) : ''))}
    ${g('attribute', tos.map(x => r('value', '', x.col, `→ ${x.col} ${short(x.head)}`, `${x.head}에 붙는 값`)).join('') || '<small class="sub">entity 열을 먼저 정해 주세요</small>')}
    ${g('content', tos.map(x => r('text', '', x.col, `→ ${x.col} ${short(x.head)}`, `${x.head}에 붙는 글`)).join('') || '<small class="sub">entity 열을 먼저 정해 주세요</small>')}
    ${g('그 밖', r('meta', '', '', 'meta', ROLE.meta.what) + r('skip', '', '', 'skip', ROLE.skip.what))}
    <button type="button" class="lnk" data-book="1">역할 설명 열기</button>
    ${c.ms.length ? `<label style="margin:10px 0 0">빈칸의 뜻 (빈칸 ${c.empty}개)<select data-set="blank"><option value="">정하지 않음</option>${H.blanks.map(k => `<option value="${esc(k)}" ${c.blank?.m === k ? 'selected' : ''}>${esc(BLANK[k] || k)}</option>`).join('')}</select></label>
    ${m.as === 'value' ? `<label class="chk"><input type="checkbox" data-set="by" ${m.by_model ? 'checked' : ''}>모델이나 라인(context)마다 값이 다릅니다</label>` : ''}<label class="chk"><input type="checkbox" data-set="multi" ${c.multi ? 'checked' : ''}>한 칸에 값이 여러 개 들어 있습니다</label>` : ''}
    ${es.length || more.length ? `<h4>관계</h4>${es.map(e => `<div class="row" style="margin:2px 0">${esc(nm(e.a))} → <b>${esc(e.rel)}</b> → ${esc(nm(e.b))} ${B(`data-cut="${esc([e.a, e.rel, e.b].join('|'))}"`, '빼기')}</div>`).join('')}${more.map(t => B(`data-edge="${esc(t.join('|'))}"`, `＋ ${esc(nm(t[0]))} → ${esc(t[1])} → ${esc(nm(t[2]))}`)).join(' ')}` : ''}
    <div class="foot">${!c.lock && c.state !== 'unsure' ? B('data-okc="1"', '지금 역할이 맞음') : c.lock ? '<span class="tag">직접 정함. 다시 판정해도 남습니다</span>' : ''}${B(`data-hc="${c.col}"`, '화면에서 숨기기')}</div>`;
}
function place() {
  const M = $('menu'); if (!menu || M.hidden) return;
  const c0 = menu.c || menu.cs?.[0], r0 = menu.r || menu.rs?.[0], el = c0 ? document.querySelector(`.grid thead th[data-c="${c0}"]`) : r0 ? document.querySelector(`.grid th.r[data-r="${r0}"]`) : $('next'); if (!el) return;
  const b = el.getBoundingClientRect(), g = document.querySelector('.gridbox').getBoundingClientRect(), y = r0 ? Math.min(Math.max(b.top, g.top), g.bottom - 60) : b.bottom + 4;
  const h = innerHeight - 42 - y, up = h < 260; M.style.maxHeight = `${Math.max(220, up ? innerHeight - 60 : h)}px`;
  M.style.left = `${Math.max(8, Math.min(r0 ? b.right + 6 : b.left, innerWidth - M.offsetWidth - 8))}px`; M.style.top = `${up ? Math.max(8, innerHeight - 42 - M.offsetHeight) : y}px`;
}
function drawMenu() { const M = $('menu'), y = M.scrollTop; M.hidden = !menu || !!busy; if (M.hidden) return; M.innerHTML = menuHtml(); place(); M.scrollTop = M.dataset.k === JSON.stringify(menu) ? y : 0; M.dataset.k = JSON.stringify(menu); }
function open(m, move) {
  const hd = hidden(); if (m && (m.c || m.r) && (m.c ? hd.c.includes(m.c) : hd.r.includes(m.r))) { setHidden({r: hd.r.filter(x => x !== m.r), c: hd.c.filter(x => x !== m.c)}); tools(); doc(); }   // 숨긴 곳을 가리키면 다시 보인다
  menu = m; document.querySelectorAll('.grid .on').forEach(x => x.classList.remove('on')); if (!m?.cs && !m?.rs) mark(null);
  const g = document.querySelector('.gridbox');
  if (g && m?.c) { const h = g.querySelector(`th[data-c="${m.c}"]`); if (h && (move || h.offsetLeft < g.scrollLeft + 74 || h.offsetLeft + h.offsetWidth > g.scrollLeft + g.clientWidth)) g.scrollLeft = Math.max(0, h.offsetLeft - 160); h?.classList.add('on'); }
  if (g && m?.r) { const h = g.querySelector(`th.r[data-r="${m.r}"]`); if (h && move) g.scrollTop = Math.max(0, h.offsetTop - 150); h?.parentNode.classList.add('on'); }
  drawMenu(); talkPick();
}

// ---------------------------------------------------------------- 원문과 그 위의 줄
const hidden = () => keep('hide:' + V.name + ':' + (st() ? V.setup.sheet : form?.sheet)) || {r: [], c: []}, setHidden = h => keep('hide:' + V.name + ':' + (st() ? V.setup.sheet : form?.sheet), h);
const blanks = () => st() ? st().cols.filter(c => !c.ex.length).map(c => c.col) : Sheet.empty(sheetNow());
const sheetNow = () => G?.sheets.find(x => x.name === (st() ? V.setup.sheet : form?.sheet));
function tools() {
  const T = $('tools'), S = st(), s = sheetNow(); if (!s) { T.innerHTML = ''; return; }
  const q = asks(), h = hidden(), e = blanks().filter(c => !h.c.includes(c)), R = S?.rows, un = S && !S.roles ? S.cols.filter(c => c.state === 'unsure').length : 0;
  const l = (d, t) => `<button type="button" class="lnk" ${d}>${t}</button>`, done = V.done?.now;
  const see = [h.r.length || h.c.length ? l('id="showall"', `숨긴 ${[h.r.length && `행 ${h.r.length}`, h.c.length && `열 ${h.c.length}`].filter(Boolean).join(', ')} 다시 보이기`) : '', e.length ? l('id="hideempty"', `값 없는 열 ${e.length}개 숨기기`) : ''].join('');
  if (!S) { T.innerHTML = `<span>${V.rows ? `header를 ${span(V.rows.header)}으로 정해 두었습니다.` : '행 번호를 누르거나 끌어서 header 행을 미리 정해 둘 수 있습니다. 정하지 않으면 LLM이 찾습니다.'}</span><span class="gap"></span>${see}`; return; }
  T.innerHTML = `${q.length ? `<button id="next" class="todo">정할 것 <b>${q.reduce((s, t) => s + (t.cols?.length || 1), 0)}</b> 다음</button>` : '<span class="ok">✓ 정할 것이 없습니다</span>'}
    <span class="sub">header ${span(R.header)}, 데이터 ${R.start}~${R.end}행, ${S.cols.length}개 열 가운데 ${S.cols.filter(c => c.state === 'read').length}개 읽음${un ? `, 미정 ${un}개` : ''}</span>${sending ? '<span class="sub">검사하는 중…</span>' : ''}<span class="gap"></span>
    ${see}${l('id="undo"' + (V.undo.length && !sending ? ` title="${esc(V.undo[0])}"` : ' disabled'), '되돌리기')}${V.runs?.length > 1 ? l('id="cmp"', '모델 비교') : ''}
    ${V.done ? `<span class="${done ? 'ok' : 'tag'}">${done ? S.roles ? '✓ 변형으로 등록함' : '✓ 확정함' : S.roles ? '등록한 뒤 고침' : '확정한 뒤 고침'}</span>` : ''}${done ? B('id="make"', '결과 보기') + goIn('go') : `<button id="make" class="go">${S.roles ? '결과 보고 등록' : '결과 보고 확정'}</button>`}`;
}
function doc() {
  const D = $('doc'), s = sheetNow(), S = st();
  if (!V.samples.length) { D.innerHTML = '<p>등록할 문서가 없습니다. 문서 인입에서 올리면 여기로 이어집니다.</p><p><a class="go" href="/ingest">문서 인입으로</a></p>'; return; }
  if (!s) { D.innerHTML = V.name ? '<p class="sub">시트를 고르면 원문이 보입니다.</p>' : ''; return; }
  const box = document.querySelector('.gridbox'), y = box && box.dataset.s === V.name + s.name && [box.scrollLeft, box.scrollTop], h = hidden(), q = asks(), R = S?.rows || (V.rows ? {header: V.rows.header, start: V.rows.data.start, end: V.rows.data.end, skip: V.rows.data.skip, unread: []} : null);
  const need = new Set(q.flatMap(t => t.kind === 'empty' || t.kind === 'lost' ? t.cols : t.col || [])), rows = new Set(q.flatMap(t => t.r ? t.rows : [])), un = new Set(R?.unread);
  D.innerHTML = Sheet.html(s, {hideR: new Set(h.r), hideC: new Set(h.c), min: S ? 132 : 64,
    head: c => { const x = C(c); return `<span class="let"><span>${c}</span>${need.has(c) ? '<span class="need">정하기</span>' : x?.lock ? '<span class="lk">✓</span>' : ''}</span>${x ? `<span class="nm">${esc(x.head)}</span><button class="rb" aria-haspopup="true">${esc(roles(x))}</button>${x.ms[0]?.to && !S.roles ? `<span class="to">→ ${x.ms[0].to} ${esc(nm(x.ms[0].to))}</span>` : ''}` : S ? '' : '<button class="rb" hidden></button>'}`; },
    col: c => { const x = C(c); return x ? tone(x) + (menu?.c === c ? ' on' : '') : ''; },
    row: r => !R ? {cls: menu?.r === r ? 'on' : ''} : {cls: (r >= R.header[0] && r <= R.header[1] ? 'hd' : r < R.header[0] ? 'pre' : R.skip.includes(r) || un.has(r) ? 'off' : '') + (menu?.r === r ? ' on' : ''),
      tag: rows.has(r) ? '물음' : r >= R.header[0] && r <= R.header[1] ? 'header' : r === R.start ? '시작' : R.skip.includes(r) || un.has(r) ? '안 읽음' : r === R.end ? '끝' : ''}});
  if (menu?.rs || menu?.cs) mark(menu); const nb = document.querySelector('.gridbox'); nb.dataset.s = V.name + s.name; if (y) [nb.scrollLeft, nb.scrollTop] = y; nb.onscroll = place;
}

// ---------------------------------------------------------------- 오른쪽 위: 이 양식의 온톨로지
function may(S) { const seen = new Set(), out = []; for (const t of S.todo) if (t.kind === 'loose' || t.kind === 'adrift') for (const x of t.kind === 'adrift' ? t.opts : links(S, t.col)) if (!seen.has(x.join())) { seen.add(x.join()); out.push(x); } return out.slice(0, 6); }
function warns(S) {
  const N = Form.parts(S), out = [], p = N[0];
  if (!p.on) out.push('공정 이름(process_ref)으로 정한 열이 없습니다.');
  const l = N.filter(n => n.on && n.id !== '공정' && !S.edges.some(e => n.with.some(k => [e.a, e.b].includes(k))));
  if (p.on && N.length > 1 && !S.edges.some(e => e.a === '공정' || e.b === '공정')) out.push('공정과 이어진 이름이 하나도 없습니다. 초록 점선을 눌러 이어 주세요.');
  const o = S.todo.find(t => t.kind === 'lost'); if (o) out.push(`값과 글 ${o.cols.length}개가 붙을 entity가 없습니다. 확정하면 읽지 않습니다. 쓰려면 「다음」을 눌러 붙일 곳을 정해 주세요.`);
  if (l.length) out.push(`${l.map(n => `${n.col} ${esc(nm(n.col))}`).join(', ')}: 아직 이어지지 않았습니다. 초록 점선을 누르면 이어집니다.`);
  return out;
}
function onto() {
  const S = st(), B1 = $('ontobody'), v = isVar(); $('big').hidden = !S; $('big').textContent = v ? '온톨로지 그림' : '크게'; book();
  document.querySelector('#onto h2').textContent = !v ? '이 양식의 온톨로지' : S ? `역할 ${Var.count(S)[0]}개 가운데 ${Var.count(S)[1]}개 찾음` : '역할 맞추기'; document.querySelector('.work').classList.toggle('var', v);
  if (v) { const y = B1.scrollTop; B1.innerHTML = Var.panel(S); B1.scrollTop = y; return; }
  if (!S) { B1.innerHTML = '<p class="sub">판정하면 열의 역할대로 온톨로지가 여기에 그려지고, 역할을 바꾸면 바로 따라 바뀝니다.</p>'; return; }
  const cs = S.cols.flatMap(c => c.ms.filter(m => m.as === 'coord' && m.name !== 'process_ref').map(m => `<span class="pill c1">${m.name}</span> ${c.col}`)), k = (c, t) => `<span class="pill ${c}">${t}</span>`, p = S.cols.some(c => c.ms.some(m => m.name === 'process_ref'));
  B1.innerHTML = `<div class="fmap">${Form.svg(S, {hot, may: may(S), all: keep('unused'), pick: node})}</div>${node ? Form.info(S, node, true) : ''}${warns(S).map(w => `<p class="err">${w}</p>`).join('')}
    <div class="chips sub">${k('c2', 'entity')}동그라미 ${k('c3', 'attribute')}${k('c4', 'content')}작은 점, 속이 빈 것은 이 표본에 값이 없는 열${cs.length ? `. 공정 위치 ${cs.join(' ')}` : ''}</div>${node ? '' : '<p class="sub">동그라미를 누르면 정의와 붙은 열이 보입니다.</p>'}${unusedBox(S)}`;
}
function book(on) {                                                   // 역할 설명 — 온톨로지 왼쪽에 열고 닫는다
  if (on !== undefined) keep('book', on); on = !!keep('book');
  const K = $('book'), h = on ? Form.book(st(), V?.layers || [], form?.layer || V?.setup?.layer) : '';
  document.querySelector('.work').classList.toggle('booked', on); K.hidden = !on; document.querySelector('#onto [data-book]').setAttribute('aria-expanded', on);
  if (K.dataset.h !== h) { K.innerHTML = h; K.dataset.h = h; }
}
const unusedBox = S => { const n = Form.unused(S).length; return n ? `<label class="chk sub"><input type="checkbox" data-unused="1" ${keep('unused') ? 'checked' : ''}>이 양식에서 쓰지 않는 종류 ${n}개도 보기</label>` : ''; };
function dialog(title, body, cls = '') { const D = $('dlg'); D.className = cls; D.innerHTML = `<div class="top"><h2>${title}</h2><button class="mini" data-shut="1">닫기</button></div>${body}`; if (!D.open) D.showModal(); }
function compare() {
  const rs = V.runs.slice(-3), S = V.state, one = (r, c) => { const x = r.cols[c]; return !x ? '' : x.state === 'unsure' ? '미정' : x.ms.length ? x.ms.map(m => role1(m) + (m.to ? ` → ${m.to}` : '')).join(', ') : 'skip'; };
  const diff = S.cols.filter(c => new Set(rs.map(r => one(r, c.col))).size > 1);
  dialog('모델 비교', `<p class="sub">모델마다 마지막 판정입니다. 직접 고친 것은 빼고 LLM이 처음 답한 것만 견줍니다. 어느 쪽이 맞는지는 원문을 보고 정해 주세요. 같은 모델도 다시 돌리면 조금 달라질 수 있습니다.</p>
    <table class="list"><thead><tr><th></th>${rs.map(r => `<th>${esc(r.model)}</th>`).join('')}</tr></thead><tbody>
    ${[['걸린 시간', r => `${r.secs}초`], ['입력 토큰', r => num(r.in)], ['출력 토큰', r => num(r.out)], ['header, 데이터', r => `${span(r.rows.slice(0, 2))}, ${r.rows[2]}~${r.rows[3]}행`], ['미정인 열', r => `${Object.values(r.cols).filter(x => x.state === 'unsure').length}개`]].map(([t, f]) => `<tr><td>${t}</td>${rs.map(r => `<td>${f(r)}</td>`).join('')}</tr>`).join('')}
    <tr><th colspan="${rs.length + 1}">다르게 본 열 ${diff.length}개</th></tr>${diff.map(c => `<tr><td>${c.col} ${esc(c.head)}</td>${rs.map(r => `<td>${esc(one(r, c.col))}</td>`).join('')}</tr>`).join('')}</tbody></table>`);
}

// ---------------------------------------------------------------- 결과 만들어 보기, 내려받기, 확정
async function make() { const d = await act('result', {}, '지금 고른 역할로 표본을 읽어 결과를 만드는 중입니다. LLM은 쓰지 않습니다.'); if (d?.ok) { R3 = d.out; resultBox(); } }
async function seal(k) {
  if (k === 'no' && !confirm(`${isVar() ? '변형 등록' : '확정'}을 취소할까요? 고른 역할은 그대로 남습니다.`)) return;
  const d = await act(k === 'yes' ? 'confirm' : 'unconfirm', {}, k === 'yes' ? '확정하는 중입니다.' : '확정을 취소하는 중입니다.'); if (d?.ok) resultBox(); else if ($('dlg').open) resultBox(note);
}
// 정하지 않은 것이 확정하면 어떻게 되나 — 막지 않고 알린다
function will(t) {
  if (t.kind === 'role') return '';
  const cs = (t.cols || [t.col]).map(c => `${c} ${esc(nm(c))}`).join(', ');
  return {lost: `${cs}: 붙을 entity가 없어 읽지 않습니다.`, empty: `${cs}: 값이 없어 읽지 않습니다.`, unsure: `${cs}: 역할을 정하지 않아 읽지 않습니다.`, drop: `${cs}: 읽지 않습니다.`,
    rows: `${t.rows?.slice(0, 10).join(', ')}${t.rows?.length > 10 ? ' 등' : ''}행: 데이터로 읽지 않습니다.`, over: `${t.rows?.slice(0, 10).join(', ')}행: 끝 행 아래지만 데이터로 읽습니다.`,
    carry: `${cs}: 빈칸 ${t.n}개는 빠진 값으로 봅니다.`, loose: `${cs}: 이어진 관계가 없습니다.`, adrift: `${(t.mem || []).map(c => `${c} ${esc(nm(c))}`).join(', ')}: 어느 공정의 것인지 남지 않습니다.`, clash: `${cs}: 서로 다른 값이 있는 곳은 문서를 넣을 때 정합니다.`}[t.kind];
}
function resultBox(err) {
  const r = R3, S = st(), none = V.state.todo.filter(t => t.kind === 'role').map(t => Var.label(Var.of(t.field))), todo = [...(none.length ? [`찾지 못한 역할 ${none.length}개(${esc(none.join(', '))}): 이 문서에는 없는 것으로 등록합니다.`] : []), ...V.state.todo.map(will).filter(Boolean)], stop = [...V.state.blocks, ...V.state.todo.filter(t => t.kind === 'shape').map(t => ({title: t.sure || t.said === 'bad' ? `읽을 수 없는 표입니다. ${t.what}` : `확인할 것: ${t.what}`, col: t.col}))], W = S.roles ? '등록' : '확정', cnt = {}; r.nodes.forEach(n => { cnt[n.cat] = (cnt[n.cat] || 0) + 1; });
  const some = (a, u) => a.length ? `${a.slice(0, 12).join(', ')}${a.length > 12 ? ` 외 ${a.length - 12}` : ''}${u}` : '';
  dialog('이대로 만든 결과', `<p>데이터 ${r.rows}개 행에서 노드 <b>${r.nodes.length}</b>개(${Object.entries(cnt).map(([k, n]) => `${esc(k)} ${n}`).join(', ')}), 관계 <b>${r.edges.length}</b>개, 값 <b>${r.nodes.reduce((s, n) => s + n.values.length, 0)}</b>개가 만들어집니다.</p>
    <p class="sub">이 표본만 읽어 본 것이고 온톨로지에는 아직 넣지 않았습니다. 공정은 표에 적힌 이름 그대로입니다. 골격의 어느 공정인지는 문서를 넣을 때 맞춥니다.</p>
    ${r.miss.length ? `<div class="says"><b>참고 (${W}을 막지 않습니다)</b>${r.miss.map(m => `<div>${esc(m.what)} <span class="sub">${[some(m.cols, '열'), some(m.rows, '행')].filter(Boolean).join(' · ')}</span></div>`).join('')}</div>` : ''}
    ${tree(r)}
    <div class="seal">${err ? `<div class="problem" role="alert"><b>${esc(err)}</b></div>` : ''}
      ${V.done?.now ? '' : stop.length ? `<div class="problem"><b>이것만 정하면 ${W}할 수 있습니다.</b>${stop.map(b => `<div>${esc(b.title)} ${b.col ? B(`data-go="${b.col}"`, `${b.col}열로 가기`) : ''}</div>`).join('')}</div>` : todo.length ? `<div class="says"><b>정하지 않은 것은 이렇게 ${W}됩니다.</b>${todo.map(x => `<div>${x}</div>`).join('')}</div>` : ''}
      <div class="row">${V.done?.now ? `<span class="ok">✓ ${S.roles ? '변형으로 등록' : '확정'}했습니다 (${esc(V.done.at)})</span>${goIn('go')}<a class="mini" href="/schema">스키마에서 보기</a>${B('data-done="no"', `${W} 취소`)}` : `<button class="go" data-done="yes" ${stop.length || V.stale ? 'disabled' : ''}>${V.done ? `고친 내용으로 다시 ${W}` : S.roles ? '이대로 변형으로 등록' : '이대로 확정'}</button>${V.stale ? '<span class="sub">정보층 설정이 바뀌었습니다. 다시 판정하면 ${W}할 수 있습니다.</span>' : ''}`}<a class="mini" href="/api/register/file?name=${encodeURIComponent(V.name)}">엑셀로 내려받기</a></div></div>`, 'res');
}


// ---------------------------------------------------------------- 모두 그리기
function render() {
  setup(); $('notice').innerHTML = busy ? `<div class="run">${esc(busy)}</div>` : note ? `<div class="problem" role="alert"><b>${esc(note)}</b></div>` : V.stale ? `<div class="problem warn"><b>판정한 뒤에 정보층 설정이 바뀌었습니다.</b>「${isVar() ? '다시 맞추기' : '열 역할 다시 판정'}」을 눌러 주세요.</div>` : '';
  if (V.applied) { tools(); doc(); onto(); } else $('doc').innerHTML = '';
  drawMenu(); talk(); if ($('dlg').open && $('dlg').className === 'big') bigMap(); hot = null;
}
const bigMap = () => dialog('이 양식의 온톨로지', `<div class="fmap">${Form.svg(st(), {big: true, may: may(st()), all: keep('unused'), pick: node})}</div>${node ? Form.info(st(), node, true) : ''}${unusedBox(st())}<p class="sub">실선은 정해진 관계, 초록 점선은 이을 수 있지만 아직 정하지 않은 관계입니다. 속이 빈 것은 이 표본에 값이 없는 열입니다. 동그라미를 누르면 정의와 붙은 열이, 작은 점을 누르면 그 열이 보입니다.</p>`, 'big');

// ---------------------------------------------------------------- 누르기
async function show(n) {
  busy = '여는 중입니다.'; note = ''; wide = false; menu = L = node = null; at = -1; mark(null); render();
  try {
    const [a, b] = await Promise.all(['/api/register', '/api/sample'].map(async u => { const r = await fetch(`${u}?name=${encodeURIComponent(n)}`, {cache: 'no-store'}), d = await r.json(); if (!r.ok) throw Error(d.why); return d; }));
    V = a; G = b; form = null;                                        // 앞 표본에서 고르던 것이 남지 않게
  } catch (e) { note = e.message; }
  busy = ''; if (V.name) history.replaceState(null, '', '#' + encodeURIComponent(V.name)); render();
}
const what = t => `${menu?.c ? menu.c + ' ' + nm(menu.c) + ': ' : ''}${t}`;
function answer(D, b) {                                               // 메뉴와 그림이 함께 쓰는 답
  const S = st(), one = (o, w) => { hot = o.col; edit(o, w); };
  if ('vrole' in D) Var.pickMenu(D.vrole);
  else if (D.as) { const c = menu.c; one({do: 'col', col: c, as: D.as, name: D.name, to: D.to, by_model: false}, what(`${AS2[D.as]} ${b.querySelector('.pill').textContent}`)); menu = null; drawMenu(); }
  else if (D.skip) { menu = null; edit({do: 'col', col: D.skip, as: 'skip'}, `${D.skip}열 skip`); }
  else if (D.skips) { menu = null; edit(D.skips.split(',').map(c => ({do: 'col', col: c, as: 'skip'})), `${D.skips.split(',').length}개 열 skip`); }
  else if (D.tie) { menu = null; edit(D.cols.split(',').map(c => { const m = C(c).ms[0]; return {do: 'col', col: c, as: m.as, name: '', to: D.tie, by_model: !!m.by_model}; }), `${D.tie}열에 붙이기`); }
  else if (D.blank) edit({do: 'blank', col: D.blank, meaning: D.m}, `${nm(D.blank)}의 빈칸`);
  else if (D.key) edit({do: 'opt', key: D.key, i: +D.i}, b.textContent);
  else if (D.keep) edit({do: 'keep', col: D.keep}, `${nm(D.keep)} 그대로 두기`);
  else if (D.edge || D.cut) { const [a, rel, z] = (D.edge || D.cut).split('|'); one({do: D.edge ? 'edge_add' : 'edge_del', col: a, rel, other: z}, `관계 ${rel} ${D.edge ? '더하기' : '빼기'}`); }
  else if (D.edges) { menu = null; edit(D.edges.split(';').map(x => x.split('|')).map(([a, rel, z]) => ({do: 'edge_add', col: a, rel, other: z})), '공정과 잇기'); }
  else if (D.many) { const [as, to] = D.many.split('|'), cs = menu.cs; menu = null; edit(cs.map(c => ({do: 'col', col: c, as, name: '', to, by_model: false})), `${cs[0]}~${cs.at(-1)}열 ${AS2[as]}`); }
  else if (D.none) { const cs = menu.cs, ops = S.roles.filter(r => r.cols.some(c => cs.includes(c))).map(r => ({do: 'role', field: r.field, cols: r.cols.filter(c => !cs.includes(c))})); menu = null; if (ops.length) edit(ops, `${cs[0]}~${cs.at(-1)}열 읽지 않음`); else drawMenu(); }
  else if (D.shape) { menu = null; edit({do: 'shape', id: D.shape, ok: D.ok === '1' ? true : D.ok === '0' ? false : null}, '표의 모양 확인'); }
  else if (D.leave) { menu = null; edit({do: 'leave', rows: D.leave.split(',').map(Number)}, '읽지 않는 행 확인'); }
  else if (D.over) { const t = S.todo.find(x => x.kind === 'over'), R = S.rows; menu = null; edit({do: 'rows', header: R.header, data: {start: R.start, end: t.rows.at(-1), skip: D.over === 'skip' ? [...R.skip, ...t.rows] : R.skip}}, '끝 행 아래의 행'); }
  else if (D.okc) edit({do: 'ok', col: menu.c}, `${nm(menu.c)} 확인`);
  else if (D.hr || D.hc) { const h = hidden(); if (D.hr) h.r.push(...D.hr.split(',').map(Number)); else h.c.push(...D.hc.split(',')); setHidden(h); menu = null; render(); }
  else if (D.row) {
    const rs = menu.rs || [menu.r], r = rs[0], z = rs.at(-1), last = sheetNow().max_row, R = S?.rows || {header: V.rows?.header || [r, z], start: V.rows?.data.start || z + 1, end: V.rows?.data.end || last, skip: []}, h = [...R.header], d = {start: R.start, end: R.end, skip: [...R.skip]};
    if (D.row === 'h') { h[0] = r; h[1] = z; }
    if (D.row === 'd') { d.start = r; d.end = z; }
    if (D.row === 'h1') { h[0] = r; h[1] = Math.max(h[1], r); }
    if (D.row === 'h2') { h[1] = r; h[0] = Math.min(h[0], r); }
    if (D.row === 'd1') d.start = r;
    if (D.row === 'd2') d.end = r;
    if (D.row === 'skip') d.skip = rs.every(x => d.skip.includes(x)) ? d.skip.filter(x => !rs.includes(x)) : [...new Set([...d.skip, ...rs])].sort((a, b) => a - b);
    if (D.row[0] === 'h' && (d.start <= h[1] || D.row === 'h')) d.start = h[1] + 1;
    menu = null; edit({do: 'rows', header: h, data: d}, r === z ? `${r}행` : `${r}~${z}행`);
  } else return false;
  return true;
}
$('menu').onclick = e => { const b = e.target.closest('button'); if (b && !busy) answer(b.dataset, b); };
$('menu').onchange = e => {
  const t = e.target, k = t.dataset.set, c = menu.c, m = C(c).ms[0];
  if (k === 'blank' && t.value) edit({do: 'blank', col: c, meaning: t.value}, `${nm(c)}의 빈칸`);
  if (k === 'multi') edit({do: 'multi', col: c, on: t.checked}, `${nm(c)}의 여러 값`);
  if (k === 'by') edit({do: 'col', col: c, as: 'value', name: '', to: m.to, by_model: t.checked}, `${nm(c)} 모델마다`);
};
$('tools').onclick = e => {
  const b = e.target.closest('button'); if (!b || busy) return;
  if (b.id === 'next') { const q = asks(); at = (at + 1) % q.length; const t = q[at]; if (t.field && !t.col && !t.r) { open(null); Var.focus(t.field); return; } open(t.r ? {r: t.r} : t.col ? {c: t.col} : {q: at}, true); }
  else if (b.id === 'showall') { setHidden({r: [], c: []}); render(); }
  else if (b.id === 'hideempty') { const h = hidden(); h.c.push(...blanks().filter(c => !h.c.includes(c))); setHidden(h); render(); }
  else if (b.id === 'undo') act('undo', {}, '되돌리는 중입니다.');
  else if (b.id === 'cmp') compare();
  else if (b.id === 'make') make();
};
// 행 번호나 열 머리를 끌면 여럿을 함께 고른다. Shift를 누르고 눌러도 된다. 손가락으로 끄는 것은 화면 넘기기다
let drag = null, moved = false;
const heads = k => [...document.querySelectorAll(k === 'cs' ? '.grid thead th[data-c]' : '.grid tbody th.r')], idOf = (k, x) => k === 'cs' ? x.dataset.c : +x.dataset.r;
const between = (k, a, b) => { const L = heads(k).map(x => idOf(k, x)), [i, j] = [L.indexOf(a), L.indexOf(b)].sort((x, y) => x - y); return i < 0 ? [b] : L.slice(i, j + 1); };
function mark(m) {
  document.querySelectorAll('.grid .sel').forEach(x => x.classList.remove('sel')); if (!m) return;
  const k = m.cs ? 'cs' : 'rs'; heads(k).forEach(x => { if (m[k].includes(idOf(k, x))) (k === 'cs' ? x : x.parentNode).classList.add('sel'); });
}
$('doc').addEventListener('pointerdown', e => {
  moved = false; const th = e.target.closest('.grid th[data-c],.grid tbody th.r'); if (!th || busy || e.button || e.pointerType === 'touch') return;
  const k = th.dataset.c ? 'cs' : 'rs', a = idOf(k, th), was = k === 'cs' ? menu?.c || menu?.cs?.[0] : menu?.r || menu?.rs?.[0];
  if (e.shiftKey && was && was !== a) { e.preventDefault(); moved = true; const got = between(k, was, a); open({[k]: got}); return mark({[k]: got}); }
  drag = {k, a, got: [a]};
});
addEventListener('pointermove', e => {
  if (!drag) return; if (!(e.buttons & 1)) { drag = null; return; }
  const G1 = document.querySelector('.gridbox'), g = G1.getBoundingClientRect(), c = drag.k === 'cs', v = c ? e.clientX : e.clientY;
  if (c) G1.scrollLeft += v > g.right - 24 ? 16 : v < g.left + 90 ? -16 : 0; else G1.scrollTop += v > g.bottom - 24 ? 16 : v < g.top + 90 ? -16 : 0;
  const x = heads(drag.k).find(x => { const b = x.getBoundingClientRect(); return c ? v >= b.left && v < b.right : v >= b.top && v < b.bottom; }); if (!x) return;
  const got = between(drag.k, drag.a, idOf(drag.k, x)); if (got.join() === drag.got.join()) return;
  if (menu) open(null); drag.got = got; mark(got.length > 1 ? {[drag.k]: got} : null);
});
addEventListener('pointerup', () => { if (drag?.got.length > 1) { moved = true; const m = {[drag.k]: drag.got}; open(m); mark(m); } drag = null; });
$('doc').onclick = e => {
  if (moved) { moved = false; return; }
  const th = e.target.closest('th'); if (!th || busy) return;
  const m = th.dataset.c ? {c: th.dataset.c} : th.dataset.r ? {r: +th.dataset.r} : null; open(m && JSON.stringify(m) !== JSON.stringify(menu) ? m : null);
};
document.addEventListener('pointerdown', e => { if (menu && !e.target.closest('#menu,.grid th,#next,#notes,aside,#llm,#book')) open(null); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && menu) open(null); });
addEventListener('resize', place);
const mapClick = e => { const x = e.target.closest('[data-edge],[data-go],[data-node]'); if (!x || busy) return; if (x.dataset.node) { node = node === x.dataset.node ? null : x.dataset.node; onto(); if ($('dlg').open && $('dlg').className === 'big') bigMap(); } else if (x.dataset.edge) answer({edge: x.dataset.edge}, x); else { if ($('dlg').open) $('dlg').close(); open({c: x.dataset.go}, true); } };
$('ontobody').onclick = mapClick;
const mapKey = e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.closest?.('[data-node]')) { e.preventDefault(); mapClick(e); } }, mapSet = e => { if (e.target.dataset.unused) { keep('unused', e.target.checked); if (node?.[0] === '~') node = null; onto(); if ($('dlg').open) bigMap(); } };
$('ontobody').onkeydown = $('dlg').onkeydown = mapKey; $('ontobody').onchange = $('dlg').onchange = mapSet;
$('dlg').onclick = e => { if (e.target.closest('[data-shut]') || e.target === $('dlg')) $('dlg').close(); else if (e.target.closest('[data-done]')) seal(e.target.closest('[data-done]').dataset.done); else mapClick(e); };
document.addEventListener('click', e => { const b = e.target.closest('[data-book]'); if (b) { book(b.dataset.book === '1' && !(b.closest('#onto') && keep('book'))); place(); } });
$('big').onclick = bigMap;

$('setup').onchange = async e => {
  const t = e.target, v = t.value;
  if (t.name === 'sample') { if (v === '-') { t.value = V.name; if (confirm(`${V.name}과(와) 그 등록 초안을 지울까요?`)) { const d = await act('drop_sample', {}); if (d?.ok) boot(); } } else show(v); }
  else if (t.name === 'model') { keep('model', v); }
  else if (t.name === 'base') { const b = V.forms.find(x => x.dt === v); Object.assign(form, {base: v, layer: b?.layer || '', kind: v}); if (!V.state) render(); else setup(); }
  else if (t.name) { form[t.name] = v; if (!V.state) render(); else { setup(); book(); } }
};
$('setup').onclick = async e => { if ('wide' in e.target.dataset && !busy) { wide = !!e.target.dataset.wide; return setup(); } if (e.target.id !== 'guess' || busy) return; const f = {...form}; const d = await act('guess', {form: f, model: model()}, 'LLM이 표본을 보고 시트, 층, 문서 종류를 골라 보는 중입니다. 10초쯤 걸립니다.'); if (d?.ok) { form = null; render(); } };
$('setup').onsubmit = async e => {
  e.preventDefault(); if (busy) return;
  if (e.target.elements.kind) form.kind = e.target.elements.kind.value; const s = V.setup, f = {...form};
  if (V.state && s && (s.sheet !== f.sheet || s.layer !== f.layer || (s.base || '') !== (f.base || '')) && !confirm('시트나 정보층, 등록 방법을 바꾸면 앞 판정과 직접 정한 것이 사라집니다. 바꿀까요?')) return;
  const d = await act('setup', f, '준비하는 중입니다.'); if (!d?.ok) return;
  form = null; at = -1; wide = false; const j = await act('judge', {model: model()}, `${model()}이(가) ${f.base ? '등록한 양식의 역할마다 맞는 열을 찾고' : 'header 행과 열의 역할을 찾고'} 코드가 검사하는 중입니다. 30초쯤 걸립니다.`);
  if (j?.ok && f.base && !keep('hide:' + V.name + ':' + V.setup.sheet)) { setHidden({r: Array.from({length: V.state.rows.header[0] - 1}, (_, i) => i + 1), c: blanks()}); render(); }      // 처음 맞춘 뒤에는 볼 것만 남긴다. 「다시 보이기」로 되돌린다
};

// ---------------------------------------------------------------- 코파일럿
function changes(a, b) {
  const out = [], d = r => `${r.start}~${r.end}행${r.skip.length ? `, 건너뜀 ${r.skip.join(', ')}` : ''}`;
  if (span(a.rows.header) !== span(b.rows.header)) out.push(['header', span(a.rows.header), span(b.rows.header)]);
  if (d(a.rows) !== d(b.rows)) out.push(['데이터', d(a.rows), d(b.rows)]);
  a.cols.forEach((x, i) => { const p = full(x, a), q = full(b.cols[i], b); if (p !== q) out.push([`${x.col} ${x.head}`, p, q, x.lock]); });
  const h = (S, c) => S.cols.find(x => x.col === c)?.head || c, E = s => new Set(s.edges.map(e => `${h(s, e.a)} → ${e.rel} → ${h(s, e.b)}`)), p = E(a), q = E(b);
  p.forEach(x => q.has(x) || out.push(['관계', x, '없음'])); q.forEach(x => p.has(x) || out.push(['관계', '없음', x]));
  const n = b.blocks.length + b.todo.length, m = a.blocks.length + a.todo.length; if (n !== m) out.push(['정할 것', `${m}개`, `${n}개`]);
  return out;
}
const table = (rows, go) => `<table class="ba"><tr><th></th><th>전</th><th>후</th></tr>${rows.map(([k, a, b, l]) => `<tr><td>${esc(k)}${l ? '<br><span class="tag">직접 정했던 것</span>' : ''}</td><td>${esc(a)}</td><td>${esc(b)}</td></tr>`).join('')}</table><div class="row"><button class="go mini" data-yes="1">${go}</button><button class="mini" data-yes="0">그만두기</button></div>`;
const bubble = m => { const E = m.edit, end = E && E.state !== 'open';
  return `<div class="msg ${m.who === 'me' ? 'me' : ''} ${m.bad ? 'bad' : ''} ${E && !end ? 'wide' : ''}">${m.pick ? `<span class="tag">${esc(m.pick)}</span> ` : ''}${esc(m.text)}${!E ? '' : end ? `<div class="row sub">${E.state === 'done' ? '고쳤습니다.' : '고치지 않았습니다.'}</div>`
    : E.put ? table(Object.entries(E.put).map(([k, v]) => k === 'rows' ? ['header', '정하지 않음', span(v.header)] : [FIELD[k], E.from[k] || '비어 있음', v]), '이대로 넣기')
    : E.head ? table([['header', span(E.before.rows.header), span(E.ops[0].header)]], '고치고 다시 판정') : table(changes(E.before, E.after), '이대로 고치기')}</div>`; };
const picked = () => menu?.c ? `${menu.c} ${C(menu.c) ? nm(menu.c) : '열'}` : menu?.r ? `${menu.r}행` : menu?.rs || menu?.cs ? SPAN(menu) : null;
let kept = null;
function talkPick() { const p = kept = picked() || kept; $('pick').hidden = !p; $('pick').innerHTML = p ? `짚은 곳: <b>${esc(p)}</b> <button type="button" class="mini" id="unpick">풀기</button>` : ''; }
function talk() {
  const g = V.guide, c = V.chat || [], parts = [hi('안녕하세요. 양식 등록의 코파일럿입니다.\n열의 역할을 묻거나 말로 고칠 수 있습니다. 고칠 안을 먼저 보여 드리고, 누르셔야 들어갑니다.'), ...c.map(bubble)];
  if (waiting) parts.push(`<div class="msg me">${esc(waiting)}</div><div class="msg sub" id="wait">원문을 보고 있습니다.</div>`);
  else parts.push(`<div class="msg now"><b>${esc(g ? g.now : V.applied ? '표본 엑셀을 넣어 주세요.' : '준비를 먼저 끝내 주세요.')}</b>${esc(g ? g.todo : V.applied ? '등록하려는 양식으로 된 문서 한 건이면 됩니다.' : '')}</div>`);
  const h = parts.join(''), B2 = $('log'); if (B2.dataset.h !== h) { B2.innerHTML = h; B2.dataset.h = h; B2.scrollTop = B2.scrollHeight; }
  $('clear').hidden = !c.length; const can = !!V.name && V.llm; $('ask').disabled = !can; $('askf').querySelector('button.go').disabled = !can || !!busy; talkPick();
}
$('askf').onclick = e => { if (e.target.id === 'unpick') { kept = null; open(null); } };
$('askf').onsubmit = async e => {
  e.preventDefault(); const text = $('ask').value.trim(); if (!text || busy) return;
  const p = kept; $('ask').value = ''; $('ask').style.height = ''; waiting = text; const run = act('ask', {text, pick: p, form, model: model()}, '코파일럿이 보고 있습니다.');
  await run.finally(() => { waiting = null; }); render();
};
$('ask').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askf').requestSubmit(); } };
$('ask').oninput = () => { $('ask').style.height = 'auto'; $('ask').style.height = $('ask').scrollHeight + 2 + 'px'; };
$('log').onclick = async e => { const b = e.target.closest('[data-yes]'); if (!b || busy) return; const yes = b.dataset.yes === '1', early = !V.state; const d = await act('answer', {yes}, yes ? '고치고 다시 검사하는 중입니다.' : '닫는 중입니다.'); if (d?.ok && yes && early) { form = null; render(); } };
$('clear').onclick = () => { if (!busy && confirm('대화를 지울까요? 판정은 그대로 있습니다.')) act('clear', {}, '지우는 중입니다.'); };

async function boot() {
  try { V = await (await fetch('/api/register', {cache: 'no-store'})).json(); G = form = menu = null; const h = decodeURIComponent(location.hash.slice(1)), n = V.samples.includes(h) ? h : V.samples[0]; if (V.applied && n) await show(n); else render(); const c = CAME.get('col'); if (c && n === h && C(c)) open({c}, true); else if (c && !note) { note = '고치려던 열을 찾지 못했습니다. 그 양식의 표본이 지워졌는지 확인하세요.'; render(); } }
  catch (e) { $('doc').innerHTML = '<div class="problem"><b>서버에 연결하지 못했습니다.</b></div>'; }
}
boot();
