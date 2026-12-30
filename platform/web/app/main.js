// 메인 — 지금 온톨로지에 든 것을 보이고, 눌러서 종류 → 노드 → 값과 관계까지 내려간다. 읽기만 한다. 자리는 주소의 # 뒤에 적는다.
'use strict';
let V = null, waiting = null, sent = 0;
const body = $('body'), nf = n => Number(n || 0).toLocaleString('ko'), enc = encodeURIComponent;
const get = async u => { const r = await fetch(u, {cache: 'no-store'}), d = await r.json(); if (!r.ok) throw Error(d.why || '읽지 못했습니다.'); return d; };
const A = (h, t) => `<a href="${h}">${t}</a>`, K = k => `#k=${enc(k)}`, N = i => `#n=${enc(i)}`, R = (a, r, b) => `#r=${enc([a, r, b].join('|'))}`;
const crumb = (...xs) => `<nav class="crumb" aria-label="지금 자리">${[A('#', '메인'), ...xs].join('<span>›</span>')}</nav>`;
const state = d => d.need ? '양식 등록 필요' : d.prose ? `산문, 목차 ${d.prose.ok}/${d.prose.all} 시트 정함` : d.put ? `${nf(d.put.rows)}행 가운데 ${nf(d.put.in)}행 들어감` : '아직 넣지 않음';
const from = ps => ps.map(p => { const m = /^(.*?)#(.*)!R(\d+)$/.exec(p); return esc(m ? `${m[1]}, ${m[2]} 시트 ${m[3]}행` : p); }).join('<br>');
const hue = l => { const i = V.layers.indexOf(l); return i < 0 ? '#7b8494' : OMap.PAL[i % OMap.PAL.length]; }, dot = l => `<i class="dot" style="background:${hue(l)}"></i>`;
const table = (heads, rows, none) => rows.length ? `<table class="list"><thead><tr>${heads.map(h => `<th${h[0] === '#' ? ' class="n"' : ''}>${h.replace('#', '')}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>` : `<p class="none">${none}</p>`;
const more = d => d.start + d.rows.length < d.total ? `<p><button type="button" class="mini" data-more="${d.start + d.rows.length}">${nf(d.total - d.start - d.rows.length)}개 더 보기</button></p>` : '';

function home() {
  const c = V.counts, docs = V.docs.slice().sort((a, b) => b.up.localeCompare(a.up));
  const stat = (h, t, n) => `<a href="${h}"><span>${t}</span><b>${nf(n)}</b></a>`;
  body.innerHTML = `<h1 class="vh">메인</h1>
    <section><h2>현황</h2><div class="stats">${stat('/ingest', '문서', c.docs)}${stat('#k=*', '노드', c.nodes)}${stat('#r=*', '관계', c.edges)}${stat('/ingest', '확인할 것', c.later)}</div></section>
    <div class="mid"><section class="box"><h2>온톨로지 맵</h2><div id="omap"></div></section>
      <section class="box"><h2>종류</h2>${table(['종류', '정보층', '#노드', '#관계'], V.kinds.map(k => `<tr><td>${dot(k.layer)}${A(K(k.name), esc(k.name))}</td><td>${esc(k.layer || '')}</td><td class="n">${nf(k.n)}</td><td class="n">${nf(k.rels)}</td></tr>`), '종류가 없습니다.')}</section></div>
    <section class="box"><h2>문서</h2>${table(['이름', '양식', '상태', '#확인할 것', '올린 날'], docs.slice(0, 8).map(d => `<tr><td>${A(`/ingest#${enc(d.name)}`, esc(d.name))}</td><td>${esc(d.form || '')}</td><td>${state(d)}</td><td class="n">${nf(d.later)}</td><td>${esc(d.up)}</td></tr>`), `올린 문서가 없습니다. ${A('/ingest', '문서 인입에서 올리기')}`)}
      ${docs.length > 8 ? `<p>${A('/ingest', `문서 ${nf(docs.length)}개 모두 보기`)}</p>` : ''}</section>
    <section class="box"><h2>모델</h2>${table(['하는 일', '모델'], V.models.map(m => `<tr><td>${esc(m.job)}</td><td>${esc(m.model)}</td></tr>`), 'LLM이 연결되어 있지 않습니다.')}</section>`;
  OMap.draw($('omap'), V, (what, v) => { location.hash = what === 'k' ? K(v) : `#r=${enc(v)}`; });
}

async function kind(k, q = '') {
  const all = k === '*', K0 = V.kinds.find(x => x.name === k), url = s => `/api/main/nodes?kind=${all ? '' : enc(k)}&q=${enc(q)}&start=${s}`;
  const row = n => `<tr><td>${A(N(n.id), esc(n.name))}</td>${all ? `<td>${dot(n.layer)}${esc(n.kind)}</td>` : ''}<td>${esc(n.up)}</td><td class="n">${nf(n.vals)}</td><td class="n">${nf(n.rels)}</td><td>${n.docs.map(esc).join(', ')}</td></tr>`;
  const heads = ['이름', ...(all ? ['종류'] : []), '위', '#값', '#관계', '나온 문서'];
  const d = await get(url(0));
  body.innerHTML = `${crumb(all ? '모든 노드' : esc(k))}<h1>${all ? '모든 노드' : `${dot(K0?.layer)}${esc(k)}`}</h1>
    <div class="bar"><span>${all ? '' : `${esc(K0?.layer || '')} 층, `}<b id="tot">${nf(d.total)}</b>개</span><input type="search" id="q" value="${esc(q)}" placeholder="이름으로 찾기" aria-label="이름으로 찾기"></div>
    <div id="rows">${table(heads, d.rows.map(row), q ? '찾는 이름이 없습니다.' : '아직 이 종류의 노드가 없습니다. 문서를 넣으면 생깁니다.')}${more(d)}</div>`;
  let t = 0; $('q').oninput = e => { clearTimeout(t); t = setTimeout(async () => { q = e.target.value.trim(); const x = await get(url(0)); $('tot').textContent = nf(x.total); $('rows').innerHTML = table(heads, x.rows.map(row), '찾는 이름이 없습니다.') + more(x); }, 250); };
  $('rows').onclick = async e => { const b = e.target.closest('[data-more]'); if (!b) return; const x = await get(url(b.dataset.more)); b.parentNode.remove(); $('rows').querySelector('tbody').insertAdjacentHTML('beforeend', x.rows.map(row).join('')); $('rows').insertAdjacentHTML('beforeend', more(x)); };
}

async function node(i) {
  const n = await get(`/api/main/node?id=${enc(i)}`), me = `<b>${esc(n.name)}</b>`, o = x => `${A(N(x.id), esc(x.name))} <span class="k">${esc(x.kind)}</span>`;
  const rels = [...n.out.map(x => `<tr><td>${me}</td><td>${esc(x.rel)}</td><td>${o(x)}</td><td>${from(x.from)}</td></tr>`), ...n.in.map(x => `<tr><td>${o(x)}</td><td>${esc(x.rel)}</td><td>${me}</td><td>${from(x.from)}</td></tr>`)];
  body.innerHTML = `${crumb(A(K(n.kind), esc(n.kind)), esc(n.name))}<h1>${dot(n.layer)}${esc(n.name)}</h1>
    <dl class="facts"><dt>종류</dt><dd>${A(K(n.kind), esc(n.kind))}</dd><dt>정보층</dt><dd>${esc(n.layer || '')}</dd>${n.up ? `<dt>위</dt><dd>${esc(n.up)}</dd>` : ''}${n.aliases.length ? `<dt>다른 표기</dt><dd>${n.aliases.map(esc).join(', ')}</dd>` : ''}${n.from.length ? `<dt>나온 곳</dt><dd>${from(n.from)}</dd>` : ''}</dl>
    <section class="box"><h2>값 ${nf(n.attrs.length)}</h2>${table(['항목', '값', '적용 범위', '나온 곳'], n.attrs.map(a => `<tr><td>${esc(a.name)}</td><td>${esc(a.value)}</td><td>${esc(a.on)}</td><td>${from(a.from)}</td></tr>`), '붙은 값이 없습니다.')}</section>
    ${n.texts.length ? `<section class="box"><h2>글 ${nf(n.texts.length)}</h2>${table(['항목', '글', '나온 곳'], n.texts.map(a => `<tr><td>${esc(a.name)}</td><td>${esc(a.value)}</td><td>${from(a.from)}</td></tr>`), '')}</section>` : ''}
    <section class="box"><h2>관계 ${nf(n.n_out + n.n_in)}</h2>${table(['무엇이', '관계', '무엇에', '나온 곳'], rels, '이어진 관계가 없습니다.')}${rels.length < n.n_out + n.n_in ? `<p class="none">앞의 ${nf(rels.length)}개만 보였습니다.</p>` : ''}</section>`;
}

async function rel(key) {
  if (key === '*') {
    body.innerHTML = `${crumb('관계')}<h1>관계</h1>${table(['무엇이', '관계', '무엇에', '뜻', '#이어진 수'], V.lines.slice().sort((a, b) => b.n - a.n).map(x => `<tr><td>${esc(x.src)}</td><td>${x.n ? A(R(x.src, x.rel, x.dst), esc(x.rel)) : esc(x.rel)}</td><td>${esc(x.dst)}</td><td>${esc(x.what || '')}</td><td class="n">${nf(x.n)}</td></tr>`), '설정에 관계가 없습니다.')}`;
    return;
  }
  const [a, r, b] = key.split('|'), url = s => `/api/main/pairs?src=${enc(a)}&rel=${enc(r)}&dst=${enc(b)}&start=${s}`, d = await get(url(0)), two = x => `${A(N(x.id), esc(x.name))}${x.up ? ` <span class="k">${esc(x.up)}</span>` : ''}`;
  const row = x => `<tr><td>${two(x.a)}</td><td>${esc(r)}</td><td>${two(x.b)}</td><td>${from(x.from)}</td></tr>`;
  body.innerHTML = `${crumb(A('#r=*', '관계'), `${esc(a)} ${esc(r)} ${esc(b)}`)}<h1>${esc(a)} <span class="k">${esc(r)}</span> ${esc(b)}</h1>
    <div class="bar"><span><b>${nf(d.total)}</b>개</span></div><div id="rows">${table([esc(a), '관계', esc(b), '나온 곳'], d.rows.map(row), '아직 이어진 것이 없습니다.')}${more(d)}</div>`;
  $('rows').onclick = async e => { const m = e.target.closest('[data-more]'); if (!m) return; const x = await get(url(m.dataset.more)); m.parentNode.remove(); $('rows').querySelector('tbody').insertAdjacentHTML('beforeend', x.rows.map(row).join('')); $('rows').insertAdjacentHTML('beforeend', more(x)); };
}

async function render() {
  const h = Object.fromEntries(new URLSearchParams(location.hash.slice(1)));
  if (!V.ready) { body.innerHTML = `<h1>메인</h1><p>아직 준비가 끝나지 않았습니다. 정보층과 공정 골격을 먼저 넣어 주세요.</p><p><a class="go" href="/prepare">준비로 가기</a></p>`; return; }
  try { await (h.k ? kind(h.k) : h.n ? node(h.n) : h.r ? rel(h.r) : home()); } catch (e) { body.innerHTML = `${crumb('없는 자리')}<div class="problem"><b>보여 드리지 못했습니다.</b>${esc(e.message)}</div>`; }
  body.scrollTop = 0;
}

// ---------------------------------------------------------------- 코파일럿: 현황을 묻는다. 고치지 않는다
const ASKS = ['지금 뭐부터 하면 돼?', '어떤 종류가 가장 많이 들어 있어?', '아직 안 들어간 문서가 있어?'];
function talk(err) {
  const c = V.chat || [], m = x => `<div class="msg ${x.who === 'me' ? 'me' : ''} ${x.bad ? 'bad' : ''}">${esc(x.text)}${x.at ? `<time>${esc(x.at)}</time>` : ''}</div>`;
  $('log').innerHTML = hi('안녕하세요. 메인 화면의 코파일럿입니다.\n지금 무엇이 얼마나 들어 있는지, 다음에 무엇을 하면 되는지 물어보세요.') + c.map(m).join('')
    + (waiting ? `<div class="msg me">${esc(waiting)}</div><div class="msg dots" id="wait" aria-label="답을 쓰는 중"><i></i><i></i><i></i></div>` : '') + (err ? `<div class="msg bad" role="alert">${esc(err)}</div>` : '')
    + (!V.llm ? '<div class="msg">LLM이 연결되어 있지 않아 대화는 할 수 없습니다.</div>' : !waiting && V.ready ? `<div class="chips">${ASKS.map(q => `<button type="button" data-q="1">${q}</button>`).join('')}</div>` : '');
  $('log').scrollTop = 1e6; $('clear').hidden = !c.length;
}
async function send(name, b) { const r = await fetch('/api/main/' + name, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b || {})}).catch(() => null), d = r ? await r.json() : {ok: false, why: '서버와 연결이 끊겼습니다.'}; if (d.view) V = {...V, chat: d.view.chat}; return d; }
async function ask(text) {
  text = text.trim(); if (!text || waiting) return;
  waiting = text; sent++; talk();
  const d = await send('ask', {text}); waiting = null;
  if (!d.ok) V.chat = (await get('/api/main')).chat;
  talk(d.ok || V.chat.at(-1)?.bad ? '' : d.why);
}
$('askf').onsubmit = e => { e.preventDefault(); const t = $('ask').value; $('ask').value = ''; ask(t); };
$('ask').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('askf').requestSubmit(); } };
$('log').onclick = e => { const b = e.target.closest('[data-q]'); if (b) ask(b.textContent); };
$('clear').onclick = async () => { await send('clear'); talk(); };

async function load() { try { V = await get('/api/main'); } catch (e) { body.innerHTML = `<div class="problem"><b>읽지 못했습니다.</b>${esc(e.message)}</div>`; return; } await render(); talk(); }
window.onhashchange = render;
document.addEventListener('visibilitychange', () => { if (!document.hidden && V && !waiting) load(); });
load();
